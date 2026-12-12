//! HTML 报告渲染：所有用户内容均做转义。

use crate::actions::ActionRecord;
use crate::insights::Insight;
use crate::report::ReportData;
use crate::report_common::{
    actions_by_status, by_rule, rule_status_label, status_label, RULE_SECTION_TITLES,
    STATUS_ORDER,
};
use crate::util::{collapse_whitespace, html_escape};

const HTML_CSS: &str = r#":root{--bg:#f5f7fa;--panel:#ffffff;--line:#e4e9f2;--text:#1b2430;--muted:#667085;--accent:#3b6fd4;--accent-soft:#eef3ff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font-family:"PingFang SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.65}
.wrap{max-width:980px;margin:0 auto;padding:32px 20px 48px}
header{margin-bottom:22px}
h1{font-size:24px;margin:0 0 6px}
h2{font-size:17px;margin:26px 0 12px;padding-bottom:7px;border-bottom:1px solid var(--line)}
h3{font-size:14px;margin:0 0 6px}
.meta,.muted{color:var(--muted);font-size:12.5px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.stat{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.stat strong{display:block;font-size:19px;font-variant-numeric:tabular-nums}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin-bottom:10px}
.card-head{display:flex;align-items:center;gap:10px}
.count{margin-left:auto;font-size:11.5px;color:var(--accent);background:var(--accent-soft);border-radius:999px;padding:2px 8px}
.sources{list-style:none;padding:0;margin:8px 0 0;display:flex;flex-direction:column;gap:7px}
.sources li{border-top:1px solid var(--line);padding-top:7px;font-size:12.5px}
.source-index{color:var(--accent);font-weight:600;margin-right:5px}
.source-meta{color:var(--muted);font-size:11.5px}
.source-text{margin-top:2px}
.chips{display:flex;flex-wrap:wrap;gap:7px}
.chip{background:var(--accent-soft);color:var(--accent);border-radius:999px;padding:3px 10px;font-size:12px}
.action-group{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin-bottom:10px}
.action-group ul{margin:6px 0 0;padding-left:18px;font-size:13px}
footer{margin-top:30px;color:var(--muted);font-size:11.5px}
"#;

fn escape(value: &str) -> String {
    html_escape(&collapse_whitespace(value))
}

fn insight_section(title: &str, insights: &[&Insight]) -> String {
    let mut output = String::new();
    if insights.is_empty() {
        output.push_str(&format!(
            "<section><h2>{title}</h2><p class=\"muted\">暂无相关记录。</p></section>"
        ));
        return output;
    }
    let mut cards = String::new();
    for insight in insights {
        let mut sources = String::new();
        for (index, source) in insight.sources.iter().enumerate() {
            let nickname = if source.nickname.is_empty() {
                "匿名"
            } else {
                &source.nickname
            };
            sources.push_str(&format!(
                "<li><span class=\"source-index\">[C{}]</span>\
                 <span class=\"source-meta\">{} · {}</span>\
                 <div class=\"source-text\">{}</div></li>",
                index + 1,
                escape(nickname),
                escape(&source.timestamp),
                escape(&source.content)
            ));
        }
        cards.push_str(&format!(
            "<article class=\"card\"><div class=\"card-head\"><h3>{}</h3>\
             <span class=\"count\">{} 条</span></div>\
             <ul class=\"sources\">{}</ul></article>",
            escape(&insight.title),
            insight.count,
            sources
        ));
    }
    output.push_str(&format!("<section><h2>{title}</h2>{cards}</section>"));
    output
}

fn action_group(status: &str, items: &[&ActionRecord]) -> String {
    let rows = if items.is_empty() {
        "<li class=\"muted\">暂无记录。</li>".to_string()
    } else {
        let mut rows = String::new();
        for item in items {
            let nickname = if item.nickname.is_empty() {
                "洞察"
            } else {
                &item.nickname
            };
            rows.push_str(&format!(
                "<li><strong>{}</strong><span class=\"muted\"> · {} · 来源 {} 条</span></li>",
                escape(&item.label),
                escape(nickname),
                item.source_ids.len()
            ));
        }
        rows
    };
    format!(
        "<div class=\"action-group\"><h3>{}（{}）</h3><ul>{rows}</ul></div>",
        status_label(status),
        items.len()
    )
}

/// 渲染独立 HTML 报告，所有用户内容均做转义。
pub fn render_html(data: &ReportData) -> String {
    let overview = &data.overview;
    let counts = &data.action_counts;
    let insights = &data.insights;

    let mut sections: Vec<String> = Vec::new();
    sections.push(insight_section(
        "高频问题（重复提问）",
        &by_rule(insights, "duplicate_question"),
    ));
    for (rule, title) in RULE_SECTION_TITLES {
        sections.push(insight_section(title, &by_rule(insights, rule)));
    }

    let frequency = by_rule(insights, "high_frequency");
    let chips = if frequency.is_empty() {
        "<p class=\"muted\">暂无高频词。</p>".to_string()
    } else {
        frequency
            .iter()
            .map(|item| {
                format!(
                    "<span class=\"chip\">{} · {}</span>",
                    escape(&item.title),
                    item.count
                )
            })
            .collect::<String>()
    };
    sections.push(format!(
        "<section><h2>高频词</h2><div class=\"chips\">{chips}</div></section>"
    ));

    let grouped = actions_by_status(&data.actions);
    let mut action_blocks = String::new();
    for status in STATUS_ORDER {
        let items = grouped.get(status).cloned().unwrap_or_default();
        action_blocks.push_str(&action_group(status, &items));
    }
    sections.push(format!(
        "<section><h2>行动清单</h2>{action_blocks}</section>"
    ));

    let mut evidence = String::new();
    for insight in insights {
        let title = rule_status_label(&insight.rule).unwrap_or(insight.title.as_str());
        evidence.push_str(&format!("<h3>{}</h3><ul>", escape(title)));
        for (index, source) in insight.sources.iter().enumerate() {
            let nickname = if source.nickname.is_empty() {
                "匿名"
            } else {
                &source.nickname
            };
            evidence.push_str(&format!(
                "<li><span class=\"source-index\">[C{}]</span> {} · {}\
                 <div class=\"source-text\">{}</div></li>",
                index + 1,
                escape(nickname),
                escape(&source.timestamp),
                escape(&source.content)
            ));
        }
        evidence.push_str("</ul>");
    }
    if evidence.is_empty() {
        sections.push(
            "<section><h2>证据引用</h2><p class=muted>暂无可用证据。</p></section>".to_string(),
        );
    } else {
        sections.push(format!("<section><h2>证据引用</h2>{evidence}</section>"));
    }

    let coverage = data
        .coverage_notes
        .iter()
        .map(|note| format!("<li>{}</li>", escape(note)))
        .collect::<String>();
    sections.push(format!(
        "<section><h2>覆盖范围与未验证项</h2><ul>{coverage}</ul></section>"
    ));

    let mut output = String::new();
    output.push_str("<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n");
    output.push_str("<meta charset=\"UTF-8\">\n");
    output.push_str("<meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\">\n");
    output.push_str("<title>抖音直播评论报告</title>\n<style>\n");
    output.push_str(HTML_CSS);
    output.push_str("</style>\n</head>\n<body>\n<div class=\"wrap\">\n");
    output.push_str("<header>\n<h1>抖音直播评论报告</h1>\n");
    output.push_str(&format!(
        "<p class=\"meta\">生成时间：{} · 统计范围：{}</p>\n</header>\n<section>\n",
        data.generated_at, data.window.label
    ));
    output.push_str("<h2>直播概览</h2>\n<div class=\"stats\">\n");
    output.push_str(&format!(
        "<div class=\"stat\"><span class=\"muted\">评论总数</span><strong>{}</strong></div>\n",
        overview.comment_count
    ));
    output.push_str(&format!(
        "<div class=\"stat\"><span class=\"muted\">参与人数</span><strong>{}</strong></div>\n",
        overview.participant_count
    ));
    output.push_str(&format!(
        "<div class=\"stat\"><span class=\"muted\">待回答</span><strong>{}</strong></div>\n",
        counts.pending
    ));
    output.push_str(&format!(
        "<div class=\"stat\"><span class=\"muted\">已回答</span><strong>{}</strong></div>\n",
        counts.answered
    ));
    output.push_str(&format!(
        "<div class=\"stat\"><span class=\"muted\">重点</span><strong>{}</strong></div>\n",
        counts.important
    ));
    output.push_str("</div>\n");
    output.push_str(&format!(
        "<p class=\"meta\">采集起止：{} 至 {}</p>\n</section>\n",
        overview.started_at, overview.ended_at
    ));
    output.push_str(&sections.concat());
    output.push_str(
        "\n<footer>本报告由本地评论助手生成；评论、行动状态与报告仅保存在本机。</footer>\n\
         </div>\n</body>\n</html>\n",
    );
    output
}
