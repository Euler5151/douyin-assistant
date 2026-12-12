"""本地查询与评测命令行工具。

用法示例：
    python -m app.cli query --q 价格 --intent price --json
    python -m app.cli insights --q 价格 --json
    python -m app.cli eval --json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app import config
from app.evaluation import GOLDEN_SET_PATH, run_evaluation
from app.insights import analyze_insights
from app.query import SearchIndex, ensure_utc, format_time, to_comments
from app.storage import load_history_from_file

INTENTS = ("price", "stock", "order", "product", "negative")


def _load_index() -> SearchIndex:
    path = config.COMMENTS_FILE
    # 评论文件的 mtime+size 作为指纹，未变化时跳过全量重建
    fingerprint = f"{path.stat().st_mtime_ns}:{path.stat().st_size}" if path.exists() else "empty"
    comments = load_history_from_file(path)
    index = SearchIndex(config.SEARCH_DB)
    index.rebuild_if_needed(comments, fingerprint)
    return index


def _print_comments(items: list[dict], total: int) -> None:
    print(f"共 {total} 条")
    for item in items:
        intents = ",".join(item.get("intents", [])) or "-"
        print(f"{format_time(item['timestamp'])} | {item['nickname'] or '匿名'} | {item['content']} | {intents}")


def _query(args: argparse.Namespace) -> int:
    try:
        start_epoch = ensure_utc(args.start)
        end_epoch = ensure_utc(args.end)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    index = _load_index()
    items, total = index.search(
        q=args.q,
        nickname=args.nickname,
        start_epoch=start_epoch,
        end_epoch=end_epoch,
        intent=args.intent,
        room_id=args.room_id,
        limit=max(1, min(args.limit, 1000)),
        offset=max(0, args.offset),
    )
    if args.json:
        print(json.dumps({"total": total, "comments": items}, ensure_ascii=False, indent=2))
    else:
        _print_comments(items, total)
    return 0


def _insights(args: argparse.Namespace) -> int:
    try:
        start_epoch = ensure_utc(args.start)
        end_epoch = ensure_utc(args.end)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    index = _load_index()
    items, total = index.search(
        q=args.q,
        nickname=args.nickname,
        start_epoch=start_epoch,
        end_epoch=end_epoch,
        intent=args.intent,
        room_id=args.room_id,
        limit=5000,
        offset=0,
    )
    result = analyze_insights(to_comments(items), window="all")
    payload = {
        "total": total,
        "truncated": total > len(items),
        "window": result["window"],
        "insights": result["insights"],
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"共 {total} 条评论，{len(result['insights'])} 条洞察")
        for item in result["insights"]:
            print(f"- [{item['rule']}] {item['title']}：{item['count']} 条")
    return 0


def _eval(args: argparse.Namespace) -> int:
    path = Path(args.file) if args.file else GOLDEN_SET_PATH
    metrics = run_evaluation(path)
    if args.json:
        print(json.dumps(metrics, ensure_ascii=False, indent=2))
    else:
        intents = metrics["intents"]
        evidence = metrics["evidence"]
        print(f"黄金集：{metrics['version']}")
        print(f"意图案例：{intents['cases']}；完全匹配准确率：{intents['accuracy']}")
        print(
            f"意图 micro：precision={intents['micro']['precision']} "
            f"recall={intents['micro']['recall']} f1={intents['micro']['f1']}"
        )
        print(f"证据命中：{evidence['hits']}/{evidence['cases']}，命中率={evidence['hit_rate']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="抖音直播助手本地查询与评测")
    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_filters(target: argparse.ArgumentParser) -> None:
        target.add_argument("--q", default=None, help="关键词（内容或昵称）")
        target.add_argument("--nickname", default=None, help="昵称精确匹配")
        target.add_argument("--start", default=None, help="开始时间（ISO 格式）")
        target.add_argument("--end", default=None, help="结束时间（ISO 格式）")
        target.add_argument("--intent", choices=INTENTS, default=None, help="意图标签")
        target.add_argument("--room-id", default=None, help="直播间房间号")
        target.add_argument("--json", action="store_true", help="输出 JSON")

    query = subparsers.add_parser("query", help="查询评论")
    add_filters(query)
    query.add_argument("--limit", type=int, default=50)
    query.add_argument("--offset", type=int, default=0)
    query.set_defaults(func=_query)

    insights = subparsers.add_parser("insights", help="对查询结果生成洞察")
    add_filters(insights)
    insights.set_defaults(func=_insights)

    evaluation = subparsers.add_parser("eval", help="运行黄金集评测")
    evaluation.add_argument("--file", default=None, help="黄金集 JSON 路径")
    evaluation.add_argument("--json", action="store_true", help="输出 JSON")
    evaluation.set_defaults(func=_eval)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
