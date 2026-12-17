from __future__ import annotations

from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.agents.orchestrator import WorkflowOrchestrator
from tests.conftest import ScriptedLLMAdapter


def test_websocket_auth_and_live_ping(test_app) -> None:
    app, _sf = test_app
    app.state.orchestrator = WorkflowOrchestrator(llm_adapter=ScriptedLLMAdapter())

    with TestClient(app) as sync_client:
        reg_a = sync_client.post(
            "/api/auth/register",
            json={"email": "wsa@agentflow.dev", "full_name": "WS A", "password": "StrongPass123"},
        ).json()
        reg_b = sync_client.post(
            "/api/auth/register",
            json={"email": "wsb@agentflow.dev", "full_name": "WS B", "password": "StrongPass123"},
        ).json()

        token_a = reg_a["access_token"]
        token_b = reg_b["access_token"]
        headers_a = {"Authorization": f"Bearer {token_a}"}

        sync_client.put(
            "/api/settings/providers",
            headers=headers_a,
            json={"provider": "gemini", "model_name": "gemini-2.5-flash", "api_key": "AIzaWSKey1234", "is_default": True},
        )
        exec_resp = sync_client.post(
            "/api/executions/quick-run",
            headers=headers_a,
            json={"input_prompt": "Test WebSocket live channel"},
        )
        exec_id = exec_resp.json()["id"]

        # Unauthenticated WS rejected
        try:
            with sync_client.websocket_connect(f"/api/ws/executions/{exec_id}"):
                raise AssertionError("Should have rejected unauthenticated WebSocket")
        except WebSocketDisconnect:
            pass

        # User B WS rejected for User A execution
        try:
            with sync_client.websocket_connect(f"/api/ws/executions/{exec_id}?token={token_b}"):
                raise AssertionError("Should have rejected unauthorized WebSocket")
        except WebSocketDisconnect:
            pass

        # Authorized User A connects and exchanges ping/pong
        with sync_client.websocket_connect(f"/api/ws/executions/{exec_id}?token={token_a}") as ws:
            hello = ws.receive_json()
            assert hello["event"] == "connected"
            assert hello["data"]["execution_id"] == exec_id
            ws.send_text("ping")
            pong = ws.receive_json()
            assert pong["event"] == "pong"
