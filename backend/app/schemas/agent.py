from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

AgentRole = Literal["planner", "research", "analysis", "writer", "reviewer", "custom"]
AgentStatus = Literal["idle", "running", "error", "disabled"]


class AgentCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    role: AgentRole = "custom"
    description: str = Field(default="", max_length=1000)
    system_instructions: str = Field(min_length=10, max_length=8000)
    available_tools: list[str] = Field(default_factory=list)
    input_schema: dict[str, Any] = Field(default_factory=dict)
    output_schema: dict[str, Any] = Field(default_factory=dict)


class AgentUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    role: AgentRole | None = None
    description: str | None = Field(default=None, max_length=1000)
    system_instructions: str | None = Field(default=None, min_length=10, max_length=8000)
    available_tools: list[str] | None = None
    input_schema: dict[str, Any] | None = None
    output_schema: dict[str, Any] | None = None
    status: AgentStatus | None = None


class AgentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    name: str
    role: str
    description: str
    system_instructions: str
    available_tools: list[str]
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    status: str
    is_default: bool
    created_at: datetime
    updated_at: datetime
