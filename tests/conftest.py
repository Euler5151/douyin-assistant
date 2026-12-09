"""共享测试夹具：FastAPI 测试客户端 + 采集器/AI 测试替身。

用 FakeCollector / FakeAI 替换真实 Playwright 采集器与 DeepSeek 客户端，
评论存储指向临时文件，避免污染真实数据。
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import pytest
from fastapi.testclient import TestClient

from app.main import _on_comments_batch
from app.main import app as fastapi_app
from app.models import Comment
from app.storage import CommentStore


class FakeCollector:
    """DouyinCollector 替身：不启动真实浏览器，可注入启动失败。"""

    def __init__(self) -> None:
        self._running = False
        self.on_batch: Callable[[list[Comment]], Awaitable[None]] | None = None
        self.start_calls: list[str] = []
        self.stop_calls = 0
        self.fail_error: Exception | None = None
        self.selector = "[class*='webcast-chatroom'] [class*='chat-list']"

    @property
    def running(self) -> bool:
        return self._running

    async def start(self, live_url: str, on_batch) -> str:
        self.start_calls.append(live_url)
        if self.fail_error is not None:
            raise self.fail_error
        self.on_batch = on_batch
        self._running = True
        return self.selector

    async def stop(self) -> None:
        self.stop_calls += 1
        self._running = False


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

    async def ask_stream(self, question, comments_text, history=None, truncated=False):
        self.calls.append({
            "question": question,
            "comments_text": comments_text,
            "history": history,
            "truncated": truncated,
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


@pytest.fixture()
def client(tmp_path, fake_collector, fake_ai):
    """带测试替身的 FastAPI 测试客户端，评论写入临时 JSONL 文件。"""
    store = CommentStore(file_path=tmp_path / "comments.jsonl")
    with TestClient(fastapi_app) as c:
        fastapi_app.state.store = store
        fastapi_app.state.collector = fake_collector
        fastapi_app.state.ai = fake_ai
        fastapi_app.state.live_url = None
        fastapi_app.state.last_error = None
        c.test_store = store            # type: ignore[attr-defined]
        c.test_collector = fake_collector  # type: ignore[attr-defined]
        c.test_ai = fake_ai             # type: ignore[attr-defined]
        yield c
        fake_collector._running = False


def push_comments(client: TestClient, comments: list[Comment]) -> None:
    """模拟采集器回调：等同 Collector 收到新弹幕批次。"""
    on_batch = client.test_collector.on_batch  # type: ignore[attr-defined]
    assert on_batch is not None, "需先 POST /api/start 使采集器拿到回调"
    client.portal.call(on_batch, comments)  # type: ignore[union-attr]


__all__ = ["FakeCollector", "FakeAI", "push_comments", "_on_comments_batch"]
