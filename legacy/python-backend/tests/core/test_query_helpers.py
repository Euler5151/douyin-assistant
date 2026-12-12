"""本地查询索引辅助函数特征测试。

锁定：索引路径属性、空批次写入、计数、行转模型与时间格式化。
"""

from __future__ import annotations

import re

from app.models import Comment
from app.query import SearchIndex, format_time, to_comments


class TestPath:
    def test_path_returns_db_path(self, tmp_path):
        index = SearchIndex(tmp_path / "search.db")
        assert index.path == tmp_path / "search.db"


class TestAddManyEmpty:
    def test_empty_list_returns_zero_without_creating_db(self, tmp_path):
        index = SearchIndex(tmp_path / "search.db")
        assert index.add_many([]) == 0
        assert not (tmp_path / "search.db").exists()

    def test_count_after_rebuild(self, tmp_path):
        index = SearchIndex(tmp_path / "search.db")
        index.rebuild(
            [
                Comment(id="c0", nickname="a", content="一", timestamp="2026-12-09T10:00:00+08:00"),
                Comment(id="c1", nickname="b", content="二", timestamp="2026-12-09T10:01:00+08:00"),
            ]
        )
        assert index.count() == 2


class TestToComments:
    def test_maps_rows_and_defaults_missing_fields(self):
        comments = to_comments(
            [
                {
                    "id": "c0",
                    "nickname": "小明",
                    "content": "多少钱",
                    "timestamp": "2026-12-09T10:00:00+08:00",
                },
                {"id": "c1", "content": "讲得很清楚"},
            ]
        )
        assert [c.id for c in comments] == ["c0", "c1"]
        assert comments[1].nickname == ""
        assert comments[1].timestamp == ""


class TestFormatTime:
    def test_valid_timestamp_formatted(self):
        assert re.fullmatch(
            r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}",
            format_time("2026-12-09T10:00:00+08:00"),
        )

    def test_unparsable_value_returned_unchanged(self):
        assert format_time("昨天") == "昨天"
        assert format_time("") == ""
