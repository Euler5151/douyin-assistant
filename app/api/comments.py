"""评论读取、本地查询与规则洞察路由。"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Request

from app.api_utils import _attach_action_status
from app.insights import analyze_insights
from app.query import ensure_utc, to_comments

router = APIRouter()


@router.get("/api/comments")
async def get_comments(request: Request, limit: int = 200) -> dict:
    """返回最近 limit 条评论（前端刷新后回填）。"""
    state = request.app.state
    comments = await state.store.get_recent(max(1, min(limit, 2000)))
    return {
        "total": await state.store.count(),
        "comments": [c.model_dump() for c in comments],
    }


@router.get("/api/query/comments")
async def query_comments(
    request: Request,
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
    items, total = request.app.state.search.search(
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


@router.get("/api/query/insights")
async def query_insights(
    request: Request,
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
    items, total = request.app.state.search.search(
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


@router.get("/api/insights")
async def get_insights(request: Request, window: Literal["15m", "all"] = "15m") -> dict:
    """按时间窗口返回规则洞察，并附带行动状态。"""
    state = request.app.state
    comments = await state.store.get_all()
    result = analyze_insights(comments, window=window)
    _attach_action_status(result["insights"], state.actions.all())
    result["counts"] = state.actions.counts()
    return result
