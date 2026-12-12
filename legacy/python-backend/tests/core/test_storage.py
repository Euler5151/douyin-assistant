"""CommentStore 测试：内存累积、JSONL 落盘、恢复与 AI 截断策略（spec：数据留存）。"""

from __future__ import annotations

import json

import pytest

import app.storage as storage_mod
from app.storage import CommentStore, load_history_from_file

from tests.utils import make_comment


@pytest.fixture()
def store(tmp_path):
    return CommentStore(file_path=tmp_path / "comments.jsonl")


class TestRestore:
    async def test_restore_only_writes_memory(self, store):
        store.restore([make_comment(i=0), make_comment(i=1)])
        assert await store.count() == 2
        # spec：启动恢复只写内存，不重复落盘、不广播
        assert not store.file_path.exists()


class TestAddAndQuery:
    async def test_add_many_and_count(self, store):
        assert await store.count() == 0
        n = await store.add_many([make_comment(i=i) for i in range(3)])
        assert n == 3
        assert await store.count() == 3

    async def test_add_many_empty_is_noop(self, store):
        assert await store.add_many([]) == 0
        assert await store.count() == 0

    async def test_order_preserved(self, store):
        comments = [make_comment(content=f"c{i}", i=i) for i in range(5)]
        await store.add_many(comments)
        assert [c.content for c in await store.get_all()] == [f"c{i}" for i in range(5)]

    async def test_multiple_batches_accumulate(self, store):
        await store.add_many([make_comment(content="a", i=0)])
        await store.add_many([make_comment(content="b", i=1), make_comment(content="c", i=2)])
        assert await store.count() == 3

    async def test_get_recent(self, store):
        comments = [make_comment(content=f"c{i}", i=i) for i in range(5)]
        await store.add_many(comments)
        assert [c.content for c in await store.get_recent(2)] == ["c3", "c4"]
        assert [c.content for c in await store.get_recent(10)] == [f"c{i}" for i in range(5)]

    async def test_clear_empties_memory_only(self, store):
        await store.add_many([make_comment(i=0)])
        await store.clear()
        assert await store.count() == 0
        assert await store.get_all() == []
        # spec：clear 仅清内存，落盘文件保留
        assert store.file_path.exists()


class TestJSONLPersistence:
    async def test_lines_written_and_parseable(self, store):
        await store.add_many([
            make_comment(nickname="小明", content="666", i=0),
            make_comment(nickname="小红", content="多少钱", i=1),
        ])
        lines = store.file_path.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 2
        parsed = [json.loads(line) for line in lines]
        assert parsed[0]["nickname"] == "小明"
        assert parsed[0]["content"] == "666"
        assert set(parsed[0]) == {"id", "nickname", "content", "timestamp"}

    async def test_append_not_overwrite(self, store):
        await store.add_many([make_comment(i=0)])
        await store.add_many([make_comment(content="第二条", i=1)])
        lines = store.file_path.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 2

    async def test_write_failure_does_not_lose_memory(self, tmp_path):
        # file_path 指向已存在的目录 → 落盘抛 OSError，但内存数据不受影响
        bad = CommentStore(file_path=tmp_path / "as_dir")
        (tmp_path / "as_dir").mkdir()
        n = await bad.add_many([make_comment(i=0)])
        assert n == 1
        assert await bad.count() == 1

    async def test_store_roundtrip_via_load_history(self, tmp_path):
        store = CommentStore(file_path=tmp_path / "r.jsonl")
        comments = [make_comment(content=f"c{i}", i=i) for i in range(4)]
        await store.add_many(comments)
        loaded = load_history_from_file(store.file_path)
        assert loaded == comments


class TestForAIPrompt:
    async def test_empty_store(self, store):
        assert await store.for_ai_prompt() == ("", False)

    async def test_serialized_format(self, store):
        await store.add_many([
            make_comment(nickname="小明", content="666", i=0),
            make_comment(nickname="小红", content="多少钱", i=1),
        ])
        text, truncated = await store.for_ai_prompt()
        assert text == "小明: 666\n小红: 多少钱"
        assert truncated is False

    async def test_empty_nickname_rendered_as_anonymous(self, store):
        await store.add_many([make_comment(nickname="", content="主播加油", i=0)])
        text, _ = await store.for_ai_prompt()
        assert text == "匿名: 主播加油"

    async def test_truncation_keeps_most_recent(self, store, monkeypatch):
        monkeypatch.setattr(storage_mod, "AI_CONTEXT_MAX_CHARS", 30)
        # 4 行 "u1: aaa"（7 字符/行），拼接后 31 字符 > 30
        comments = [make_comment(nickname=f"u{i}", content="aaa", i=i) for i in range(1, 5)]
        await store.add_many(comments)
        text, truncated = await store.for_ai_prompt()
        assert truncated is True
        assert "仅保留最近 3 条" in text
        assert "u4: aaa" in text
        assert "u1: aaa" not in text

    async def test_boundary_exactly_at_limit_not_truncated(self, store, monkeypatch):
        monkeypatch.setattr(storage_mod, "AI_CONTEXT_MAX_CHARS", 31)
        comments = [make_comment(nickname=f"u{i}", content="aaa", i=i) for i in range(1, 5)]
        await store.add_many(comments)
        text, truncated = await store.for_ai_prompt()
        assert truncated is False
        assert "u1: aaa" in text and "u4: aaa" in text


class TestLoadHistoryFromFile:
    def test_missing_file_returns_empty(self, tmp_path):
        assert load_history_from_file(tmp_path / "nope.jsonl") == []

    def test_load_preserves_order(self, tmp_path):
        f = tmp_path / "h.jsonl"
        comments = [make_comment(content=f"c{i}", i=i) for i in range(3)]
        f.write_text("\n".join(c.model_dump_json() for c in comments) + "\n", encoding="utf-8")
        loaded = load_history_from_file(f)
        assert [c.content for c in loaded] == ["c0", "c1", "c2"]

    def test_tolerates_bad_lines(self, tmp_path):
        # spec：启动时从 JSONL 恢复历史评论（容错解析）
        f = tmp_path / "h.jsonl"
        good1 = make_comment(content="好", i=0).model_dump_json()
        good2 = make_comment(content="很好", i=1).model_dump_json()
        f.write_text(
            "\n".join([
                good1,
                "",
                "   ",
                "not a json line",
                json.dumps({"nickname": "缺字段"}),
                good2,
            ]) + "\n",
            encoding="utf-8",
        )
        loaded = load_history_from_file(f)
        assert [c.content for c in loaded] == ["好", "很好"]

    def test_empty_file(self, tmp_path):
        f = tmp_path / "h.jsonl"
        f.write_text("", encoding="utf-8")
        assert load_history_from_file(f) == []

    def test_read_error_returns_empty(self, tmp_path, monkeypatch):
        f = tmp_path / "h.jsonl"
        f.write_text("", encoding="utf-8")
        real_open = type(f).open

        def boom(self, *args, **kwargs):
            if self == f:
                raise OSError("读取失败")
            return real_open(self, *args, **kwargs)

        monkeypatch.setattr(type(f), "open", boom)
        assert load_history_from_file(f) == []
