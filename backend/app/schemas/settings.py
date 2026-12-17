from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ProviderType = Literal["gemini", "openai"]


class ProviderConfigUpsertRequest(BaseModel):
    provider: ProviderType
    model_name: str = Field(min_length=2, max_length=120)
    api_key: str | None = Field(default=None, max_length=512)
    base_url: str = Field(default="", max_length=255)
    is_default: bool = True


class ProviderConfigResponse(BaseModel):
    provider: str
    model_name: str
    has_api_key: bool
    key_hint: str
    base_url: str
    is_default: bool
    using_server_env: bool = False
    updated_at: datetime | None = None


class UsageByAgentItem(BaseModel):
    agent_role: str
    tokens: int
    cost_usd: float
    calls: int


class UsageSummaryResponse(BaseModel):
    total_executions: int
    completed_executions: int
    failed_executions: int
    awaiting_approval_executions: int
    total_tokens: int
    prompt_tokens: int
    completion_tokens: int
    total_cost_usd: float
    avg_duration_ms: float
    by_agent: list[UsageByAgentItem]
    recent_daily: list[dict]
