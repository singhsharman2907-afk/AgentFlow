from __future__ import annotations

import json
from typing import Any

import pytest
from httpx import AsyncClient
from langchain_core.messages import AIMessage

from app.agents.llm_adapter import LangChainLLMAdapter, _extract_json_block, estimate_cost_usd
from app.agents.tools import safe_calculate
from app.core.exceptions import RateLimitExceededError
from app.core.rate_limit import SlidingWindowRateLimiter


class _MockBoundModel:
    def __init__(self, responses: list[AIMessage]) -> None:
        self._responses = list(responses)

    async def ainvoke(self, _messages: Any) -> AIMessage:
        return self._responses.pop(0)


class _MockChatModel:
    def __init__(self, responses: list[AIMessage]) -> None:
        self._responses = responses

    def bind_tools(self, _tools: Any) -> _MockBoundModel:
        return _MockBoundModel(self._responses)

    async def ainvoke(self, _messages: Any) -> AIMessage:
        return self._responses[0]


@pytest.mark.asyncio
async def test_llm_adapter_tool_calling_and_structured_output(monkeypatch: pytest.MonkeyPatch) -> None:
    adapter = LangChainLLMAdapter()
    tool_call_msg = AIMessage(
        content="",
        tool_calls=[{"id": "tc_1", "name": "calculator", "args": {"expression": "10 * 5"}}],
        usage_metadata={"input_tokens": 50, "output_tokens": 20, "total_tokens": 70},
    )
    final_msg = AIMessage(
        content=json.dumps(
            {
                "comparisons": [{"entity": "X", "business_model": "SaaS"}],
                "key_insights": ["50 computed cleanly"],
                "risks": [],
                "confidence_score": 0.9,
            }
        ),
        usage_metadata={"input_tokens": 80, "output_tokens": 40, "total_tokens": 120},
    )
    monkeypatch.setattr(adapter, "_build_chat_model", lambda **_kw: _MockChatModel([tool_call_msg, final_msg]))

    from langchain_core.tools import StructuredTool

    calc_tool = StructuredTool.from_function(
        func=safe_calculate,
        name="calculator",
        description="Safe math calculator",
    )

    res = await adapter.run_agent(
        role="analysis",
        system_instructions="Analyze data",
        user_payload={"task_prompt": "Calculate 10*5"},
        tools=[calc_tool],
        provider="openai",
        model_name="gpt-4o-mini",
        api_key="sk-test",
    )
    assert res.output["key_insights"] == ["50 computed cleanly"]
    assert res.prompt_tokens == 130
    assert res.completion_tokens == 60
    assert res.cost_usd == estimate_cost_usd("gpt-4o-mini", 130, 60)


def test_extract_json_block_and_rate_limiter() -> None:
    fenced = 'Here is output:\n```json\n{"a": 1}\n```'
    assert _extract_json_block(fenced) == {"a": 1}

    limiter = SlidingWindowRateLimiter()
    limiter.check("k1", max_requests=2, window_seconds=60)
    limiter.check("k1", max_requests=2, window_seconds=60)
    with pytest.raises(RateLimitExceededError):
        limiter.check("k1", max_requests=2, window_seconds=60)


@pytest.mark.asyncio
async def test_agent_and_workflow_crud_and_validation(client: AsyncClient) -> None:
    reg = await client.post(
        "/api/auth/register",
        json={"email": "crud@agentflow.dev", "full_name": "CRUD User", "password": "StrongPass123"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Create & update custom agent
    created_agent = await client.post(
        "/api/agents",
        headers=headers,
        json={
            "name": "Compliance Auditor",
            "role": "custom",
            "description": "Checks policy adherence",
            "system_instructions": "Audit outputs carefully and return JSON.",
            "available_tools": ["memory_search"],
        },
    )
    assert created_agent.status_code == 201
    ag_id = created_agent.json()["id"]

    upd_agent = await client.patch(
        f"/api/agents/{ag_id}",
        headers=headers,
        json={"description": "Updated policy auditor"},
    )
    assert upd_agent.status_code == 200
    assert upd_agent.json()["description"] == "Updated policy auditor"

    # Invalid workflow graph (unknown target) rejected
    bad_wf = await client.post(
        "/api/workflows",
        headers=headers,
        json={
            "name": "Broken WF",
            "description": "Bad edge",
            "graph_definition": {
                "nodes": [{"id": "n1", "type": "agent", "position": {"x": 0, "y": 0}, "data": {"role": "planner"}}],
                "edges": [{"id": "e1", "source": "n1", "target": "missing_node"}],
            },
            "config": {"require_human_approval": False, "max_revisions": 1, "max_retries": 1},
        },
    )
    assert bad_wf.status_code == 400

    # Valid custom workflow CRUD
    good_wf = await client.post(
        "/api/workflows",
        headers=headers,
        json={
            "name": "Two Step Pipeline",
            "description": "Planner -> Writer",
            "graph_definition": {
                "nodes": [
                    {"id": "planner", "type": "agent", "position": {"x": 0, "y": 0}, "data": {"role": "planner"}},
                    {"id": "writer", "type": "agent", "position": {"x": 250, "y": 0}, "data": {"role": "writer"}},
                ],
                "edges": [{"id": "e1", "source": "planner", "target": "writer"}],
            },
            "config": {"require_human_approval": False, "max_revisions": 1, "max_retries": 1},
        },
    )
    assert good_wf.status_code == 201
    wf_id = good_wf.json()["id"]

    del_wf = await client.delete(f"/api/workflows/{wf_id}", headers=headers)
    assert del_wf.status_code == 204
    del_ag = await client.delete(f"/api/agents/{ag_id}", headers=headers)
    assert del_ag.status_code == 204
