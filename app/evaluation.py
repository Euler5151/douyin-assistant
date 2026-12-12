"""规则与证据检索评测。

黄金集为合成评论，只用于可复现的规则回归和证据命中率记录，
不代表真实直播间的模型效果或线上分布。
"""

from __future__ import annotations

import json
from pathlib import Path

from app.ai_service import select_evidence
from app.insights import classify_intents
from app.models import Comment

INTENT_LABELS: tuple[str, ...] = ("price", "stock", "order", "product", "negative")
GOLDEN_SET_PATH = Path(__file__).resolve().parent.parent / "course_materials" / "golden_set_intent_evidence.json"


def load_golden_set(path: Path = GOLDEN_SET_PATH) -> dict:
    """读取黄金集 JSON。"""
    return json.loads(path.read_text(encoding="utf-8"))


def _ratio(numerator: int, denominator: int) -> float:
    return round(numerator / denominator, 4) if denominator else 0.0


def _f1(precision: float, recall: float) -> float:
    return round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0


def evaluate_intents(cases: list[dict]) -> dict:
    """计算意图识别的 precision/recall/F1 与完全匹配准确率。"""
    per_label = {
        label: {"tp": 0, "fp": 0, "fn": 0, "precision": 0.0, "recall": 0.0, "f1": 0.0}
        for label in INTENT_LABELS
    }
    misses: list[dict] = []
    exact = 0
    for case in cases:
        text = case.get("text", "")
        expected = set(case.get("intents", []))
        predicted = set(classify_intents(text))
        if expected == predicted:
            exact += 1
        else:
            misses.append(
                {"text": text, "expected": sorted(expected), "predicted": sorted(predicted)}
            )
        for label in INTENT_LABELS:
            in_expected = label in expected
            in_predicted = label in predicted
            if in_expected and in_predicted:
                per_label[label]["tp"] += 1
            elif in_predicted:
                per_label[label]["fp"] += 1
            elif in_expected:
                per_label[label]["fn"] += 1

    total_tp = total_fp = total_fn = 0
    for label, metrics in per_label.items():
        tp, fp, fn = metrics["tp"], metrics["fp"], metrics["fn"]
        metrics["precision"] = _ratio(tp, tp + fp)
        metrics["recall"] = _ratio(tp, tp + fn)
        metrics["f1"] = _f1(metrics["precision"], metrics["recall"])
        total_tp += tp
        total_fp += fp
        total_fn += fn
    micro_precision = _ratio(total_tp, total_tp + total_fp)
    micro_recall = _ratio(total_tp, total_tp + total_fn)

    return {
        "cases": len(cases),
        "accuracy": _ratio(exact, len(cases)),
        "micro": {
            "precision": micro_precision,
            "recall": micro_recall,
            "f1": _f1(micro_precision, micro_recall),
        },
        "per_label": per_label,
        "misses": misses,
    }


def evaluate_evidence(comments: list[Comment], cases: list[dict], limit: int = 3) -> dict:
    """计算问题到来源评论的命中率。"""
    details = []
    hits = 0
    for case in cases:
        question = case.get("question", "")
        expected = set(case.get("expected_ids", []))
        evidence, sufficient = select_evidence(question, comments, limit=limit)
        returned = [comment.id for comment in evidence]
        hit = bool(expected & set(returned))
        if hit:
            hits += 1
        details.append(
            {
                "question": question,
                "expected": sorted(expected),
                "returned": returned,
                "sufficient": sufficient,
                "hit": hit,
            }
        )
    return {
        "cases": len(cases),
        "hits": hits,
        "hit_rate": _ratio(hits, len(cases)),
        "details": details,
    }


def run_evaluation(path: Path = GOLDEN_SET_PATH) -> dict:
    """运行意图与证据两部分评测。"""
    data = load_golden_set(path)
    comments = [
        Comment(
            id=item["id"],
            nickname=item.get("nickname", ""),
            content=item.get("content", ""),
            timestamp=item.get("timestamp", ""),
        )
        for item in data.get("comments", [])
    ]
    return {
        "version": data.get("version", ""),
        "note": data.get("note", ""),
        "intents": evaluate_intents(data.get("intent_cases", [])),
        "evidence": evaluate_evidence(comments, data.get("evidence_cases", [])),
    }
