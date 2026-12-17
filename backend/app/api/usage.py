from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_auth_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.settings import UsageSummaryResponse
from app.services import settings_service

router = APIRouter(prefix="/usage", tags=["Usage"])


@router.get("/summary", response_model=UsageSummaryResponse)
async def usage_summary(
    user: User = Depends(get_auth_user),
    db: AsyncSession = Depends(get_db),
) -> UsageSummaryResponse:
    return await settings_service.get_usage_summary(db, user.id)
