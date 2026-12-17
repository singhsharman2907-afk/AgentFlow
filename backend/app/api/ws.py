from __future__ import annotations

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import decode_access_token
from app.models.user import User
from app.models.workflow import WorkflowExecution
from app.services.auth_service import is_token_revoked
from app.services.ws_manager import ws_manager

router = APIRouter(tags=["WebSockets"])


@router.websocket("/ws/executions/{execution_id}")
async def execution_ws(
    websocket: WebSocket,
    execution_id: str,
    token: str = Query(default=""),
) -> None:
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    try:
        payload = decode_access_token(token)
        user_id = str(payload["sub"])
        jti = str(payload["jti"])
    except Exception:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    session_factory = getattr(websocket.app.state, "session_factory", AsyncSessionLocal)
    async with session_factory() as db:
        if await is_token_revoked(db, jti):
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

        user_res = await db.execute(select(User).where(User.id == user_id, User.is_active.is_(True)))
        if not user_res.scalar_one_or_none():
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

        exc_res = await db.execute(
            select(WorkflowExecution).where(
                WorkflowExecution.id == execution_id,
                WorkflowExecution.user_id == user_id,
            )
        )
        execution = exc_res.scalar_one_or_none()
        if not execution:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        current_status = execution.status
        current_node = execution.current_node

    await ws_manager.connect(execution_id, websocket)
    try:
        await websocket.send_json(
            {
                "event": "connected",
                "data": {
                    "execution_id": execution_id,
                    "status": current_status,
                    "current_node": current_node,
                },
            }
        )
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"event": "pong", "data": {}})
    except WebSocketDisconnect:
        await ws_manager.disconnect(execution_id, websocket)
    except Exception:
        await ws_manager.disconnect(execution_id, websocket)
