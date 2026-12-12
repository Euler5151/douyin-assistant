//! 应用共享状态与采集回调。

use std::collections::HashMap;
use std::sync::Arc;

use serde_json::{json, Value};
use tokio::sync::{mpsc::unbounded_channel, RwLock};
use tracing::warn;

use crate::actions::ActionRecord;
use crate::actions::ActionStore;
use crate::ai::AIService;
use crate::asr::QwenAsr;
use crate::collector::CollectorControl;
use crate::config::Config;
use crate::connection::ConnectionManager;
use crate::models::Comment;
use crate::query::SearchIndex;
use crate::report::ReportService;
use crate::storage::{load_history_from_file, CommentStore};
use crate::transcript::{load_transcript_history, TranscriptService, TranscriptStore};

/// 应用共享状态。
pub struct AppState {
    pub config: Arc<Config>,
    pub store: Arc<CommentStore>,
    pub search: Arc<SearchIndex>,
    pub actions: Arc<ActionStore>,
    pub reports: Arc<ReportService>,
    pub transcripts: Arc<TranscriptStore>,
    pub transcript: Arc<TranscriptService>,
    pub ai: Arc<AIService>,
    pub collector: Arc<dyn CollectorControl>,
    pub manager: Arc<ConnectionManager>,
    pub live_url: RwLock<Option<String>>,
    pub current_room_id: RwLock<Option<String>>,
    pub last_error: RwLock<Option<String>>,
}

impl AppState {
    /// 初始化共享对象、恢复历史数据并重建查询索引。
    pub async fn new(
        config: Arc<Config>,
        collector: Arc<dyn CollectorControl>,
    ) -> Result<Arc<Self>, String> {
        let store = Arc::new(CommentStore::new(config.comments_file.clone()));
        let history = load_history_from_file(&config.comments_file);
        if !history.is_empty() {
            store.restore(history.clone()).await;
        }
        let search = Arc::new(SearchIndex::new(config.search_db.clone()));
        search
            .rebuild(&history, "")
            .map_err(|error| format!("重建查询索引失败：{error}"))?;

        let transcripts = Arc::new(TranscriptStore::new(config.transcripts_file.clone()));
        let transcript_history = load_transcript_history(&config.transcripts_file);
        if !transcript_history.is_empty() {
            transcripts.restore(transcript_history).await;
        }
        let actions = Arc::new(ActionStore::new(config.actions_db.clone()));
        let reports = Arc::new(ReportService::new(config.reports_dir.clone()));
        let manager = Arc::new(ConnectionManager::new());
        let asr = Arc::new(QwenAsr::new(&config));
        let transcript = Arc::new(TranscriptService::new(
            transcripts.clone(),
            collector.clone(),
            asr,
            manager.clone(),
        ));
        let ai = Arc::new(AIService::new(&config)?);

        Ok(Arc::new(Self {
            config,
            store,
            search,
            actions,
            reports,
            transcripts,
            transcript,
            ai,
            collector,
            manager,
            live_url: RwLock::new(None),
            current_room_id: RwLock::new(None),
            last_error: RwLock::new(None),
        }))
    }
}

/// 当前状态响应（与 GET /api/status 相同）。
pub async fn status_json(state: &AppState) -> Value {
    json!({
        "monitoring": state.collector.running(),
        "live_url": state.live_url.read().await.clone(),
        "comment_count": state.store.count().await,
        "ai_ready": state.ai.ready(),
        "error": state.last_error.read().await.clone()
    })
}

/// 采集器回调：写存储 + 本地索引 + 广播。
pub async fn on_comments_batch(state: &Arc<AppState>, comments: Vec<Comment>) {
    if comments.is_empty() {
        return;
    }
    state.store.add_many(comments.clone()).await;
    let room_id = state
        .current_room_id
        .read()
        .await
        .clone()
        .unwrap_or_default();
    let search = state.search.clone();
    let batch = comments.clone();
    if let Err(error) =
        tokio::task::spawn_blocking(move || search.add_many(&batch, &room_id)).await
    {
        warn!("评论索引写入任务失败：{}", error);
    }
    state
        .manager
        .broadcast(&json!({"type": "comments", "data": comments}))
        .await;
}

