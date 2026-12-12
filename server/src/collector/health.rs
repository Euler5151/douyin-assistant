//! 采集健康状态、页面诊断与快照保存。

use std::sync::atomic::Ordering;

use serde_json::{json, Value};

use super::browser::call_params;
use super::cdp::DouyinCollector;
use super::scripts::PAGE_STATE_JS;
use crate::config;
use crate::util::{file_stamp, now_local_iso};

/// 页面诊断脚本需要的选择器与提示文案。
pub(crate) fn page_state_params() -> Value {
    json!({
        "containerSelectors": config::CHAT_CONTAINER_SELECTORS,
        "itemSelectors": config::CHAT_ITEM_SELECTORS,
        "loginHints": config::LOGIN_HINT_TEXTS,
        "avatarSelectors": config::LOGIN_AVATAR_SELECTORS,
        "unavailableHints": config::LIVE_UNAVAILABLE_TEXTS,
    })
}

/// 浏览器未打开或页面读取失败时的健康状态。
pub(crate) fn empty_health(
    running: bool,
    error: Option<String>,
    browser_open: bool,
    diagnostics_path: Option<String>,
) -> Value {
    json!({
        "browser_open": browser_open,
        "monitoring": running,
        "login": {"logged_in": null, "hint": null},
        "page": {"title": null, "url": null},
        "live_status": "unknown",
        "unavailable_hint": null,
        "selectors": {
            "container_selector": null,
            "item_selector": null,
            "item_count": 0,
            "container_candidates": [],
            "item_candidates": []
        },
        "diagnostics_path": diagnostics_path,
        "checked_at": now_local_iso(),
        "error": error
    })
}

/// 把页面诊断结果整理为 API 健康状态。
pub(crate) fn format_health(
    state: &Value,
    running: bool,
    diagnostics_path: Option<String>,
) -> Value {
    let login = state
        .get("login")
        .cloned()
        .unwrap_or_else(|| json!({"logged_in": null, "hint": null}));
    let page = json!({
        "title": state.get("title").cloned().unwrap_or(Value::Null),
        "url": state.get("url").cloned().unwrap_or(Value::Null)
    });
    let selectors = json!({
        "container_selector": state.get("container_selector").cloned().unwrap_or(Value::Null),
        "item_selector": state.get("item_selector").cloned().unwrap_or(Value::Null),
        "item_count": state.get("item_count").cloned().unwrap_or_else(|| json!(0)),
        "container_candidates": state.get("container_candidates").cloned().unwrap_or_else(|| json!([])),
        "item_candidates": state.get("item_candidates").cloned().unwrap_or_else(|| json!([]))
    });
    json!({
        "browser_open": true,
        "monitoring": running,
        "login": login,
        "page": page,
        "live_status": state.get("live_status").cloned().unwrap_or_else(|| json!("unknown")),
        "unavailable_hint": state.get("unavailable_hint").cloned().unwrap_or(Value::Null),
        "selectors": selectors,
        "diagnostics_path": diagnostics_path,
        "checked_at": now_local_iso(),
        "error": null
    })
}

/// 读取当前页面健康状态；不读取 Cookie 或任何登录凭证。
pub(crate) async fn health(collector: &DouyinCollector) -> Value {
    let (page, diagnostics_path) = {
        let inner = collector.inner.lock().await;
        (inner.page.clone(), inner.last_diagnostics_path.clone())
    };
    let running = collector.running.load(Ordering::SeqCst);
    let Some(page) = page else {
        return empty_health(running, None, false, diagnostics_path);
    };
    let params = page_state_params();
    match page
        .evaluate_function(call_params(PAGE_STATE_JS, &[params]))
        .await
    {
        Ok(result) => match result.into_value::<Value>() {
            Ok(state) => format_health(&state, running, diagnostics_path),
            Err(error) => {
                empty_health(running, Some(error.to_string()), true, diagnostics_path)
            }
        },
        Err(error) => empty_health(running, Some(error.to_string()), true, diagnostics_path),
    }
}

/// 保存当前页面 DOM 快照与选择器命中结果，供离线校准。
pub(crate) async fn capture_diagnostics(
    collector: &DouyinCollector,
    reason: &str,
) -> Result<Value, String> {
    let page = collector
        .current_page()
        .await
        .ok_or_else(|| "浏览器未打开，无法保存诊断快照".to_string())?;
    let params = page_state_params();
    let state = page
        .evaluate_function(call_params(PAGE_STATE_JS, &[params]))
        .await
        .map_err(|error| error.to_string())?
        .into_value::<Value>()
        .map_err(|error| error.to_string())?;
    let html = page.content().await.map_err(|error| error.to_string())?;
    let folder = collector
        .config
        .diagnostics_dir
        .join(format!("diagnostic-{}", file_stamp()));
    std::fs::create_dir_all(&folder).map_err(|error| error.to_string())?;
    std::fs::write(folder.join("page.html"), html.as_bytes())
        .map_err(|error| error.to_string())?;
    let report = json!({
        "captured_at": now_local_iso(),
        "reason": reason,
        "url": state.get("url").cloned().unwrap_or(Value::Null),
        "title": state.get("title").cloned().unwrap_or(Value::Null),
        "login": state.get("login").cloned().unwrap_or(Value::Null),
        "live_status": state.get("live_status").cloned().unwrap_or(Value::Null),
        "unavailable_hint": state.get("unavailable_hint").cloned().unwrap_or(Value::Null),
        "container_candidates": state.get("container_candidates").cloned().unwrap_or_else(|| json!([])),
        "item_candidates": state.get("item_candidates").cloned().unwrap_or_else(|| json!([])),
        "container_selector": state.get("container_selector").cloned().unwrap_or(Value::Null),
        "item_selector": state.get("item_selector").cloned().unwrap_or(Value::Null),
        "item_count": state.get("item_count").cloned().unwrap_or_else(|| json!(0)),
        "chat_text_sample": state.get("chat_text_sample").cloned().unwrap_or_else(|| json!(""))
    });
    let report_path = folder.join("report.json");
    std::fs::write(
        &report_path,
        serde_json::to_string_pretty(&report)
            .map_err(|error| error.to_string())?
            .as_bytes(),
    )
    .map_err(|error| error.to_string())?;
    let path = report_path.to_string_lossy().to_string();
    collector.inner.lock().await.last_diagnostics_path = Some(path.clone());
    tracing::info!("诊断快照已保存：{}（原因：{}）", path, reason);
    Ok(json!({"path": path, "report": report}))
}
