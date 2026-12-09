"""ConnectionManager 单元测试：连接管理与广播容错。"""

from __future__ import annotations

import json

from app.main import ConnectionManager


class FakeWS:
    """最小化的 WebSocket 替身。"""

    def __init__(self, fail_send: bool = False) -> None:
        self.accepted = False
        self.sent: list[str] = []
        self.fail_send = fail_send

    async def accept(self) -> None:
        self.accepted = True

    async def send_text(self, text: str) -> None:
        if self.fail_send:
            raise RuntimeError("connection closed")
        self.sent.append(text)


class TestConnectionManager:
    async def test_connect_accepts_and_counts(self):
        m = ConnectionManager()
        ws = FakeWS()
        await m.connect(ws)
        assert ws.accepted is True
        assert m.count == 1

    async def test_disconnect_removes(self):
        m = ConnectionManager()
        ws = FakeWS()
        await m.connect(ws)
        await m.disconnect(ws)
        assert m.count == 0

    async def test_disconnect_unknown_is_noop(self):
        m = ConnectionManager()
        await m.disconnect(FakeWS())  # 不在列表中也不报错
        assert m.count == 0

    async def test_broadcast_reaches_all_clients(self):
        m = ConnectionManager()
        a, b = FakeWS(), FakeWS()
        await m.connect(a)
        await m.connect(b)
        await m.broadcast({"type": "comments", "data": [{"content": "666"}]})
        assert len(a.sent) == 1
        assert len(b.sent) == 1
        assert json.loads(a.sent[0]) == {"type": "comments", "data": [{"content": "666"}]}

    async def test_broadcast_removes_dead_connection(self):
        m = ConnectionManager()
        dead, alive = FakeWS(fail_send=True), FakeWS()
        await m.connect(dead)
        await m.connect(alive)
        await m.broadcast({"type": "ping"})
        assert m.count == 1
        assert len(alive.sent) == 1

    async def test_broadcast_ensure_ascii_false(self):
        # 中文内容不被转义为 \uXXXX
        m = ConnectionManager()
        ws = FakeWS()
        await m.connect(ws)
        await m.broadcast({"type": "comments", "data": [{"nickname": "小明"}]})
        assert "小明" in ws.sent[0]