/// 根据采集健康状态生成明确的用户提示。
pub fn collector_warning(health: &Value) -> Option<String> {
    let login = health.get("login");
    let selectors = health.get("selectors");
    let mut warnings: Vec<String> = Vec::new();
    if login
        .and_then(|value| value.get("logged_in"))
        .and_then(Value::as_bool)
        == Some(false)
    {
        let detail = login
            .and_then(|value| value.get("hint"))
            .and_then(Value::as_str)
            .unwrap_or("页面提示需要登录");
        warnings.push(format!(
            "检测到登录要求（{detail}），请在 Edge 窗口中登录后继续观察评论"
        ));
    }
    let container_selector = selectors
        .and_then(|value| value.get("container_selector"))
        .and_then(Value::as_str)
        .unwrap_or("");
    let item_count = selectors
        .and_then(|value| value.get("item_count"))
        .and_then(Value::as_u64)
        .unwrap_or(0);
    if !container_selector.is_empty() && item_count == 0 {
        warnings.push(
            "已命中弹幕容器，但暂未匹配到评论项：可能未登录或页面结构已变化".to_string(),
        );
    }
    if health.get("live_status").and_then(Value::as_str) == Some("unavailable") {
        let detail = health
            .get("unavailable_hint")
            .and_then(Value::as_str)
            .unwrap_or("直播间不可用");
        warnings.push(format!("直播间不可用（{detail}）"));
    }
    if warnings.is_empty() {
        None
    } else {
        Some(warnings.join("；"))
    }
}

/// 把行动状态附加到洞察与来源评论，供前端直接展示。
pub fn attach_action_status(insights: &mut Value, actions: &[ActionRecord]) {
    let mut status_map: HashMap<String, String> = HashMap::new();
    for action in actions {
        status_map.insert(
            format!("{}|{}", action.target_type, action.target_id),
            action.status.clone(),
        );
    }
    let Some(array) = insights.as_array_mut() else {
        return;
    };
    for insight in array {
        let Some(object) = insight.as_object_mut() else {
            continue;
        };
        let id = object
            .get("id")
            .and_then(Value::as_str)
            .unwrap_or_default()
            .to_string();
        let status = status_map
            .get(&format!("insight|{id}"))
            .cloned()
            .map(Value::String)
            .unwrap_or(Value::Null);
        object.insert("action_status".to_string(), status);
        if let Some(sources) = object.get_mut("sources").and_then(Value::as_array_mut) {
            for source in sources {
                let Some(source_object) = source.as_object_mut() else {
                    continue;
                };
                let source_id = source_object
                    .get("id")
                    .and_then(Value::as_str)
                    .unwrap_or_default()
                    .to_string();
                let status = status_map
                    .get(&format!("comment|{source_id}"))
                    .cloned()
                    .map(Value::String)
                    .unwrap_or(Value::Null);
                source_object.insert("action_status".to_string(), status);
            }
        }
    }
}

/// 启动采集评论消费任务，返回是否成功。
pub fn spawn_comment_pipeline(state: &Arc<AppState>) -> tokio::sync::mpsc::UnboundedSender<Vec<Comment>> {
    let (sender, mut receiver) = unbounded_channel();
    let state = state.clone();
    tokio::spawn(async move {
        while let Some(batch) = receiver.recv().await {
            on_comments_batch(&state, batch).await;
        }
    });
    sender
}

/// 最近一次错误写入（供启动失败等场景使用）。
pub async fn set_last_error(state: &AppState, error: Option<String>) {
    *state.last_error.write().await = error;
}
