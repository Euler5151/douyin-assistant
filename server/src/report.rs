//! 直播报告与导出：数据汇总、报告服务与渲染入口。
//!
//! 报告只基于本地评论与行动记录生成；不包含密钥，不访问外部服务。

use std::collections::HashSet;
use std::path::{Path, PathBuf};

use chrono::{DateTime, FixedOffset};
use serde::Serialize;

use crate::actions::{ActionCounts, ActionRecord};
use crate::insights::{analyze_insights, dedup_comments, Insight, WindowMeta};
use crate::models::Comment;
use crate::report_common::STATUS_ORDER;
use crate::report_csv::{build_actions_csv, build_comments_csv};
use crate::report_html::render_html;
use crate::report_markdown::render_markdown;
use crate::util::{file_stamp, iso_seconds, parse_timestamp};

/// 直播概览。
#[derive(Debug, Clone, Serialize)]
pub struct Overview {
    pub comment_count: usize,
    pub participant_count: usize,
    pub started_at: String,
    pub ended_at: String,
}

/// 报告数据。
#[derive(Debug, Clone, Serialize)]
pub struct ReportData {
    pub generated_at: String,
    pub window: WindowMeta,
    pub overview: Overview,
    pub insights: Vec<Insight>,
    pub actions: Vec<ActionRecord>,
    pub action_counts: ActionCounts,
    pub coverage_notes: Vec<String>,
}

/// 汇总报告所需的评论、洞察、行动与覆盖范围信息。
pub fn build_report_data(
    comments: &[Comment],
    actions: &[ActionRecord],
    now: DateTime<FixedOffset>,
) -> Result<ReportData, String> {
    let unique = dedup_comments(comments);
    let analysis = analyze_insights(&unique, "all", now)?;
    let timestamps: Vec<DateTime<FixedOffset>> = unique
        .iter()
        .filter_map(|comment| parse_timestamp(&comment.timestamp))
        .collect();
    let started_at = timestamps
        .iter()
        .min()
        .map(iso_seconds)
        .unwrap_or_else(|| "未知".to_string());
    let ended_at = timestamps
        .iter()
        .max()
        .map(iso_seconds)
        .unwrap_or_else(|| "未知".to_string());

    let mut action_counts = ActionCounts::default();
    for action in actions {
        match action.status.as_str() {
            "pending" => action_counts.pending += 1,
            "answered" => action_counts.answered += 1,
            "ignored" => action_counts.ignored += 1,
            "important" => action_counts.important += 1,
            _ => {}
        }
    }
    action_counts.total = actions.len();
    debug_assert_eq!(
        STATUS_ORDER.len(),
        4,
        "行动状态数量与计数结构不一致"
    );

    let participants: HashSet<String> = unique
        .iter()
        .map(|comment| {
            if comment.nickname.is_empty() {
                "匿名".to_string()
            } else {
                comment.nickname.clone()
            }
        })
        .collect();

    Ok(ReportData {
        generated_at: iso_seconds(&now),
        window: analysis.window,
        overview: Overview {
            comment_count: unique.len(),
            participant_count: participants.len(),
            started_at,
            ended_at,
        },
        insights: analysis.insights,
        actions: actions.to_vec(),
        action_counts,
        coverage_notes: vec![
            "本报告仅基于本地评论记录生成，未验证抖音登录状态与平台数据完整性。".to_string(),
            "采集覆盖范围以实际监听时段为准；离线历史评论可能包含此前直播场次。".to_string(),
            "应用不向直播间发送回复或私信，行动状态仅用于本地复盘。".to_string(),
        ],
    })
}

/// 报告生成与本地文件保存。
pub struct ReportService {
    output_dir: PathBuf,
}

impl ReportService {
    pub fn new(output_dir: impl AsRef<Path>) -> Self {
        Self {
            output_dir: output_dir.as_ref().to_path_buf(),
        }
    }

    pub fn output_dir(&self) -> &Path {
        &self.output_dir
    }

    fn save(&self, content: &str, filename: &str) -> std::io::Result<PathBuf> {
        std::fs::create_dir_all(&self.output_dir)?;
        let path = self.output_dir.join(filename);
        std::fs::write(&path, content.as_bytes())?;
        Ok(path)
    }

    /// 生成 Markdown 或 HTML 报告并保存。
    pub fn generate(
        &self,
        format: &str,
        comments: &[Comment],
        actions: &[ActionRecord],
    ) -> std::io::Result<PathBuf> {
        if format != "markdown" && format != "html" {
            return Err(std::io::Error::new(
                std::io::ErrorKind::InvalidInput,
                format!("不支持的报告格式：{format}"),
            ));
        }
        let data = build_report_data(comments, actions, crate::util::now_local())
            .map_err(|message| std::io::Error::new(std::io::ErrorKind::InvalidInput, message))?;
        let stamp = file_stamp();
        if format == "markdown" {
            self.save(
                &render_markdown(&data),
                &format!("douyin-report-{stamp}.md"),
            )
        } else {
            self.save(&render_html(&data), &format!("douyin-report-{stamp}.html"))
        }
    }

    /// 导出评论或行动 CSV 并保存。
    pub fn export(
        &self,
        kind: &str,
        comments: &[Comment],
        actions: &[ActionRecord],
    ) -> std::io::Result<PathBuf> {
        let stamp = file_stamp();
        if kind == "comments" {
            return self.save(
                &build_comments_csv(comments),
                &format!("douyin-comments-{stamp}.csv"),
            );
        }
        if kind == "actions" {
            return self.save(
                &build_actions_csv(actions),
                &format!("douyin-actions-{stamp}.csv"),
            );
        }
        Err(std::io::Error::new(
            std::io::ErrorKind::InvalidInput,
            format!("不支持的导出类型：{kind}"),
        ))
    }

    /// 解析下载文件，拒绝目录穿越；文件不存在返回 None。
    pub fn resolve(&self, filename: &str) -> Option<PathBuf> {
        let base = self.output_dir.canonicalize().ok()?;
        let target = base.join(filename).canonicalize().ok()?;
        if target.parent() != Some(base.as_path()) || !target.is_file() {
            return None;
        }
        Some(target)
    }
}
