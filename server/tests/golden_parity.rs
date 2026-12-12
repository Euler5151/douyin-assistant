//! 黄金夹具比对：Rust 输出必须与 Python 现状逐字一致。

use chrono::DateTime;
use douyin_assistant::actions::ActionRecord;
use douyin_assistant::evaluation::run_evaluation;
use douyin_assistant::evidence::select_evidence;
use douyin_assistant::insights::analyze_insights;
use douyin_assistant::models::Comment;
use douyin_assistant::report::build_report_data;
use douyin_assistant::report_csv::{build_actions_csv, build_comments_csv};
use douyin_assistant::report_html::render_html;
use douyin_assistant::report_markdown::render_markdown;
use serde_json::Value;

fn fixture(name: &str) -> String {
    std::fs::read_to_string(format!("{}/tests/{}", env!("CARGO_MANIFEST_DIR"), name))
        .unwrap_or_else(|error| panic!("读取 {name} 失败：{error}"))
}

fn golden(name: &str) -> String {
    fixture(&format!("golden/{name}"))
}

fn comments() -> Vec<Comment> {
    serde_json::from_str(&fixture("fixtures/comments.json")).expect("评论夹具")
}

fn actions() -> Vec<ActionRecord> {
    serde_json::from_str(&fixture("fixtures/actions.json")).expect("行动夹具")
}

fn fixed_now() -> DateTime<chrono::FixedOffset> {
    DateTime::parse_from_rfc3339("2026-10-12T10:15:00+08:00").expect("固定时间")
}

fn assert_json_matches(actual: &Value, golden_text: &str) {
    let expected: Value = serde_json::from_str(golden_text).expect("黄金 JSON");
    assert_eq!(actual, &expected);
    let pretty = serde_json::to_string_pretty(actual).expect("序列化");
    // Python 在 Windows 上写出的 JSON 夹具使用 CRLF，行尾不属于契约。
    let normalized = golden_text.replace("\r\n", "\n");
    assert_eq!(pretty.trim_end(), normalized.trim_end());
}

#[test]
fn insights_match_golden() {
    let all = analyze_insights(&comments(), "all", fixed_now()).expect("全场洞察");
    assert_json_matches(
        &serde_json::to_value(&all).expect("序列化"),
        &golden("insights_all.json"),
    );
    let window = analyze_insights(&comments(), "15m", fixed_now()).expect("窗口洞察");
    assert_json_matches(
        &serde_json::to_value(&window).expect("序列化"),
        &golden("insights_15m.json"),
    );
}

#[test]
fn evidence_matches_golden() {
    let cases: Vec<Value> =
        serde_json::from_str(&golden("evidence.json")).expect("证据黄金夹具");
    for case in cases {
        let question = case["question"].as_str().expect("问题");
        let contextual = case["contextual"].as_bool().unwrap_or(false);
        let (selected, sufficient) = select_evidence(question, &comments(), 6, contextual);
        let ids: Vec<String> = selected.into_iter().map(|item| item.id).collect();
        let expected: Vec<String> = case["ids"]
            .as_array()
            .expect("ids")
            .iter()
            .map(|item| item.as_str().unwrap_or_default().to_string())
            .collect();
        assert_eq!(ids, expected, "问题：{question}");
        assert_eq!(sufficient, case["sufficient"].as_bool().unwrap_or(false));
    }
}

#[test]
fn report_markdown_matches_golden() {
    let data = build_report_data(&comments(), &actions(), fixed_now()).expect("报告数据");
    assert_eq!(render_markdown(&data), golden("report.md"));
}

#[test]
fn report_html_matches_golden() {
    let data = build_report_data(&comments(), &actions(), fixed_now()).expect("报告数据");
    assert_eq!(render_html(&data), golden("report.html"));
}

#[test]
fn csv_matches_golden() {
    assert_eq!(build_comments_csv(&comments()), golden("comments.csv"));
    assert_eq!(build_actions_csv(&actions()), golden("actions.csv"));
}

#[test]
fn evaluation_matches_golden() {
    let golden_path = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .expect("仓库根目录")
        .join("course_materials")
        .join("golden_set_intent_evidence.json");
    let result = run_evaluation(&golden_path).expect("评测");
    assert_json_matches(
        &serde_json::to_value(&result).expect("序列化"),
        &golden("evaluation.json"),
    );
}
