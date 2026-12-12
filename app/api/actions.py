"""行动队列路由：标记、筛选与删除。"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request

from app.insights import analyze_insights
from app.models import ActionRequest

router = APIRouter()


@router.post("/api/actions")
async def set_action(req: ActionRequest, request: Request) -> dict:
    """标记评论或洞察的行动状态。"""
    state = request.app.state
    if req.target_type == "comment":
        comment = await state.store.get_by_id(req.target_id)
        if comment is None:
            return {"ok": False, "error": "评论不存在或已被清理"}
        item = state.actions.set_status(
            "comment",
            comment.id,
            req.status,
            label=comment.content,
            nickname=comment.nickname,
            content=comment.content,
            source_ids=[comment.id],
        )
    else:
        comments = await state.store.get_all()
        result = analyze_insights(comments, window="all")
        insight = next(
            (item for item in result["insights"] if item["id"] == req.target_id),
            None,
        )
        if insight is None:
            return {"ok": False, "error": "洞察不存在或已失效，请刷新洞察后重试"}
        item = state.actions.set_status(
            "insight",
            insight["id"],
            req.status,
            label=insight["title"],
            content=insight["title"],
            source_ids=[source["id"] for source in insight["sources"]],
        )
    return {"ok": True, "action": item}


@router.get("/api/actions")
async def list_actions(
    request: Request,
    target_type: Literal["comment", "insight"] | None = None,
    status: Literal["pending", "answered", "ignored", "important"] | None = None,
    nickname: str | None = None,
    keyword: str | None = None,
) -> dict:
    """按类型、状态、昵称与关键词筛选行动队列。"""
    actions = request.app.state.actions
    items = actions.list(
        target_type=target_type,
        status=status,
        nickname=nickname,
        keyword=keyword,
    )
    return {"actions": items, "counts": actions.counts()}


@router.delete("/api/actions/{target_type}/{target_id}")
async def delete_action(
    target_type: Literal["comment", "insight"], target_id: str, request: Request
) -> dict:
    """移除一条行动标记。"""
    removed = request.app.state.actions.remove(target_type, target_id)
    return {"ok": True, "removed": removed}
