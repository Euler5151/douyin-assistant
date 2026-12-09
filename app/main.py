"""FastAPI 应用：REST 路由 + WebSocket 实时推送 + 静态前端。"""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.ai_service import AIService
from app.collector import DouyinCollector
from app.config import SAMPLE_LIVE_URL, BASE_DIR
from app.models import AskRequest, Comment, StartRequest, StatusResponse
from app.storage import CommentStore, load_history_from_file

logger = logging.getLogger(__name__)


class ConnectionManager:
    """WebSocket 连接管理器：广播新评论与状态事件。"""

    def __init__(self) -> None:
        self._connections: list[WebSocket] = []
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        async with self._lock:
            self._connections.append(ws)

    async def disconnect(self, ws: WebSocket) -> None:
        async with self._lock:
            if ws in self._connections:
                self._connections.remove(ws)

    @property
    def count(self) -> int:
        return len(self._connections)

    async def broadcast(self, message: dict) -> None:
        """广播 JSON 消息给所有连接，失效连接静默移除。"""
        payload = json.dumps(message, ensure_ascii=False)
        async with self._lock:
            connections = list(self._connections)
        for ws in connections:
            try:
                await ws.send_text(payload)
            except Exception:  # noqa: BLE001
                await self.disconnect(ws)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：初始化共享对象，退出时确保浏览器关闭。"""
    app.state.store = CommentStore()
    app.state.collector = DouyinCollector()
    app.state.ai = AIService()
    app.state.manager = ConnectionManager()
    app.state.live_url: str | None = None
    app.state.last_error: str | None = None

    # 恢复历史评论
    history = load_history_from_file(app.state.store.file_path)
    if history:
        from datetime import datetime

        # 直接放入内存（不再重复落盘）
        app.state.store._comments.extend(history)
    yield
    if app.state.collector.running:
        await app.state.collector.stop()


app = FastAPI(title="抖音直播间评论助手", lifespan=lifespan)


async def _on_comments_batch(comments: list[Comment]) -> None:
    """采集器回调：写存储 + 广播。"""
    await app.state.store.add_many(comments)
    await app.state.manager.broadcast(
        {"type": "comments", "data": [c.model_dump() for c in comments]}
    )


# ---------------------------------------------------------------------------
# REST API
# ---------------------------------------------------------------------------
@app.post("/api/start")
async def start_monitoring(req: StartRequest) -> dict:
    url = req.url.strip()
    if "live.douyin.com" not in url:
        return {"ok": False, "error": "请输入有效的抖音直播间地址（https://live.douyin.com/<房间号>）"}
    if app.state.collector.running:
        return {"ok": False, "error": "已有监听任务在运行，请先停止"}

    app.state.last_error = None
    try:
        selector = await app.state.collector.start(url, _on_comments_batch)
    except Exception as exc:  # noqa: BLE001
        logger.exception("启动采集失败")
        app.state.last_error = str(exc)
        return {"ok": False, "error": f"启动失败：{exc}"}

    app.state.live_url = url
    await app.state.manager.broadcast({"type": "status", "data": {"monitoring": True, "url": url}})
    return {"ok": True, "selector": selector, "comment_count": await app.state.store.count()}


@app.post("/api/stop")
async def stop_monitoring() -> dict:
    if not app.state.collector.running:
        return {"ok": True, "error": None}
    await app.state.collector.stop()
    app.state.live_url = None
    await app.state.manager.broadcast({"type": "status", "data": {"monitoring": False}})
    return {"ok": True, "error": None}


@app.get("/api/status")
async def status() -> StatusResponse:
    return StatusResponse(
        monitoring=app.state.collector.running,
        live_url=app.state.live_url,
        comment_count=await app.state.store.count(),
        ai_ready=app.state.ai.ready,
        error=app.state.last_error,
    )


@app.get("/api/comments")
async def get_comments(limit: int = 200) -> dict:
    """返回最近 limit 条评论（前端刷新后回填）。"""
    comments = await app.state.store.get_recent(max(1, min(limit, 2000)))
    return {
        "total": await app.state.store.count(),
        "comments": [c.model_dump() for c in comments],
    }


@app.post("/api/ask")
async def ask(req: AskRequest) -> StreamingResponse:
    """基于评论记录向 AI 提问，SSE 流式返回。"""
    store: CommentStore = app.state.store
    ai: AIService = app.state.ai

    async def event_stream():
        # SSE 事件序列：meta -> delta* -> done / error
        comments_text, truncated = await store.for_ai_prompt()
        if not comments_text:
            yield f"event: error\ndata: {json.dumps({'message': '尚未监听到任何评论，请先开始监听'}, ensure_ascii=False)}\n\n"
            return
        if not ai.ready:
            yield f"event: error\ndata: {json.dumps({'message': 'DEEPSEEK_API_KEY 未配置，请在 .env 中设置后重启'}, ensure_ascii=False)}\n\n"
            return
        yield f"event: meta\ndata: {json.dumps({'truncated': truncated}, ensure_ascii=False)}\n\n"
        try:
            async for delta in ai.ask_stream(
                req.question, comments_text, req.history, truncated=truncated
            ):
                yield f"event: delta\ndata: {json.dumps({'text': delta}, ensure_ascii=False)}\n\n"
        except Exception as exc:  # noqa: BLE001
            logger.exception("AI 请求失败")
            yield f"event: error\ndata: {json.dumps({'message': f'AI 请求失败：{exc}'}, ensure_ascii=False)}\n\n"
            return
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------------------------------------------------------------------------
# WebSocket 实时评论推送
# ---------------------------------------------------------------------------
@app.websocket("/ws/comments")
async def ws_comments(ws: WebSocket) -> None:
    await app.state.manager.connect(ws)
    try:
        # 连接后立即下发当前状态与评论总数
        await ws.send_json(
            json.loads(
                StatusResponse(
                    monitoring=app.state.collector.running,
                    live_url=app.state.live_url,
                    comment_count=await app.state.store.count(),
                    ai_ready=app.state.ai.ready,
                    error=app.state.last_error,
                ).model_dump_json()
            )
        )
        while True:
            # 保持连接；客户端心跳
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await app.state.manager.disconnect(ws)


# ---------------------------------------------------------------------------
# 静态前端
# ---------------------------------------------------------------------------
app.mount("/", StaticFiles(directory=BASE_DIR / "app" / "static", html=True), name="static")
