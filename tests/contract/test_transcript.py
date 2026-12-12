"""主播转写状态与控制契约。"""

from __future__ import annotations


class TestTranscript:
    def test_initial_state_and_segments(self, api):
        body = api.get("/api/transcript").json()
        status = body["status"]
        assert status["state"] == "idle"
        assert status["model"] == "qwen3-asr-flash"
        assert status["last_error"] is None
        assert status["started_at"] is None
        assert isinstance(status["updated_at"], str) and status["updated_at"]
        assert [item["id"] for item in body["segments"]] == ["t0", "t1"]
        assert body["segments"][0]["text"] == "欢迎来到直播间"
        assert body["segments"][0]["source"] == "qwen3-asr-flash"
        assert body["total"] == 2

    def test_limit_returns_most_recent(self, api):
        body = api.get("/api/transcript", limit=1).json()
        assert body["total"] == 2
        assert [item["id"] for item in body["segments"]] == ["t1"]

    def test_limit_minimum(self, api):
        for limit in [0, -1]:
            body = api.get("/api/transcript", limit=limit).json()
            assert len(body["segments"]) == 1
            assert body["segments"][0]["id"] == "t1"

    def test_start_requires_monitoring(self, api):
        body = api.post("/api/transcript/start").json()
        assert body["ok"] is False
        assert body["error"] == "请先开始监听直播间"
        assert body["status"]["state"] == "idle"

    def test_stop_is_idempotent(self, api):
        body = api.post("/api/transcript/stop").json()
        assert body["ok"] is True
        assert body["status"]["state"] == "idle"
