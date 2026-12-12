//! 报告生成、CSV 导出与本地文件下载路由。

use std::sync::Arc;

use axum::extract::{Path, State};
use axum::http::{header, HeaderValue, StatusCode};
use axum::response::Response;
use axum::Json;
use serde_json::{json, Value};

use super::{internal_error, unprocessable, ApiError};
use crate::models::{ExportRequest, ReportRequest};
use crate::state::AppState;

pub(crate) async fn create_report(
    State(state): State<Arc<AppState>>,
    Json(request): Json<ReportRequest>,
) -> Result<Json<Value>, ApiError> {
    if request.format != "markdown" && request.format != "html" {
        return Err(unprocessable("format"));
    }
    let comments = state.store.get_all().await;
    let actions = state.actions.all().map_err(internal_error)?;
    match state.reports.generate(&request.format, &comments, &actions) {
        Ok(path) => {
            let name = path
                .file_name()
                .map(|value| value.to_string_lossy().to_string())
                .unwrap_or_default();
            Ok(Json(json!({
                "ok": true,
                "path": path.to_string_lossy(),
                "download": format!("/api/download/{name}")
            })))
        }
        Err(error) => Ok(Json(json!({
            "ok": false,
            "error": format!("生成报告失败：{error}")
        }))),
    }
}

pub(crate) async fn export_data(
    State(state): State<Arc<AppState>>,
    Json(request): Json<ExportRequest>,
) -> Result<Json<Value>, ApiError> {
    if request.kind != "comments" && request.kind != "actions" {
        return Err(unprocessable("kind"));
    }
    let comments = state.store.get_all().await;
    let actions = state.actions.all().map_err(internal_error)?;
    match state.reports.export(&request.kind, &comments, &actions) {
        Ok(path) => {
            let name = path
                .file_name()
                .map(|value| value.to_string_lossy().to_string())
                .unwrap_or_default();
            Ok(Json(json!({
                "ok": true,
                "path": path.to_string_lossy(),
                "download": format!("/api/download/{name}")
            })))
        }
        Err(error) => Ok(Json(json!({
            "ok": false,
            "error": format!("导出失败：{error}")
        }))),
    }
}

pub(crate) async fn download(
    State(state): State<Arc<AppState>>,
    Path(filename): Path<String>,
) -> Result<Response, ApiError> {
    let Some(path) = state.reports.resolve(&filename) else {
        return Err((
            StatusCode::NOT_FOUND,
            Json(json!({"detail": "文件不存在"})),
        ));
    };
    let bytes = std::fs::read(&path).map_err(|error| internal_error(error.to_string()))?;
    let media_type = match path
        .extension()
        .map(|value| value.to_string_lossy().to_lowercase())
        .as_deref()
    {
        Some("md") => "text/markdown; charset=utf-8",
        Some("html") => "text/html; charset=utf-8",
        Some("csv") => "text/csv; charset=utf-8",
        _ => "application/octet-stream",
    };
    let mut response = Response::new(axum::body::Body::from(bytes));
    response
        .headers_mut()
        .insert(header::CONTENT_TYPE, HeaderValue::from_static(media_type));
    if let Ok(value) = HeaderValue::from_str(&format!(
        "attachment; filename=\"{}\"",
        path.file_name()
            .map(|item| item.to_string_lossy().to_string())
            .unwrap_or_default()
    )) {
        response
            .headers_mut()
            .insert(header::CONTENT_DISPOSITION, value);
    }
    Ok(response)
}
