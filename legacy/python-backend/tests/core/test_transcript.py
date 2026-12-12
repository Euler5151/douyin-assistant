"""主播语音转写测试：存储、ASR 响应解析、服务状态与 API。"""

from __future__ import annotations

import pytest

from app.models import TranscriptSegment
from app.transcript import (
    QwenASRService,
    TranscriptService,
    TranscriptStore,
    extract_text,
    load_transcript_history,
)
from tests.conftest import FakeASR, FakeCollector

from tests.utils import make_comment


class Recorder:
    def __init__(self) -> None:
        self.messages: list[dict] = []

    async def __call__(self, message: dict) -> None:
        self.messages.append(message)


def segment(text: str = "主播你好", i: int = 0) -> TranscriptSegment:
    return TranscriptSegment(
        id=f"seg-{i}",
        text=text,
        started_at=f"2026-12-09T22:00:0{i}+08:00",
        ended_at=f"2026-12-09T22:00:0{i + 1}+08:00",
        created_at="2026-12-09T22:00:10+08:00",
        source="qwen3-asr-flash",
    )


class TestTranscriptRestore:
    async def test_restore_only_writes_memory(self, tmp_path):
        store = TranscriptStore(tmp_path / "transcripts.jsonl")
        store.restore([segment("第一段", 0)])
        assert await store.count() == 1
        # spec：启动恢复只写内存，不重复落盘
        assert not store.file_path.exists()


class TestTranscriptStore:
    async def test_add_and_recent(self, tmp_path):
        store = TranscriptStore(tmp_path / "transcripts.jsonl")
        await store.add(segment("第一段", 0))
        await store.add(segment("第二段", 1))
        assert await store.count() == 2
        recent = await store.get_recent(1)
        assert [item.text for item in recent] == ["第二段"]
        lines = store.file_path.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 2

    async def test_history_restore(self, tmp_path):
        path = tmp_path / "transcripts.jsonl"
        store = TranscriptStore(path)
        await store.add(segment("恢复我", 0))
        restored = load_transcript_history(path)
        assert [item.text for item in restored] == ["恢复我"]


class TestExtractText:
    def test_concat_content_texts(self):
        output = {
            "choices": [
                {"message": {"content": [{"text": "主播"}, {"text": "你好"}]}}
            ]
        }
        assert extract_text(output) == "主播你好"

    def test_empty_output(self):
        assert extract_text(None) == ""
        assert extract_text({}) == ""


class TestASRReady:
    def test_missing_key_raises(self, monkeypatch):
        from app import config

        monkeypatch.setattr(config, "DASHSCOPE_API_KEY", "")
        service = QwenASRService()
        assert service.ready is False
        with pytest.raises(RuntimeError, match="DASHSCOPE_API_KEY"):
            import asyncio

            asyncio.run(service.transcribe("ZmFrZQ=="))


def make_service(tmp_path):
    collector = FakeCollector()
    collector._running = True
    asr = FakeASR()
    store = TranscriptStore(tmp_path / "transcripts.jsonl")
    recorder = Recorder()
    service = TranscriptService(
        store=store,
        collector=collector,
        asr=asr,
        broadcast=recorder,
    )
    return service, collector, asr, store, recorder


def audio_payload(rms: float = 0.2) -> dict:
    return {
        "wav": "ZmFrZQ==",
        "rms": rms,
        "duration": 6,
        "started_at": "2026-12-09T22:00:00+08:00",
        "ended_at": "2026-12-09T22:00:06+08:00",
    }


class TestTranscriptService:
    async def test_start_requires_monitoring(self, tmp_path):
        service, collector, _, _, recorder = make_service(tmp_path)
        collector._running = False
        with pytest.raises(RuntimeError, match="请先开始监听"):
            await service.start()
        assert service.status["state"] == "idle"
        assert recorder.messages == []

    async def test_start_and_chunk(self, tmp_path):
        service, collector, asr, store, recorder = make_service(tmp_path)
        status = await service.start()
        assert status["state"] == "running"
        assert collector.audio_start_calls == 1
        assert recorder.messages[-1]["type"] == "transcript_status"

        await service.handle_chunk(audio_payload())
        assert asr.calls == ["ZmFrZQ=="]
        assert await store.count() == 1
        assert any(message["type"] == "transcript" for message in recorder.messages)

    async def test_silence_skipped(self, tmp_path):
        service, _, asr, store, _ = make_service(tmp_path)
        await service.start()
        await service.handle_chunk(audio_payload(rms=0.0))
        assert asr.calls == []
        assert await store.count() == 0

    async def test_asr_error_and_recovery(self, tmp_path):
        service, _, asr, store, recorder = make_service(tmp_path)
        await service.start()
        asr.error = RuntimeError("识别超时")
        await service.handle_chunk(audio_payload())
        assert service.status["state"] == "error"
        assert "识别超时" in service.status["last_error"]
        assert await store.count() == 0

        asr.error = None
        await service.handle_chunk(audio_payload())
        assert service.status["state"] == "running"
        assert service.status["last_error"] is None
        assert await store.count() == 1
        assert recorder.messages[-1]["type"] == "transcript_status"

    async def test_start_audio_failure_sets_error(self, tmp_path):
        service, collector, _, _, recorder = make_service(tmp_path)
        collector.audio_error = RuntimeError("视频没有可用的音频轨道")
        with pytest.raises(RuntimeError, match="音频轨道"):
            await service.start()
        assert service.status["state"] == "error"
        assert "音频轨道" in service.status["last_error"]
        assert recorder.messages[-1]["type"] == "transcript_status"

    async def test_missing_key_does_not_start(self, tmp_path):
        service, collector, asr, _, _ = make_service(tmp_path)
        asr._ready = False
        with pytest.raises(RuntimeError, match="DASHSCOPE_API_KEY"):
            await service.start()
        assert collector.audio_start_calls == 0

    async def test_stop(self, tmp_path):
        service, collector, _, _, recorder = make_service(tmp_path)
        await service.start()
        status = await service.stop()
        assert status["state"] == "stopped"
        assert collector.audio_stop_calls == 1
        assert recorder.messages[-1]["type"] == "transcript_status"

    async def test_stop_idle_is_noop(self, tmp_path):
        service, collector, _, _, recorder = make_service(tmp_path)
        status = await service.stop()
        assert status["state"] == "idle"
        assert collector.audio_stop_calls == 0
        assert recorder.messages == []


