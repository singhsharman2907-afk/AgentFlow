from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from app.agents.orchestrator import WorkflowOrchestrator
from app.core.database import AsyncSessionLocal
from app.core.exceptions import AppError, ForbiddenError, NotFoundError
from app.models.agent import Agent
from app.models.workflow import ApprovalCheckpoint, Workflow, WorkflowExecution
from app.schemas.execution import ApprovalDecisionRequest
from app.services.settings_service import resolve_provider_credentials
from app.services.workflow_service import get_workflow_owned
from app.services.ws_manager import ws_manager

_active_tasks: dict[str, asyncio.Task[Any]] = {}


def utcnow() -> datetime:
    return datetime.now(UTC)


async def list_executions(db: AsyncSession, user_id: str, limit: int = 50) -> list[WorkflowExecution]:
    result = await db.execute(
        select(WorkflowExecution)
        .where(WorkflowExecution.user_id == user_id)
        .order_by(WorkflowExecution.started_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())


async def get_execution_owned(
    db: AsyncSession, execution_id: str, user_id: str, with_details: bool = False
) -> WorkflowExecution:
    stmt = select(WorkflowExecution).where(WorkflowExecution.id == execution_id)
    if with_details:
        stmt = stmt.options(
            selectinload(WorkflowExecution.steps),
            selectinload(WorkflowExecution.checkpoints),
            selectinload(WorkflowExecution.workflow),
        )
    result = await db.execute(stmt)
    exc = result.scalar_one_or_none()
    if not exc:
        raise NotFoundError("Workflow execution")
    if exc.user_id != user_id:
        raise ForbiddenError("You do not own this workflow execution")
    return exc


async def delete_execution(db: AsyncSession, execution_id: str, user_id: str) -> None:
    exc = await get_execution_owned(db, execution_id, user_id)
    task = _active_tasks.get(execution_id)
    if task and not task.done():
        task.cancel()
    await db.delete(exc)
    await db.commit()


async def _run_execution_task(
    *,
    execution_id: str,
    user_id: str,
    provider: str,
    model_name: str,
    api_key: str,
    base_url: str,
    config_override: dict[str, Any],
    resume_state: dict[str, Any] | None,
    session_factory: async_sessionmaker[AsyncSession],
    orchestrator: WorkflowOrchestrator,
) -> None:
    async with session_factory() as db:
        try:
            result = await db.execute(
                select(WorkflowExecution)
                .where(WorkflowExecution.id == execution_id)
                .options(selectinload(WorkflowExecution.workflow))
            )
            execution = result.scalar_one_or_none()
            if not execution:
                return

            agents_res = await db.execute(select(Agent).where(Agent.user_id == user_id))
            agents = list(agents_res.scalars().all())
            agents_by_role = {a.role: a for a in agents}
            agents_by_id = {a.id: a for a in agents}

            wf_config = dict(execution.workflow.config or {})
            wf_config.update(config_override)

            async def _emit(event_type: str, payload: dict[str, Any]) -> None:
                await ws_manager.broadcast(execution_id, event_type, payload)

            await orchestrator.execute(
                db=db,
                execution=execution,
                graph_definition=execution.workflow.graph_definition,
                workflow_config=wf_config,
                agents_by_role=agents_by_role,
                agents_by_id=agents_by_id,
                provider=provider,
                model_name=model_name,
                api_key=api_key,
                base_url=base_url,
                emit_event=_emit,
                resume_state=resume_state,
            )
        except asyncio.CancelledError:
            res = await db.execute(select(WorkflowExecution).where(WorkflowExecution.id == execution_id))
            exc_row = res.scalar_one_or_none()
            if exc_row and exc_row.status == "running":
                exc_row.status = "cancelled"
                exc_row.completed_at = utcnow()
                exc_row.error_message = "Execution cancelled by user"
                await db.commit()
                await ws_manager.broadcast(execution_id, "execution_failed", {"error": exc_row.error_message})
        except Exception as exc:
            res = await db.execute(select(WorkflowExecution).where(WorkflowExecution.id == execution_id))
            exc_row = res.scalar_one_or_none()
            if exc_row:
                exc_row.status = "failed"
                exc_row.error_message = str(exc)
                exc_row.completed_at = utcnow()
                await db.commit()
            await ws_manager.broadcast(execution_id, "execution_failed", {"error": str(exc)})
        finally:
            _active_tasks.pop(execution_id, None)


def _schedule_execution_task(**kwargs: Any) -> asyncio.Task[Any]:
    execution_id = kwargs["execution_id"]
    task = asyncio.create_task(_run_execution_task(**kwargs))
    _active_tasks[execution_id] = task
    return task


async def start_execution(
    db: AsyncSession,
    *,
    user_id: str,
    workflow_id: str,
    input_prompt: str,
    require_human_approval: bool | None = None,
    requested_provider: str | None = None,
    requested_model: str | None = None,
    session_factory: async_sessionmaker[AsyncSession] = AsyncSessionLocal,
    orchestrator: WorkflowOrchestrator | None = None,
    run_inline: bool = False,
) -> WorkflowExecution:
    workflow = await get_workflow_owned(db, workflow_id, user_id)

    wf_cfg = dict(workflow.config or {})
    provider, model_name, api_key, base_url = await resolve_provider_credentials(
        db,
        user_id=user_id,
        requested_provider=requested_provider or wf_cfg.get("provider"),
        requested_model=requested_model or wf_cfg.get("model_name"),
    )

    if orchestrator is None and not api_key and not (provider == "openai" and base_url):
        raise AppError(
            f"No API key configured for '{provider}'. Add one in Settings or set it in .env before running workflows.",
            status_code=400,
            code="missing_api_key",
        )

    config_override: dict[str, Any] = {}
    if require_human_approval is not None:
        config_override["require_human_approval"] = require_human_approval

    execution = WorkflowExecution(
        workflow_id=workflow.id,
        user_id=user_id,
        input_prompt=input_prompt.strip(),
        status="running",
        state_snapshot={"config_override": config_override, "provider": provider, "model_name": model_name},
    )
    db.add(execution)
    await db.commit()
    await db.refresh(execution)

    orch = orchestrator or WorkflowOrchestrator()
    task_kwargs = dict(
        execution_id=execution.id,
        user_id=user_id,
        provider=provider,
        model_name=model_name,
        api_key=api_key,
        base_url=base_url,
        config_override=config_override,
        resume_state=None,
        session_factory=session_factory,
        orchestrator=orch,
    )

    if run_inline:
        await _run_execution_task(**task_kwargs)
        await db.refresh(execution)
    else:
        _schedule_execution_task(**task_kwargs)

    return execution


async def quick_run_execution(
    db: AsyncSession,
    *,
    user_id: str,
    input_prompt: str,
    workflow_id: str | None = None,
    require_human_approval: bool = False,
    requested_provider: str | None = None,
    requested_model: str | None = None,
    session_factory: async_sessionmaker[AsyncSession] = AsyncSessionLocal,
    orchestrator: WorkflowOrchestrator | None = None,
    run_inline: bool = False,
) -> WorkflowExecution:
    target_wf_id = workflow_id
    if not target_wf_id:
        res = await db.execute(
            select(Workflow)
            .where(Workflow.user_id == user_id)
            .order_by(Workflow.is_template.desc(), Workflow.created_at.asc())
            .limit(1)
        )
        wf = res.scalar_one_or_none()
        if not wf:
            raise NotFoundError("Default workflow")
        target_wf_id = wf.id

    return await start_execution(
        db,
        user_id=user_id,
        workflow_id=target_wf_id,
        input_prompt=input_prompt,
        require_human_approval=require_human_approval,
        requested_provider=requested_provider,
        requested_model=requested_model,
        session_factory=session_factory,
        orchestrator=orchestrator,
        run_inline=run_inline,
    )


async def decide_approval(
    db: AsyncSession,
    *,
    execution_id: str,
    user_id: str,
    payload: ApprovalDecisionRequest,
    session_factory: async_sessionmaker[AsyncSession] = AsyncSessionLocal,
    orchestrator: WorkflowOrchestrator | None = None,
    run_inline: bool = False,
) -> WorkflowExecution:
    execution = await get_execution_owned(db, execution_id, user_id, with_details=True)
    if execution.status != "awaiting_approval":
        raise AppError("Execution is not awaiting human approval", status_code=400, code="invalid_state")

    pending_cp: ApprovalCheckpoint | None = next(
        (cp for cp in reversed(execution.checkpoints) if cp.status == "pending"),
        None,
    )
    if not pending_cp:
        raise AppError("No pending approval checkpoint found", status_code=400, code="invalid_state")

    status_map = {"approve": "approved", "revise": "revise", "reject": "rejected"}
    pending_cp.status = status_map[payload.decision]
    pending_cp.reviewer_comment = payload.comment.strip()
    pending_cp.decided_at = utcnow()

    snapshot = dict(execution.state_snapshot or {})
    snapshot["approval_status"] = status_map[payload.decision]
    snapshot["approval_comment"] = payload.comment.strip()
    snapshot["paused_for_approval"] = False

    if payload.decision == "reject":
        execution.status = "cancelled"
        execution.error_message = payload.comment.strip() or "Rejected at human approval checkpoint"
        execution.completed_at = utcnow()
        execution.state_snapshot = snapshot
        await db.commit()
        await ws_manager.broadcast(execution.id, "execution_failed", {"error": execution.error_message})
        return execution

    execution.status = "running"
    execution.state_snapshot = snapshot
    await db.commit()

    provider, model_name, api_key, base_url = await resolve_provider_credentials(
        db,
        user_id=user_id,
        requested_provider=snapshot.get("provider"),
        requested_model=snapshot.get("model_name"),
    )

    orch = orchestrator or WorkflowOrchestrator()
    task_kwargs = dict(
        execution_id=execution.id,
        user_id=user_id,
        provider=provider,
        model_name=model_name,
        api_key=api_key,
        base_url=base_url,
        config_override=snapshot.get("config_override", {}),
        resume_state=snapshot,
        session_factory=session_factory,
        orchestrator=orch,
    )

    if run_inline:
        await _run_execution_task(**task_kwargs)
        await db.refresh(execution)
    else:
        _schedule_execution_task(**task_kwargs)

    return execution


async def retry_execution(
    db: AsyncSession,
    *,
    execution_id: str,
    user_id: str,
    session_factory: async_sessionmaker[AsyncSession] = AsyncSessionLocal,
    orchestrator: WorkflowOrchestrator | None = None,
    run_inline: bool = False,
) -> WorkflowExecution:
    execution = await get_execution_owned(db, execution_id, user_id, with_details=True)
    if execution.status not in {"failed", "cancelled"}:
        raise AppError("Only failed or cancelled executions can be retried", status_code=400, code="invalid_state")

    snapshot = dict(execution.state_snapshot or {})
    snapshot["error_message"] = ""
    snapshot["paused_for_approval"] = False

    provider, model_name, api_key, base_url = await resolve_provider_credentials(
        db,
        user_id=user_id,
        requested_provider=snapshot.get("provider"),
        requested_model=snapshot.get("model_name"),
    )

    if orchestrator is None and not api_key and not (provider == "openai" and base_url):
        raise AppError(
            f"No API key configured for '{provider}'. Add one in Settings or .env before retrying.",
            status_code=400,
            code="missing_api_key",
        )

    execution.status = "running"
    execution.error_message = None
    execution.completed_at = None
    execution.state_snapshot = snapshot
    await db.commit()

    orch = orchestrator or WorkflowOrchestrator()
    task_kwargs = dict(
        execution_id=execution.id,
        user_id=user_id,
        provider=provider,
        model_name=model_name,
        api_key=api_key,
        base_url=base_url,
        config_override=snapshot.get("config_override", {}),
        resume_state=snapshot,
        session_factory=session_factory,
        orchestrator=orch,
    )

    if run_inline:
        await _run_execution_task(**task_kwargs)
        await db.refresh(execution)
    else:
        _schedule_execution_task(**task_kwargs)

    return execution


async def cancel_execution(db: AsyncSession, execution_id: str, user_id: str) -> WorkflowExecution:
    execution = await get_execution_owned(db, execution_id, user_id)
    if execution.status not in {"pending", "running", "awaiting_approval"}:
        raise AppError("Execution is already finished", status_code=400, code="invalid_state")

    task = _active_tasks.get(execution_id)
    if task and not task.done():
        task.cancel()

    execution.status = "cancelled"
    execution.completed_at = utcnow()
    execution.error_message = "Cancelled by user"
    await db.commit()
    await ws_manager.broadcast(execution.id, "execution_failed", {"error": execution.error_message})
    return execution
