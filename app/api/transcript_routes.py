"""主播语音转写状态与控制路由。"""

from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/api/transcript")
async def get_transcript(request: Request, limit: int = 500) -> dict:
    """返回主播转写状态与最近文本。"""
    state = request.app.state
    segments = await state.transcripts.get_recent(max(1, min(limit, 2000)))
    return {
        "status": state.transcript.status,
        "segments": [segment.model_dump() for segment in segments],
        "total": await state.transcripts.count(),
    }


@router.post("/api/transcript/start")
async def start_transcript(request: Request) -> dict:
    """开始捕获直播间音频并转写主播发言。"""
    state = request.app.state
    try:
        status = await state.transcript.start()
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "error": str(exc),
            "status": state.transcript.status,
        }
    return {"ok": True, "status": status}


@router.post("/api/transcript/stop")
async def stop_transcript(request: Request) -> dict:
    """停止主播音频采集。"""
    status = await request.app.state.transcript.stop()
    return {"ok": True, "status": status}
