"""WebSocket 契约：连接初始状态、心跳与多客户端。"""

from __future__ import annotations

import json

from websockets.sync.client import connect


def _receive(ws) -> dict:
    return json.loads(ws.recv(timeout=10))


class TestWebSocket:
    def test_initial_status_on_connect(self, server):
        with connect(server.ws_url, open_timeout=10) as ws:
            message = _receive(ws)
            assert message == {
                "type": "status",
                "data": {
                    "monitoring": False,
                    "live_url": None,
                    "comment_count": 13,
                    "ai_ready": True,
                    "error": None,
                },
            }
            ws.send("ping")
            ws.send("第二帧心跳")

    def test_multiple_clients_receive_initial_status(self, server):
        with connect(server.ws_url, open_timeout=10) as first:
            with connect(server.ws_url, open_timeout=10) as second:
                assert _receive(first)["data"]["comment_count"] == 13
                assert _receive(second)["data"]["comment_count"] == 13
