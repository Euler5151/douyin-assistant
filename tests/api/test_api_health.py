"""采集健康、登录窗口与诊断快照接口测试。"""

from __future__ import annotations


class TestHealth:
    def test_initial_health(self, client):
        body = client.get("/api/health").json()
        assert body["browser_open"] is False
        assert body["monitoring"] is False
        assert body["login"]["logged_in"] is None
        assert body["page"]["title"] is None
        assert body["selectors"]["container_selector"] is None
        assert body["last_error"] is None

    def test_health_reads_collector_state(self, client):
        state = client.test_collector.health_state
        state["browser_open"] = True
        state["login"] = {"logged_in": False, "hint": "检测到登录提示：需先登录，才能开始聊天"}
        state["page"] = {"title": "抖音直播", "url": "https://live.douyin.com/1"}
        state["live_status"] = "available"
        state["selectors"] = {
            "container_selector": ".webcast-chatroom___list",
            "item_selector": ".webcast-chatroom___item_new",
            "item_count": 12,
            "container_candidates": [{"selector": ".webcast-chatroom___list", "count": 1}],
            "item_candidates": [{"selector": ".webcast-chatroom___item_new", "count": 12}],
        }
        body = client.get("/api/health").json()
        assert body["browser_open"] is True
        assert body["login"]["logged_in"] is False
        assert "登录提示" in body["login"]["hint"]
        assert body["page"]["title"] == "抖音直播"
        assert body["selectors"]["item_count"] == 12

    def test_health_reports_last_start_error(self, client):
        client.test_collector.fail_error = RuntimeError(
            "未找到弹幕列表容器；诊断快照已保存：data/diagnostics/demo/report.json"
        )
        client.post("/api/start", json={"url": "https://live.douyin.com/1"})
        body = client.get("/api/health").json()
        assert body["last_error"]
        assert "诊断快照" in body["last_error"]


class TestLogin:
    def test_open_login_window(self, client):
        body = client.post("/api/login").json()
        assert body["ok"] is True
        assert client.test_collector.login_calls == 1
        assert body["health"]["browser_open"] is True

    def test_login_failure_reported(self, client):
        client.test_collector.login_error = RuntimeError("浏览器启动失败")
        body = client.post("/api/login").json()
        assert body["ok"] is False
        assert "打开登录窗口失败" in body["error"]
        assert "浏览器启动失败" in body["error"]
        assert client.get("/api/health").json()["last_error"]


class TestDiagnostics:
    def test_capture_snapshot(self, client):
        body = client.post("/api/diagnostics").json()
        assert body["ok"] is True
        assert "diagnostic" in body["path"]
        assert body["report"]["reason"] == "manual"
        assert client.test_collector.diagnostics_calls == ["manual"]

    def test_capture_failure_reported(self, client):
        client.test_collector.diagnostics_error = RuntimeError("浏览器未打开")
        body = client.post("/api/diagnostics").json()
        assert body["ok"] is False
        assert "保存诊断快照失败" in body["error"]
