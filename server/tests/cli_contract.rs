//! CLI 契约：查询、洞察与评测输出对齐 Python 版。

use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use serde_json::Value;
use tempfile::TempDir;

fn binary() -> PathBuf {
    PathBuf::from(env!("CARGO_BIN_EXE_douyin-assistant"))
}

fn workspace() -> TempDir {
    let dir = tempfile::tempdir().expect("临时目录");
    let fixture = std::fs::read_to_string(format!(
        "{}/tests/fixtures/comments.json",
        env!("CARGO_MANIFEST_DIR")
    ))
    .expect("评论夹具");
    let comments: Vec<Value> = serde_json::from_str(&fixture).expect("解析夹具");
    let mut lines = String::new();
    for comment in comments {
        lines.push_str(&serde_json::to_string(&comment).expect("序列化"));
        lines.push('\n');
    }
    std::fs::create_dir_all(dir.path().join("data")).expect("创建数据目录");
    std::fs::write(dir.path().join("data").join("comments.jsonl"), lines).expect("写入评论");
    dir
}

fn run(cwd: &Path, args: &[&str]) -> Output {
    Command::new(binary())
        .current_dir(cwd)
        .args(args)
        .output()
        .expect("运行 CLI")
}

#[test]
fn query_json_matches_contract() {
    let dir = workspace();
    let output = run(dir.path(), &["query", "--q", "价格", "--json"]);
    assert!(output.status.success());
    let body: Value = serde_json::from_slice(&output.stdout).expect("查询 JSON");
    assert_eq!(body["total"], 3);
    assert_eq!(body["comments"][0]["id"], "c11");
    assert_eq!(body["comments"][1]["id"], "c5");
    assert_eq!(body["comments"][2]["id"], "c0");
}

#[test]
fn query_text_matches_contract() {
    let dir = workspace();
    let output = run(dir.path(), &["query", "--q", "价格"]);
    assert!(output.status.success());
    let text = String::from_utf8_lossy(&output.stdout);
    assert!(text.starts_with("共 3 条\n"));
    assert!(text.contains("2026-10-12 09:50:00 | 小明 | 这个价格有点贵 | price"));
}

#[test]
fn insights_json_matches_contract() {
    let dir = workspace();
    let output = run(dir.path(), &["insights", "--q", "价格", "--json"]);
    assert!(output.status.success());
    let body: Value = serde_json::from_slice(&output.stdout).expect("洞察 JSON");
    assert_eq!(body["total"], 3);
    assert_eq!(body["truncated"], false);
    assert_eq!(body["window"]["mode"], "all");
    assert_eq!(body["window"]["comment_count"], 3);
    let price = body["insights"]
        .as_array()
        .expect("洞察数组")
        .iter()
        .find(|item| item["rule"] == "price")
        .expect("价格洞察");
    assert_eq!(price["count"], 3);
}

#[test]
fn eval_matches_golden() {
    let dir = workspace();
    let golden_path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .expect("仓库根目录")
        .join("course_materials")
        .join("golden_set_intent_evidence.json");
    let output = run(
        dir.path(),
        &[
            "eval",
            "--json",
            "--file",
            golden_path.to_str().expect("路径"),
        ],
    );
    assert!(output.status.success());
    let actual: Value = serde_json::from_slice(&output.stdout).expect("评测 JSON");
    let golden: Value = serde_json::from_str(
        &std::fs::read_to_string(format!(
            "{}/tests/golden/evaluation.json",
            env!("CARGO_MANIFEST_DIR")
        ))
        .expect("评测黄金夹具"),
    )
    .expect("解析黄金夹具");
    assert_eq!(actual, golden);
}

#[test]
fn invalid_date_exits_with_code_two() {
    let dir = workspace();
    let output = run(dir.path(), &["query", "--start", "bad-date"]);
    assert_eq!(output.status.code(), Some(2));
    let stderr = String::from_utf8_lossy(&output.stderr);
    assert!(stderr.contains("无法解析时间：bad-date"));
}
