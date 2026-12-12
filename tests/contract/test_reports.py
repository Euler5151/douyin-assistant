"""报告、导出与下载契约。"""

from __future__ import annotations


class TestReports:
    def test_markdown_report(self, api):
        body = api.post("/api/report", json_body={"format": "markdown"}).json()
        assert body["ok"] is True
        assert body["path"].endswith(".md")
        assert body["download"].startswith("/api/download/")
        response = api.get(body["download"])
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/markdown")
        text = response.text
        assert text.startswith("# 抖音直播评论报告")
        assert "## 一、直播概览" in text
        assert "## 二、高频问题（重复提问）" in text
        assert "## 八、高频词" in text
        assert "## 十一、覆盖范围与未验证项" in text
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text
        assert "<script>alert(1)</script>" not in text

    def test_html_report(self, api):
        body = api.post("/api/report", json_body={"format": "html"}).json()
        assert body["ok"] is True
        assert body["path"].endswith(".html")
        response = api.get(body["download"])
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/html")
        text = response.text
        assert "<!DOCTYPE html>" in text
        assert "抖音直播评论报告" in text
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text
        assert "<script>alert(1)</script>" not in text


class TestExports:
    def test_comments_csv(self, api):
        body = api.post("/api/export", json_body={"kind": "comments"}).json()
        assert body["ok"] is True
        assert body["path"].endswith(".csv")
        response = api.get(body["download"])
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/csv")
        assert response.content.startswith(b"\xef\xbb\xbf")
        text = response.content.decode("utf-8-sig")
        lines = text.split("\r\n")
        assert lines[0] == "id,nickname,content,timestamp"
        assert "'=1+1 优惠" in text

    def test_actions_csv(self, api):
        api.post(
            "/api/actions",
            json_body={"target_type": "comment", "target_id": "c1", "status": "pending"},
        )
        body = api.post("/api/export", json_body={"kind": "actions"}).json()
        assert body["ok"] is True
        response = api.get(body["download"])
        assert response.status_code == 200
        text = response.content.decode("utf-8-sig")
        assert text.split("\r\n")[0] == (
            "target_type,target_id,status,label,nickname,content,source_ids,updated_at"
        )
        assert "comment,c1,pending" in text


class TestDownloadSafety:
    def test_missing_file(self, api):
        response = api.get("/api/download/not-exists.md")
        assert response.status_code == 404
        assert response.json() == {"detail": "文件不存在"}

    def test_traversal_rejected(self, api):
        response = api.session.get(
            f"{api.base_url}/api/download/%2E%2E%2Fcomments.jsonl",
            timeout=20,
        )
        assert response.status_code == 404
