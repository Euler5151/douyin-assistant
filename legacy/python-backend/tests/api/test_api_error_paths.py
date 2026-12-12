"""API 错误分支与提示文案特征测试。"""

from __future__ import annotations

import pytest

from app.main import _collector_warning


class TestCollectorWarning:
    def test_login_required_uses_default_hint(self):
        warning = _collector_warning({"login": {"logged_in": False}})
        assert "检测到登录要求（页面提示需要登录）" in warning

    def test_container_hit_without_items(self):
        warning = _collector_warning(
            {"selectors": {"container_selector": "sel", "item_count": 0}}
        )
        assert "已命中弹幕容器，但暂未匹配到评论项" in warning

    def test_unavailable_uses_default_hint(self):
        warning = _collector_warning({"live_status": "unavailable"})
        assert "直播间不可用（直播间不可用）" in warning

    def test_multiple_warnings_joined(self):
        warning = _collector_warning(
            {
                "login": {"logged_in": False, "hint": "需要验证码"},
                "live_status": "unavailable",
            }
        )
        assert "需要验证码" in warning
        assert warning.count("；") == 1

    def test_no_warning_returns_none(self):
        assert _collector_warning({}) is None


class TestLoginGuard:
    def test_login_blocked_while_monitoring(self, client):
        client.test_collector._running = True
        body = client.post("/api/login").json()
        assert body["ok"] is False
        assert "采集中，请先停止监听再打开登录窗口" in body["error"]


class TestInvalidDateFilters:
    def test_query_comments_rejects_bad_start(self, client):
        response = client.get("/api/query/comments", params={"start": "bad-date"})
        assert response.status_code == 400

    def test_query_insights_rejects_bad_end(self, client):
        response = client.get("/api/query/insights", params={"end": "bad-date"})
        assert response.status_code == 400


class TestReportFailures:
    def test_report_oserror_returns_error(self, client, monkeypatch):
        def boom(*args, **kwargs):
            raise OSError("磁盘已满")

        monkeypatch.setattr(client.test_reports, "generate", boom)
        body = client.post("/api/report", json={"format": "markdown"}).json()
        assert body["ok"] is False
        assert "生成报告失败：磁盘已满" in body["error"]

    def test_export_oserror_returns_error(self, client, monkeypatch):
        def boom(*args, **kwargs):
            raise OSError("磁盘已满")

        monkeypatch.setattr(client.test_reports, "export", boom)
        body = client.post("/api/export", json={"kind": "comments"}).json()
        assert body["ok"] is False
        assert "导出失败：磁盘已满" in body["error"]


@pytest.mark.parametrize("path", ["/api/query/comments", "/api/query/insights"])
def test_bad_date_returns_400_for_both_query_endpoints(client, path):
    assert client.get(path, params={"start": "not-a-date"}).status_code == 400
