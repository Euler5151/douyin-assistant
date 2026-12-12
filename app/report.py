"""直播报告与导出：Markdown、HTML 与 CSV。

报告只基于本地评论与行动记录生成；不包含密钥，不访问外部服务。
"""

from __future__ import annotations

import csv
import html
import io
from datetime import datetime
from pathlib import Path

from app import config
from app.insights import analyze_insights, parse_timestamp
from app.models import Comment

RULE_SECTION_TITLES: dict[str, str] = {
    "price": "价格与优惠",
    "stock": "库存与补货",
    "order": "下单与购买",
    "product": "商品与规格",
    "negative": "负面反馈",
}

STATUS_ORDER: tuple[str, ...] = tuple(config.ACTION_STATUS_LABELS.keys())


def build_report_data(
    comments: list[Comment], actions: list[dict], now: datetime | None = None
) -> dict:
    """汇总报告所需的评论、洞察、行动与覆盖范围信息。"""
    base_time = now or datetime.now().astimezone()
    unique: list[Comment] = []
    seen: set[str] = set()
    for comment in comments:
        if comment.id in seen:
            continue
        seen.add(comment.id)
        unique.append(comment)

    analysis = analyze_insights(unique, window="all", now=base_time)
    timestamps = [parsed for parsed in (parse_timestamp(c.timestamp) for c in unique) if parsed]

    action_counts = {status: 0 for status in STATUS_ORDER}
    for action in actions:
        if action.get("status") in action_counts:
            action_counts[action["status"]] += 1
    action_counts["total"] = len(actions)

    return {
        "generated_at": base_time.isoformat(timespec="seconds"),
        "window": analysis["window"],
        "overview": {
            "comment_count": len(unique),
            "participant_count": len({comment.nickname or "匿名" for comment in unique}),
            "started_at": min(timestamps).isoformat(timespec="seconds") if timestamps else "未知",
            "ended_at": max(timestamps).isoformat(timespec="seconds") if timestamps else "未知",
        },
        "insights": analysis["insights"],
        "actions": list(actions),
        "action_counts": action_counts,
        "coverage_notes": [
            "本报告仅基于本地评论记录生成，未验证抖音登录状态与平台数据完整性。",
            "采集覆盖范围以实际监听时段为准；离线历史评论可能包含此前直播场次。",
            "应用不向直播间发送回复或私信，行动状态仅用于本地复盘。",
        ],
    }


def _safe_markdown(text: str) -> str:
    """把用户内容压成单行并转义 HTML，避免 Markdown 查看器执行标签。"""
    cleaned = " ".join((text or "").split())
    return html.escape(cleaned)


def _by_rule(insights: list[dict], rule: str) -> list[dict]:
    return [item for item in insights if item["rule"] == rule]


def _actions_by_status(actions: list[dict]) -> dict[str, list[dict]]:
    grouped = {status: [] for status in STATUS_ORDER}
    for action in actions:
        if action.get("status") in grouped:
            grouped[action["status"]].append(action)
    return grouped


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


def _html_escape(text: str) -> str:
    return html.escape(" ".join((text or "").split()))


def _html_insight_section(title: str, insights: list[dict]) -> str:
    if not insights:
        return f'<section><h2>{title}</h2><p class="muted">暂无相关记录。</p></section>'
    cards = []
    for insight in insights:
        sources = "".join(
            f'<li><span class="source-index">[C{index}]</span>'
            f'<span class="source-meta">{_html_escape(source["nickname"] or "匿名")} · {_html_escape(source["timestamp"])}</span>'
            f'<div class="source-text">{_html_escape(source["content"])}</div></li>'
            for index, source in enumerate(insight["sources"], 1)
        )
        cards.append(
            '<article class="card">'
            f'<div class="card-head"><h3>{_html_escape(insight["title"])}</h3>'
            f'<span class="count">{insight["count"]} 条</span></div>'
            f'<ul class="sources">{sources}</ul>'
            "</article>"
        )
    return f'<section><h2>{title}</h2>{"".join(cards)}</section>'


