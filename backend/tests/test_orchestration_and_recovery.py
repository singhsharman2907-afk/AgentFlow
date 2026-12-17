from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.agents.orchestrator import WorkflowOrchestrator
from tests.conftest import ScriptedLLMAdapter


async def _setup_user_and_workflow(client: AsyncClient, email: str):
    reg = await client.post(
        "/api/auth/register",
        json={"email": email, "full_name": "Orchestrator Tester", "password": "StrongPass123"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Store a dummy provider key so credential resolution passes cleanly
    await client.put(
        "/api/settings/providers",
        headers=headers,
        json={
            "provider": "gemini",
            "model_name": "gemini-2.5-flash",
            "api_key": "AIzaTestKeyForOrchestrator1234",
            "is_default": True,
        },
    )

    wfs = (await client.get("/api/workflows", headers=headers)).json()
    return headers, wfs[0]


@pytest.mark.asyncio
async def test_missing_api_key_returns_clear_error(client: AsyncClient) -> None:
    reg = await client.post(
        "/api/auth/register",
        json={"email": "nokey@agentflow.dev", "full_name": "No Key", "password": "StrongPass123"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    resp = await client.post(
        "/api/executions/quick-run",
        headers=headers,
        json={"input_prompt": "Research top AI startups and write a report"},
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "missing_api_key"


@pytest.mark.asyncio
async def test_full_multi_agent_execution_and_export(test_app, client: AsyncClient) -> None:
    app, _sf = test_app
    adapter = ScriptedLLMAdapter()
    app.state.orchestrator = WorkflowOrchestrator(llm_adapter=adapter)

    headers, wf = await _setup_user_and_workflow(client, "fullrun@agentflow.dev")

    start_resp = await client.post(
        f"/api/workflows/{wf['id']}/execute",
        headers=headers,
        json={"input_prompt": "Research the top 5 AI startups and compare business models."},
    )
    assert start_resp.status_code == 202
    exec_id = start_resp.json()["id"]

    # Wait briefly for background asyncio task completion
    import asyncio

    detail = None
    for _ in range(40):
        res = await client.get(f"/api/executions/{exec_id}", headers=headers)
        detail = res.json()
        if detail["status"] in {"completed", "failed"}:
            break
        await asyncio.sleep(0.05)

    assert detail is not None
    assert detail["status"] == "completed"
    assert adapter.calls == ["planner", "research", "analysis", "writer", "reviewer"]
    assert len(detail["steps"]) == 5
    assert detail["total_tokens"] > 0
    assert "# AI Startups Strategic Report" in detail["final_report"]

    # Export Markdown report
    export_resp = await client.get(f"/api/executions/{exec_id}/export", headers=headers)
    assert export_resp.status_code == 200
    assert "text/markdown" in export_resp.headers["content-type"]
    assert "# AI Startups Strategic Report" in export_resp.text

    # Usage telemetry recorded
    usage = (await client.get("/api/usage/summary", headers=headers)).json()
    assert usage["completed_executions"] == 1
    assert usage["total_tokens"] == detail["total_tokens"]


@pytest.mark.asyncio
async def test_conditional_reviewer_revision_loop(test_app, client: AsyncClient) -> None:
    app, _sf = test_app
    adapter = ScriptedLLMAdapter(require_revision_once=True)
    app.state.orchestrator = WorkflowOrchestrator(llm_adapter=adapter)

    headers, wf = await _setup_user_and_workflow(client, "revloop@agentflow.dev")

    start_resp = await client.post(
        f"/api/workflows/{wf['id']}/execute",
        headers=headers,
        json={"input_prompt": "Compare AI infrastructure startups."},
    )
    exec_id = start_resp.json()["id"]

    import asyncio

    detail = None
    for _ in range(50):
        detail = (await client.get(f"/api/executions/{exec_id}", headers=headers)).json()
        if detail["status"] in {"completed", "failed"}:
            break
        await asyncio.sleep(0.05)

    assert detail is not None
    assert detail["status"] == "completed"
    # Reviewer requested revision once -> Writer re-ran -> Reviewer approved
    assert adapter.calls == ["planner", "research", "analysis", "writer", "reviewer", "writer", "reviewer"]


@pytest.mark.asyncio
async def test_human_approval_checkpoint_pause_and_resume(test_app, client: AsyncClient) -> None:
    app, _sf = test_app
    adapter = ScriptedLLMAdapter()
    app.state.orchestrator = WorkflowOrchestrator(llm_adapter=adapter)

    headers, wf = await _setup_user_and_workflow(client, "hitl@agentflow.dev")

    start_resp = await client.post(
        f"/api/workflows/{wf['id']}/execute",
        headers=headers,
        json={
            "input_prompt": "Analyze enterprise AI vendors.",
            "require_human_approval": True,
        },
    )
    exec_id = start_resp.json()["id"]

    import asyncio

    detail = None
    for _ in range(40):
        detail = (await client.get(f"/api/executions/{exec_id}", headers=headers)).json()
        if detail["status"] in {"awaiting_approval", "completed", "failed"}:
            break
        await asyncio.sleep(0.05)

    assert detail is not None
    assert detail["status"] == "awaiting_approval"
    assert len(detail["checkpoints"]) == 1
    assert detail["checkpoints"][0]["status"] == "pending"
    assert adapter.calls == ["planner", "research", "analysis", "writer"]

    # Human approves checkpoint -> Reviewer runs without re-running Planner..Writer
    approve_resp = await client.post(
        f"/api/executions/{exec_id}/approve",
        headers=headers,
        json={"decision": "approve", "comment": "Looks great, proceed to final review."},
    )
    assert approve_resp.status_code == 200

    for _ in range(40):
        detail = (await client.get(f"/api/executions/{exec_id}", headers=headers)).json()
        if detail["status"] in {"completed", "failed"}:
            break
        await asyncio.sleep(0.05)

    assert detail["status"] == "completed"
    assert adapter.calls == ["planner", "research", "analysis", "writer", "reviewer"]


@pytest.mark.asyncio
async def test_failure_and_checkpoint_retry_recovery(test_app, client: AsyncClient) -> None:
    app, _sf = test_app
    # Fail once permanently (exhausting node retries on first run) -> fail on 'analysis'
    adapter = ScriptedLLMAdapter(fail_role_once="analysis")
    app.state.orchestrator = WorkflowOrchestrator(llm_adapter=adapter)

    headers, wf = await _setup_user_and_workflow(client, "retry@agentflow.dev")
    # Set max_retries=0 so first failure transitions execution to 'failed'
    await client.patch(
        f"/api/workflows/{wf['id']}",
        headers=headers,
        json={"config": {"require_human_approval": False, "max_revisions": 1, "max_retries": 0}},
    )

    start_resp = await client.post(
        f"/api/workflows/{wf['id']}/execute",
        headers=headers,
        json={"input_prompt": "Evaluate AI startups."},
    )
    exec_id = start_resp.json()["id"]

    import asyncio

    detail = None
    for _ in range(40):
        detail = (await client.get(f"/api/executions/{exec_id}", headers=headers)).json()
        if detail["status"] in {"failed", "completed"}:
            break
        await asyncio.sleep(0.05)

    assert detail is not None
    assert detail["status"] == "failed"
    assert "analysis" in (detail["error_message"] or "").lower()
    assert adapter.calls == ["planner", "research", "analysis"]

    # Retry execution -> resumes from 'analysis' without re-running planner or research!
    retry_resp = await client.post(f"/api/executions/{exec_id}/retry", headers=headers)
    assert retry_resp.status_code == 200

    for _ in range(40):
        detail = (await client.get(f"/api/executions/{exec_id}", headers=headers)).json()
        if detail["status"] in {"completed", "failed"}:
            break
        await asyncio.sleep(0.05)

    assert detail["status"] == "completed"
    assert adapter.calls == ["planner", "research", "analysis", "analysis", "writer", "reviewer"]
