"""报告生成、CSV 导出与本地文件下载路由。"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from app.models import ExportRequest, ReportRequest

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/api/report")
async def create_report(req: ReportRequest, request: Request) -> dict:
    """生成并在本地保存 Markdown/HTML 直播报告。"""
    state = request.app.state
    comments = await state.store.get_all()
    actions = state.actions.all()
    try:
        path = state.reports.generate(req.format, comments, actions)
    except OSError as exc:
        logger.exception("生成报告失败")
        return {"ok": False, "error": f"生成报告失败：{exc}"}
    return {"ok": True, "path": str(path), "download": f"/api/download/{path.name}"}


@router.post("/api/export")
async def export_data(req: ExportRequest, request: Request) -> dict:
    """导出评论或行动 CSV 并保存到本地报告目录。"""
    state = request.app.state
    comments = await state.store.get_all()
    actions = state.actions.all()
    try:
        path = state.reports.export(req.kind, comments, actions)
    except OSError as exc:
        logger.exception("导出失败")
        return {"ok": False, "error": f"导出失败：{exc}"}
    return {"ok": True, "path": str(path), "download": f"/api/download/{path.name}"}


@router.get("/api/download/{filename}")
async def download(filename: str, request: Request) -> FileResponse:
    """下载本地报告或导出文件。"""
    try:
        path = request.app.state.reports.resolve(filename)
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
