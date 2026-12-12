"""黄金集评测测试。"""

from __future__ import annotations

from app.evaluation import evaluate_evidence, evaluate_intents, load_golden_set, run_evaluation

from tests.utils import make_comment


class TestIntentEvaluation:
    def test_default_golden_set_matches_rules(self):
        metrics = run_evaluation()
        assert metrics["version"] == "intent-evidence-v1"
        assert metrics["intents"]["cases"] == 20
        assert metrics["intents"]["accuracy"] == 1.0
        assert metrics["intents"]["micro"]["f1"] == 1.0
        assert metrics["evidence"]["hit_rate"] == 1.0

    def test_miss_is_reported(self):
        result = evaluate_intents([{"text": "666", "intents": ["price"]}])
        assert result["accuracy"] == 0.0
        assert result["per_label"]["price"]["fn"] == 1
        assert result["misses"][0]["text"] == "666"

    def test_false_positive_is_reported(self):
        result = evaluate_intents([{"text": "多少钱", "intents": []}])
        assert result["per_label"]["price"]["fp"] == 1

    def test_golden_set_is_labeled_synthetic(self):
        data = load_golden_set()
        assert "合成" in data["note"]


class TestEvidenceEvaluation:
    def test_hit_rate(self):
        comments = [
            make_comment(nickname="A", content="这个价格有点贵", i=0),
            make_comment(nickname="B", content="库存还有吗", i=1),
        ]
        cases = [
            {"question": "价格怎么样", "expected_ids": ["key-0"]},
            {"question": "库存还有吗", "expected_ids": ["key-1"]},
        ]
        result = evaluate_evidence(comments, cases)
        assert result["hits"] == 2
        assert result["hit_rate"] == 1.0

    def test_miss_reported(self):
        comments = [make_comment(nickname="A", content="666", i=0)]
        result = evaluate_evidence(comments, [{"question": "价格", "expected_ids": ["missing"]}])
        assert result["hits"] == 0
        assert result["details"][0]["hit"] is False
