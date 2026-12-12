"""报告 CSV 导出。"""

from __future__ import annotations

import csv
import io

from app.models import Comment


def _csv_cell(value: object) -> str:
    """转成单元格文本；以公式字符开头时加单引号前缀，避免 Excel 把评论当公式执行。"""
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def build_comments_csv(comments: list[Comment]) -> str:
    """评论 CSV（带 BOM，便于 Excel 打开）。"""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(["id", "nickname", "content", "timestamp"])
    for comment in comments:
        writer.writerow([
            _csv_cell(comment.id),
            _csv_cell(comment.nickname),
            _csv_cell(comment.content),
            _csv_cell(comment.timestamp),
        ])
    return "\ufeff" + buffer.getvalue()


def build_actions_csv(actions: list[dict]) -> str:
    """行动清单 CSV（带 BOM）。"""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow([
        "target_type", "target_id", "status", "label", "nickname",
        "content", "source_ids", "updated_at",
    ])
    for action in actions:
        writer.writerow([
            _csv_cell(action.get("target_type", "")),
            _csv_cell(action.get("target_id", "")),
            _csv_cell(action.get("status", "")),
            _csv_cell(action.get("label", "")),
            _csv_cell(action.get("nickname", "")),
            _csv_cell(action.get("content", "")),
            _csv_cell("|".join(action.get("source_ids", []))),
            _csv_cell(action.get("updated_at", "")),
        ])
    return "\ufeff" + buffer.getvalue()
