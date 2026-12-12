//! 评论读取、本地查询与规则洞察路由。

use std::sync::Arc;

use axum::extract::{RawQuery, State};
use axum::Json;
use serde_json::{json, Value};

use super::{
    internal_error, parse_filters, parse_limit, parse_window, ApiError,
};
use crate::insights::analyze_insights;
use crate::query::{to_comments, SearchParams};
use crate::state::{attach_action_status, AppState};
use crate::util::now_local;

pub(crate) async fn get_comments(
    State(state): State<Arc<AppState>>,
    RawQuery(raw): RawQuery,
) -> Result<Json<Value>, ApiError> {
    let limit = parse_limit(raw.as_deref(), 200, 2000)?;
    let comments = state.store.get_recent(limit).await;
    Ok(Json(json!({
        "total": state.store.count().await,
        "comments": comments
    })))
}

pub(crate) async fn query_comments(
    State(state): State<Arc<AppState>>,
    RawQuery(raw): RawQuery,
) -> Result<Json<Value>, ApiError> {
    let filters = parse_filters(raw.as_deref(), 100, 1000)?;
    let params = SearchParams {
        q: filters.q,
        nickname: filters.nickname,
        start_epoch: filters.start_epoch,
        end_epoch: filters.end_epoch,
        intent: filters.intent,
        room_id: filters.room_id,
        limit: filters.limit,
        offset: filters.offset,
    };
    let (items, total) = state
        .search
        .search(&params)
        .map_err(|error| internal_error(format!("查询失败：{error}")))?;
    Ok(Json(json!({"total": total, "comments": items})))
}

pub(crate) async fn query_insights(
    State(state): State<Arc<AppState>>,
    RawQuery(raw): RawQuery,
) -> Result<Json<Value>, ApiError> {
    let filters = parse_filters(raw.as_deref(), 5000, 5000)?;
    let params = SearchParams {
        q: filters.q,
        nickname: filters.nickname,
        start_epoch: filters.start_epoch,
        end_epoch: filters.end_epoch,
        intent: filters.intent,
        room_id: filters.room_id,
        limit: 5000,
        offset: 0,
    };
    let (items, total) = state
        .search
        .search(&params)
        .map_err(|error| internal_error(format!("查询失败：{error}")))?;
    let analysis =
        analyze_insights(&to_comments(&items), "all", now_local()).map_err(internal_error)?;
    Ok(Json(json!({
        "total": total,
        "truncated": total > items.len(),
        "window": analysis.window,
        "insights": analysis.insights
    })))
}

pub(crate) async fn get_insights(
    State(state): State<Arc<AppState>>,
    RawQuery(raw): RawQuery,
) -> Result<Json<Value>, ApiError> {
    let window = parse_window(raw.as_deref())?;
    let comments = state.store.get_all().await;
    let analysis = analyze_insights(&comments, &window, now_local()).map_err(internal_error)?;
    let actions = state
        .actions
        .all()
        .map_err(|error| internal_error(format!("读取行动队列失败：{error}")))?;
    let counts = state
        .actions
        .counts()
        .map_err(|error| internal_error(format!("读取行动计数失败：{error}")))?;
    let mut payload = serde_json::to_value(&analysis)
        .map_err(|error| internal_error(format!("序列化洞察失败：{error}")))?;
    if let Some(insights) = payload.get_mut("insights") {
        attach_action_status(insights, &actions);
    }
    if let Some(object) = payload.as_object_mut() {
        object.insert(
            "counts".to_string(),
            serde_json::to_value(counts)
                .map_err(|error| internal_error(format!("序列化行动计数失败：{error}")))?,
        );
    }
    Ok(Json(payload))
}
