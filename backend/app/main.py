from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import agents, auth, executions, usage, workflows, ws
from app.api import settings as settings_router
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, init_db
from app.core.exceptions import register_exception_handlers


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    if not hasattr(app.state, "session_factory"):
        app.state.session_factory = AsyncSessionLocal
    yield


def create_app() -> FastAPI:
    cfg = get_settings()
    app = FastAPI(
        title="AgentFlow API",
        description="Multi-Agent AI Workflow Automation Platform powered by LangGraph & FastAPI",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    @app.get("/api/health", tags=["Health"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "agentflow-backend"}

    app.include_router(auth.router, prefix="/api")
    app.include_router(agents.router, prefix="/api")
    app.include_router(workflows.router, prefix="/api")
    app.include_router(executions.router, prefix="/api")
    app.include_router(settings_router.router, prefix="/api")
    app.include_router(usage.router, prefix="/api")
    app.include_router(ws.router, prefix="/api")

    return app


app = create_app()
