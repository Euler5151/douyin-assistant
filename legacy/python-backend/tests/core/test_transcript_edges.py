"""转写与语音识别边界特征测试。

锁定：历史恢复容错、响应文本提取、ASR 错误文案与转写服务状态流转。
"""

from __future__ import annotations

import sys
import types

import pytest

from app import config
from app.models import TranscriptSegment
from app.transcript import (
    QwenASRService,
    TranscriptService,
    TranscriptStore,
    extract_text,
    load_transcript_history,
)

from tests.conftest import FakeASR, FakeCollector


def make_segment(seg_id: str = "s0", text: str = "主播你好") -> TranscriptSegment:
    return TranscriptSegment(
        id=seg_id,
        text=text,
        started_at="2026-12-12T10:00:00",
        ended_at="2026-12-12T10:00:01",
        created_at="2026-12-12T10:00:01",
        source="qwen3-asr-flash",
    )


class TestLoadHistory:
    def test_missing_file_returns_empty(self, tmp_path):
        assert load_transcript_history(tmp_path / "none.jsonl") == []

    def test_skips_blank_and_invalid_lines(self, tmp_path):
        path = tmp_path / "t.jsonl"
        path.write_text(
            make_segment("a").model_dump_json() + "\n\nnot-json\n",
            encoding="utf-8",
        )
        assert [item.id for item in load_transcript_history(path)] == ["a"]


class TestLoadHistoryReadError:
    def test_read_error_returns_empty(self, tmp_path, monkeypatch):
        path = tmp_path / "t.jsonl"
        path.write_text("{}", encoding="utf-8")
        real_open = type(path).open

        def boom(self, *args, **kwargs):
            if self == path:
                raise OSError("读取失败")
            return real_open(self, *args, **kwargs)

        monkeypatch.setattr(type(path), "open", boom)
        assert load_transcript_history(path) == []


class TestStorePersistFailure:
    async def test_add_keeps_segment_when_write_fails(self, tmp_path):
        path = tmp_path / "t.jsonl"
        store = TranscriptStore(path)
        path.mkdir()  # 让落盘打开目录失败，触发 OSError 分支
        await store.add(make_segment())
        assert await store.count() == 1


class TestExtractText:
    def test_none_and_empty_output(self):
        assert extract_text(None) == ""
        assert extract_text({}) == ""
        assert extract_text({"choices": []}) == ""

    def test_joins_text_and_skips_invalid_items(self):
        output = {
            "choices": [
                {"message": {"content": [{"text": "你好"}, {"no_text": "x"}, "bad"]}},
                {"message": None},
                {},
            ]
        }
        assert extract_text(output) == "你好"


class TestQwenASRService:
    def test_ready_follows_config(self, monkeypatch):
        monkeypatch.setattr(config, "DASHSCOPE_API_KEY", "")
        assert QwenASRService().ready is False
        monkeypatch.setattr(config, "DASHSCOPE_API_KEY", "key")
        assert QwenASRService().ready is True

    async def test_transcribe_without_key_raises(self, monkeypatch):
        monkeypatch.setattr(config, "DASHSCOPE_API_KEY", "")
        with pytest.raises(RuntimeError, match="DASHSCOPE_API_KEY 未配置"):
            await QwenASRService().transcribe("wav")

    def test_call_returns_text_on_success(self, monkeypatch):
        class Response:
            status_code = 200
            output = {"choices": [{"message": {"content": [{"text": "主播好"}]}}]}

        class FakeMultiModal:
            @staticmethod
            def call(**kwargs):
                return Response()

        fake = types.SimpleNamespace(MultiModalConversation=FakeMultiModal)
        monkeypatch.setitem(sys.modules, "dashscope", fake)
        assert QwenASRService()._call("base64") == "主播好"

    async def test_transcribe_delegates_to_call(self, monkeypatch):
        service = QwenASRService()
        monkeypatch.setattr(config, "DASHSCOPE_API_KEY", "key")
        monkeypatch.setattr(service, "_call", lambda wav: f"文本:{wav}")
        assert await service.transcribe("abc") == "文本:abc"

    def test_call_raises_with_provider_message(self, monkeypatch):
        class Response:
            status_code = 500
            message = "额度不足"

        class FakeMultiModal:
            @staticmethod
            def call(**kwargs):
                return Response()

        fake = types.SimpleNamespace(MultiModalConversation=FakeMultiModal)
        monkeypatch.setitem(sys.modules, "dashscope", fake)
        with pytest.raises(RuntimeError, match="语音识别失败：额度不足"):
            QwenASRService()._call("base64")


