from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ExecuteWorkflowRequest(BaseModel):
    input_prompt: str = Field(min_length=5, max_length=10000)
    require_human_approval: bool | None = None
    provider: str | None = None
    model_name: str | None = None


class QuickRunRequest(BaseModel):
    input_prompt: str = Field(min_length=5, max_length=10000)
    require_human_approval: bool = False
    workflow_id: str | None = None
    provider: str | None = None
    model_name: str | None = None


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approve", "revise", "reject"]
    comment: str = Field(default="", max_length=2000)


class AgentStepResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    execution_id: str
    agent_id: str | None
    node_id: str
    agent_name: str
    agent_role: str
    status: str
    attempt: int
    input_payload: dict[str, Any]
    output_payload: dict[str, Any]
    tool_calls: list[dict[str, Any]]
    tokens_used: int
    duration_ms: int | None
    error_message: str | None
    started_at: datetime
    completed_at: datetime | None


class ApprovalCheckpointResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    execution_id: str
    node_id: str
    title: str
    summary: str
    payload_preview: dict[str, Any]
    status: str
    reviewer_comment: str | None
    created_at: datetime
    decided_at: datetime | None


class WorkflowExecutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    workflow_id: str
    user_id: str
    input_prompt: str
    status: str
    current_node: str | None
    state_snapshot: dict[str, Any]
    final_report: str | None
    total_tokens: int
    estimated_cost_usd: float
    duration_ms: int | None
    error_message: str | None
    started_at: datetime
    completed_at: datetime | None


class WorkflowExecutionDetailResponse(WorkflowExecutionResponse):
    steps: list[AgentStepResponse] = Field(default_factory=list)
    checkpoints: list[ApprovalCheckpointResponse] = Field(default_factory=list)
    workflow_name: str = ""
    graph_definition: dict[str, Any] = Field(default_factory=dict)
