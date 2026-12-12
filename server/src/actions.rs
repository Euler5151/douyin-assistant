//! 行动队列存储：SQLite 本地持久化评论/洞察的处理状态。
//!
//! 状态：pending（待回答）、answered（已回答）、ignored（已忽略）、
//! important（重点）。应用只记录状态，不代替用户发送回复。

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;

use rusqlite::{params_from_iter, types::Value, Connection};
use serde::{Deserialize, Serialize};

use crate::config;
use crate::util::now_local_iso;

const SCHEMA: &str = r#"
CREATE TABLE IF NOT EXISTS actions (
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    status TEXT NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    nickname TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL DEFAULT '',
    source_ids TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (target_type, target_id)
);
CREATE INDEX IF NOT EXISTS idx_actions_status ON actions(status);
CREATE INDEX IF NOT EXISTS idx_actions_type ON actions(target_type);
"#;

/// 一条行动记录。
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct ActionRecord {
    pub target_type: String,
    pub target_id: String,
    pub status: String,
    pub label: String,
    pub nickname: String,
    pub content: String,
    pub source_ids: Vec<String>,
    pub updated_at: String,
}

/// 行动状态计数。
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, Default)]
pub struct ActionCounts {
    pub pending: usize,
    pub answered: usize,
    pub ignored: usize,
    pub important: usize,
    pub total: usize,
}

/// 线程安全的行动状态仓库（单进程内使用）。
pub struct ActionStore {
    path: PathBuf,
    lock: Mutex<()>,
    initialized: AtomicBool,
}

impl ActionStore {
    pub fn new(path: PathBuf) -> Self {
        Self {
            path,
            lock: Mutex::new(()),
            initialized: AtomicBool::new(false),
        }
    }

    pub fn path(&self) -> &Path {
        &self.path
    }

    fn prepare(&self) -> rusqlite::Result<()> {
        if self.initialized.load(Ordering::SeqCst) {
            return Ok(());
        }
        if let Some(parent) = self.path.parent() {
            let _ = std::fs::create_dir_all(parent);
        }
        let connection = Connection::open(&self.path)?;
        connection.execute_batch(SCHEMA)?;
        self.initialized.store(true, Ordering::SeqCst);
        Ok(())
    }

    /// 写入或更新一条行动状态，返回最新记录。
    pub fn set_status(
        &self,
        target_type: &str,
        target_id: &str,
        status: &str,
        label: &str,
        nickname: &str,
        content: &str,
        source_ids: &[String],
    ) -> Result<ActionRecord, String> {
        if !config::ACTION_STATUSES.contains(&status) {
            return Err(format!("不支持的行动状态：{status}"));
        }
        let updated_at = now_local_iso();
        let source_json = serde_json::to_string(source_ids).unwrap_or_else(|_| "[]".to_string());
        let _guard = self.lock.lock().expect("行动锁");
        self.prepare().map_err(|error| error.to_string())?;
        let connection = Connection::open(&self.path).map_err(|error| error.to_string())?;
        connection
            .execute(
                "INSERT INTO actions
                    (target_type, target_id, status, label, nickname, content, source_ids, updated_at)
                 VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                 ON CONFLICT(target_type, target_id) DO UPDATE SET
                    status = excluded.status,
                    label = excluded.label,
                    nickname = excluded.nickname,
                    content = excluded.content,
                    source_ids = excluded.source_ids,
                    updated_at = excluded.updated_at",
                (
                    target_type,
                    target_id,
                    status,
                    label,
                    nickname,
                    content,
                    source_json,
                    updated_at,
                ),
            )
            .map_err(|error| error.to_string())?;
        self.get_locked(&connection, target_type, target_id)
            .map_err(|error| error.to_string())?
            .ok_or_else(|| "行动记录写入后读取失败".to_string())
    }

    pub fn get(&self, target_type: &str, target_id: &str) -> Result<Option<ActionRecord>, String> {
        let _guard = self.lock.lock().expect("行动锁");
        self.prepare().map_err(|error| error.to_string())?;
        let connection = Connection::open(&self.path).map_err(|error| error.to_string())?;
        self.get_locked(&connection, target_type, target_id)
            .map_err(|error| error.to_string())
    }

    fn get_locked(
        &self,
        connection: &Connection,
        target_type: &str,
        target_id: &str,
    ) -> rusqlite::Result<Option<ActionRecord>> {
        let mut statement = connection.prepare(
            "SELECT target_type, target_id, status, label, nickname, content, source_ids, updated_at
             FROM actions WHERE target_type = ? AND target_id = ?",
        )?;
        let mut rows = statement.query((target_type, target_id))?;
        match rows.next()? {
            Some(row) => Ok(Some(row_to_record(row)?)),
            None => Ok(None),
        }
    }

