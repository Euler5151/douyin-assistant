"""共享测试夹具：FastAPI 测试客户端 + 采集器/AI 测试替身。

用 FakeCollector / FakeAI 替换真实 Playwright 采集器与 DeepSeek 客户端，
评论存储指向临时文件，避免污染真实数据。
"""

from __future__ import annotations

import copy
from collections.abc import Awaitable, Callable

import pytest
from fastapi.testclient import TestClient

from app.actions import ActionStore
from app import config
from app.main import _on_comments_batch
from app.main import app as fastapi_app
from app.models import Comment
from app.query import SearchIndex
from app.report import ReportService
from app.storage import CommentStore
from app.transcript import TranscriptService, TranscriptStore


class FakeCollector:
    """DouyinCollector 替身：不启动真实浏览器，可注入启动失败与健康状态。"""

    def __init__(self) -> None:
        self._running = False
        self.on_batch: Callable[[list[Comment]], Awaitable[None]] | None = None
        self.start_calls: list[str] = []
        self.stop_calls = 0
        self.fail_error: Exception | None = None
        self.selector = "[class*='webcast-chatroom'] [class*='chat-list']"
        self.login_calls = 0
        self.login_error: Exception | None = None
        self.diagnostics_calls: list[str] = []
        self.diagnostics_error: Exception | None = None
        self.audio_start_calls = 0
        self.audio_stop_calls = 0
        self.audio_error: Exception | None = None
        self.on_audio = None
        self.health_state: dict = {
            "browser_open": False,
            "monitoring": False,
            "login": {"logged_in": None, "hint": None},
            "page": {"title": None, "url": None},
            "live_status": "unknown",
            "selectors": {
                "container_selector": None,
                "item_selector": None,
                "item_count": 0,
                "container_candidates": [],
                "item_candidates": [],
            },
            "diagnostics_path": None,
            "checked_at": None,
        }

    @property
    def running(self) -> bool:
        return self._running

    async def start(self, live_url: str, on_batch) -> str:
        self.start_calls.append(live_url)
        if self.fail_error is not None:
            raise self.fail_error
        self.on_batch = on_batch
        self._running = True
        self.health_state["browser_open"] = True
        self.health_state["page"] = {"title": "抖音直播", "url": live_url}
        self.health_state["selectors"]["container_selector"] = self.selector
        return self.selector

    async def stop(self) -> None:
        self.stop_calls += 1
        self._running = False
        self.health_state["browser_open"] = False
        self.health_state["page"] = {"title": None, "url": None}

    async def health(self) -> dict:
        state = copy.deepcopy(self.health_state)
        state["monitoring"] = self._running
        return state

    async def open_login(self) -> dict:
        self.login_calls += 1
        if self.login_error is not None:
            raise self.login_error
        self.health_state["browser_open"] = True
        self.health_state["page"] = {"title": "抖音", "url": "https://www.douyin.com/"}
        return await self.health()

    async def capture_diagnostics(self, reason: str = "manual") -> dict:
        self.diagnostics_calls.append(reason)
        if self.diagnostics_error is not None:
            raise self.diagnostics_error
        return {
            "path": "data/diagnostics/demo/report.json",
            "report": {"reason": reason},
        }

    async def start_audio_capture(self, on_chunk) -> dict:
        self.audio_start_calls += 1
        if self.audio_error is not None:
            raise self.audio_error
        self.on_audio = on_chunk
        return {"ok": True, "sampleRate": 16000}

    async def stop_audio_capture(self) -> None:
        self.audio_stop_calls += 1
        self.on_audio = None


class FakeAI:
    """AIService 替身：可控的流式回答，记录调用参数。"""

    def __init__(self, ready: bool = True, chunks: list[str] | None = None,
                 error: Exception | None = None) -> None:
        self._ready = ready
        self.chunks = list(chunks) if chunks is not None else ["这是", "AI 的回答"]
        self.error = error
        self.calls: list[dict] = []

    @property
    def ready(self) -> bool:
        return self._ready

    async def ask_stream(self, question, comments_text, history=None, truncated=False,
                         evidence_text=""):
        self.calls.append({
            "question": question,
            "comments_text": comments_text,
            "history": history,
            "truncated": truncated,
            "evidence_text": evidence_text,
        })
        if self.error is not None:
            raise self.error
        for chunk in self.chunks:
            yield chunk


@pytest.fixture()
def fake_collector() -> FakeCollector:
    return FakeCollector()


@pytest.fixture()
def fake_ai() -> FakeAI:
    return FakeAI()


class FakeASR:
    """QwenASRService 替身：可控识别文本与错误。"""

    def __init__(self, ready: bool = True, text: str = "主播你好", error: Exception | None = None) -> None:
        self._ready = ready
        self.text = text
        self.error = error
        self.calls: list[str] = []

    @property
    def ready(self) -> bool:
        return self._ready

    async def transcribe(self, wav_base64: str) -> str:
        self.calls.append(wav_base64)
        if self.error is not None:
            raise self.error
        return self.text


@pytest.fixture()
def fake_asr() -> FakeASR:
    return FakeASR()


@pytest.fixture()
def client(tmp_path, fake_collector, fake_ai, fake_asr, monkeypatch):
    """带测试替身的 FastAPI 测试客户端，评论/行动/转写/报告/索引写入临时目录。"""
    store = CommentStore(file_path=tmp_path / "comments.jsonl")
    actions = ActionStore(tmp_path / "actions.db")
    reports = ReportService(tmp_path / "reports")
    transcripts = TranscriptStore(tmp_path / "transcripts.jsonl")
    search = SearchIndex(tmp_path / "search.db")
    monkeypatch.setattr(config, "SEARCH_DB", tmp_path / "startup-search.db")
    with TestClient(fastapi_app) as c:
        transcript = TranscriptService(
            store=transcripts,
            collector=fake_collector,
            asr=fake_asr,
            broadcast=fastapi_app.state.manager.broadcast,
        )
        fastapi_app.state.store = store
        fastapi_app.state.collector = fake_collector
        fastapi_app.state.ai = fake_ai
        fastapi_app.state.actions = actions
        fastapi_app.state.reports = reports
        fastapi_app.state.search = search
        fastapi_app.state.transcripts = transcripts
        fastapi_app.state.transcript_asr = fake_asr
        fastapi_app.state.transcript = transcript
        fastapi_app.state.live_url = None
        fastapi_app.state.last_error = None
        fastapi_app.state.current_room_id = None
        c.test_store = store            # type: ignore[attr-defined]
        c.test_collector = fake_collector  # type: ignore[attr-defined]
        c.test_ai = fake_ai             # type: ignore[attr-defined]
        c.test_actions = actions        # type: ignore[attr-defined]
        c.test_reports = reports        # type: ignore[attr-defined]
        c.test_search = search          # type: ignore[attr-defined]
        c.test_transcripts = transcripts  # type: ignore[attr-defined]
        c.test_asr = fake_asr           # type: ignore[attr-defined]
        c.test_transcript = transcript  # type: ignore[attr-defined]
        yield c
        fake_collector._running = False


def push_comments(client: TestClient, comments: list[Comment]) -> None:
    """模拟采集器回调：等同 Collector 收到新弹幕批次。"""
    on_batch = client.test_collector.on_batch  # type: ignore[attr-defined]
    assert on_batch is not None, "需先 POST /api/start 使采集器拿到回调"
    client.portal.call(on_batch, comments)  # type: ignore[union-attr]


__all__ = ["FakeCollector", "FakeAI", "push_comments", "_on_comments_batch"]
