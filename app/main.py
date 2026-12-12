"""FastAPI 应用：REST 路由 + WebSocket 实时推送 + 静态前端。"""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.actions import ActionStore
from app.ai_service import AIService, build_evidence_text, evidence_snippet, select_evidence
from app.collector import DouyinCollector
from app.config import BASE_DIR, EVIDENCE_SNIPPET_CHARS, SAMPLE_LIVE_URL
from app.insights import analyze_insights
from app.models import (
    ActionRequest,
    AskRequest,
    Comment,
    Evidence,
    ExportRequest,
    ReportRequest,
    StartRequest,
    StatusResponse,
)
from app.query import SearchIndex, ensure_utc, extract_room_id, to_comments
from app.report import ReportService
from app.storage import CommentStore, load_history_from_file
from app.transcript import (
    QwenASRService,
    TranscriptService,
    TranscriptStore,
    load_transcript_history,
)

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
    app.state.actions = ActionStore()
    app.state.reports = ReportService()
    app.state.search = SearchIndex()
    app.state.transcripts = TranscriptStore()
    app.state.transcript_asr = QwenASRService()
    app.state.transcript = TranscriptService(
        store=app.state.transcripts,
        collector=app.state.collector,
        asr=app.state.transcript_asr,
        broadcast=app.state.manager.broadcast,
    )
    app.state.live_url: str | None = None
    app.state.last_error: str | None = None
    app.state.current_room_id: str | None = None

    # 恢复历史评论与主播转写
    history = load_history_from_file(app.state.store.file_path)
    if history:
        app.state.store.restore(history)
    transcript_history = load_transcript_history(app.state.transcripts.file_path)
    if transcript_history:
        app.state.transcripts.restore(transcript_history)
    app.state.search.rebuild(await app.state.store.get_all())
    yield
    if app.state.collector.running:
        await app.state.collector.stop()


app = FastAPI(title="抖音直播间评论助手", lifespan=lifespan)


async def _on_comments_batch(comments: list[Comment]) -> None:
    """采集器回调：写存储 + 本地索引 + 广播。"""
    await app.state.store.add_many(comments)
    # 索引写入移入工作线程，避免 SQLite 写入占用事件循环
    await asyncio.to_thread(
        app.state.search.add_many, comments, room_id=app.state.current_room_id or ""
    )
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
    app.state.current_room_id = extract_room_id(url)
    await app.state.manager.broadcast({"type": "status", "data": {"monitoring": True, "url": url}})
    health = await app.state.collector.health()
    return {
        "ok": True,
        "selector": selector,
        "comment_count": await app.state.store.count(),
        "health": health,
        "warning": _collector_warning(health),
    }


def _collector_warning(health: dict) -> str | None:
    """根据采集健康状态生成明确的用户提示，避免把空列表当成采集成功。"""
    login = health.get("login") or {}
    selectors = health.get("selectors") or {}
    warnings: list[str] = []
    if login.get("logged_in") is False:
        detail = login.get("hint") or "页面提示需要登录"
        warnings.append(f"检测到登录要求（{detail}），请在 Edge 窗口中登录后继续观察评论")
    if selectors.get("container_selector") and selectors.get("item_count", 0) == 0:
        warnings.append("已命中弹幕容器，但暂未匹配到评论项：可能未登录或页面结构已变化")
    if health.get("live_status") == "unavailable":
        detail = health.get("unavailable_hint") or "直播间不可用"
        warnings.append(f"直播间不可用（{detail}）")
    return "；".join(warnings) if warnings else None


def _attach_action_status(insights: list[dict], actions: list[dict]) -> None:
    """把行动状态附加到洞察与来源评论，供前端直接展示。"""
    status_map = {
        (action["target_type"], action["target_id"]): action["status"]
        for action in actions
    }
    for insight in insights:
        insight["action_status"] = status_map.get(("insight", insight["id"]))
        for source in insight["sources"]:
            source["action_status"] = status_map.get(("comment", source["id"]))


@app.post("/api/stop")
async def stop_monitoring() -> dict:
    await app.state.transcript.stop()
    if not app.state.collector.running:
        return {"ok": True, "error": None}
    await app.state.collector.stop()
    app.state.live_url = None
    app.state.current_room_id = None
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


@app.get("/api/health")
async def health() -> dict:
    """采集健康状态：登录提示、页面标题、选择器命中与最近错误。"""
    state = await app.state.collector.health()
    state["last_error"] = app.state.last_error
    return state


@app.post("/api/login")
async def open_login() -> dict:
    """打开 Edge 登录窗口；登录态持久化在 browser_data，应用不读取凭证。"""
    if app.state.collector.running:
        return {"ok": False, "error": "采集中，请先停止监听再打开登录窗口"}
    try:
        state = await app.state.collector.open_login()
    except Exception as exc:  # noqa: BLE001
        logger.exception("打开登录窗口失败")
        app.state.last_error = str(exc)
        return {"ok": False, "error": f"打开登录窗口失败：{exc}"}
    state["last_error"] = app.state.last_error
    return {"ok": True, "health": state}