    /// 按类型、状态、昵称与关键词筛选行动记录。
    pub fn list(
        &self,
        target_type: Option<&str>,
        status: Option<&str>,
        nickname: Option<&str>,
        keyword: Option<&str>,
    ) -> Result<Vec<ActionRecord>, String> {
        let mut clauses: Vec<String> = Vec::new();
        let mut values: Vec<Value> = Vec::new();
        if let Some(value) = target_type.filter(|value| !value.is_empty()) {
            clauses.push("target_type = ?".to_string());
            values.push(Value::Text(value.to_string()));
        }
        if let Some(value) = status.filter(|value| !value.is_empty()) {
            clauses.push("status = ?".to_string());
            values.push(Value::Text(value.to_string()));
        }
        if let Some(value) = nickname.filter(|value| !value.is_empty()) {
            clauses.push("nickname = ?".to_string());
            values.push(Value::Text(value.to_string()));
        }
        if let Some(value) = keyword.filter(|value| !value.is_empty()) {
            clauses.push("(label LIKE ? OR content LIKE ? OR nickname LIKE ?)".to_string());
            let like = format!("%{value}%");
            values.push(Value::Text(like.clone()));
            values.push(Value::Text(like.clone()));
            values.push(Value::Text(like));
        }
        let where_clause = if clauses.is_empty() {
            String::new()
        } else {
            format!("WHERE {}", clauses.join(" AND "))
        };
        let sql = format!(
            "SELECT target_type, target_id, status, label, nickname, content, source_ids, updated_at
             FROM actions {where_clause} ORDER BY updated_at DESC, target_id ASC"
        );
        let _guard = self.lock.lock().expect("行动锁");
        self.prepare().map_err(|error| error.to_string())?;
        let connection = Connection::open(&self.path).map_err(|error| error.to_string())?;
        let mut statement = connection.prepare(&sql).map_err(|error| error.to_string())?;
        let rows = statement
            .query_map(params_from_iter(values.iter()), |row| row_to_record(row))
            .map_err(|error| error.to_string())?;
        let mut items = Vec::new();
        for row in rows {
            items.push(row.map_err(|error| error.to_string())?);
        }
        Ok(items)
    }

    pub fn remove(&self, target_type: &str, target_id: &str) -> Result<bool, String> {
        let _guard = self.lock.lock().expect("行动锁");
        self.prepare().map_err(|error| error.to_string())?;
        let connection = Connection::open(&self.path).map_err(|error| error.to_string())?;
        let affected = connection
            .execute(
                "DELETE FROM actions WHERE target_type = ? AND target_id = ?",
                (target_type, target_id),
            )
            .map_err(|error| error.to_string())?;
        Ok(affected > 0)
    }

    /// 返回各状态计数与总数。
    pub fn counts(&self) -> Result<ActionCounts, String> {
        let _guard = self.lock.lock().expect("行动锁");
        self.prepare().map_err(|error| error.to_string())?;
        let connection = Connection::open(&self.path).map_err(|error| error.to_string())?;
        let mut statement = connection
            .prepare("SELECT status, COUNT(*) FROM actions GROUP BY status")
            .map_err(|error| error.to_string())?;
        let rows = statement
            .query_map([], |row| {
                Ok((row.get::<_, String>(0)?, row.get::<_, i64>(1)?))
            })
            .map_err(|error| error.to_string())?;
        let mut counts = ActionCounts::default();
        for row in rows {
            let (status, count) = row.map_err(|error| error.to_string())?;
            let count = count.max(0) as usize;
            match status.as_str() {
                "pending" => counts.pending = count,
                "answered" => counts.answered = count,
                "ignored" => counts.ignored = count,
                "important" => counts.important = count,
                _ => {}
            }
        }
        counts.total = counts.pending + counts.answered + counts.ignored + counts.important;
        Ok(counts)
    }

    pub fn all(&self) -> Result<Vec<ActionRecord>, String> {
        self.list(None, None, None, None)
    }
}

fn row_to_record(row: &rusqlite::Row<'_>) -> rusqlite::Result<ActionRecord> {
    let source_text: String = row.get(6)?;
    let source_ids: Vec<String> = serde_json::from_str(&source_text).unwrap_or_default();
    Ok(ActionRecord {
        target_type: row.get(0)?,
        target_id: row.get(1)?,
        status: row.get(2)?,
        label: row.get(3)?,
        nickname: row.get(4)?,
        content: row.get(5)?,
        source_ids,
        updated_at: row.get(7)?,
    })
}
