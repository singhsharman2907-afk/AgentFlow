from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.defaults import DEFAULT_AGENTS, build_default_workflows
from app.core.config import get_settings
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import create_access_token, hash_password, verify_password
from app.models.agent import Agent
from app.models.user import RevokedToken, User
from app.models.workflow import Workflow
from app.schemas.auth import TokenResponse, UserLoginRequest, UserRegisterRequest, UserResponse


async def register_user(db: AsyncSession, payload: UserRegisterRequest) -> TokenResponse:
    existing = await db.execute(select(User).where(User.email == payload.email.lower()))
    if existing.scalar_one_or_none():
        raise ConflictError("An account with this email already exists")

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    await db.flush()

    # Seed specialized default agents for the user
    for agent_def in DEFAULT_AGENTS:
        db.add(
            Agent(
                user_id=user.id,
                name=agent_def["name"],
                role=agent_def["role"],
                description=agent_def["description"],
                system_instructions=agent_def["system_instructions"],
                available_tools=agent_def["available_tools"],
                input_schema=agent_def["input_schema"],
                output_schema=agent_def["output_schema"],
                status="idle",
                is_default=True,
            )
        )

    # Seed starter workflow templates
    for wf_def in build_default_workflows():
        db.add(
            Workflow(
                user_id=user.id,
                name=wf_def["name"],
                description=wf_def["description"],
                graph_definition=wf_def["graph_definition"],
                config=wf_def["config"],
                is_template=wf_def["is_template"],
            )
        )

    await db.commit()
    await db.refresh(user)

    settings = get_settings()
    token, _jti, _exp = create_access_token(subject=user.id, extra_claims={"email": user.email})
    return TokenResponse(
        access_token=token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


async def login_user(db: AsyncSession, payload: UserLoginRequest) -> TokenResponse:
    result = await db.execute(select(User).where(User.email == payload.email.lower()))
    user = result.scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        raise UnauthorizedError("Invalid email or password")
    if not user.is_active:
        raise UnauthorizedError("Account is disabled")

    settings = get_settings()
    token, _jti, _exp = create_access_token(subject=user.id, extra_claims={"email": user.email})
    return TokenResponse(
        access_token=token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


async def revoke_token(db: AsyncSession, jti: str, exp_timestamp: int) -> None:
    existing = await db.execute(select(RevokedToken).where(RevokedToken.jti == jti))
    if existing.scalar_one_or_none():
        return
    expires_at = datetime.fromtimestamp(exp_timestamp, tz=UTC)
    db.add(RevokedToken(jti=jti, expires_at=expires_at))
    await db.commit()


async def is_token_revoked(db: AsyncSession, jti: str) -> bool:
    result = await db.execute(select(RevokedToken.id).where(RevokedToken.jti == jti))
    return result.scalar_one_or_none() is not None
