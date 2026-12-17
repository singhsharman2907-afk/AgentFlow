from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.agent import Agent
from app.schemas.agent import AgentCreateRequest, AgentUpdateRequest


async def list_agents(db: AsyncSession, user_id: str) -> list[Agent]:
    result = await db.execute(
        select(Agent).where(Agent.user_id == user_id).order_by(Agent.is_default.desc(), Agent.created_at.asc())
    )
    return list(result.scalars().all())


async def get_agent_owned(db: AsyncSession, agent_id: str, user_id: str) -> Agent:
    result = await db.execute(select(Agent).where(Agent.id == agent_id))
    agent = result.scalar_one_or_none()
    if not agent:
        raise NotFoundError("Agent")
    if agent.user_id != user_id:
        raise ForbiddenError("You do not own this agent")
    return agent


async def create_agent(db: AsyncSession, user_id: str, payload: AgentCreateRequest) -> Agent:
    agent = Agent(
        user_id=user_id,
        name=payload.name.strip(),
        role=payload.role,
        description=payload.description.strip(),
        system_instructions=payload.system_instructions.strip(),
        available_tools=payload.available_tools,
        input_schema=payload.input_schema,
        output_schema=payload.output_schema,
        status="idle",
        is_default=False,
    )
    db.add(agent)
    await db.commit()
    await db.refresh(agent)
    return agent


async def update_agent(
    db: AsyncSession, agent_id: str, user_id: str, payload: AgentUpdateRequest
) -> Agent:
    agent = await get_agent_owned(db, agent_id, user_id)
    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(agent, field, value)
    await db.commit()
    await db.refresh(agent)
    return agent


async def delete_agent(db: AsyncSession, agent_id: str, user_id: str) -> None:
    agent = await get_agent_owned(db, agent_id, user_id)
    await db.delete(agent)
    await db.commit()
