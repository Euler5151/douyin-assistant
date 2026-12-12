"""来源检索测试：问题关键词、同义词扩展、概览回退与证据不足。"""

from __future__ import annotations

from app.ai_service import is_overview_question, question_terms, select_evidence

from tests.utils import make_comment


def sample_comments():
    return [
        make_comment(nickname="小明", content="这个价格有点贵", i=0),
        make_comment(nickname="小红", content="有没有优惠", i=1),
        make_comment(nickname="小刚", content="库存还有吗", i=2),
        make_comment(nickname="小李", content="讲得很清楚", i=3),
        make_comment(nickname="小王", content="已经下单了", i=4),
    ]


class TestQuestionTerms:
    def test_price_intent_expands_synonyms(self):
        terms = question_terms("有哪些价格问题")
        assert "价格" in terms
        assert "优惠" in terms or "多少钱" in terms

    def test_common_words_removed(self):
        terms = question_terms("大家最关心什么")
        assert "大家" not in terms
        assert "什么" not in terms

    def test_overview_question_detected(self):
        assert is_overview_question("总结一下直播氛围") is True
        assert is_overview_question("观众最关心什么") is True
        assert is_overview_question("今天天气怎么样") is False


class TestSelectEvidence:
    def test_price_question_matches_price_comments(self):
        evidence, sufficient = select_evidence("价格和优惠怎么样", sample_comments())
        assert sufficient is True
        ids = [c.id for c in evidence]
        assert "key-0" in ids
        assert "key-1" in ids

    def test_stock_question_matches_stock_comments(self):
        evidence, sufficient = select_evidence("库存还有吗", sample_comments())
        assert sufficient is True
        assert evidence[0].id == "key-2"

    def test_overview_question_falls_back_to_recent(self):
        evidence, sufficient = select_evidence("总结直播氛围", sample_comments())
        assert sufficient is True
        assert len(evidence) == 5
        assert evidence[-1].id == "key-4"

    def test_history_context_falls_back_to_recent(self):
        evidence, sufficient = select_evidence("继续问", sample_comments(), contextual=True)
        assert sufficient is True
        assert evidence[-1].id == "key-4"

    def test_unrelated_question_is_insufficient(self):
        evidence, sufficient = select_evidence("今天天气怎么样", sample_comments())
        assert evidence == []
        assert sufficient is False

    def test_no_comments_is_insufficient(self):
        assert select_evidence("价格", []) == ([], False)

    def test_limit_respected(self):
        comments = sample_comments()
        evidence, sufficient = select_evidence("多少钱 优惠 价格", comments, limit=2)
        assert sufficient is True
        assert len(evidence) == 2

    def test_matched_comments_rank_before_others(self):
        evidence, _ = select_evidence("库存还有吗", sample_comments(), limit=3)
        assert evidence[0].id == "key-2"
