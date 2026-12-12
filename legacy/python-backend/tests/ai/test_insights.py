"""洞察规则测试：重复问题、价格/库存/下单/商品、负面反馈、高频词与时间窗口。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.insights import analyze_insights, normalize_question, parse_timestamp
from app.models import Comment


def make(nickname: str, content: str, i: int, ts: str = "") -> Comment:
    return Comment(
        id=f"c{i}",
        nickname=nickname,
        content=content,
        timestamp=ts or f"2026-12-09T18:00:{i:02d}+08:00",
    )


def rule_map(result: dict) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for insight in result["insights"]:
        grouped.setdefault(insight["rule"], []).append(insight)
    return grouped


class TestRuleDetection:
    def test_price_stock_order_product_negative(self):
        comments = [
            make("小明", "这个价格有点贵", 0),
            make("小红", "有没有优惠", 1),
            make("小刚", "库存还有吗", 2),
            make("小美", "什么时候补货", 3),
            make("小强", "怎么下单", 4),
            make("小丽", "有购买链接吗", 5),
            make("小华", "这个商品有其他颜色吗", 6),
            make("小芳", "质量不好，想退货", 7),
        ]
        grouped = rule_map(analyze_insights(comments, window="all"))
        assert grouped["price"][0]["count"] == 2
        assert grouped["stock"][0]["count"] == 2
        assert grouped["order"][0]["count"] == 2
        assert grouped["product"][0]["count"] == 1
        assert grouped["negative"][0]["count"] == 1
        assert "退货" in grouped["negative"][0]["keywords"]

    def test_duplicate_question_grouped(self):
        comments = [
            make("A", "多少钱", 0),
            make("B", "多少钱？", 1),
            make("C", "多少钱", 2),
            make("D", "这个可以便宜点吗", 3),
            make("E", "这个可以便宜点吗？", 4),
        ]
        grouped = rule_map(analyze_insights(comments, window="all"))
        duplicates = grouped["duplicate_question"]
        assert len(duplicates) == 2
        assert sorted(item["count"] for item in duplicates) == [2, 3]
        assert all(len(item["sources"]) == item["count"] for item in duplicates)

    def test_non_question_not_grouped_as_duplicate(self):
        comments = [
            make("A", "666", 0),
            make("B", "666", 1),
            make("C", "666", 2),
        ]
        grouped = rule_map(analyze_insights(comments, window="all"))
        assert "duplicate_question" not in grouped

    def test_ordinary_words_not_negative(self):
        comments = [
            make("A", "这个可以吗", 0),
            make("B", "主播好", 1),
            make("C", "已经下单了", 2),
        ]
        grouped = rule_map(analyze_insights(comments, window="all"))
        assert "negative" not in grouped

    def test_sources_are_unique_and_capped(self):
        comments = [make(f"用户{i}", "多少钱", i) for i in range(8)]
        insight = rule_map(analyze_insights(comments, window="all"))["price"][0]
        assert insight["count"] == 8
        assert len(insight["sources"]) == 5
        assert len({source["id"] for source in insight["sources"]}) == 5


class TestHighFrequency:
    def test_repeated_word_detected(self):
        comments = [
            make("A", "今天真唱太好听了", 0),
            make("B", "真唱确实不错", 1),
            make("C", "支持真唱", 2),
            make("D", "随便看看", 3),
        ]
        grouped = rule_map(analyze_insights(comments, window="all"))
        words = {item["title"] for item in grouped.get("high_frequency", [])}
        assert "真唱" in words
        insight = next(item for item in grouped["high_frequency"] if item["title"] == "真唱")
        assert insight["count"] == 3

    def test_stopwords_not_reported(self):
        comments = [
            make("A", "这个可以", 0),
            make("B", "这个可以", 1),
            make("C", "这个可以", 2),
        ]
        grouped = rule_map(analyze_insights(comments, window="all"))
        words = {item["title"] for item in grouped.get("high_frequency", [])}
        assert "这个" not in words
        assert "可以" not in words


class TestWindow:
    def test_recent_15m_filters_old_comments(self):
        now = datetime(2026, 12, 9, 18, 30, tzinfo=timezone(timedelta(hours=8)))
        comments = [
            make("旧用户", "多少钱", 0, "2026-12-09T17:00:00+08:00"),
            make("新用户", "多少钱", 1, "2026-12-09T18:20:00+08:00"),
        ]
        result = analyze_insights(comments, window="15m", now=now)
        assert result["window"]["comment_count"] == 1
        assert result["window"]["mode"] == "15m"
        assert all(
            source["id"] == "c1"
            for insight in result["insights"]
            for source in insight["sources"]
        )

    def test_all_window_includes_everything(self):
        now = datetime(2026, 12, 9, 18, 30, tzinfo=timezone(timedelta(hours=8)))
        comments = [
            make("旧用户", "多少钱", 0, "2026-12-09T17:00:00+08:00"),
            make("新用户", "多少钱", 1, "2026-12-09T18:20:00+08:00"),
        ]
        result = analyze_insights(comments, window="all", now=now)
        assert result["window"]["comment_count"] == 2

    def test_empty_comments(self):
        result = analyze_insights([], window="all")
        assert result["insights"] == []
        assert result["window"]["comment_count"] == 0


class TestHelperBranches:
    def test_parse_timestamp_empty_returns_none(self):
        assert parse_timestamp("") is None

    def test_normalize_question_strips_greeting_prefix(self):
        assert normalize_question("请问 多少钱？") == "多少钱"

    def test_duplicate_ids_deduped_before_rules(self):
        comments = [
            make("A", "多少钱", 0),
            Comment(
                id="c0",
                nickname="B",
                content="多少钱",
                timestamp="2026-12-09T18:00:09+08:00",
            ),
        ]
        grouped = rule_map(analyze_insights(comments, window="all"))
        assert grouped["price"][0]["count"] == 1

    def test_punctuation_only_question_not_grouped(self):
        comments = [make("A", "？", 0), make("B", "？", 1)]
        grouped = rule_map(analyze_insights(comments, window="all"))
        assert "duplicate_question" not in grouped

    def test_invalid_window_rejected(self):
        with pytest.raises(ValueError, match="window 只支持 15m 或 all"):
            analyze_insights([], window="1h")
