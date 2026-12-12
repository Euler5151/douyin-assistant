"""HTML 报告渲染：所有用户内容均做转义。"""

from __future__ import annotations

import html

from app import config
from app.report_common import (
    RULE_SECTION_TITLES,
    STATUS_ORDER,
    actions_by_status as _actions_by_status,
    by_rule as _by_rule,
)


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
