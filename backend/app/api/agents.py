from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_auth_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.agent import AgentCreateRequest, AgentResponse, AgentUpdateRequest
from app.services import agent_service

router = APIRouter(prefix="/agents", tags=["Agents"])


@router.get("", response_model=list[AgentResponse])
async def list_agents(
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> list[AgentResponse]:
    agents = await agent_service.list_agents(db, user.id)
    return [AgentResponse.model_validate(a) for a in agents]


@router.post("", response_model=AgentResponse, status_code=status.HTTP_201_CREATED)
async def create_agent(
    payload: AgentCreateRequest,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> AgentResponse:
    agent = await agent_service.create_agent(db, user.id, payload)
    return AgentResponse.model_validate(agent)


@router.get("/{agent_id}", response_model=AgentResponse)
async def get_agent(
    agent_id: str,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> AgentResponse:
    agent = await agent_service.get_agent_owned(db, agent_id, user.id)
    return AgentResponse.model_validate(agent)


@router.patch("/{agent_id}", response_model=AgentResponse)
async def update_agent(
    agent_id: str,
    payload: AgentUpdateRequest,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> AgentResponse:
    agent = await agent_service.update_agent(db, agent_id, user.id, payload)
    return AgentResponse.model_validate(agent)


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_agent(
    agent_id: str,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await agent_service.delete_agent(db, agent_id, user.id)