class TestTranscriptApi:
    def test_initial_state(self, client):
        body = client.get("/api/transcript").json()
        assert body["status"]["state"] == "idle"
        assert body["segments"] == []
        assert body["total"] == 0

    def test_start_requires_monitoring(self, client):
        body = client.post("/api/transcript/start").json()
        assert body["ok"] is False
        assert "请先开始监听" in body["error"]
        assert client.test_collector.audio_start_calls == 0

    def test_start_and_receive_segment(self, client):
        client.post("/api/start", json={"url": "https://live.douyin.com/1"})
        body = client.post("/api/transcript/start").json()
        assert body["ok"] is True
        assert body["status"]["state"] == "running"
        assert client.test_collector.audio_start_calls == 1

        client.portal.call(client.test_collector.on_audio, audio_payload())
        data = client.get("/api/transcript").json()
        assert data["total"] == 1
        assert data["segments"][0]["text"] == "主播你好"
        assert data["status"]["state"] == "running"
        assert client.test_asr.calls == ["ZmFrZQ=="]
        assert client.test_transcripts.file_path.exists()

    def test_silence_skipped(self, client):
        client.post("/api/start", json={"url": "https://live.douyin.com/1"})
        client.post("/api/transcript/start")
        client.portal.call(client.test_collector.on_audio, audio_payload(rms=0.0))
        assert client.test_asr.calls == []
        assert client.get("/api/transcript").json()["segments"] == []

    def test_asr_error_reported(self, client):
        client.post("/api/start", json={"url": "https://live.douyin.com/1"})
        client.post("/api/transcript/start")
        client.test_asr.error = RuntimeError("ASR 超时")
        client.portal.call(client.test_collector.on_audio, audio_payload())
        body = client.get("/api/transcript").json()
        assert body["status"]["state"] == "error"
        assert "ASR 超时" in body["status"]["last_error"]
        assert body["segments"] == []

    def test_stop(self, client):
        client.post("/api/start", json={"url": "https://live.douyin.com/1"})
        client.post("/api/transcript/start")
        body = client.post("/api/transcript/stop").json()
        assert body["ok"] is True
        assert body["status"]["state"] == "stopped"
        assert client.test_collector.audio_stop_calls == 1

    def test_stop_monitoring_stops_transcript(self, client):
        client.post("/api/start", json={"url": "https://live.douyin.com/1"})
        client.post("/api/transcript/start")
        client.post("/api/stop")
        assert client.get("/api/transcript").json()["status"]["state"] == "stopped"
        assert client.test_collector.audio_stop_calls == 1

    def test_missing_asr_key(self, client):
        client.post("/api/start", json={"url": "https://live.douyin.com/1"})
        client.test_asr._ready = False
        body = client.post("/api/transcript/start").json()
        assert body["ok"] is False
        assert "DASHSCOPE_API_KEY" in body["error"]
        assert client.test_collector.audio_start_calls == 0

    def test_audio_capture_failure(self, client):
        client.post("/api/start", json={"url": "https://live.douyin.com/1"})
        client.test_collector.audio_error = RuntimeError("视频没有可用的音频轨道")
        body = client.post("/api/transcript/start").json()
        assert body["ok"] is False
        assert "音频轨道" in body["error"]
        assert body["status"]["state"] == "error"

    def test_transcript_does_not_affect_comments(self, client):
        client.post("/api/start", json={"url": "https://live.douyin.com/1"})
        from tests.conftest import push_comments

        push_comments(client, [make_comment(content="666", i=0)])
        assert client.get("/api/status").json()["comment_count"] == 1
