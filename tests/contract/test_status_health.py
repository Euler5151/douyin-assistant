"""状态、健康、校验与错误文案契约。"""

from __future__ import annotations


class TestStatus:
    def test_initial_status(self, api):
        assert api.get("/api/status").json() == {
            "monitoring": False,
            "live_url": None,
            "comment_count": 13,
            "ai_ready": True,
            "error": None,
        }

    def test_stop_is_idempotent(self, api):
        assert api.post("/api/stop").json() == {"ok": True, "error": None}


class TestHealth:
    def test_browser_closed_health_shape(self, api):
        body = api.get("/api/health").json()
        assert body["browser_open"] is False
        assert body["monitoring"] is False
        assert body["login"] == {"logged_in": None, "hint": None}
        assert body["page"] == {"title": None, "url": None}
        assert body["live_status"] == "unknown"
        assert body["unavailable_hint"] is None
        assert body["selectors"] == {
            "container_selector": None,
            "item_selector": None,
            "item_count": 0,
            "container_candidates": [],
            "item_candidates": [],
        }
        assert body["diagnostics_path"] is None
        assert isinstance(body["checked_at"], str) and body["checked_at"]
        assert body["error"] is None
        assert body["last_error"] is None

    def test_diagnostics_without_browser(self, api):
        body = api.post("/api/diagnostics").json()
        assert body == {
            "ok": False,
            "error": "保存诊断快照失败：浏览器未打开，无法保存诊断快照",
        }


class TestStartValidation:
    def test_invalid_url_rejected(self, api):
        for url in ["https://example.com/room", "not a url", "ftp://x/y"]:
            body = api.post("/api/start", json_body={"url": url}).json()
            assert body["ok"] is False
            assert "请输入有效的抖音直播间地址" in body["error"]
        status = api.get("/api/status").json()
        assert status["monitoring"] is False
        assert status["live_url"] is None
        assert status["error"] is None

    def test_empty_or_missing_url_is_422(self, api):
        assert api.post("/api/start", json_body={"url": ""}).status_code == 422
        assert api.post("/api/start", json_body={}).status_code == 422


class TestQueryValidation:
    def test_bad_date_returns_400(self, api):
        for path in ["/api/query/comments", "/api/query/insights"]:
            response = api.get(path, start="not-a-date")
            assert response.status_code == 400
            assert "无法解析时间" in response.json()["detail"]

    def test_invalid_intent_is_422(self, api):
        assert api.get("/api/query/comments", intent="unknown").status_code == 422

    def test_invalid_window_is_422(self, api):
        assert api.get("/api/insights", window="1h").status_code == 422


class TestBodyValidation:
    def test_ask_requires_question(self, api):
        assert api.post("/api/ask", json_body={"question": ""}).status_code == 422
        assert api.post("/api/ask", json_body={}).status_code == 422

    def test_action_literals(self, api):
        payload = {"target_type": "unknown", "target_id": "c0", "status": "pending"}
        assert api.post("/api/actions", json_body=payload).status_code == 422
        payload = {"target_type": "comment", "target_id": "c0", "status": "done"}
        assert api.post("/api/actions", json_body=payload).status_code == 422

    def test_report_and_export_literals(self, api):
        assert api.post("/api/report", json_body={"format": "pdf"}).status_code == 422
        assert api.post("/api/export", json_body={"kind": "all"}).status_code == 422

    def test_delete_action_type_literal(self, api):
        assert api.delete("/api/actions/unknown/c0").status_code == 422


class TestNotFound:
    def test_unknown_api_path(self, api):
        assert api.get("/api/not-exists").status_code == 404