def render_html(data: dict) -> str:
    """渲染独立 HTML 报告，所有用户内容均做转义。"""
    overview = data["overview"]
    counts = data["action_counts"]
    insights = data["insights"]

    sections = [
        _html_insight_section("高频问题（重复提问）", _by_rule(insights, "duplicate_question")),
    ]
    for rule, title in RULE_SECTION_TITLES.items():
        sections.append(_html_insight_section(title, _by_rule(insights, rule)))

    frequency = _by_rule(insights, "high_frequency")
    if frequency:
        chips = "".join(
            f'<span class="chip">{_html_escape(item["title"])} · {item["count"]}</span>'
            for item in frequency
        )
    else:
        chips = '<p class="muted">暂无高频词。</p>'
    sections.append(f'<section><h2>高频词</h2><div class="chips">{chips}</div></section>')

    grouped = _actions_by_status(data["actions"])
    action_blocks = []
    for status in STATUS_ORDER:
        items = grouped[status]
        if items:
            rows = "".join(
                f'<li><strong>{_html_escape(item["label"])}</strong>'
                f'<span class="muted"> · {_html_escape(item.get("nickname") or "洞察")}'
                f' · 来源 {len(item.get("source_ids", []))} 条</span></li>'
                for item in items
            )
        else:
            rows = '<li class="muted">暂无记录。</li>'
        action_blocks.append(
            f'<div class="action-group"><h3>{config.ACTION_STATUS_LABELS[status]}（{len(items)}）</h3>'
            f'<ul>{rows}</ul></div>'
        )
    sections.append(f'<section><h2>行动清单</h2>{"".join(action_blocks)}</section>')

    evidence = []
    for insight in insights:
        evidence.append(f'<h3>{_html_escape(config.ACTION_STATUS_LABELS.get(insight["rule"], insight["title"]))}</h3>')
        evidence.append("<ul>")
        for index, source in enumerate(insight["sources"], 1):
            evidence.append(
                f'<li><span class="source-index">[C{index}]</span> '
                f'{_html_escape(source["nickname"] or "匿名")} · {_html_escape(source["timestamp"])}'
                f'<div class="source-text">{_html_escape(source["content"])}</div></li>'
            )
        evidence.append("</ul>")
    sections.append(
        f'<section><h2>证据引用</h2>{"".join(evidence) if evidence else "<p class=muted>暂无可用证据。</p>"}</section>'
    )

    coverage = "".join(f"<li>{_html_escape(note)}</li>" for note in data["coverage_notes"])
    sections.append(f'<section><h2>覆盖范围与未验证项</h2><ul>{coverage}</ul></section>')

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>抖音直播评论报告</title>
<style>
:root{{--bg:#f5f7fa;--panel:#ffffff;--line:#e4e9f2;--text:#1b2430;--muted:#667085;--accent:#3b6fd4;--accent-soft:#eef3ff}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--text);font-family:"PingFang SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.65}}
.wrap{{max-width:980px;margin:0 auto;padding:32px 20px 48px}}
header{{margin-bottom:22px}}
h1{{font-size:24px;margin:0 0 6px}}
h2{{font-size:17px;margin:26px 0 12px;padding-bottom:7px;border-bottom:1px solid var(--line)}}
h3{{font-size:14px;margin:0 0 6px}}
.meta,.muted{{color:var(--muted);font-size:12.5px}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}}
.stat{{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px}}
.stat strong{{display:block;font-size:19px;font-variant-numeric:tabular-nums}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin-bottom:10px}}
.card-head{{display:flex;align-items:center;gap:10px}}
.count{{margin-left:auto;font-size:11.5px;color:var(--accent);background:var(--accent-soft);border-radius:999px;padding:2px 8px}}
.sources{{list-style:none;padding:0;margin:8px 0 0;display:flex;flex-direction:column;gap:7px}}
.sources li{{border-top:1px solid var(--line);padding-top:7px;font-size:12.5px}}
.source-index{{color:var(--accent);font-weight:600;margin-right:5px}}
.source-meta{{color:var(--muted);font-size:11.5px}}
.source-text{{margin-top:2px}}
.chips{{display:flex;flex-wrap:wrap;gap:7px}}
.chip{{background:var(--accent-soft);color:var(--accent);border-radius:999px;padding:3px 10px;font-size:12px}}
.action-group{{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin-bottom:10px}}
.action-group ul{{margin:6px 0 0;padding-left:18px;font-size:13px}}
footer{{margin-top:30px;color:var(--muted);font-size:11.5px}}
</style>
</head>
<body>
<div class="wrap">
<header>
<h1>抖音直播评论报告</h1>
<p class="meta">生成时间：{data['generated_at']} · 统计范围：{data['window']['label']}</p>
</header>
<section>
<h2>直播概览</h2>
<div class="stats">
<div class="stat"><span class="muted">评论总数</span><strong>{overview['comment_count']}</strong></div>
<div class="stat"><span class="muted">参与人数</span><strong>{overview['participant_count']}</strong></div>
<div class="stat"><span class="muted">待回答</span><strong>{counts['pending']}</strong></div>
<div class="stat"><span class="muted">已回答</span><strong>{counts['answered']}</strong></div>
<div class="stat"><span class="muted">重点</span><strong>{counts['important']}</strong></div>
</div>
<p class="meta">采集起止：{overview['started_at']} 至 {overview['ended_at']}</p>
</section>
{''.join(sections)}
<footer>本报告由本地评论助手生成；评论、行动状态与报告仅保存在本机。</footer>
</div>
</body>
</html>
"""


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


class ReportService:
    """报告生成与本地文件保存。"""

    def __init__(self, output_dir: Path = config.REPORTS_DIR) -> None:
        self._output_dir = Path(output_dir)

    @property
    def output_dir(self) -> Path:
        return self._output_dir

    def _save(self, content: str, filename: str) -> Path:
        self._output_dir.mkdir(parents=True, exist_ok=True)
        path = self._output_dir / filename
        with path.open("w", encoding="utf-8", newline="") as file:
            file.write(content)
        return path

    def generate(self, format: str, comments: list[Comment], actions: list[dict]) -> Path:
        """生成 Markdown 或 HTML 报告并保存。"""
        if format not in ("markdown", "html"):
            raise ValueError(f"不支持的报告格式：{format}")
        data = build_report_data(comments, actions)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        if format == "markdown":
            return self._save(render_markdown(data), f"douyin-report-{stamp}.md")
        return self._save(render_html(data), f"douyin-report-{stamp}.html")

    def export(self, kind: str, comments: list[Comment], actions: list[dict]) -> Path:
        """导出评论或行动 CSV 并保存。"""
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        if kind == "comments":
            return self._save(build_comments_csv(comments), f"douyin-comments-{stamp}.csv")
        if kind == "actions":
            return self._save(build_actions_csv(actions), f"douyin-actions-{stamp}.csv")
        raise ValueError(f"不支持的导出类型：{kind}")

    def resolve(self, filename: str) -> Path:
        """解析下载文件，拒绝目录穿越。"""
        base = self._output_dir.resolve()
        target = (base / filename).resolve()
        if target.parent != base or not target.is_file():
            raise FileNotFoundError(filename)
        return target