@app.post("/api/diagnostics")
async def capture_diagnostics() -> dict:
    """保存当前页面 DOM 快照与选择器命中结果，供离线校准。"""
    try:
        result = await app.state.collector.capture_diagnostics("manual")
    except Exception as exc:  # noqa: BLE001
        logger.exception("保存诊断快照失败")
        return {"ok": False, "error": f"保存诊断快照失败：{exc}"}
    return {"ok": True, "path": result["path"], "report": result["report"]}


@app.get("/api/transcript")
async def get_transcript(limit: int = 500) -> dict:
    """返回主播转写状态与最近文本。"""
    segments = await app.state.transcripts.get_recent(max(1, min(limit, 2000)))
    return {
        "status": app.state.transcript.status,
        "segments": [segment.model_dump() for segment in segments],
        "total": await app.state.transcripts.count(),
    }


@app.post("/api/transcript/start")
async def start_transcript() -> dict:
    """开始捕获直播间音频并转写主播发言。"""
    try:
        status = await app.state.transcript.start()
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "error": str(exc),
            "status": app.state.transcript.status,
        }
    return {"ok": True, "status": status}


@app.post("/api/transcript/stop")
async def stop_transcript() -> dict:
    """停止主播音频采集。"""
    status = await app.state.transcript.stop()
    return {"ok": True, "status": status}


@app.get("/api/comments")
async def get_comments(limit: int = 200) -> dict:
    """返回最近 limit 条评论（前端刷新后回填）。"""
    comments = await app.state.store.get_recent(max(1, min(limit, 2000)))
    return {
        "total": await app.state.store.count(),
        "comments": [c.model_dump() for c in comments],
    }


@app.get("/api/query/comments")
async def query_comments(
    q: str | None = None,
    nickname: str | None = None,
    start: str | None = None,
    end: str | None = None,
    intent: Literal["price", "stock", "order", "product", "negative"] | None = None,
    room_id: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict:
    """按关键词、昵称、时间范围、意图与房间号查询评论。"""
    try:
        start_epoch = ensure_utc(start)
        end_epoch = ensure_utc(end)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    items, total = app.state.search.search(
        q=q,
        nickname=nickname,
        start_epoch=start_epoch,
        end_epoch=end_epoch,
        intent=intent,
        room_id=room_id,
        limit=max(1, min(limit, 1000)),
        offset=max(0, offset),
    )
    return {"total": total, "comments": items}


@app.get("/api/query/insights")
async def query_insights(
    q: str | None = None,
    nickname: str | None = None,
    start: str | None = None,
    end: str | None = None,
    intent: Literal["price", "stock", "order", "product", "negative"] | None = None,
    room_id: str | None = None,
) -> dict:
    """对查询结果生成规则洞察，供本地 Agent 调用。"""
    try:
        start_epoch = ensure_utc(start)
        end_epoch = ensure_utc(end)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    items, total = app.state.search.search(
        q=q,
        nickname=nickname,
        start_epoch=start_epoch,
        end_epoch=end_epoch,
        intent=intent,
        room_id=room_id,
        limit=5000,
        offset=0,
    )
    result = analyze_insights(to_comments(items), window="all")
    return {
        "total": total,
        "truncated": total > len(items),
        "window": result["window"],
        "insights": result["insights"],
    }


@app.get("/api/insights")
async def get_insights(window: Literal["15m", "all"] = "15m") -> dict:
    """按时间窗口返回规则洞察，并附带行动状态。"""
    comments = await app.state.store.get_all()
    result = analyze_insights(comments, window=window)
    _attach_action_status(result["insights"], app.state.actions.all())
    result["counts"] = app.state.actions.counts()
    return result


@app.post("/api/actions")
async def set_action(req: ActionRequest) -> dict:
    """标记评论或洞察的行动状态。"""
    if req.target_type == "comment":
        comment = await app.state.store.get_by_id(req.target_id)
        if comment is None:
            return {"ok": False, "error": "评论不存在或已被清理"}
        item = app.state.actions.set_status(
            "comment",
            comment.id,
            req.status,
            label=comment.content,
            nickname=comment.nickname,
            content=comment.content,
            source_ids=[comment.id],
        )
    else:
        comments = await app.state.store.get_all()
        result = analyze_insights(comments, window="all")
        insight = next(
            (item for item in result["insights"] if item["id"] == req.target_id),
            None,
        )
        if insight is None:
            return {"ok": False, "error": "洞察不存在或已失效，请刷新洞察后重试"}
        item = app.state.actions.set_status(
            "insight",
            insight["id"],
            req.status,
            label=insight["title"],
            content=insight["title"],
            source_ids=[source["id"] for source in insight["sources"]],
        )
    return {"ok": True, "action": item}


@app.get("/api/actions")
async def list_actions(
    target_type: Literal["comment", "insight"] | None = None,
    status: Literal["pending", "answered", "ignored", "important"] | None = None,
    nickname: str | None = None,
    keyword: str | None = None,
) -> dict:
    """按类型、状态、昵称与关键词筛选行动队列。"""
    actions = app.state.actions.list(
        target_type=target_type,
        status=status,
        nickname=nickname,
        keyword=keyword,
    )
    return {"actions": actions, "counts": app.state.actions.counts()}


@app.delete("/api/actions/{target_type}/{target_id}")
async def delete_action(
    target_type: Literal["comment", "insight"], target_id: str
) -> dict:
    """移除一条行动标记。"""
    removed = app.state.actions.remove(target_type, target_id)
    return {"ok": True, "removed": removed}


@app.post("/api/report")
async def create_report(req: ReportRequest) -> dict:
    """生成并在本地保存 Markdown/HTML 直播报告。"""
    comments = await app.state.store.get_all()
    actions = app.state.actions.all()
    try:
        path = app.state.reports.generate(req.format, comments, actions)
    except OSError as exc:
        logger.exception("生成报告失败")
        return {"ok": False, "error": f"生成报告失败：{exc}"}
    return {"ok": True, "path": str(path), "download": f"/api/download/{path.name}"}


@app.post("/api/export")
async def export_data(req: ExportRequest) -> dict:
    """导出评论或行动 CSV 并保存到本地报告目录。"""
    comments = await app.state.store.get_all()
    actions = app.state.actions.all()
    try:
        path = app.state.reports.export(req.kind, comments, actions)
    except OSError as exc:
        logger.exception("导出失败")
        return {"ok": False, "error": f"导出失败：{exc}"}
    return {"ok": True, "path": str(path), "download": f"/api/download/{path.name}"}


@app.get("/api/download/{filename}")
async def download(filename: str) -> FileResponse:
    """下载本地报告或导出文件。"""
    try:
        path = app.state.reports.resolve(filename)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="文件不存在")
    media_types = {
        ".md": "text/markdown; charset=utf-8",
        ".html": "text/html; charset=utf-8",
        ".csv": "text/csv; charset=utf-8",
    }
    return FileResponse(
        path,
        media_type=media_types.get(path.suffix.lower(), "application/octet-stream"),
        filename=path.name,
    )


