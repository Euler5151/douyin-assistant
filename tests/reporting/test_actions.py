"""行动队列存储测试：状态持久化、筛选、更新与删除。"""

from __future__ import annotations

import pytest

from app.actions import ActionStore


def make_store(tmp_path) -> ActionStore:
    return ActionStore(tmp_path / "actions.db")


class TestActionStore:
    def test_set_and_get(self, tmp_path):
        store = make_store(tmp_path)
        item = store.set_status(
            "comment", "c1", "pending",
            label="多少钱", nickname="小明", content="多少钱",
            source_ids=["c1"],
        )
        assert item["status"] == "pending"
        assert item["source_ids"] == ["c1"]
        loaded = store.get("comment", "c1")
        assert loaded is not None
        assert loaded["label"] == "多少钱"

    def test_update_status_keeps_single_row(self, tmp_path):
        store = make_store(tmp_path)
        store.set_status("comment", "c1", "pending", label="内容")
        store.set_status("comment", "c1", "answered", label="内容")
        assert store.get("comment", "c1")["status"] == "answered"
        assert store.counts()["total"] == 1

    def test_filter_by_status_nickname_keyword(self, tmp_path):
        store = make_store(tmp_path)
        store.set_status("comment", "c1", "pending", label="多少钱", nickname="小明")
        store.set_status("comment", "c2", "answered", label="库存还有吗", nickname="小红")
        store.set_status("insight", "price:1", "important", label="价格/优惠", content="价格")
        assert [a["target_id"] for a in store.list(status="pending")] == ["c1"]
        assert [a["target_id"] for a in store.list(nickname="小红")] == ["c2"]
        assert [a["target_id"] for a in store.list(keyword="库存")] == ["c2"]
        assert len(store.list(target_type="insight")) == 1

    def test_remove(self, tmp_path):
        store = make_store(tmp_path)
        store.set_status("comment", "c1", "ignored", label="内容")
        assert store.remove("comment", "c1") is True
        assert store.get("comment", "c1") is None
        assert store.remove("comment", "c1") is False

    def test_persists_across_instances(self, tmp_path):
        path = tmp_path / "actions.db"
        first = ActionStore(path)
        first.set_status("comment", "c1", "pending", label="内容")
        second = ActionStore(path)
        loaded = second.get("comment", "c1")
        assert loaded is not None
        assert loaded["status"] == "pending"

    def test_counts_include_all_statuses(self, tmp_path):
        store = make_store(tmp_path)
        store.set_status("comment", "c1", "pending", label="a")
        store.set_status("comment", "c2", "pending", label="b")
        store.set_status("comment", "c3", "answered", label="c")
        counts = store.counts()
        assert counts["pending"] == 2
        assert counts["answered"] == 1
        assert counts["total"] == 3

    def test_path_property(self, tmp_path):
        store = make_store(tmp_path)
        assert store.path == tmp_path / "actions.db"

    def test_unknown_status_rejected(self, tmp_path):
        with pytest.raises(ValueError, match="不支持的行动状态：done"):
            make_store(tmp_path).set_status("comment", "c1", "done", label="内容")