class RecordingBroadcast:
    def __init__(self) -> None:
        self.payloads: list[dict] = []

    async def __call__(self, payload: dict) -> None:
        self.payloads.append(payload)


class TestTranscriptServiceEdges:
    async def test_start_when_running_returns_status(self, tmp_path):
        collector = FakeCollector()
        collector._running = True
        service = TranscriptService(
            store=TranscriptStore(tmp_path / "t.jsonl"),
            collector=collector,
            asr=FakeASR(),
            broadcast=RecordingBroadcast(),
        )
        service._state = "running"
        status = await service.start()
        assert status["state"] == "running"
        assert collector.audio_start_calls == 0

    async def test_stop_when_idle_returns_status(self, tmp_path):
        collector = FakeCollector()
        service = TranscriptService(
            store=TranscriptStore(tmp_path / "t.jsonl"),
            collector=collector,
            asr=FakeASR(),
            broadcast=RecordingBroadcast(),
        )
        status = await service.stop()
        assert status["state"] == "idle"
        assert collector.audio_stop_calls == 0

    async def test_handle_chunk_ignored_when_not_running(self, tmp_path):
        service = TranscriptService(
            store=TranscriptStore(tmp_path / "t.jsonl"),
            collector=FakeCollector(),
            asr=FakeASR(),
            broadcast=RecordingBroadcast(),
        )
        await service.handle_chunk({"rms": 1.0, "wav": "x"})
        assert await service._store.count() == 0

    async def test_handle_chunk_skips_silence_and_missing_wav(self, tmp_path):
        service = TranscriptService(
            store=TranscriptStore(tmp_path / "t.jsonl"),
            collector=FakeCollector(),
            asr=FakeASR(),
            broadcast=RecordingBroadcast(),
        )
        service._state = "running"
        await service.handle_chunk({"rms": 0.0, "wav": "x"})
        await service.handle_chunk({"rms": 1.0})
        assert await service._store.count() == 0

    async def test_handle_chunk_asr_error_sets_error_state(self, tmp_path):
        broadcast = RecordingBroadcast()
        service = TranscriptService(
            store=TranscriptStore(tmp_path / "t.jsonl"),
            collector=FakeCollector(),
            asr=FakeASR(error=RuntimeError("识别失败")),
            broadcast=broadcast,
        )
        service._state = "running"
        await service.handle_chunk({"rms": 1.0, "wav": "x"})
        assert service.status["state"] == "error"
        assert service.status["last_error"] == "识别失败"
        assert broadcast.payloads

    async def test_handle_chunk_skips_empty_transcript(self, tmp_path):
        store = TranscriptStore(tmp_path / "t.jsonl")
        broadcast = RecordingBroadcast()
        service = TranscriptService(
            store=store,
            collector=FakeCollector(),
            asr=FakeASR(text=""),
            broadcast=broadcast,
        )
        service._state = "running"
        await service.handle_chunk({"rms": 1.0, "wav": "x"})
        assert await store.count() == 0
        assert broadcast.payloads == []

    async def test_handle_chunk_stores_segment_on_success(self, tmp_path):
        broadcast = RecordingBroadcast()
        store = TranscriptStore(tmp_path / "t.jsonl")
        service = TranscriptService(
            store=store,
            collector=FakeCollector(),
            asr=FakeASR(text="主播你好"),
            broadcast=broadcast,
        )
        service._state = "running"
        await service.handle_chunk(
            {
                "rms": 1.0,
                "wav": "x",
                "started_at": "2026-12-12T10:00:00",
                "ended_at": "2026-12-12T10:00:01",
            }
        )
        segments = await store.get_all()
        assert len(segments) == 1
        assert segments[0].text == "主播你好"
        assert len(segments[0].id) == 16
        assert service.status["state"] == "running"
