//! 主播语音转写状态与控制路由。

use std::sync::Arc;

use axum::extract::{RawQuery, State};
use axum::Json;
use serde_json::{json, Value};

use super::{parse_limit, ApiError};
use crate::state::AppState;

pub(crate) async fn get_transcript(
    State(state): State<Arc<AppState>>,
    RawQuery(raw): RawQuery,
) -> Result<Json<Value>, ApiError> {
    let limit = parse_limit(raw.as_deref(), 500, 2000)?;
    let segments = state.transcripts.get_recent(limit).await;
    Ok(Json(json!({
        "status": state.transcript.status().await,
        "segments": segments,
        "total": state.transcripts.count().await
    })))
}

pub(crate) async fn start_transcript(State(state): State<Arc<AppState>>) -> Json<Value> {
    match state.transcript.start().await {
        Ok(status) => Json(json!({"ok": true, "status": status})),
        Err(error) => Json(json!({
            "ok": false,
            "error": error,
            "status": state.transcript.status().await
        })),
    }
}

pub(crate) async fn stop_transcript(State(state): State<Arc<AppState>>) -> Json<Value> {
    Json(json!({"ok": true, "status": state.transcript.stop().await}))
}
