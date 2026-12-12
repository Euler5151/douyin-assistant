//! 弹幕容器等待、页面回调事件与评论批处理。

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};

use chromiumoxide::cdp::js_protocol::runtime::EventBindingCalled;
use chromiumoxide::page::Page;
use futures_util::StreamExt;
use serde_json::{json, Value};
use tokio::sync::Mutex;
use tokio::task::JoinHandle;
use tracing::warn;

use super::browser::call_params;
use super::cdp::Inner;
use super::scripts::{EXTRACT_JS, OBSERVER_JS};
use crate::config;
use crate::models::{Comment, PageComment};
use crate::util::{md5_hex, now_local_iso};

/// 轮询等待候选选择器命中，安装 MutationObserver 与提取函数。
pub(crate) async fn wait_for_chat_container(page: &Page) -> Result<Option<String>, String> {
    let deadline = Instant::now() + Duration::from_secs(20);
    loop {
        let candidates = json!(config::CHAT_CONTAINER_SELECTORS);
        let hit = page
            .evaluate_function(call_params(
                "(candidates) => { for (const sel of candidates) { if (document.querySelector(sel)) return sel; } return null; }",
                &[candidates.clone()],
            ))
            .await
            .ok()
            .and_then(|result| result.into_value::<Option<String>>().ok())
            .flatten();
        if let Some(selector) = hit {
            let installed = page
                .evaluate_function(call_params(OBSERVER_JS, &[candidates]))
                .await
                .ok()
                .and_then(|result| result.into_value::<Option<String>>().ok())
                .flatten()
                .unwrap_or_default();
            if installed != "no-container" {
                let payload = json!({
                    "src": EXTRACT_JS.trim(),
                    "selectors": config::CHAT_ITEM_SELECTORS
                });
                let _ = page
                    .evaluate_function(call_params(
                        "(payload) => { const fn = new Function('return (' + payload.src + ')')(); window.__extractChatItems = () => fn(payload.selectors); }",
                        &[payload],
                    ))
                    .await;
                return Ok(Some(selector));
            }
        }
        if Instant::now() >= deadline {
            return Ok(None);
        }
        tokio::time::sleep(Duration::from_secs(1)).await;
    }
}

/// 注册 CDP binding 监听：评论载荷入队，音频分片转发到接收端。
pub(crate) fn spawn_binding_listener(page: Page, inner: Arc<Mutex<Inner>>) -> JoinHandle<()> {
    tokio::spawn(async move {
        let mut listener = match page.event_listener::<EventBindingCalled>().await {
            Ok(listener) => listener,
            Err(error) => {
                warn!("注册页面回调监听失败：{}", error);
                return;
            }
        };
        while let Some(event) = listener.next().await {
            if event.name == "__onNewComments" {
                let mut guard = inner.lock().await;
                handle_comment_payload(&mut guard, &event.payload);
            } else if event.name == "__onAudioChunk" {
                let guard = inner.lock().await;
                if guard.audio_active {
                    if let Some(sink) = guard.audio_sink.as_ref() {
                        if let Ok(value) = serde_json::from_str::<Value>(&event.payload) {
                            let _ = sink.send(value);
                        }
                    }
                }
            }
        }
    })
}

/// 解析页面评论载荷，去重并写入待 flush 队列。
pub(crate) fn handle_comment_payload(inner: &mut Inner, payload: &str) {
    let items: Vec<PageComment> = match serde_json::from_str(payload) {
        Ok(items) => items,
        Err(_) => {
            warn!("页面评论回调 JSON 解析失败");
            return;
        }
    };
    let now = now_local_iso();
    for item in items {
        let nickname = item.nickname.trim().to_string();
        let content = item.content.trim().to_string();
        if content.is_empty() {
            continue;
        }
        let key = md5_hex(&format!("{nickname}|{content}"));
        if !inner.seen_keys.insert(key.clone()) {
            continue;
        }
        inner.pending.push(Comment {
            id: key,
            nickname,
            content,
            timestamp: now.clone(),
        });
    }
}

/// 定期把队列中的新评论批量回调，避免逐条 WebSocket 洪泛。
pub(crate) fn spawn_flush(inner: Arc<Mutex<Inner>>, running: Arc<AtomicBool>) -> JoinHandle<()> {
    tokio::spawn(async move {
        loop {
            tokio::time::sleep(Duration::from_millis(config::FLUSH_INTERVAL_MS)).await;
            if !running.load(Ordering::SeqCst) {
                return;
            }
            let (batch, sink) = {
                let mut guard = inner.lock().await;
                if guard.pending.is_empty() {
                    continue;
                }
                (std::mem::take(&mut guard.pending), guard.comment_sink.clone())
            };
            if let Some(sink) = sink {
                if sink.send(batch).is_err() {
                    warn!("评论批次回调失败：接收端已关闭");
                }
            }
        }
    })
}
