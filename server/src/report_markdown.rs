//! Markdown 报告渲染。

use crate::insights::Insight;
use crate::report::ReportData;
use crate::report_common::{
    actions_by_status, by_rule, rule_status_label, status_label, RULE_SECTION_TITLES,
    STATUS_ORDER,
};
use crate::util::safe_markdown;

fn insight_block(title: &str, insights: &[&Insight]) -> Vec<String> {
    let mut lines = vec![format!("## {title}"), String::new()];
    if insights.is_empty() {
        lines.push("暂无相关记录。".to_string());
        lines.push(String::new());
        return lines;
    }
    for insight in insights {
        lines.push(format!(
            "- **{}**：{} 条",
            safe_markdown(&insight.title),
            insight.count
        ));
        for (index, source) in insight.sources.iter().enumerate() {
            let nickname = if source.nickname.is_empty() {
                "匿名"
            } else {
                &source.nickname
            };
            lines.push(format!(
                "  - [C{}] {}（{}）：{}",
                index + 1,
                safe_markdown(nickname),
                source.timestamp,
                safe_markdown(&source.content)
            ));
        }
    }
    lines.push(String::new());
    lines
}

/// 渲染 Markdown 报告。
pub fn render_markdown(data: &ReportData) -> String {
    let overview = &data.overview;
    let counts = &data.action_counts;
    let insights = &data.insights;
    let mut lines = vec![
        "# 抖音直播评论报告".to_string(),
        String::new(),
        format!("- 生成时间：{}", data.generated_at),
        format!("- 统计范围：{}", data.window.label),
        String::new(),
        "## 一、直播概览".to_string(),
        format!("- 评论总数：{} 条", overview.comment_count),
        format!("- 参与人数：{} 人", overview.participant_count),
        format!(
            "- 采集起止：{} 至 {}",
            overview.started_at, overview.ended_at
        ),
        format!(
            "- 行动记录：待回答 {} / 已回答 {} / 已忽略 {} / 重点 {}",
            counts.pending, counts.answered, counts.ignored, counts.important
        ),
        String::new(),
    ];

    lines.extend(insight_block(
        "二、高频问题（重复提问）",
        &by_rule(insights, "duplicate_question"),
    ));
    for (index, (rule, title)) in RULE_SECTION_TITLES.iter().enumerate() {
        lines.extend(insight_block(
            &format!("{}、{}", cn_number(index + 3), title),
            &by_rule(insights, rule),
        ));
    }

    lines.push("## 八、高频词".to_string());
    lines.push(String::new());
    let frequency = by_rule(insights, "high_frequency");
    if frequency.is_empty() {
        lines.push("暂无高频词。".to_string());
    } else {
        for insight in frequency {
            lines.push(format!(
                "- **{}**：{} 条",
                safe_markdown(&insight.title),
                insight.count
            ));
        }
    }
    lines.push(String::new());

    lines.push("## 九、行动清单".to_string());
    lines.push(String::new());
    let grouped = actions_by_status(&data.actions);
    for status in STATUS_ORDER {
        let items = grouped.get(status).cloned().unwrap_or_default();
        lines.push(format!("### {}（{}）", status_label(status), items.len()));
        if items.is_empty() {
            lines.push("暂无记录。".to_string());
        }
        for action in items {
            let nickname = if action.nickname.is_empty() {
                "洞察"
            } else {
                &action.nickname
            };
            lines.push(format!(
                "- {}（{}，来源 {} 条）",
                safe_markdown(&action.label),
                nickname,
                action.source_ids.len()
            ));
        }
        lines.push(String::new());
    }

    lines.push("## 十、证据引用".to_string());
    lines.push(String::new());
    if insights.is_empty() {
        lines.push("暂无可用证据。".to_string());
        lines.push(String::new());
    } else {
        for insight in insights {
            let title = rule_status_label(&insight.rule).unwrap_or(insight.title.as_str());
            lines.push(format!("### {title}"));
            for (index, source) in insight.sources.iter().enumerate() {
                let nickname = if source.nickname.is_empty() {
                    "匿名"
                } else {
                    &source.nickname
                };
                lines.push(format!(
                    "- [C{}] {}（{}）：{}",
                    index + 1,
                    safe_markdown(nickname),
                    source.timestamp,
                    safe_markdown(&source.content)
                ));
            }
            lines.push(String::new());
        }
    }

    lines.push("## 十一、覆盖范围与未验证项".to_string());
    lines.push(String::new());
    for note in &data.coverage_notes {
        lines.push(format!("- {note}"));
    }
    lines.push(String::new());
    lines.join("\n")
}

fn cn_number(value: usize) -> String {
    match value {
        3 => "三".to_string(),
        4 => "四".to_string(),
        5 => "五".to_string(),
        6 => "六".to_string(),
        7 => "七".to_string(),
        8 => "八".to_string(),
        9 => "九".to_string(),
        other => other.to_string(),
    }
}
