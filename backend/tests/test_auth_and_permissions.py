from __future__ import annotations

import pytest
from httpx import AsyncClient


async def _register(client: AsyncClient, email: str, name: str = "Test Engineer", password: str = "StrongPass123"):
    resp = await client.post(
        "/api/auth/register",
        json={"email": email, "full_name": name, "password": password},
    )
    assert resp.status_code == 201
    return resp.json()


@pytest.mark.asyncio
async def test_register_seeds_agents_and_workflows(client: AsyncClient) -> None:
    data = await _register(client, "alice@agentflow.dev", "Alice")
    token = data["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = await client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "alice@agentflow.dev"

    agents = await client.get("/api/agents", headers=headers)
    assert agents.status_code == 200
    roles = {a["role"] for a in agents.json()}
    assert roles == {"planner", "research", "analysis", "writer", "reviewer"}

    workflows = await client.get("/api/workflows", headers=headers)
    assert workflows.status_code == 200
    assert len(workflows.json()) == 2


@pytest.mark.asyncio
async def test_duplicate_register_and_bad_login_rejected(client: AsyncClient) -> None:
    await _register(client, "bob@agentflow.dev", "Bob")

    dup = await client.post(
        "/api/auth/register",
        json={"email": "bob@agentflow.dev", "full_name": "Bob 2", "password": "StrongPass123"},
    )
    assert dup.status_code == 409

    bad_pw = await client.post(
        "/api/auth/login",
        json={"email": "bob@agentflow.dev", "password": "WrongPassword"},
    )
    assert bad_pw.status_code == 401


@pytest.mark.asyncio
async def test_logout_revokes_token(client: AsyncClient) -> None:
    data = await _register(client, "carol@agentflow.dev", "Carol")
    headers = {"Authorization": f"Bearer {data['access_token']}"}

    ok_before = await client.get("/api/auth/me", headers=headers)
    assert ok_before.status_code == 200

    logout_resp = await client.post("/api/auth/logout", headers=headers)
    assert logout_resp.status_code == 204

    denied_after = await client.get("/api/auth/me", headers=headers)
    assert denied_after.status_code == 401


@pytest.mark.asyncio
async def test_ownership_isolation_across_users(client: AsyncClient) -> None:
    user_a = await _register(client, "owner_a@agentflow.dev", "Owner A")
    user_b = await _register(client, "owner_b@agentflow.dev", "Owner B")

    headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}

    a_agents = (await client.get("/api/agents", headers=headers_a)).json()
    a_workflows = (await client.get("/api/workflows", headers=headers_a)).json()

    # User B must not be able to read, modify, or delete User A's agent or workflow
    r1 = await client.get(f"/api/agents/{a_agents[0]['id']}", headers=headers_b)
    assert r1.status_code == 403

    r2 = await client.patch(
        f"/api/agents/{a_agents[0]['id']}",
        headers=headers_b,
        json={"name": "Hijacked Agent"},
    )
    assert r2.status_code == 403

    r3 = await client.get(f"/api/workflows/{a_workflows[0]['id']}", headers=headers_b)
    assert r3.status_code == 403

    r4 = await client.delete(f"/api/workflows/{a_workflows[0]['id']}", headers=headers_b)
    assert r4.status_code == 403

    r5 = await client.post(
        f"/api/workflows/{a_workflows[0]['id']}/execute",
        headers=headers_b,
        json={"input_prompt": "Unauthorized run attempt"},
    )
    assert r5.status_code == 403
