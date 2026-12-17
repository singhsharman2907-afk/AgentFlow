from __future__ import annotations

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.orchestrator import WorkflowOrchestrator
from app.core.database import AsyncSessionLocal, get_db
from app.core.exceptions import UnauthorizedError
from app.core.security import decode_access_token
from app.models.user import User
from app.services.auth_service import is_token_revoked

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> tuple[User, dict]:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Missing bearer authentication token")

    payload = decode_access_token(credentials.credentials)
    jti = str(payload["jti"])
    if await is_token_revoked(db, jti):
        raise UnauthorizedError("Token has been revoked")

    user_id = str(payload["sub"])
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise UnauthorizedError("User account not found or inactive")

    return user, payload


async def get_auth_user(auth_ctx: tuple[User, dict] = Depends(get_current_user)) -> User:
    return auth_ctx[0]


def get_session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    return getattr(request.app.state, "session_factory", AsyncSessionLocal)


def get_orchestrator(request: Request) -> WorkflowOrchestrator | None:
    return getattr(request.app.state, "orchestrator", None)