@app.post("/api/ask")
async def ask(req: AskRequest) -> StreamingResponse:
    """基于评论记录向 AI 提问，SSE 流式返回。"""
    store: CommentStore = app.state.store
    ai: AIService = app.state.ai

    async def event_stream():
        # SSE 事件序列：meta（含来源）-> delta* -> done / error
        comments_text, truncated = await store.for_ai_prompt()
        if not comments_text:
            yield f"event: error\ndata: {json.dumps({'message': '尚未监听到任何评论，请先开始监听'}, ensure_ascii=False)}\n\n"
            return
        if not ai.ready:
            yield f"event: error\ndata: {json.dumps({'message': 'DEEPSEEK_API_KEY 未配置，请在 .env 中设置后重启'}, ensure_ascii=False)}\n\n"
            return

        # 来源由服务端从评论记录检索，不信任模型自报的引用；
        # 全量扫描放到工作线程，避免评论量大时阻塞事件循环
        comments = await store.get_all()
        evidence, sufficient = await asyncio.to_thread(
            select_evidence, req.question, comments, contextual=bool(req.history)
        )
        evidence_payload = [
            Evidence(
                id=comment.id,
                nickname=comment.nickname,
                content=evidence_snippet(comment.content, EVIDENCE_SNIPPET_CHARS),
                timestamp=comment.timestamp,
            ).model_dump()
            for comment in evidence
        ]
        meta = {
            "truncated": truncated,
            "evidence": evidence_payload,
            "evidence_sufficient": sufficient,
        }
        yield f"event: meta\ndata: {json.dumps(meta, ensure_ascii=False)}\n\n"

        if not sufficient:
            # 无可靠来源时不调用模型，避免生成无依据结论
            message = "证据不足：评论记录中没有找到与问题相关的来源，暂不生成结论。"
            yield f"event: delta\ndata: {json.dumps({'text': message}, ensure_ascii=False)}\n\n"
            yield "event: done\ndata: {}\n\n"
            return

        try:
            async for delta in ai.ask_stream(
                req.question,
                comments_text,
                req.history,
                truncated=truncated,
                evidence_text=build_evidence_text(evidence),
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
        # 连接后立即下发当前状态与评论总数，与后续广播统一使用 {type, data} 信封
        await ws.send_json(
            {
                "type": "status",
                "data": StatusResponse(
                    monitoring=app.state.collector.running,
                    live_url=app.state.live_url,
                    comment_count=await app.state.store.count(),
                    ai_ready=app.state.ai.ready,
                    error=app.state.last_error,
                ).model_dump(),
            }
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
