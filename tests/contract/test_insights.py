"""规则洞察契约：顺序、计数、来源、高频词与行动状态附加。"""

from __future__ import annotations


class TestInsights:
    def test_window_all_structure(self, api):
        body = api.get("/api/insights", window="all").json()
        window = body["window"]
        assert window["mode"] == "all"
        assert window["label"] == "全场"
        assert window["since"] is None
        assert isinstance(window["until"], str) and window["until"]
        assert window["comment_count"] == 13
        assert body["counts"] == {
            "pending": 0,
            "answered": 0,
            "ignored": 0,
            "important": 0,
            "total": 0,
        }
        assert [item["rule"] for item in body["insights"]] == [
            "duplicate_question",
            "price",
            "stock",
            "order",
            "product",
            "negative",
            "high_frequency",
        ]

    def test_duplicate_question(self, api):
        body = api.get("/api/insights", window="all").json()
        duplicate = body["insights"][0]
        assert duplicate["title"] == "多少钱"
        assert duplicate["count"] == 2
        assert duplicate["id"].startswith("duplicate:")
        assert [source["id"] for source in duplicate["sources"]] == ["c6", "c7"]

    def test_category_counts_and_sources(self, api):
        body = api.get("/api/insights", window="all").json()
        by_rule = {item["rule"]: item for item in body["insights"]}
        assert by_rule["price"]["count"] == 7
        assert by_rule["price"]["title"] == "价格/优惠"
        assert [source["id"] for source in by_rule["price"]["sources"]] == [
            "c5",
            "c6",
            "c7",
            "c11",
            "c12",
        ]
        assert by_rule["stock"]["count"] == 1
        assert by_rule["order"]["count"] == 1
        assert by_rule["product"]["count"] == 2
        assert [source["id"] for source in by_rule["product"]["sources"]] == ["c8", "c10"]
        assert by_rule["negative"]["count"] == 1
        assert by_rule["negative"]["sources"][0]["id"] == "c9"

    def test_high_frequency(self, api):
        body = api.get("/api/insights", window="all").json()
        frequency = [item for item in body["insights"] if item["rule"] == "high_frequency"]
        assert len(frequency) == 1
        assert frequency[0]["title"] == "好看"
        assert frequency[0]["count"] == 3
        assert frequency[0]["id"].startswith("freq:")
        assert [source["id"] for source in frequency[0]["sources"]] == ["c8", "c10", "c11"]

    def test_action_status_attached(self, api):
        body = api.get("/api/insights", window="all").json()
        for insight in body["insights"]:
            assert "action_status" in insight
            assert insight["action_status"] is None
            for source in insight["sources"]:
                assert "action_status" in source
                assert source["action_status"] is None

    def test_window_15m_filters_old_comments(self, api):
        body = api.get("/api/insights", window="15m").json()
        assert body["window"]["mode"] == "15m"
        assert body["window"]["label"] == "最近 15 分钟"
        assert body["window"]["since"]
        assert body["window"]["comment_count"] == 0
        assert body["insights"] == []
