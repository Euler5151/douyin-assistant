"""从 Python 现状生成 Rust 迁移用的黄金夹具。

迁移完成后本脚本随 Python 后端一起删除；夹具保留在 server/tests/golden/。
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.evaluation import run_evaluation
from app.insights import analyze_insights
from app.models import Comment
from app.report import build_report_data
from app.report_csv import build_actions_csv, build_comments_csv
from app.report_html import render_html
from app.report_markdown import render_markdown
from tests.contract.conftest import STANDARD_COMMENTS

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "server" / "tests" / "golden"

NOW = datetime(2026, 10, 12, 10, 15, 0, tzinfo=timezone(timedelta(hours=8)))

ACTIONS = [
    {
        "target_type": "comment",
        "target_id": "c0",
        "status": "pending",
        "label": "这个价格有点贵",
        "nickname": "小明",
        "content": "这个价格有点贵",
        "source_ids": ["c0"],
        "updated_at": "2026-10-12T10:10:00",
    },
    {
        "target_type": "insight",
        "target_id": "price",
        "status": "important",
        "label": "价格/优惠",
        "nickname": "",
        "content": "价格/优惠",
        "source_ids": ["c5", "c6", "c7", "c11", "c12"],
        "updated_at": "2026-10-12T10:11:00",
    },
]

EVIDENCE_CASES = [
    ("价格怎么样", False),
    ("大家最关心什么", False),
    ("今天天气怎么样", False),
    ("库存还有吗", False),
    ("总结直播氛围", False),
    ("多少钱", False),
    ("继续问", True),
]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    comments = [
        Comment(
            id=item["id"],
            nickname=item["nickname"],
            content=item["content"],
            timestamp=item["timestamp"],
        )
        for item in STANDARD_COMMENTS
    ]

    all_insights = analyze_insights(comments, window="all", now=NOW)
    window_insights = analyze_insights(comments, window="15m", now=NOW)
    (OUT / "insights_all.json").write_text(
        json.dumps(all_insights, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (OUT / "insights_15m.json").write_text(
        json.dumps(window_insights, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    from app.evidence import select_evidence

    evidence = []
    for question, contextual in EVIDENCE_CASES:
        selected, sufficient = select_evidence(
            question, comments, contextual=contextual
        )
        evidence.append(
            {
                "question": question,
                "contextual": contextual,
                "ids": [item.id for item in selected],
                "sufficient": sufficient,
            }
        )
    (OUT / "evidence.json").write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    data = build_report_data(comments, ACTIONS, now=NOW)
    (OUT / "report.md").write_text(render_markdown(data), encoding="utf-8", newline="")
    (OUT / "report.html").write_text(render_html(data), encoding="utf-8", newline="")
    (OUT / "comments.csv").write_text(
        build_comments_csv(comments), encoding="utf-8", newline=""
    )
    (OUT / "actions.csv").write_text(
        build_actions_csv(ACTIONS), encoding="utf-8", newline=""
    )

    evaluation = run_evaluation()
    (OUT / "evaluation.json").write_text(
        json.dumps(evaluation, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    for path in sorted(OUT.iterdir()):
        print(f"{path.name}: {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()
