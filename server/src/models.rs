//! 数据契约：与 Python Pydantic 模型字段顺序保持一致。

use serde::{Deserialize, Serialize};

/// 一条观众评论。
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct Comment {
    /// 去重 key 的哈希（昵称+内容）。
    pub id: String,
    /// 观众昵称。
    #[serde(default)]
    pub nickname: String,
    /// 评论内容。
    pub content: String,
    /// 采集时间（ISO 格式）。
    pub timestamp: String,
}

/// 一段主播语音转写文本。
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct TranscriptSegment {
    pub id: String,
    pub text: String,
    pub started_at: String,
    pub ended_at: String,
    pub created_at: String,
    #[serde(default = "default_asr_source")]
    pub source: String,
}

fn default_asr_source() -> String {
    "qwen3-asr-flash".to_string()
}

/// POST /api/start 请求体。
#[derive(Debug, Deserialize)]
pub struct StartRequest {
    pub url: String,
}

/// POST /api/ask 请求体。
#[derive(Debug, Deserialize)]
pub struct AskRequest {
    pub question: String,
    #[serde(default)]
    pub history: Vec<serde_json::Value>,
}

/// GET /api/status 响应。
#[derive(Debug, Serialize)]
pub struct StatusResponse {
    pub monitoring: bool,
    pub live_url: Option<String>,
    pub comment_count: usize,
    pub ai_ready: bool,
    pub error: Option<String>,
}

/// POST /api/actions 请求体。
#[derive(Debug, Deserialize)]
pub struct ActionRequest {
    pub target_type: String,
    pub target_id: String,
    pub status: String,
}

/// POST /api/report 请求体。
#[derive(Debug, Deserialize)]
pub struct ReportRequest {
    #[serde(default = "default_report_format")]
    pub format: String,
}

fn default_report_format() -> String {
    "markdown".to_string()
}

/// POST /api/export 请求体。
#[derive(Debug, Deserialize)]
pub struct ExportRequest {
    pub kind: String,
}

/// 页面回调上报的单条评论。
#[derive(Debug, Deserialize)]
pub struct PageComment {
    #[serde(default)]
    pub nickname: String,
    #[serde(default)]
    pub content: String,
}
