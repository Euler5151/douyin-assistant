"""API 路由辅助：采集回调、健康提示与洞察行动状态附加。"""

from __future__ import annotations

import asyncio

from fastapi import FastAPI

from app.models import Comment


async def on_comments_batch(app: FastAPI, comments: list[Comment]) -> None:
    """采集器回调：写存储 + 本地索引 + 广播。"""
    await app.state.store.add_many(comments)
    # 索引写入移入工作线程，避免 SQLite 写入占用事件循环
    await asyncio.to_thread(
        app.state.search.add_many, comments, room_id=app.state.current_room_id or ""
    )
    await app.state.manager.broadcast(
        {"type": "comments", "data": [c.model_dump() for c in comments]}
    )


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
