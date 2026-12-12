"""监听控制、健康状态、登录窗口与诊断快照路由。"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Request

from app.api_utils import _collector_warning, on_comments_batch
from app.models import StartRequest, StatusResponse
from app.query import extract_room_id

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/api/start")
async def start_monitoring(req: StartRequest, request: Request) -> dict:
    state = request.app.state
    url = req.url.strip()
    if "live.douyin.com" not in url:
        return {"ok": False, "error": "请输入有效的抖音直播间地址（https://live.douyin.com/<房间号>）"}
    if state.collector.running:
        return {"ok": False, "error": "已有监听任务在运行，请先停止"}

    state.last_error = None

    async def handle_batch(comments) -> None:
        await on_comments_batch(request.app, comments)

    try:
        selector = await state.collector.start(url, handle_batch)
    except Exception as exc:  # noqa: BLE001
        logger.exception("启动采集失败")
        state.last_error = str(exc)
        return {"ok": False, "error": f"启动失败：{exc}"}

    state.live_url = url
    state.current_room_id = extract_room_id(url)
    await state.manager.broadcast({"type": "status", "data": {"monitoring": True, "url": url}})
    health = await state.collector.health()
    return {
        "ok": True,
        "selector": selector,
        "comment_count": await state.store.count(),
        "health": health,
        "warning": _collector_warning(health),
    }


@router.post("/api/stop")
async def stop_monitoring(request: Request) -> dict:
    state = request.app.state
    await state.transcript.stop()
    if not state.collector.running:
        return {"ok": True, "error": None}
    await state.collector.stop()
    state.live_url = None
    state.current_room_id = None
    await state.manager.broadcast({"type": "status", "data": {"monitoring": False}})
    return {"ok": True, "error": None}


@router.get("/api/status")
async def status(request: Request) -> StatusResponse:
    state = request.app.state
    return StatusResponse(
        monitoring=state.collector.running,
        live_url=state.live_url,
        comment_count=await state.store.count(),
        ai_ready=state.ai.ready,
        error=state.last_error,
    )


@router.get("/api/health")
async def health(request: Request) -> dict:
    """采集健康状态：登录提示、页面标题、选择器命中与最近错误。"""
    state = request.app.state
    payload = await state.collector.health()
    payload["last_error"] = state.last_error
    return payload


@router.post("/api/login")
async def open_login(request: Request) -> dict:
    """打开 Edge 登录窗口；登录态持久化在 browser_data，应用不读取凭证。"""
    state = request.app.state
    if state.collector.running:
        return {"ok": False, "error": "采集中，请先停止监听再打开登录窗口"}
    try:
        payload = await state.collector.open_login()
    except Exception as exc:  # noqa: BLE001
        logger.exception("打开登录窗口失败")
        state.last_error = str(exc)
        return {"ok": False, "error": f"打开登录窗口失败：{exc}"}
    payload["last_error"] = state.last_error
    return {"ok": True, "health": payload}


@router.post("/api/diagnostics")
async def capture_diagnostics(request: Request) -> dict:
    """保存当前页面 DOM 快照与选择器命中结果，供离线校准。"""
    state = request.app.state
    try:
        result = await state.collector.capture_diagnostics("manual")
    except Exception as exc:  # noqa: BLE001
        logger.exception("保存诊断快照失败")
        return {"ok": False, "error": f"保存诊断快照失败：{exc}"}
    return {"ok": True, "path": result["path"], "report": result["report"]}
