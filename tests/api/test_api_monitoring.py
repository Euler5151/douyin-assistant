"""监听控制 API 测试（spec：输入 URL，一键开始/停止，页面显示监听状态与已收集评论数）。"""

from __future__ import annotations

from tests.conftest import push_comments
from tests.utils import make_comment


class TestBatchIndexOffload:
    def test_index_write_runs_in_worker_thread(self, client, monkeypatch):
        import asyncio

        import app.main as main_module

        calls: list[str] = []
        real_to_thread = asyncio.to_thread

        async def spy(func, *args, **kwargs):
            calls.append(getattr(func, "__name__", str(func)))
            return await real_to_thread(func, *args, **kwargs)

        monkeypatch.setattr(main_module.asyncio, "to_thread", spy)
        client.portal.call(main_module._on_comments_batch, [make_comment(i=0)])
        # spec：采集回调中的索引写入移出事件循环
        assert "add_many" in calls


class TestStart:
    def test_start_success(self, client):
        resp = client.post("/api/start", json={"url": "https://live.douyin.com/278228793217"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert body["selector"]
        assert body["comment_count"] == 0
        assert client.test_collector.start_calls == ["https://live.douyin.com/278228793217"]
        status = client.get("/api/status").json()
        assert status["monitoring"] is True
        assert status["live_url"] == "https://live.douyin.com/278228793217"

    def test_start_with_sample_url_with_query(self, client):
        url = (
            "https://live.douyin.com/278228793217?anchor_id=80697682835978"
            "&category_name=all&is_vs=0&page_type=main_category_page"
        )
        assert client.post("/api/start", json={"url": url}).json()["ok"] is True

    def test_start_arbitrary_room_url(self, client):
        # spec：支持任意抖音直播间地址，不锁死单一直播间
        assert client.post("/api/start", json={"url": "https://live.douyin.com/999888777"}).json()["ok"] is True

    def test_url_whitespace_stripped(self, client):
        body = client.post("/api/start", json={"url": "  https://live.douyin.com/123  "}).json()
        assert body["ok"] is True
        assert client.test_collector.start_calls == ["https://live.douyin.com/123"]

    def test_invalid_url_rejected(self, client):
        for url in ["https://example.com/room", "not a url", "ftp://x/y"]:
            body = client.post("/api/start", json={"url": url}).json()
            assert body["ok"] is False, url
            assert "有效" in body["error"]
        assert client.test_collector.start_calls == []
        assert client.get("/api/status").json()["monitoring"] is False

    def test_empty_or_missing_url_422(self, client):
        assert client.post("/api/start", json={"url": ""}).status_code == 422
        assert client.post("/api/start", json={}).status_code == 422

    def test_start_twice_rejected(self, client):
        assert client.post("/api/start", json={"url": "https://live.douyin.com/1"}).json()["ok"] is True
        body = client.post("/api/start", json={"url": "https://live.douyin.com/2"}).json()
        assert body["ok"] is False
        assert "先停止" in body["error"]
        assert client.test_collector.start_calls == ["https://live.douyin.com/1"]

    def test_start_failure_reported_and_recoverable(self, client):
        client.test_collector.fail_error = RuntimeError("浏览器启动失败")
        body = client.post("/api/start", json={"url": "https://live.douyin.com/1"}).json()
        assert body["ok"] is False
        assert "启动失败" in body["error"]
        assert "浏览器启动失败" in body["error"]
        status = client.get("/api/status").json()
        assert status["monitoring"] is False
        assert "浏览器启动失败" in status["error"]

        # 故障恢复后可再次启动，错误状态被清除
        client.test_collector.fail_error = None
        assert client.post("/api/start", json={"url": "https://live.douyin.com/1"}).json()["ok"] is True
        assert client.get("/api/status").json()["error"] is None


class TestStop:
    def test_stop_running(self, client):
        client.post("/api/start", json={"url": "https://live.douyin.com/1"})
        body = client.post("/api/stop").json()
        assert body["ok"] is True
        assert client.test_collector.stop_calls == 1
        status = client.get("/api/status").json()
        assert status["monitoring"] is False
        assert status["live_url"] is None

    def test_stop_when_idle_is_idempotent(self, client):
        body = client.post("/api/stop").json()
        assert body["ok"] is True
        assert client.test_collector.stop_calls == 0

    def test_restart_after_stop(self, client):
        client.post("/api/start", json={"url": "https://live.douyin.com/1"})
        client.post("/api/stop")
        body = client.post("/api/start", json={"url": "https://live.douyin.com/2"}).json()
        assert body["ok"] is True
        assert client.get("/api/status").json()["live_url"] == "https://live.douyin.com/2"


class TestStatus:
    def test_initial_status(self, client):
        assert client.get("/api/status").json() == {
            "monitoring": False,
            "live_url": None,
            "comment_count": 0,
            "ai_ready": True,
            "error": None,
        }

    def test_comment_count_accumulates_via_callback(self, client):
        client.post("/api/start", json={"url": "https://live.douyin.com/1"})
        push_comments(client, [make_comment(i=0), make_comment(content="多少钱", i=1)])
        assert client.get("/api/status").json()["comment_count"] == 2
        push_comments(client, [make_comment(content="第三条", i=2)])
        assert client.get("/api/status").json()["comment_count"] == 3

    def test_ai_ready_reflects_configuration(self, client):
        client.test_ai._ready = False
        assert client.get("/api/status").json()["ai_ready"] is False

    def test_comments_survive_stop(self, client):
        # 停止监听后已收集的评论仍保留
        client.post("/api/start", json={"url": "https://live.douyin.com/1"})
        push_comments(client, [make_comment(i=0)])
        client.post("/api/stop")
        status = client.get("/api/status").json()
        assert status["monitoring"] is False
        assert status["comment_count"] == 1


def test_lifespan_shutdown_stops_running_collector(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app import config
    from app.main import app as fastapi_app
    from tests.conftest import FakeCollector

    monkeypatch.setattr(config, "SEARCH_DB", tmp_path / "search.db")
    fake = FakeCollector()
    fake._running = True
    with TestClient(fastapi_app):
        fastapi_app.state.collector = fake
    assert fake.stop_calls == 1
