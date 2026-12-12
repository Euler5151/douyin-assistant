//! REST 与 WebSocket 路由装配。
//!
//! 共享参数校验与错误响应放在本模块；具体处理器按领域拆分在子模块中。

pub mod actions;
pub mod ask;
pub mod comments;
pub mod monitoring;
pub mod reports;
pub mod transcript;
pub mod ws;

use std::collections::HashMap;
use std::sync::Arc;

use axum::http::StatusCode;
use axum::routing::{delete, get, post};
use axum::{Json, Router};
use serde_json::{json, Value};

use crate::query::ensure_utc;
use crate::state::AppState;

/// API 错误响应：状态码 + `{detail}` JSON。
pub(crate) type ApiError = (StatusCode, Json<Value>);

pub(crate) fn bad_request(message: String) -> ApiError {
    (StatusCode::BAD_REQUEST, Json(json!({"detail": message})))
}

pub(crate) fn unprocessable(message: &str) -> ApiError {
    (
        StatusCode::UNPROCESSABLE_ENTITY,
        Json(json!({"detail": message})),
    )
}

pub(crate) fn internal_error(message: String) -> ApiError {
    (
        StatusCode::INTERNAL_SERVER_ERROR,
        Json(json!({"detail": message})),
    )
}

pub(crate) fn parse_query(raw: Option<&str>) -> HashMap<String, String> {
    let mut map = HashMap::new();
    if let Some(raw) = raw {
        for (key, value) in url::form_urlencoded::parse(raw.as_bytes()) {
            map.insert(key.to_string(), value.to_string());
        }
    }
    map
}

pub(crate) struct Filters {
    pub(crate) q: Option<String>,
    pub(crate) nickname: Option<String>,
    pub(crate) intent: Option<String>,
    pub(crate) room_id: Option<String>,
    pub(crate) start_epoch: Option<f64>,
    pub(crate) end_epoch: Option<f64>,
    pub(crate) limit: usize,
    pub(crate) offset: usize,
}

pub(crate) fn parse_filters(
    raw: Option<&str>,
    default_limit: usize,
    max_limit: usize,
) -> Result<Filters, ApiError> {
    let map = parse_query(raw);
    let value = |key: &str| map.get(key).cloned().filter(|item| !item.is_empty());
    let intent = map.get("intent").cloned();
    if let Some(intent) = intent.as_deref() {
        if !["price", "stock", "order", "product", "negative"].contains(&intent) {
            return Err(unprocessable("intent"));
        }
    }
    let limit = match map.get("limit") {
        Some(raw_limit) => raw_limit
            .parse::<i64>()
            .map_err(|_| unprocessable("limit"))?,
        None => default_limit as i64,
    }
    .clamp(1, max_limit as i64) as usize;
    let offset = match map.get("offset") {
        Some(raw_offset) => raw_offset
            .parse::<i64>()
            .map_err(|_| unprocessable("offset"))?,
        None => 0,
    }
    .max(0) as usize;
    let start = value("start");
    let end = value("end");
    let start_epoch = ensure_utc(start.as_deref()).map_err(bad_request)?;
    let end_epoch = ensure_utc(end.as_deref()).map_err(bad_request)?;
    Ok(Filters {
        q: value("q"),
        nickname: value("nickname"),
        intent,
        room_id: value("room_id"),
        start_epoch,
        end_epoch,
        limit,
        offset,
    })
}

pub(crate) fn parse_limit(
    raw: Option<&str>,
    default_limit: usize,
    max_limit: usize,
) -> Result<usize, ApiError> {
    let map = parse_query(raw);
    let limit = match map.get("limit") {
        Some(value) => value.parse::<i64>().map_err(|_| unprocessable("limit"))?,
        None => default_limit as i64,
    };
    Ok(limit.clamp(1, max_limit as i64) as usize)
}

pub(crate) fn parse_window(raw: Option<&str>) -> Result<String, ApiError> {
    let map = parse_query(raw);
    match map.get("window").map(String::as_str) {
        None => Ok("15m".to_string()),
        Some(value) if value == "15m" || value == "all" => Ok(value.to_string()),
        Some(_) => Err(unprocessable("window")),
    }
}

/// 路由表。
pub fn router() -> Router<Arc<AppState>> {
    Router::new()
        .route("/api/start", post(monitoring::start_monitoring))
        .route("/api/stop", post(monitoring::stop_monitoring))
        .route("/api/status", get(monitoring::get_status))
        .route("/api/health", get(monitoring::get_health))
        .route("/api/login", post(monitoring::open_login))
        .route("/api/diagnostics", post(monitoring::capture_diagnostics))
        .route("/api/comments", get(comments::get_comments))
        .route("/api/query/comments", get(comments::query_comments))
        .route("/api/query/insights", get(comments::query_insights))
        .route("/api/insights", get(comments::get_insights))
        .route("/api/actions", post(actions::set_action).get(actions::list_actions))
        .route(
            "/api/actions/{target_type}/{target_id}",
            delete(actions::delete_action),
        )
        .route("/api/report", post(reports::create_report))
        .route("/api/export", post(reports::export_data))
        .route("/api/download/{filename}", get(reports::download))
        .route("/api/ask", post(ask::ask))
        .route("/api/transcript", get(transcript::get_transcript))
        .route("/api/transcript/start", post(transcript::start_transcript))
        .route("/api/transcript/stop", post(transcript::stop_transcript))
        .route("/ws/comments", get(ws::ws_comments))
}
