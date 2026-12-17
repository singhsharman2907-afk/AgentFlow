from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from langchain_core.tools import StructuredTool

from app.agents.llm_adapter import LLMInvocationResult
from app.core.database import create_engine_and_session, get_db, init_db
from app.core.rate_limit import rate_limiter
from app.main import create_app


class ScriptedLLMAdapter:
    """Deterministic LLM adapter for testing multi-agent orchestration without external API keys."""

    def __init__(self, *, require_revision_once: bool = False, fail_role_once: str | None = None) -> None:
        self.require_revision_once = require_revision_once
        self.fail_role_once = fail_role_once
        self.calls: list[str] = []
        self._review_attempts = 0
        self._failed_once = False

    async def run_agent(
        self,
        *,
        role: str,
        system_instructions: str,
        user_payload: dict[str, Any],
        tools: list[StructuredTool],
        provider: str,
        model_name: str,
        api_key: str,
        base_url: str = "",
    ) -> LLMInvocationResult:
        self.calls.append(role)

        if self.fail_role_once == role and not self._failed_once:
            self._failed_once = True
            raise RuntimeError(f"Simulated transient failure in {role}")

        # Exercise safe tool if available
        if role == "analysis":
            calc = next((t for t in tools if t.name == "calculator"), None)
            if calc:
                await calc.ainvoke({"expression": "(100 + 50) / 2"})
        if role == "research":
            mem_store = next((t for t in tools if t.name == "memory_store"), None)
            if mem_store:
                await mem_store.ainvoke(
                    {"title": "Startup Fact", "content": "Startup A offers enterprise AI orchestration."}
                )

        outputs: dict[str, dict[str, Any]] = {
            "planner": {
                "objective": user_payload.get("task_prompt", "Research objective"),
                "subtasks": [
                    {
                        "id": "s1",
                        "title": "Gather startup landscape",
                        "assigned_role": "research",
                        "instructions": "Identify top startups and sources",
                    },
                    {
                        "id": "s2",
                        "title": "Compare business models",
                        "assigned_role": "analysis",
                        "instructions": "Compare pricing and differentiation",
                    },
                ],
                "search_queries": ["top AI startups 2026"],
                "success_criteria": ["Clear comparison table", "Grounded citations"],
            },
            "research": {
                "findings": [
                    {
                        "topic": "Startup Alpha",
                        "summary": "Enterprise agent platform with usage-based pricing.",
                        "evidence": "Verified product docs",
                    }
                ],
                "sources": [{"title": "AI Industry Report", "url": "https://example.com/report"}],
                "gaps": [],
            },
            "analysis": {
                "comparisons": [
                    {
                        "entity": "Startup Alpha",
                        "category": "Agent Infrastructure",
                        "product_summary": "Stateful workflow engine",
                        "business_model": "Usage + Enterprise seat tier",
                        "strengths": ["Reliability"],
                        "weaknesses": ["Ecosystem maturity"],
                    }
                ],
                "key_insights": ["Enterprise adoption favors observable stateful graphs."],
                "risks": ["Model cost volatility"],
                "confidence_score": 0.91,
            },
            "writer": {
                "title": "AI Startups Strategic Report",
                "executive_summary": "Comprehensive analysis of leading AI startups.",
                "sections": ["Executive Summary", "Comparison", "Business Models"],
                "markdown_report": (
                    "# AI Startups Strategic Report\n\n"
                    "## Executive Summary\nComprehensive analysis of leading AI startups.\n\n"
                    "| Startup | Business Model |\n| --- | --- |\n| Startup Alpha | Enterprise SaaS |\n"
                ),
            },
        }

        if role == "reviewer":
            self._review_attempts += 1
            if self.require_revision_once and self._review_attempts == 1:
                output = {
                    "verdict": "needs_revision",
                    "score": 0.65,
                    "strengths": ["Clear table"],
                    "issues": ["Add risk mitigation details"],
                    "revision_target": "writer",
                    "feedback": "Expand the risk mitigation section.",
                }
            else:
                output = {
                    "verdict": "approved",
                    "score": 0.94,
                    "strengths": ["Well structured", "Grounded analysis"],
                    "issues": [],
                    "revision_target": "writer",
                    "feedback": "Ready for publication.",
                }
        else:
            output = outputs.get(
                role,
                {"summary": f"Completed {role}", "details": {}, "recommendations": []},
            )

        return LLMInvocationResult(
            output=output,
            prompt_tokens=150,
            completion_tokens=120,
            cost_usd=0.0002,
            provider=provider or "gemini",
            model_name=model_name or "gemini-2.5-flash",
        )


@pytest_asyncio.fixture()
async def test_app(tmp_path: Path):
    rate_limiter.reset()
    db_file = tmp_path / "test_agentflow.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    engine, session_factory = create_engine_and_session(db_url)
    await init_db(engine)

    app = create_app()
    app.state.session_factory = session_factory

    async def override_get_db() -> AsyncGenerator:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    yield app, session_factory

    app.dependency_overrides.clear()
    await engine.dispose()


@pytest_asyncio.fixture()
async def client(test_app) -> AsyncGenerator[AsyncClient, None]:
    app, _session_factory = test_app
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
