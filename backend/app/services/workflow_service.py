from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, ForbiddenError, NotFoundError
from app.models.workflow import Workflow
from app.schemas.workflow import WorkflowCreateRequest, WorkflowUpdateRequest


def _validate_graph(graph_dict: dict) -> None:
    nodes = graph_dict.get("nodes", [])
    if not nodes:
        raise AppError("Workflow must contain at least one node", status_code=400, code="invalid_graph")
    node_ids = {n["id"] for n in nodes}
    for edge in graph_dict.get("edges", []):
        if edge.get("source") not in node_ids or edge.get("target") not in node_ids:
            raise AppError(
                f"Edge '{edge.get('id')}' references an unknown node",
                status_code=400,
                code="invalid_graph",
            )


async def list_workflows(db: AsyncSession, user_id: str) -> list[Workflow]:
    result = await db.execute(
        select(Workflow).where(Workflow.user_id == user_id).order_by(Workflow.updated_at.desc())
    )
    return list(result.scalars().all())


async def get_workflow_owned(db: AsyncSession, workflow_id: str, user_id: str) -> Workflow:
    result = await db.execute(select(Workflow).where(Workflow.id == workflow_id))
    wf = result.scalar_one_or_none()
    if not wf:
        raise NotFoundError("Workflow")
    if wf.user_id != user_id:
        raise ForbiddenError("You do not own this workflow")
    return wf


async def create_workflow(db: AsyncSession, user_id: str, payload: WorkflowCreateRequest) -> Workflow:
    graph_dict = payload.graph_definition.model_dump()
    _validate_graph(graph_dict)

    wf = Workflow(
        user_id=user_id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        graph_definition=graph_dict,
        config=payload.config.model_dump(),
        is_template=False,
    )
    db.add(wf)
    await db.commit()
    await db.refresh(wf)
    return wf


async def update_workflow(
    db: AsyncSession, workflow_id: str, user_id: str, payload: WorkflowUpdateRequest
) -> Workflow:
    wf = await get_workflow_owned(db, workflow_id, user_id)
    if payload.name is not None:
        wf.name = payload.name.strip()
    if payload.description is not None:
        wf.description = payload.description.strip()
    if payload.graph_definition is not None:
        graph_dict = payload.graph_definition.model_dump()
        _validate_graph(graph_dict)
        wf.graph_definition = graph_dict
    if payload.config is not None:
        wf.config = payload.config.model_dump()
    await db.commit()
    await db.refresh(wf)
    return wf


async def delete_workflow(db: AsyncSession, workflow_id: str, user_id: str) -> None:
    wf = await get_workflow_owned(db, workflow_id, user_id)
    await db.delete(wf)
    await db.commit()
