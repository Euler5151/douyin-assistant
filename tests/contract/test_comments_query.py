"""评论回填与本地查询契约。"""

from __future__ import annotations


class TestComments:
    def test_default_returns_all(self, api):
        body = api.get("/api/comments").json()
        assert body["total"] == 13
        assert len(body["comments"]) == 13
        assert [item["id"] for item in body["comments"]] == [f"c{i}" for i in range(13)]
        assert set(body["comments"][0]) == {"id", "nickname", "content", "timestamp"}

    def test_limit_returns_most_recent(self, api):
        body = api.get("/api/comments", limit=2).json()
        assert body["total"] == 13
        assert [item["id"] for item in body["comments"]] == ["c11", "c12"]

    def test_limit_minimum(self, api):
        for limit in [0, -10]:
            body = api.get("/api/comments", limit=limit).json()
            assert len(body["comments"]) == 1
            assert body["comments"][0]["id"] == "c12"

    def test_limit_maximum(self, api):
        body = api.get("/api/comments", limit=99999).json()
        assert body["total"] == 13
        assert len(body["comments"]) == 13


class TestQueryComments:
    def test_keyword(self, api):
        body = api.get("/api/query/comments", q="价格").json()
        assert body["total"] == 3
        assert [item["id"] for item in body["comments"]] == ["c11", "c5", "c0"]

    def test_nickname(self, api):
        body = api.get("/api/query/comments", nickname="小红").json()
        assert body["total"] == 3
        assert [item["id"] for item in body["comments"]] == ["c11", "c6", "c1"]

    def test_time_range_end_exclusive(self, api):
        body = api.get(
            "/api/query/comments",
            start="2026-10-12T09:50:00",
            end="2026-10-12T09:55:00",
        ).json()
        assert body["total"] == 5
        assert [item["id"] for item in body["comments"]] == ["c4", "c3", "c2", "c1", "c0"]

    def test_intent(self, api):
        body = api.get("/api/query/comments", intent="price").json()
        assert body["total"] == 7
        assert all("price" in item["intents"] for item in body["comments"])

    def test_negative_intent(self, api):
        body = api.get("/api/query/comments", intent="negative").json()
        assert body["total"] == 1
        assert body["comments"][0]["id"] == "c9"

    def test_room_filter_unknown(self, api):
        body = api.get("/api/query/comments", room_id="278228793217").json()
        assert body["total"] == 0
        assert body["comments"] == []

    def test_pagination(self, api):
        body = api.get("/api/query/comments", limit=2, offset=1).json()
        assert body["total"] == 13
        assert [item["id"] for item in body["comments"]] == ["c11", "c10"]

    def test_limit_clamped_to_1000(self, api):
        body = api.get("/api/query/comments", limit=99999).json()
        assert body["total"] == 13
        assert len(body["comments"]) == 13

    def test_offset_negative_clamped(self, api):
        body = api.get("/api/query/comments", limit=1, offset=-5).json()
        assert [item["id"] for item in body["comments"]] == ["c12"]


class TestQueryInsights:
    def test_price_query_insights(self, api):
        body = api.get("/api/query/insights", q="价格").json()
        assert body["total"] == 3
        assert body["truncated"] is False
        assert body["window"]["mode"] == "all"
        assert body["window"]["comment_count"] == 3
        price = next(item for item in body["insights"] if item["rule"] == "price")
        assert price["count"] == 3
        assert {source["id"] for source in price["sources"]} == {"c0", "c5", "c11"}

    def test_no_match(self, api):
        body = api.get("/api/query/insights", q="不存在的词").json()
        assert body["total"] == 0
        assert body["insights"] == []
