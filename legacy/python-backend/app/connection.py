"""WebSocket 连接管理：注册连接并广播 JSON 消息。"""

from __future__ import annotations

import asyncio
import json

from fastapi import WebSocket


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
