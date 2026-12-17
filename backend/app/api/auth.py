from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_auth_user, get_current_user
from app.core.database import get_db
from app.core.rate_limit import enforce_auth_rate_limit
from app.models.user import User
from app.schemas.auth import TokenResponse, UserLoginRequest, UserRegisterRequest, UserResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def register(payload: UserRegisterRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    return await auth_service.register_user(db, payload)


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def login(payload: UserLoginRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    return await auth_service.login_user(db, payload)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    auth_ctx: tuple[User, dict] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    _user, token_payload = auth_ctx
    await auth_service.revoke_token(db, jti=str(token_payload["jti"]), exp_timestamp=int(token_payload["exp"]))


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_auth_user)) -> UserResponse:
    return UserResponse.model_validate(user)
