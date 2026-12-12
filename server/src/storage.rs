//! 评论存储：内存列表 + JSONL 追加落盘。
//!
//! 职责与 Python 版 `app/storage.py` 一致：追加新评论并落盘、分页/全量读取、
//! 为 AI Prompt 序列化评论记录（超长时保留最近 N 条并返回提示）。

use std::path::{Path, PathBuf};

use tokio::io::AsyncWriteExt;
use tokio::sync::Mutex;
use tracing::{info, warn};

use crate::config;
use crate::jsonl::load_jsonl;
use crate::models::Comment;
use crate::util::char_len;

/// 线程安全的评论仓库（单事件循环内使用）。
pub struct CommentStore {
    comments: Mutex<Vec<Comment>>,
    write_lock: Mutex<()>,
    file_path: PathBuf,
}

impl CommentStore {
    pub fn new(file_path: PathBuf) -> Self {
        if let Some(parent) = file_path.parent() {
            let _ = std::fs::create_dir_all(parent);
        }
        Self {
            comments: Mutex::new(Vec::new()),
            write_lock: Mutex::new(()),
            file_path,
        }
    }

    pub fn file_path(&self) -> &Path {
        &self.file_path
    }

    /// 批量写入新评论，返回实际新增条数。
    pub async fn add_many(&self, comments: Vec<Comment>) -> usize {
        if comments.is_empty() {
            return 0;
        }
        let _write_guard = self.write_lock.lock().await;
        let total = {
            let mut guard = self.comments.lock().await;
            guard.extend(comments.iter().cloned());
            guard.len()
        };
        match tokio::fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(&self.file_path)
            .await
        {
            Ok(mut file) => {
                let mut buffer = String::new();
                for comment in &comments {
                    match serde_json::to_string(comment) {
                        Ok(line) => {
                            buffer.push_str(&line);
                            buffer.push('\n');
                        }
                        Err(error) => warn!("评论序列化失败：{}", error),
                    }
                }
                if let Err(error) = file.write_all(buffer.as_bytes()).await {
                    warn!("评论落盘失败：{}", error);
                }
            }
            Err(error) => warn!("评论落盘失败：{}", error),
        }
        if total % 50 < comments.len() {
            info!("已收集评论累计 {} 条", total);
        }
        comments.len()
    }

    /// 启动时恢复历史评论：只写内存，不重复落盘、不广播。
    pub async fn restore(&self, comments: Vec<Comment>) {
        self.comments.lock().await.extend(comments);
    }

    pub async fn count(&self) -> usize {
        self.comments.lock().await.len()
    }

    pub async fn get_all(&self) -> Vec<Comment> {
        self.comments.lock().await.clone()
    }

    /// 返回最近 n 条评论（时间正序）。
    pub async fn get_recent(&self, n: usize) -> Vec<Comment> {
        let guard = self.comments.lock().await;
        let start = guard.len().saturating_sub(n);
        guard[start..].to_vec()
    }

    /// 按评论 id 查找；重复 id 时返回最后一条。
    pub async fn get_by_id(&self, comment_id: &str) -> Option<Comment> {
        let guard = self.comments.lock().await;
        guard
            .iter()
            .rev()
            .find(|comment| comment.id == comment_id)
            .cloned()
    }

    pub async fn clear(&self) {
        self.comments.lock().await.clear();
        info!("评论存储已清空（文件 {} 保留）", self.file_path.display());
    }

    /// 序列化评论记录供 AI Prompt 使用，返回 (文本, 是否截断)。
    pub async fn for_ai_prompt(&self) -> (String, bool) {
        let comments = self.comments.lock().await.clone();
        if comments.is_empty() {
            return (String::new(), false);
        }
        let lines: Vec<String> = comments
            .iter()
            .map(|comment| {
                let nickname = if comment.nickname.is_empty() {
                    "匿名"
                } else {
                    comment.nickname.as_str()
                };
                format!("{}: {}", nickname, comment.content)
            })
            .collect();
        let text = lines.join("\n");
        if char_len(&text) <= config::AI_CONTEXT_MAX_CHARS {
            return (text, false);
        }

        let mut kept: Vec<&String> = Vec::new();
        let mut used = 0usize;
        for line in lines.iter().rev() {
            let cost = char_len(line) + 1;
            if used + cost > config::AI_CONTEXT_MAX_CHARS {
                break;
            }
            kept.push(line);
            used += cost;
        }
        kept.reverse();
        let omitted = lines.len() - kept.len();
        let header = format!(
            "[注意：共 {} 条评论，仅保留最近 {} 条，较早的 {} 条已省略]\n",
            lines.len(),
            kept.len(),
            omitted
        );
        let body = kept
            .into_iter()
            .map(|line| line.as_str())
            .collect::<Vec<_>>()
            .join("\n");
        (format!("{header}{body}"), true)
    }
}

/// 启动时从 JSONL 文件恢复历史评论（容错解析）。
pub fn load_history_from_file(file_path: &Path) -> Vec<Comment> {
    load_jsonl(file_path, "评论")
}
