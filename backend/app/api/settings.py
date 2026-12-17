from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_auth_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.settings import ProviderConfigResponse, ProviderConfigUpsertRequest, ProviderType
from app.services import settings_service

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("/providers", response_model=list[ProviderConfigResponse])
async def list_providers(
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> list[ProviderConfigResponse]:
    return await settings_service.list_provider_configs(db, user.id)


@router.put("/providers", response_model=ProviderConfigResponse)
async def upsert_provider(
    payload: ProviderConfigUpsertRequest,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> ProviderConfigResponse:
    return await settings_service.upsert_provider_config(db, user.id, payload)


@router.delete("/providers/{provider}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_provider_key(
    provider: ProviderType,
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await settings_service.delete_provider_key(db, user.id, provider)
