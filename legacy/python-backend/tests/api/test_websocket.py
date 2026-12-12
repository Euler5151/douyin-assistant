"""WebSocket 实时评论推送测试（spec：新评论实时推送 + 状态事件广播）。"""

from __future__ import annotations

from app.main import app as fastapi_app

from tests.conftest import push_comments
from tests.utils import make_comment, wait_until_sync


class TestWSConnection:
    def test_initial_status_sent_on_connect(self, client):
        with client.websocket_connect("/ws/comments") as ws:
            data = ws.receive_json()
            # spec：初始状态与后续广播统一使用 {type, data} 信封
            assert data == {
                "type": "status",
                "data": {
                    "monitoring": False,
                    "live_url": None,
                    "comment_count": 0,
                    "ai_ready": True,
                    "error": None,
                },
            }

    def test_initial_status_reflects_store(self, client):
        client.portal.call(
            client.test_store.add_many, [make_comment(i=0), make_comment(i=1)]
        )
        with client.websocket_connect("/ws/comments") as ws:
            assert ws.receive_json()["data"]["comment_count"] == 2

    def test_client_heartbeat_keeps_connection(self, client):
        with client.websocket_connect("/ws/comments") as ws:
            ws.receive_json()
            ws.send_text("ping")  # 客户端心跳
            client.post("/api/start", json={"url": "https://live.douyin.com/1"})
            assert ws.receive_json()["type"] == "status"

    def test_disconnect_cleans_up(self, client):
        with client.websocket_connect("/ws/comments") as ws:
            ws.receive_json()
        assert wait_until_sync(
            lambda: client.portal.call(lambda: fastapi_app.state.manager.count) == 0
        )


class TestWSComments:
    def test_new_comments_pushed_in_realtime(self, client):
        with client.websocket_connect("/ws/comments") as ws:
            ws.receive_json()  # 初始状态
            client.post("/api/start", json={"url": "https://live.douyin.com/1"})
            ws.receive_json()  # status: monitoring=true
            push_comments(client, [make_comment(nickname="小明", content="666", i=0)])
            msg = ws.receive_json()
            assert msg["type"] == "comments"
            assert msg["data"] == [
                {
                    "id": "key-0",
                    "nickname": "小明",
                    "content": "666",
                    "timestamp": "2026-10-12T10:00:00",
                }
            ]

    def test_batch_pushed_as_single_message(self, client):
        with client.websocket_connect("/ws/comments") as ws:
            ws.receive_json()
            client.post("/api/start", json={"url": "https://live.douyin.com/1"})
            ws.receive_json()
            push_comments(
                client,
                [make_comment(content=f"c{i}", i=i) for i in range(3)],
            )
            msg = ws.receive_json()
            assert msg["type"] == "comments"
            assert [c["content"] for c in msg["data"]] == ["c0", "c1", "c2"]

    def test_multiple_clients_all_receive(self, client):
        with (
            client.websocket_connect("/ws/comments") as ws1,
            client.websocket_connect("/ws/comments") as ws2,
        ):
            ws1.receive_json()
            ws2.receive_json()
            client.post("/api/start", json={"url": "https://live.douyin.com/1"})
            ws1.receive_json()
            ws2.receive_json()
            push_comments(client, [make_comment(content="hello", i=0)])
            for ws in (ws1, ws2):
                msg = ws.receive_json()
                assert msg["type"] == "comments"
                assert msg["data"][0]["content"] == "hello"

    def test_chinese_not_escaped(self, client):
        with client.websocket_connect("/ws/comments") as ws:
            ws.receive_json()
            client.post("/api/start", json={"url": "https://live.douyin.com/1"})
            ws.receive_json()
            push_comments(client, [make_comment(nickname="小明", content="多少钱", i=0)])
            # receive_json 保证可解析；再验证中文未被 \uXXXX 转义
            raw = ws.receive_text()
            assert "小明" in raw and "多少钱" in raw


class TestWSStatusEvents:
    def test_status_events_on_start_and_stop(self, client):
        with client.websocket_connect("/ws/comments") as ws:
            ws.receive_json()
            client.post("/api/start", json={"url": "https://live.douyin.com/9"})
            started = ws.receive_json()
            assert started == {
                "type": "status",
                "data": {"monitoring": True, "url": "https://live.douyin.com/9"},
            }
            client.post("/api/stop")
            stopped = ws.receive_json()
            assert stopped == {"type": "status", "data": {"monitoring": False}}

    def test_failed_start_does_not_broadcast_monitoring_true(self, client):
        with client.websocket_connect("/ws/comments") as ws:
            ws.receive_json()
            client.test_collector.fail_error = RuntimeError("boom")
            assert client.post("/api/start", json={"url": "https://live.douyin.com/1"}).json()["ok"] is False
            # 随后成功启动：若失败时曾广播过状态，这里会先收到失败事件
            client.test_collector.fail_error = None
            assert client.post("/api/start", json={"url": "https://live.douyin.com/1"}).json()["ok"] is True
            msg = ws.receive_json()
            assert msg == {
                "type": "status",
                "data": {"monitoring": True, "url": "https://live.douyin.com/1"},
            }
