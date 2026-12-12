"""DouyinCollector 纯逻辑单元测试（不启动真实浏览器）。

覆盖：去重、空内容过滤、页面回调容错、批量 flush 聚合与健壮性。
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
from datetime import datetime

from app.collector import DouyinCollector

from tests.utils import make_comment, until


def md5_of(nickname: str, content: str) -> str:
    return hashlib.md5(f"{nickname}|{content}".encode("utf-8")).hexdigest()


class TestLaunchArgs:
    def test_browser_not_force_muted(self):
        # spec 009：采集器不再强制静音，声音由用户自行控制
        from app.collector import LAUNCH_ARGS

        assert "--mute-audio" not in LAUNCH_ARGS

    def test_automation_flag_kept(self):
        from app.collector import LAUNCH_ARGS

        assert "--disable-blink-features=AutomationControlled" in LAUNCH_ARGS


class TestMakeComment:
    def test_basic_fields_and_stripping(self):
        c = DouyinCollector()._make_comment(" 小明 ", "  666  ")
        assert c is not None
        assert c.nickname == "小明"
        assert c.content == "666"
        assert c.id == md5_of("小明", "666")
        assert len(c.id) == 32  # md5 hex

    def test_dedup_same_nickname_and_content(self):
        col = DouyinCollector()
        assert col._make_comment("小明", "666") is not None
        assert col._make_comment("小明", "666") is None

    def test_same_content_different_nickname_not_deduped(self):
        col = DouyinCollector()
        assert col._make_comment("小明", "666") is not None
        assert col._make_comment("小红", "666") is not None

    def test_blank_content_rejected(self):
        assert DouyinCollector()._make_comment("小明", "") is None
        assert DouyinCollector()._make_comment("小明", "   ") is None

    def test_empty_nickname_allowed(self):
        c = DouyinCollector()._make_comment("", "没昵称的评论")
        assert c is not None
        assert c.nickname == ""


class TestHandlePageComments:
    async def test_invalid_json_ignored(self):
        col = DouyinCollector()
        await col._handle_page_comments("{not json")
        await col._handle_page_comments("")
        assert col._pending == []

    async def test_items_enqueued_with_iso_timestamp(self):
        col = DouyinCollector()
        await col._handle_page_comments(
            '[{"nickname": "小明", "content": "666"}, {"nickname": "小红", "content": "多少钱"}]'
        )
        assert [c.content for c in col._pending] == ["666", "多少钱"]
        assert [c.nickname for c in col._pending] == ["小明", "小红"]
        for c in col._pending:
            datetime.fromisoformat(c.timestamp)  # ISO 格式可解析

    async def test_blank_content_and_missing_keys_tolerated(self):
        col = DouyinCollector()
        await col._handle_page_comments(
            '[{"nickname": "小明", "content": "  "}, {"content": "没昵称"}, {}]'
        )
        assert [c.content for c in col._pending] == ["没昵称"]
        assert col._pending[0].nickname == ""

    async def test_dedup_across_payloads(self):
        # MutationObserver 会重复提取已有节点，重复载荷只入队一次
        col = DouyinCollector()
        payload = '[{"nickname": "小明", "content": "666"}]'
        await col._handle_page_comments(payload)
        await col._handle_page_comments(payload)
        assert len(col._pending) == 1


class TestFlushLoop:
    async def test_batches_flushed_periodically(self):
        col = DouyinCollector()
        batches: list[list] = []

        async def on_batch(batch):
            batches.append(list(batch))

        task = asyncio.create_task(col._flush_loop(on_batch))
        try:
            col._pending.append(make_comment(content="第一条", i=0))
            assert await until(lambda: len(batches) >= 1)
            assert [c.content for c in batches[0]] == ["第一条"]
            # 空队列时不产生回调
            n = len(batches)
            await asyncio.sleep(0.5)
            assert len(batches) == n
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def test_batching_aggregates_multiple_comments(self):
        col = DouyinCollector()
        batches: list[list] = []

        async def on_batch(batch):
            batches.append(list(batch))

        task = asyncio.create_task(col._flush_loop(on_batch))
        try:
            # 一个 flush 周期内到达的多条评论聚合为一批
            for i in range(5):
                col._pending.append(make_comment(content=f"c{i}", i=i))
            assert await until(lambda: len(batches) >= 1)
            assert [c.content for c in batches[0]] == [f"c{i}" for i in range(5)]
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def test_callback_error_does_not_kill_loop(self):
        col = DouyinCollector()
        batches: list[list] = []
        calls = 0

        async def flaky(batch):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise RuntimeError("boom")
            batches.append(list(batch))

        task = asyncio.create_task(col._flush_loop(flaky))
        try:
            col._pending.append(make_comment(content="a", i=0))
            await asyncio.sleep(0.35)
            assert batches == []  # 首次回调抛异常
            col._pending.append(make_comment(content="b", i=1))
            assert await until(lambda: len(batches) >= 1)
            assert [c.content for c in batches[0]] == ["b"]
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


class TestStop:
    async def test_stop_when_idle_is_graceful(self):
        col = DouyinCollector()
        await col.stop()  # 未启动时也能优雅停止，不抛异常
        assert col.running is False

    async def test_stop_cancels_flush_task(self):
        col = DouyinCollector()

        async def on_batch(batch):
            pass

        col._flush_task = asyncio.create_task(col._flush_loop(on_batch))
        await col.stop()
        assert col._flush_task is None
        assert col.running is False
