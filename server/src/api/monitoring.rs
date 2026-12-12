//! 监听控制、健康状态、登录窗口与诊断快照路由。

use std::sync::Arc;

use axum::extract::State;
use axum::Json;
use serde_json::{json, Value};

use super::{unprocessable, ApiError};
use crate::models::StartRequest;
use crate::query::extract_room_id;
use crate::state::{
    collector_warning, spawn_comment_pipeline, status_json, AppState,
};

pub(crate) async fn start_monitoring(
    State(state): State<Arc<AppState>>,
    Json(request): Json<StartRequest>,
) -> Result<Json<Value>, ApiError> {
    if request.url.is_empty() {
        return Err(unprocessable("url"));
    }
    let url = request.url.trim().to_string();
    if !url.contains("live.douyin.com") {
        return Ok(Json(json!({
            "ok": false,
            "error": "请输入有效的抖音直播间地址（https://live.douyin.com/<房间号>）"
        })));
    }
    if state.collector.running() {
        return Ok(Json(json!({
            "ok": false,
            "error": "已有监听任务在运行，请先停止"
        })));
    }
    *state.last_error.write().await = None;
    let sink = spawn_comment_pipeline(&state);
    let selector = match state.collector.start(&url, sink).await {
        Ok(selector) => selector,
        Err(error) => {
            *state.last_error.write().await = Some(error.clone());
            return Ok(Json(json!({
                "ok": false,
                "error": format!("启动失败：{error}")
            })));
        }
    };
    *state.live_url.write().await = Some(url.clone());
    *state.current_room_id.write().await = Some(extract_room_id(Some(&url)));
    state
        .manager
        .broadcast(&json!({
            "type": "status",
            "data": {"monitoring": true, "url": url}
        }))
        .await;
    let health = state.collector.health().await;
    let warning = collector_warning(&health);
    Ok(Json(json!({
        "ok": true,
        "selector": selector,
        "comment_count": state.store.count().await,
        "health": health,
        "warning": warning
    })))
}

pub(crate) async fn stop_monitoring(State(state): State<Arc<AppState>>) -> Json<Value> {
    let _ = state.transcript.stop().await;
    if !state.collector.running() {
        return Json(json!({"ok": true, "error": null}));
    }
    state.collector.stop().await;
    *state.live_url.write().await = None;
    *state.current_room_id.write().await = None;
    state
        .manager
        .broadcast(&json!({"type": "status", "data": {"monitoring": false}}))
        .await;
    Json(json!({"ok": true, "error": null}))
}

pub(crate) async fn get_status(State(state): State<Arc<AppState>>) -> Json<Value> {
    Json(status_json(&state).await)
}

pub(crate) async fn get_health(State(state): State<Arc<AppState>>) -> Json<Value> {
    let mut payload = state.collector.health().await;
    if let Some(object) = payload.as_object_mut() {
        object.insert(
            "last_error".to_string(),
            json!(state.last_error.read().await.clone()),
        );
    }
    Json(payload)
}

pub(crate) async fn open_login(State(state): State<Arc<AppState>>) -> Json<Value> {
    if state.collector.running() {
        return Json(json!({
            "ok": false,
            "error": "采集中，请先停止监听再打开登录窗口"
        }));
    }
    match state.collector.open_login().await {
        Ok(mut payload) => {
            if let Some(object) = payload.as_object_mut() {
                object.insert(
                    "last_error".to_string(),
                    json!(state.last_error.read().await.clone()),
                );
            }
            Json(json!({"ok": true, "health": payload}))
        }
        Err(error) => {
            *state.last_error.write().await = Some(error.clone());
            Json(json!({
                "ok": false,
                "error": format!("打开登录窗口失败：{error}")
            }))
        }
    }
}

pub(crate) async fn capture_diagnostics(State(state): State<Arc<AppState>>) -> Json<Value> {
    match state.collector.capture_diagnostics("manual").await {
        Ok(result) => Json(json!({
            "ok": true,
            "path": result.get("path").cloned().unwrap_or(Value::Null),
            "report": result.get("report").cloned().unwrap_or(Value::Null)
        })),
        Err(error) => Json(json!({
            "ok": false,
            "error": format!("保存诊断快照失败：{error}")
        })),
    }
}
