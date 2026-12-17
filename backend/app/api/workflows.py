from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.orchestrator import WorkflowOrchestrator
from app.api.deps import get_auth_user, get_orchestrator, get_session_factory
from app.core.database import get_db
from app.core.rate_limit import enforce_api_rate_limit
from app.models.user import User
from app.schemas.execution import ExecuteWorkflowRequest, WorkflowExecutionResponse
from app.schemas.workflow import WorkflowCreateRequest, WorkflowResponse, WorkflowUpdateRequest
from app.services import execution_service, workflow_service

router = APIRouter(prefix="/workflows", tags=["Workflows"])


@router.get("", response_model=list[WorkflowResponse])
async def list_workflows(
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> list[WorkflowResponse]:
    workflows = await workflow_service.list_workflows(db, user.id)
    return [WorkflowResponse.model_validate(w) for w in workflows]


@router.post("", response_model=WorkflowResponse, status_code=status.HTTP_201_CREATED)
async def create_workflow(
    payload: WorkflowCreateRequest,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> WorkflowResponse:
    wf = await workflow_service.create_workflow(db, user.id, payload)
    return WorkflowResponse.model_validate(wf)


@router.get("/{workflow_id}", response_model=WorkflowResponse)
async def get_workflow(
    workflow_id: str,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> WorkflowResponse:
    wf = await workflow_service.get_workflow_owned(db, workflow_id, user.id)
    return WorkflowResponse.model_validate(wf)


@router.patch("/{workflow_id}", response_model=WorkflowResponse)
async def update_workflow(
    workflow_id: str,
    payload: WorkflowUpdateRequest,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> WorkflowResponse:
    wf = await workflow_service.update_workflow(db, workflow_id, user.id, payload)
    return WorkflowResponse.model_validate(wf)


@router.delete("/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_workflow(
    workflow_id: str,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await workflow_service.delete_workflow(db, workflow_id, user.id)


@router.post(
    "/{workflow_id}/execute",
    response_model=WorkflowExecutionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_api_rate_limit)],
)
async def execute_workflow(
    workflow_id: str,
    payload: ExecuteWorkflowRequest,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
    session_factory: async_sessionmaker[AsyncSession] = Depends(get_session_factory),
    orchestrator: WorkflowOrchestrator | None = Depends(get_orchestrator),
) -> WorkflowExecutionResponse:
    execution = await execution_service.start_execution(
        db,
        user_id=user.id,
        workflow_id=workflow_id,
        input_prompt=payload.input_prompt,
        require_human_approval=payload.require_human_approval,
        requested_provider=payload.provider,
        requested_model=payload.model_name,
        session_factory=session_factory,
        orchestrator=orchestrator,
    )
    return WorkflowExecutionResponse.model_validate(execution)
