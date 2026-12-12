"""WebSocket 实时评论推送路由。"""

from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.models import StatusResponse

router = APIRouter()


@router.websocket("/ws/comments")
async def ws_comments(ws: WebSocket) -> None:
    state = ws.app.state
    await state.manager.connect(ws)
    try:
        # 连接后立即下发当前状态与评论总数，与后续广播统一使用 {type, data} 信封
        await ws.send_json(
            {
                "type": "status",
                "data": StatusResponse(
                    monitoring=state.collector.running,
                    live_url=state.live_url,
                    comment_count=await state.store.count(),
                    ai_ready=state.ai.ready,
                    error=state.last_error,
                ).model_dump(),
            }
        )
        while True:
            # 保持连接；客户端心跳
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await state.manager.disconnect(ws)
