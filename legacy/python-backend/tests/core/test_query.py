"""本地评论索引与查询 API 测试。"""

from __future__ import annotations

from app.models import Comment
from app.query import SearchIndex, ensure_utc, extract_room_id

from tests.conftest import push_comments
from tests.utils import make_comment


def comment(i: int, content: str, nickname: str = "小明", ts: str = "") -> Comment:
    return Comment(
        id=f"q{i}",
        nickname=nickname,
        content=content,
        timestamp=ts or f"2026-12-09T10:00:{i:02d}+08:00",
    )


def sample() -> list[Comment]:
    return [
        comment(0, "这个价格有点贵"),
        comment(1, "有没有优惠", ts="2026-12-09T10:05:00+08:00"),
        comment(2, "库存还有吗", ts="2026-12-09T11:00:00+08:00"),
        comment(3, "讲得很清楚", nickname="小红", ts="2026-12-09T11:05:00+08:00"),
    ]


class TestRoomId:
    def test_extract(self):
        assert extract_room_id("https://live.douyin.com/278228793217") == "278228793217"
        assert extract_room_id("https://example.com/1") == "unknown"
        assert extract_room_id(None) == "unknown"


class TestSearchIndex:
    def test_rebuild_and_keyword(self, tmp_path):
        index = SearchIndex(tmp_path / "search.db")
        assert index.rebuild(sample(), room_id="room-a") == 4
        items, total = index.search(q="价格")
        assert total == 1
        assert items[0]["content"] == "这个价格有点贵"
        assert "price" in items[0]["intents"]
        assert items[0]["room_id"] == "room-a"

    def test_nickname_and_time_range(self, tmp_path):
        index = SearchIndex(tmp_path / "search.db")
        index.rebuild(sample(), room_id="room-a")
        items, total = index.search(nickname="小红")
        assert total == 1
        assert items[0]["content"] == "讲得很清楚"

        start = ensure_utc("2026-12-09T10:30:00+08:00")
        end = ensure_utc("2026-12-09T11:01:00+08:00")
        items, total = index.search(start_epoch=start, end_epoch=end)
        assert total == 1
        assert items[0]["content"] == "库存还有吗"

    def test_intent_and_room_filter(self, tmp_path):
        index = SearchIndex(tmp_path / "search.db")
        index.rebuild(sample(), room_id="room-a")
        index.add_many([comment(9, "多少钱", ts="2026-12-09T12:00:00+08:00")], room_id="room-b")
        items, total = index.search(intent="price")
        assert total == 3
        items, total = index.search(intent="price", room_id="room-b")
        assert total == 1
        assert items[0]["room_id"] == "room-b"

    def test_limit_offset_and_total(self, tmp_path):
        index = SearchIndex(tmp_path / "search.db")
        index.rebuild(sample())
        items, total = index.search(limit=2, offset=0)
        assert total == 4
        assert len(items) == 2
        items2, _ = index.search(limit=2, offset=2)
        assert len(items2) == 2
        assert {item["id"] for item in items}.isdisjoint({item["id"] for item in items2})

    def test_intent_filter_with_pagination(self, tmp_path):
        index = SearchIndex(tmp_path / "search.db")
        index.rebuild(sample())
        items, total = index.search(intent="price", limit=1, offset=0)
        assert total == 2
        assert len(items) == 1
        items2, total2 = index.search(intent="price", limit=1, offset=1)
        assert total2 == 2
        assert len(items2) == 1
        assert items[0]["id"] != items2[0]["id"]

    def test_search_pushes_intent_and_pagination_into_sql(self, tmp_path, monkeypatch):
        import app.query as query_module

        statements: list[str] = []
        real_connect = query_module.sqlite3.connect

        class ConnProxy:
            def __init__(self, conn):
                self._conn = conn

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                self._conn.close()

            def execute(self, sql, params=()):
                statements.append(sql)
                return self._conn.execute(sql, params)

            def executemany(self, sql, rows):
                return self._conn.executemany(sql, rows)

            def executescript(self, sql):
                return self._conn.executescript(sql)

        monkeypatch.setattr(
            query_module.sqlite3, "connect", lambda path: ConnProxy(real_connect(path))
        )
        index = SearchIndex(tmp_path / "search.db")
        index.rebuild(sample())
        index.search(intent="price", limit=1, offset=1)
        # spec：intent 过滤与分页下推到 SQL，不再全量取回内存切片
        select = next(
            s for s in statements if "SELECT id" in s and "FROM comment_index" in s
        )
        assert "intents LIKE ?" in select
        assert "LIMIT ? OFFSET ?" in select


class TestIncrementalRebuild:
    def test_rebuild_if_needed_skips_unchanged_fingerprint(self, tmp_path):
        index = SearchIndex(tmp_path / "search.db")
        comments = sample()
        assert index.rebuild_if_needed(comments, "v1") is True
        # spec：指纹一致时跳过重建，即使传入空列表也不会清空索引
        assert index.rebuild_if_needed([], "v1") is False
        _, total = index.search()
        assert total == 4
        assert index.rebuild_if_needed(comments, "v2") is True


class TestQueryApi:
    def seed(self, client):
        comments = sample()
        client.portal.call(client.test_store.add_many, comments)
        client.test_search.rebuild(comments, room_id="room-a")
        return comments

    def test_keyword_query(self, client):
        self.seed(client)
        body = client.get("/api/query/comments?q=价格").json()
        assert body["total"] == 1
        assert body["comments"][0]["content"] == "这个价格有点贵"

    def test_intent_query(self, client):
        self.seed(client)
        body = client.get("/api/query/comments?intent=price").json()
        assert body["total"] == 2
        assert all("price" in item["intents"] for item in body["comments"])

    def test_time_query(self, client):
        self.seed(client)
        body = client.get(
            "/api/query/comments",
            params={
                "start": "2026-12-09T10:30:00+08:00",
                "end": "2026-12-09T11:01:00+08:00",
            },
        ).json()
        assert body["total"] == 1
        assert body["comments"][0]["content"] == "库存还有吗"

    def test_invalid_time_400(self, client):
        self.seed(client)
        assert client.get("/api/query/comments?start=bad-time").status_code == 400

    def test_insights_from_query(self, client):
        self.seed(client)
        body = client.get("/api/query/insights?intent=price").json()
        assert body["total"] == 2
        assert any(item["rule"] == "price" for item in body["insights"])

    def test_incremental_index_via_batch(self, client):
        client.post("/api/start", json={"url": "https://live.douyin.com/278228793217"})
        push_comments(client, [make_comment(content="多少钱", i=0)])
        body = client.get("/api/query/comments").json()
        assert body["total"] == 1
        assert body["comments"][0]["room_id"] == "278228793217"
