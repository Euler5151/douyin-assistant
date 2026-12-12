//! 本地评论索引与查询。
//!
//! 使用 SQLite 普通表保存评论、时间戳、意图标签与房间号，支持关键词、昵称、
//! 时间范围、意图与房间号筛选。表结构与 Python 版完全一致，数据文件互通。

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, OnceLock};

use regex::Regex;
use rusqlite::types::Value;
use rusqlite::{params_from_iter, Connection};
use serde::{Deserialize, Serialize};

use crate::insights::classify_intents;
use crate::models::Comment;
use crate::util::parse_timestamp;

const SCHEMA: &str = r#"
CREATE TABLE IF NOT EXISTS comment_index (
    id TEXT PRIMARY KEY,
    nickname TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL,
    timestamp TEXT NOT NULL DEFAULT '',
    ts_utc REAL,
    intents TEXT NOT NULL DEFAULT '[]',
    room_id TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_comment_nickname ON comment_index(nickname);
CREATE INDEX IF NOT EXISTS idx_comment_ts ON comment_index(ts_utc);
CREATE INDEX IF NOT EXISTS idx_comment_room ON comment_index(room_id);
CREATE TABLE IF NOT EXISTS index_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"#;

/// 查询结果中的一条评论。
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct SearchItem {
    pub id: String,
    pub nickname: String,
    pub content: String,
    pub timestamp: String,
    pub intents: Vec<String>,
    pub room_id: String,
}

/// 查询条件。
#[derive(Debug, Clone, Default)]
pub struct SearchParams {
    pub q: Option<String>,
    pub nickname: Option<String>,
    pub start_epoch: Option<f64>,
    pub end_epoch: Option<f64>,
    pub intent: Option<String>,
    pub room_id: Option<String>,
    pub limit: usize,
    pub offset: usize,
}

/// 从直播间地址提取房间号；无法识别时返回 unknown。
pub fn extract_room_id(url: Option<&str>) -> String {
    static VALUE: OnceLock<Regex> = OnceLock::new();
    let pattern = VALUE.get_or_init(|| Regex::new(r"live\.douyin\.com/(\d+)").expect("房间号正则"));
    match url.and_then(|value| pattern.captures(value)) {
        Some(captures) => captures
            .get(1)
            .map(|group| group.as_str().to_string())
            .unwrap_or_else(|| "unknown".to_string()),
        None => "unknown".to_string(),
    }
}

/// 把 ISO 时间转为 UTC 时间戳，供时间范围过滤。
pub fn timestamp_to_epoch(value: &str) -> Option<f64> {
    parse_timestamp(value).map(|parsed| parsed.timestamp_millis() as f64 / 1000.0)
}

/// 解析 API/CLI 传入的时间字符串；非法时返回错误文案。
pub fn ensure_utc(value: Option<&str>) -> Result<Option<f64>, String> {
    let Some(value) = value else {
        return Ok(None);
    };
    if value.is_empty() {
        return Ok(None);
    }
    match timestamp_to_epoch(value) {
        Some(epoch) => Ok(Some(epoch)),
        None => Err(format!("无法解析时间：{value}")),
    }
}

/// 把查询结果转为 Comment 模型，供洞察规则复用。
pub fn to_comments(items: &[SearchItem]) -> Vec<Comment> {
    items
        .iter()
        .map(|item| Comment {
            id: item.id.clone(),
            nickname: item.nickname.clone(),
            content: item.content.clone(),
            timestamp: item.timestamp.clone(),
        })
        .collect()
}

/// 线程安全的本地评论查询索引。
pub struct SearchIndex {
    path: PathBuf,
    lock: Mutex<()>,
    initialized: AtomicBool,
}

impl SearchIndex {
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

    fn insert_many(
        connection: &Connection,
        comments: &[Comment],
        room_id: &str,
    ) -> rusqlite::Result<()> {
        let mut statement = connection.prepare(
            "INSERT OR REPLACE INTO comment_index
                (id, nickname, content, timestamp, ts_utc, intents, room_id)
             VALUES (?, ?, ?, ?, ?, ?, ?)",
        )?;
        for comment in comments {
            let intents = serde_json::to_string(&classify_intents(&comment.content))
                .unwrap_or_else(|_| "[]".to_string());
            statement.execute((
                &comment.id,
                &comment.nickname,
                &comment.content,
                &comment.timestamp,
                timestamp_to_epoch(&comment.timestamp),
                intents,
                room_id,
            ))?;
        }
        Ok(())
    }

    /// 清空索引并重建。
    pub fn rebuild(&self, comments: &[Comment], room_id: &str) -> rusqlite::Result<usize> {
        let _guard = self.lock.lock().expect("索引锁");
        self.prepare()?;
        let connection = Connection::open(&self.path)?;
        connection.execute("DELETE FROM comment_index", [])?;
        Self::insert_many(&connection, comments, room_id)?;
        Ok(comments.len())
    }

    /// 增量写入评论索引。
    pub fn add_many(&self, comments: &[Comment], room_id: &str) -> rusqlite::Result<usize> {
        if comments.is_empty() {
            return Ok(0);
        }
        let _guard = self.lock.lock().expect("索引锁");
        self.prepare()?;
        let connection = Connection::open(&self.path)?;
        Self::insert_many(&connection, comments, room_id)?;
        Ok(comments.len())
    }

    /// 指纹一致时跳过全量重建，返回是否真正执行了重建。
    pub fn rebuild_if_needed(
        &self,
        comments: &[Comment],
        fingerprint: &str,
    ) -> rusqlite::Result<bool> {
        {
            let _guard = self.lock.lock().expect("索引锁");
            self.prepare()?;
            let connection = Connection::open(&self.path)?;
            let existing: Option<String> = connection
                .query_row(
                    "SELECT value FROM index_meta WHERE key = 'fingerprint'",
                    [],
                    |row| row.get(0),
                )
                .ok();
            if existing.as_deref() == Some(fingerprint) {
                return Ok(false);
            }
            connection.execute("DELETE FROM comment_index", [])?;
            Self::insert_many(&connection, comments, "")?;
            connection.execute(
                "INSERT OR REPLACE INTO index_meta(key, value) VALUES('fingerprint', ?)",
                [fingerprint],
            )?;
        }
        Ok(true)
    }

    /// 按条件查询评论，返回 (当前页, 总数)。
    pub fn search(&self, params: &SearchParams) -> rusqlite::Result<(Vec<SearchItem>, usize)> {
        let mut clauses: Vec<String> = Vec::new();
        let mut values: Vec<Value> = Vec::new();
        if let Some(q) = params.q.as_deref().filter(|value| !value.is_empty()) {
            clauses.push("(content LIKE ? OR nickname LIKE ?)".to_string());
            let like = format!("%{q}%");
            values.push(Value::Text(like.clone()));
            values.push(Value::Text(like));
        }
        if let Some(nickname) = params
            .nickname
            .as_deref()
            .filter(|value| !value.is_empty())
        {
            clauses.push("nickname = ?".to_string());
            values.push(Value::Text(nickname.to_string()));
        }
        if let Some(start) = params.start_epoch {
            clauses.push("ts_utc >= ?".to_string());
            values.push(Value::Real(start));
        }
        if let Some(end) = params.end_epoch {
            clauses.push("ts_utc < ?".to_string());
            values.push(Value::Real(end));
        }
        if let Some(room_id) = params.room_id.as_deref().filter(|value| !value.is_empty()) {
            clauses.push("room_id = ?".to_string());
            values.push(Value::Text(room_id.to_string()));
        }
        if let Some(intent) = params.intent.as_deref().filter(|value| !value.is_empty()) {
            clauses.push("intents LIKE ?".to_string());
            values.push(Value::Text(format!("%\"{intent}\"%")));
        }
        let where_clause = if clauses.is_empty() {
            String::new()
        } else {
            format!("WHERE {}", clauses.join(" AND "))
        };
        let base_sql = format!(
            "SELECT id, nickname, content, timestamp, intents, room_id
             FROM comment_index {where_clause}
             ORDER BY ts_utc IS NULL, ts_utc DESC, id DESC"
        );

        let _guard = self.lock.lock().expect("索引锁");
        self.prepare()?;
        let connection = Connection::open(&self.path)?;
        let total: i64 = connection.query_row(
            &format!("SELECT COUNT(*) FROM comment_index {where_clause}"),
            params_from_iter(values.iter()),
            |row| row.get(0),
        )?;

        let mut page_values = values;
        page_values.push(Value::Integer(params.limit as i64));
        page_values.push(Value::Integer(params.offset as i64));
        let mut statement = connection.prepare(&format!("{base_sql} LIMIT ? OFFSET ?"))?;
        let rows = statement.query_map(params_from_iter(page_values.iter()), |row| {
            let intents_text: String = row.get(4)?;
            let intents: Vec<String> = serde_json::from_str(&intents_text).unwrap_or_default();
            Ok(SearchItem {
                id: row.get(0)?,
                nickname: row.get(1)?,
                content: row.get(2)?,
                timestamp: row.get(3)?,
                intents,
                room_id: row.get(5)?,
            })
        })?;
        let mut items = Vec::new();
        for row in rows {
            items.push(row?);
        }
        Ok((items, total as usize))
    }

    pub fn count(&self) -> rusqlite::Result<usize> {
        let _guard = self.lock.lock().expect("索引锁");
        self.prepare()?;
        let connection = Connection::open(&self.path)?;
        let total: i64 =
            connection.query_row("SELECT COUNT(*) FROM comment_index", [], |row| row.get(0))?;
        Ok(total as usize)
    }
}
