from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class WorkflowNode(BaseModel):
    id: str = Field(min_length=1, max_length=120)
    type: Literal["agent", "approval", "start", "end"] = "agent"
    position: dict[str, float] = Field(default_factory=lambda: {"x": 0.0, "y": 0.0})
    data: dict[str, Any] = Field(default_factory=dict)


class WorkflowEdge(BaseModel):
    id: str = Field(min_length=1, max_length=120)
    source: str
    target: str
    label: str | None = None
    condition: str | None = None


class GraphDefinition(BaseModel):
    nodes: list[WorkflowNode] = Field(min_length=1)
    edges: list[WorkflowEdge] = Field(default_factory=list)


class WorkflowConfig(BaseModel):
    require_human_approval: bool = False
    max_revisions: int = Field(default=2, ge=0, le=5)
    max_retries: int = Field(default=2, ge=0, le=5)
    provider: str | None = None
    model_name: str | None = None


class WorkflowCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=2000)
    graph_definition: GraphDefinition
    config: WorkflowConfig = Field(default_factory=WorkflowConfig)


class WorkflowUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    graph_definition: GraphDefinition | None = None
    config: WorkflowConfig | None = None


class WorkflowResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    name: str
    description: str
    graph_definition: dict[str, Any]
    config: dict[str, Any]
    is_template: bool
    created_at: datetime
    updated_at: datetime
