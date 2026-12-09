"""测试工具：评论构造、SSE 解析、异步轮询等待。"""

from __future__ import annotations

import asyncio
import json
import time

from app.models import Comment


def make_comment(nickname: str = "小明", content: str = "666", i: int = 0) -> Comment:
    """构造一条测试评论，id/timestamp 按 i 区分。"""
    return Comment(
        id=f"key-{i}",
        nickname=nickname,
        content=content,
        timestamp=f"2026-10-12T10:00:{i:02d}",
    )


def parse_sse(text: str) -> list[dict]:
    """把 SSE 文本解析为 [{"event":..., "data":...}] 列表，data 尝试解析为 JSON。"""
    events: list[dict] = []
    for block in text.split("\n\n"):
        if not block.strip():
            continue
        event = {"event": "message", "data": ""}
        for line in block.splitlines():
            if line.startswith("event:"):
                event["event"] = line[len("event:"):].strip()
            elif line.startswith("data:"):
                raw = line[len("data:"):].strip()
                try:
                    event["data"] = json.loads(raw)
                except json.JSONDecodeError:
                    event["data"] = raw
        events.append(event)
    return events


async def until(cond, timeout: float = 2.0, interval: float = 0.02) -> bool:
    """异步轮询等待条件成立（用于时序相关的断言）。超时返回当前条件值。"""
    loop = asyncio.get_event_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        if cond():
            return True
        await asyncio.sleep(interval)
    return bool(cond())


def wait_until_sync(cond, timeout: float = 2.0, interval: float = 0.02) -> bool:
    """同步轮询等待条件成立。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if cond():
            return True
        time.sleep(interval)
    return bool(cond())
