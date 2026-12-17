from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.agents.memory import SemanticMemoryStore
from app.agents.tools import build_agent_tools, safe_calculate, validate_public_url
from app.core.security import decrypt_secret, encrypt_secret, mask_api_key


def test_safe_calculator_blocks_code_injection() -> None:
    assert float(safe_calculate("(100 + 50) * 2")) == 300.0
    assert float(safe_calculate("sqrt(144) + round(3.6)")) == 16.0

    bad = safe_calculate("__import__('os').system('echo pwned')")
    assert bad.startswith("Calculation error:")


def test_ssrf_url_validation_blocks_private_targets() -> None:
    for blocked in (
        "http://localhost:8000/secret",
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data/",
        "file:///etc/passwd",
        "ftp://example.com/resource",
    ):
        with pytest.raises(ValueError):
            validate_public_url(blocked)


def test_fernet_key_encryption_and_masking() -> None:
    raw = "sk-test-1234567890abcdef"
    enc = encrypt_secret(raw)
    assert enc != raw
    assert decrypt_secret(enc) == raw
    assert mask_api_key(raw) == "sk-t...cdef"


@pytest.mark.asyncio
async def test_settings_api_never_exposes_raw_api_key(client: AsyncClient) -> None:
    reg = await client.post(
        "/api/auth/register",
        json={"email": "sec@agentflow.dev", "full_name": "Sec User", "password": "StrongPass123"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    secret_key = "AIzaSySecretKeyMaterial9988"
    put_resp = await client.put(
        "/api/settings/providers",
        headers=headers,
        json={
            "provider": "gemini",
            "model_name": "gemini-2.5-flash",
            "api_key": secret_key,
            "is_default": True,
        },
    )
    assert put_resp.status_code == 200
    body = put_resp.json()
    assert body["has_api_key"] is True
    assert body["key_hint"] == "AIza...9988"
    assert secret_key not in str(body)

    list_resp = await client.get("/api/settings/providers", headers=headers)
    assert list_resp.status_code == 200
    assert secret_key not in list_resp.text


@pytest.mark.asyncio
async def test_semantic_memory_user_isolation_and_tool_whitelist(test_app) -> None:
    from app.core.security import hash_password
    from app.models.user import User

    _app, session_factory = test_app
    store = SemanticMemoryStore()

    async with session_factory() as db:
        db.add(User(id="user-1", email="u1@agentflow.dev", full_name="U1", password_hash=hash_password("Pass1234!")))
        db.add(User(id="user-2", email="u2@agentflow.dev", full_name="U2", password_hash=hash_password("Pass1234!")))
        await db.commit()

        await store.store(
            db,
            user_id="user-1",
            title="Private AI Research",
            content="Anthropic builds Claude safety systems.",
        )
        await store.store(
            db,
            user_id="user-2",
            title="User 2 Secret",
            content="Confidential internal roadmap for user 2.",
        )

        hits_1 = await store.search(db, user_id="user-1", query="Anthropic Claude")
        assert len(hits_1) == 1
        assert hits_1[0]["title"] == "Private AI Research"

        hits_cross = await store.search(db, user_id="user-1", query="Confidential roadmap")
        assert hits_cross == []

        # Tool whitelist blocks sensitive / undeclared tools
        tool_log: list[dict] = []
        tools = build_agent_tools(
            allowed_tools=["calculator", "external_webhook", "nonexistent"],
            db=db,
            user_id="user-1",
            execution_id="exec-1",
            tool_log=tool_log,
        )
        assert [t.name for t in tools] == ["calculator"]
