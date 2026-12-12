//! Axum 应用装配与启动入口。

use std::sync::Arc;
use std::time::Duration;

use axum::extract::Request;
use axum::http::{header, HeaderValue};
use axum::middleware::{self, Next};
use axum::response::Response;
use axum::Router;
use tokio::net::TcpListener;
use tower_http::services::ServeDir;
use tracing::info;

use crate::collector::cdp::DouyinCollector;
use crate::config::Config;
use crate::state::AppState;

/// 为静态文本响应补充 UTF-8 字符集，避免浏览器与客户端按 Latin-1 解码。
async fn static_charset(request: Request, next: Next) -> Response {
    let mut response = next.run(request).await;
    let content_type = response
        .headers()
        .get(header::CONTENT_TYPE)
        .and_then(|value| value.to_str().ok())
        .map(str::to_string);
    if let Some(content_type) = content_type {
        let needs_charset = (content_type.starts_with("text/")
            || content_type == "application/javascript")
            && !content_type.contains("charset");
        if needs_charset {
            if let Ok(value) =
                HeaderValue::from_str(&format!("{content_type}; charset=utf-8"))
            {
                response
                    .headers_mut()
                    .insert(header::CONTENT_TYPE, value);
            }
        }
    }
    response
}

/// 构建路由：API 在前，静态前端挂在最后。
pub fn build_router(state: Arc<AppState>) -> Router {
    let api = crate::api::router().with_state(state.clone());
    let static_dir = state.config.base_dir.join("web");
    let static_router = Router::new()
        .fallback_service(ServeDir::new(static_dir).append_index_html_on_directories(true))
        .layer(middleware::from_fn(static_charset));
    api.fallback_service(static_router)
}

/// 启动 HTTP 服务，默认延迟打开浏览器。
pub async fn serve(
    config: Config,
    host: &str,
    port: u16,
    no_open: bool,
) -> Result<(), String> {
    let config = Arc::new(config);
    let collector = Arc::new(DouyinCollector::new(config.clone()));
    let state = AppState::new(config.clone(), collector.clone()).await?;
    let app = build_router(state.clone());
    let listener = TcpListener::bind((host, port))
        .await
        .map_err(|error| format!("监听端口失败：{error}"))?;
    let url = format!("http://{host}:{port}");
    info!("服务启动：{}", url);
    if !no_open {
        let target = url.clone();
        tokio::spawn(async move {
            tokio::time::sleep(Duration::from_millis(1500)).await;
            let _ = open::that(target);
        });
    }
    axum::serve(listener, app)
        .with_graceful_shutdown(shutdown_signal())
        .await
        .map_err(|error| format!("服务运行失败：{error}"))?;
    if state.collector.running() {
        state.collector.stop().await;
    }
    Ok(())
}

async fn shutdown_signal() {
    let _ = tokio::signal::ctrl_c().await;
}
