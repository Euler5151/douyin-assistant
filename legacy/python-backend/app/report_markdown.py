"""Markdown 报告渲染。"""

from __future__ import annotations

import html

from app import config
from app.report_common import (
    RULE_SECTION_TITLES,
    STATUS_ORDER,
    actions_by_status as _actions_by_status,
    by_rule as _by_rule,
)


def _safe_markdown(text: str) -> str:
    """把用户内容压成单行并转义 HTML，避免 Markdown 查看器执行标签。"""
    cleaned = " ".join((text or "").split())
    return html.escape(cleaned)


def _markdown_insight_block(title: str, insights: list[dict]) -> list[str]:
    lines = [f"## {title}", ""]
    if not insights:
        lines.append("暂无相关记录。")
        lines.append("")
        return lines
    for insight in insights:
        lines.append(f"- **{_safe_markdown(insight['title'])}**：{insight['count']} 条")
        for index, source in enumerate(insight["sources"], 1):
            lines.append(
                f"  - [C{index}] {_safe_markdown(source['nickname'] or '匿名')}"
                f"（{source['timestamp']}）：{_safe_markdown(source['content'])}"
            )
    lines.append("")
    return lines


def render_markdown(data: dict) -> str:
    """渲染 Markdown 报告。"""
    overview = data["overview"]
    counts = data["action_counts"]
    insights = data["insights"]
    lines = [
        "# 抖音直播评论报告",
        "",
        f"- 生成时间：{data['generated_at']}",
        f"- 统计范围：{data['window']['label']}",
        "",
        "## 一、直播概览",
        f"- 评论总数：{overview['comment_count']} 条",
        f"- 参与人数：{overview['participant_count']} 人",
        f"- 采集起止：{overview['started_at']} 至 {overview['ended_at']}",
        f"- 行动记录：待回答 {counts['pending']} / 已回答 {counts['answered']}"
        f" / 已忽略 {counts['ignored']} / 重点 {counts['important']}",
        "",
    ]

    lines.extend(_markdown_insight_block("二、高频问题（重复提问）", _by_rule(insights, "duplicate_question")))
    for index, (rule, title) in enumerate(RULE_SECTION_TITLES.items(), start=3):
        lines.extend(_markdown_insight_block(f"{_cn_number(index)}、{title}", _by_rule(insights, rule)))

    lines.append("## 八、高频词")
    lines.append("")
    frequency = _by_rule(insights, "high_frequency")
    if frequency:
        for insight in frequency:
            lines.append(f"- **{_safe_markdown(insight['title'])}**：{insight['count']} 条")
    else:
        lines.append("暂无高频词。")
    lines.append("")

    lines.append("## 九、行动清单")
    lines.append("")
    grouped = _actions_by_status(data["actions"])
    for status in STATUS_ORDER:
        items = grouped[status]
        lines.append(f"### {config.ACTION_STATUS_LABELS[status]}（{len(items)}）")
        if not items:
            lines.append("暂无记录。")
        for action in items:
            lines.append(
                f"- {_safe_markdown(action['label'])}"
                f"（{action.get('nickname') or '洞察'}，来源 {len(action.get('source_ids', []))} 条）"
            )
        lines.append("")

    lines.append("## 十、证据引用")
    lines.append("")
    if insights:
        for insight in insights:
            lines.append(f"### {config.ACTION_STATUS_LABELS.get(insight['rule'], insight['title'])}")
            for index, source in enumerate(insight["sources"], 1):
                lines.append(
                    f"- [C{index}] {_safe_markdown(source['nickname'] or '匿名')}"
                    f"（{source['timestamp']}）：{_safe_markdown(source['content'])}"
                )
            lines.append("")
    else:
        lines.append("暂无可用证据。")
        lines.append("")

    lines.append("## 十一、覆盖范围与未验证项")
    lines.append("")
    for note in data["coverage_notes"]:
        lines.append(f"- {note}")
    lines.append("")
    return "\n".join(lines)


def _cn_number(value: int) -> str:
    """把 3–9 转为中文序号，供章节标题使用。"""
    mapping = {3: "三", 4: "四", 5: "五", 6: "六", 7: "七", 8: "八", 9: "九"}
    return mapping.get(value, str(value))
