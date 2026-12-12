//! 行动队列路由：标记、筛选与删除。

use std::sync::Arc;

use axum::extract::{Path, RawQuery, State};
use axum::Json;
use serde_json::{json, Value};

use super::{internal_error, parse_query, unprocessable, ApiError};
use crate::insights::analyze_insights;
use crate::models::ActionRequest;
use crate::state::AppState;
use crate::util::now_local;

pub(crate) async fn set_action(
    State(state): State<Arc<AppState>>,
    Json(request): Json<ActionRequest>,
) -> Result<Json<Value>, ApiError> {
    if request.target_type != "comment" && request.target_type != "insight" {
        return Err(unprocessable("target_type"));
    }
    if !["pending", "answered", "ignored", "important"].contains(&request.status.as_str()) {
        return Err(unprocessable("status"));
    }
    if request.target_type == "comment" {
        let Some(comment) = state.store.get_by_id(&request.target_id).await else {
            return Ok(Json(json!({"ok": false, "error": "评论不存在或已被清理"})));
        };
        let action = state
            .actions
            .set_status(
                "comment",
                &comment.id,
                &request.status,
                &comment.content,
                &comment.nickname,
                &comment.content,
                &[comment.id.clone()],
            )
            .map_err(internal_error)?;
        return Ok(Json(json!({"ok": true, "action": action})));
    }

    let comments = state.store.get_all().await;
    let analysis = analyze_insights(&comments, "all", now_local()).map_err(internal_error)?;
    let Some(insight) = analysis
        .insights
        .iter()
        .find(|item| item.id == request.target_id)
    else {
        return Ok(Json(json!({
            "ok": false,
            "error": "洞察不存在或已失效，请刷新洞察后重试"
        })));
    };
    let source_ids: Vec<String> = insight.sources.iter().map(|item| item.id.clone()).collect();
    let action = state
        .actions
        .set_status(
            "insight",
            &insight.id,
            &request.status,
            &insight.title,
            "",
            &insight.title,
            &source_ids,
        )
        .map_err(internal_error)?;
    Ok(Json(json!({"ok": true, "action": action})))
}

pub(crate) async fn list_actions(
    State(state): State<Arc<AppState>>,
    RawQuery(raw): RawQuery,
) -> Result<Json<Value>, ApiError> {
    let map = parse_query(raw.as_deref());
    let value = |key: &str| map.get(key).cloned().filter(|item| !item.is_empty());
    let target_type = map.get("target_type").cloned();
    if let Some(target_type) = target_type.as_deref() {
        if target_type != "comment" && target_type != "insight" {
            return Err(unprocessable("target_type"));
        }
    }
    let status = map.get("status").cloned();
    if let Some(status) = status.as_deref() {
        if !["pending", "answered", "ignored", "important"].contains(&status) {
            return Err(unprocessable("status"));
        }
    }
    let actions = state
        .actions
        .list(
            target_type.as_deref(),
            status.as_deref(),
            value("nickname").as_deref(),
            value("keyword").as_deref(),
        )
        .map_err(internal_error)?;
    let counts = state.actions.counts().map_err(internal_error)?;
    Ok(Json(json!({"actions": actions, "counts": counts})))
}

pub(crate) async fn delete_action(
    State(state): State<Arc<AppState>>,
    Path((target_type, target_id)): Path<(String, String)>,
) -> Result<Json<Value>, ApiError> {
    if target_type != "comment" && target_type != "insight" {
        return Err(unprocessable("target_type"));
    }
    let removed = state
        .actions
        .remove(&target_type, &target_id)
        .map_err(internal_error)?;
    Ok(Json(json!({"ok": true, "removed": removed})))
}
