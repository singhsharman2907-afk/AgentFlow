from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.orchestrator import WorkflowOrchestrator
from app.api.deps import get_auth_user, get_orchestrator, get_session_factory
from app.core.database import get_db
from app.core.rate_limit import enforce_api_rate_limit
from app.models.user import User
from app.schemas.execution import (
    AgentStepResponse,
    ApprovalCheckpointResponse,
    ApprovalDecisionRequest,
    QuickRunRequest,
    WorkflowExecutionDetailResponse,
    WorkflowExecutionResponse,
)
from app.services import execution_service

router = APIRouter(prefix="/executions", tags=["Executions"])


@router.get("", response_model=list[WorkflowExecutionResponse])
async def list_executions(
    limit: int = 50,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> list[WorkflowExecutionResponse]:
    items = await execution_service.list_executions(db, user.id, limit=min(max(limit, 1), 200))
    return [WorkflowExecutionResponse.model_validate(e) for e in items]


@router.post(
    "/quick-run",
    response_model=WorkflowExecutionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_api_rate_limit)],
)
async def quick_run(
    payload: QuickRunRequest,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
    session_factory: async_sessionmaker[AsyncSession] = Depends(get_session_factory),
    orchestrator: WorkflowOrchestrator | None = Depends(get_orchestrator),
) -> WorkflowExecutionResponse:
    execution = await execution_service.quick_run_execution(
        db,
        user_id=user.id,
        input_prompt=payload.input_prompt,
        workflow_id=payload.workflow_id,
        require_human_approval=payload.require_human_approval,
        requested_provider=payload.provider,
        requested_model=payload.model_name,
        session_factory=session_factory,
        orchestrator=orchestrator,
    )
    return WorkflowExecutionResponse.model_validate(execution)


@router.get("/{execution_id}", response_model=WorkflowExecutionDetailResponse)
async def get_execution(
    execution_id: str,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> WorkflowExecutionDetailResponse:
    exc = await execution_service.get_execution_owned(db, execution_id, user.id, with_details=True)
    base = WorkflowExecutionResponse.model_validate(exc).model_dump()
    return WorkflowExecutionDetailResponse(
        **base,
        steps=[AgentStepResponse.model_validate(s) for s in exc.steps],
        checkpoints=[ApprovalCheckpointResponse.model_validate(c) for c in exc.checkpoints],
        workflow_name=exc.workflow.name if exc.workflow else "",
        graph_definition=exc.workflow.graph_definition if exc.workflow else {},
    )


@router.post("/{execution_id}/approve", response_model=WorkflowExecutionResponse)
async def approve_execution(
    execution_id: str,
    payload: ApprovalDecisionRequest,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
    session_factory: async_sessionmaker[AsyncSession] = Depends(get_session_factory),
    orchestrator: WorkflowOrchestrator | None = Depends(get_orchestrator),
) -> WorkflowExecutionResponse:
    exc = await execution_service.decide_approval(
        db,
        execution_id=execution_id,
        user_id=user.id,
        payload=payload,
        session_factory=session_factory,
        orchestrator=orchestrator,
    )
    return WorkflowExecutionResponse.model_validate(exc)


@router.post("/{execution_id}/retry", response_model=WorkflowExecutionResponse)
async def retry_execution(
    execution_id: str,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
    session_factory: async_sessionmaker[AsyncSession] = Depends(get_session_factory),
    orchestrator: WorkflowOrchestrator | None = Depends(get_orchestrator),
) -> WorkflowExecutionResponse:
    exc = await execution_service.retry_execution(
        db,
        execution_id=execution_id,
        user_id=user.id,
        session_factory=session_factory,
        orchestrator=orchestrator,
    )
    return WorkflowExecutionResponse.model_validate(exc)


@router.post("/{execution_id}/cancel", response_model=WorkflowExecutionResponse)
async def cancel_execution(
    execution_id: str,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> WorkflowExecutionResponse:
    exc = await execution_service.cancel_execution(db, execution_id, user.id)
    return WorkflowExecutionResponse.model_validate(exc)


@router.delete("/{execution_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_execution(
    execution_id: str,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await execution_service.delete_execution(db, execution_id, user.id)


@router.get("/{execution_id}/export")
async def export_markdown(
    execution_id: str,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    exc = await execution_service.get_execution_owned(db, execution_id, user.id, with_details=True)
    report_body = exc.final_report or f"# Execution Report ({exc.status})\n\nNo final report was generated."
    header = (
        f"<!-- Generated by AgentFlow | Execution ID: {exc.id} | Status: {exc.status} "
        f"| Tokens: {exc.total_tokens} | Duration: {exc.duration_ms or 0}ms -->\n\n"
    )
    content = header + report_body
    return Response(
        content=content,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="agentflow-report-{exc.id[:8]}.md"'
        },
    )
