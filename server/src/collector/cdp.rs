//! 基于 CDP 的抖音直播间采集器生命周期。
//!
//! 浏览器启动、评论回调、健康诊断与音频采集分别位于 browser/comments/
//! health/audio 子模块；本模块只保留采集器状态与启动、停止编排。

use std::collections::HashSet;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::Duration;

use async_trait::async_trait;
use chromiumoxide::browser::Browser;
use chromiumoxide::page::Page;
use tokio::sync::Mutex;
use tokio::task::JoinHandle;
use tracing::{info, warn};

use super::{
    audio, browser, comments, health, AudioSink, CollectorControl, CommentSink,
};
use crate::config::{self, Config};
use crate::models::Comment;

pub(crate) struct Inner {
    pub(crate) browser: Option<Browser>,
    pub(crate) page: Option<Page>,
    pub(crate) handler_task: Option<JoinHandle<()>>,
    pub(crate) binding_task: Option<JoinHandle<()>>,
    pub(crate) flush_task: Option<JoinHandle<()>>,
    pub(crate) comment_sink: Option<CommentSink>,
    pub(crate) audio_sink: Option<AudioSink>,
    pub(crate) audio_active: bool,
    pub(crate) seen_keys: HashSet<String>,
    pub(crate) pending: Vec<Comment>,
    pub(crate) last_diagnostics_path: Option<String>,
}

/// 管理浏览器生命周期与弹幕采集。
pub struct DouyinCollector {
    pub(crate) config: Arc<Config>,
    pub(crate) inner: Arc<Mutex<Inner>>,
    pub(crate) running: Arc<AtomicBool>,
}

impl DouyinCollector {
    pub fn new(config: Arc<Config>) -> Self {
        Self {
            config,
            inner: Arc::new(Mutex::new(Inner {
                browser: None,
                page: None,
                handler_task: None,
                binding_task: None,
                flush_task: None,
                comment_sink: None,
                audio_sink: None,
                audio_active: false,
                seen_keys: HashSet::new(),
                pending: Vec::new(),
                last_diagnostics_path: None,
            })),
            running: Arc::new(AtomicBool::new(false)),
        }
    }

    pub(crate) async fn current_page(&self) -> Option<Page> {
        self.inner.lock().await.page.clone()
    }
}

#[async_trait]
impl CollectorControl for DouyinCollector {
    fn running(&self) -> bool {
        self.running.load(Ordering::SeqCst)
    }

    async fn start(&self, live_url: &str, sink: CommentSink) -> Result<String, String> {
        if self.running() {
            return Err("采集器已在运行中".to_string());
        }
        let page = match browser::ensure_browser(&self.inner, &self.config).await {
            Ok(page) => page,
            Err(error) => {
                self.stop().await;
                return Err(error);
            }
        };
        info!("打开直播间：{}", live_url);
        let started = async {
            tokio::time::timeout(Duration::from_secs(30), page.goto(live_url))
                .await
                .map_err(|_| "打开直播间超时".to_string())?
                .map_err(|error| format!("打开直播间失败：{error}"))?;
            browser::hide_login_masks(&page).await?;
            match comments::wait_for_chat_container(&page).await? {
                Some(selector) => Ok(selector),
                None => {
                    let diagnostics_path = health::capture_diagnostics(
                        self,
                        "container_not_found",
                    )
                    .await
                    .ok()
                    .and_then(|value| {
                        value
                            .get("path")
                            .and_then(serde_json::Value::as_str)
                            .map(str::to_string)
                    });
                    let mut message = "未找到弹幕列表容器：页面可能未加载完成、直播间不存在、未登录，或抖音页面结构已变更。请确认直播间地址有效；若直播间正常但一直失败，请打开页面健康面板保存诊断快照后重新校准选择器。".to_string();
                    if let Some(path) = diagnostics_path {
                        message.push_str(&format!(" 诊断快照已保存：{path}"));
                    }
                    Err(message)
                }
            }
        }
        .await;

        match started {
            Ok(selector) => {
                self.running.store(true, Ordering::SeqCst);
                let flush = comments::spawn_flush(self.inner.clone(), self.running.clone());
                {
                    let mut inner = self.inner.lock().await;
                    inner.comment_sink = Some(sink);
                    inner.flush_task = Some(flush);
                }
                info!("采集已启动，容器选择器：{}", selector);
                Ok(selector)
            }
            Err(error) => {
                self.stop().await;
                if error.starts_with("未找到弹幕列表容器") {
                    Err(error)
                } else {
                    Err(format!("启动采集失败：{error}"))
                }
            }
        }
    }

    async fn stop(&self) {
        self.running.store(false, Ordering::SeqCst);
        let (browser, handler_task, binding_task, flush_task) = {
            let mut inner = self.inner.lock().await;
            inner.audio_active = false;
            inner.audio_sink = None;
            inner.comment_sink = None;
            (
                inner.browser.take(),
                inner.handler_task.take(),
                inner.binding_task.take(),
                inner.flush_task.take(),
            )
        };
        if let Some(task) = binding_task {
            task.abort();
        }
        if let Some(task) = flush_task {
            task.abort();
        }
        if let Some(mut browser) = browser {
            if let Err(error) = browser.close().await {
                warn!("关闭浏览器资源异常：{}", error);
            }
        }
        if let Some(task) = handler_task {
            task.abort();
        }
        {
            let mut inner = self.inner.lock().await;
            inner.page = None;
        }
        info!("采集已停止，浏览器已关闭");
    }

    async fn health(&self) -> serde_json::Value {
        health::health(self).await
    }

    async fn open_login(&self) -> Result<serde_json::Value, String> {
        if self.running() {
            return Err("采集中，请先停止监听再打开登录窗口".to_string());
        }
        let page = browser::ensure_browser(&self.inner, &self.config).await?;
        info!("打开登录窗口：{}", config::LOGIN_URL);
        tokio::time::timeout(Duration::from_secs(30), page.goto(config::LOGIN_URL))
            .await
            .map_err(|_| "打开登录窗口超时".to_string())?
            .map_err(|error| format!("打开登录窗口失败：{error}"))?;
        if let Err(error) = page.bring_to_front().await {
            warn!("置前登录窗口失败：{}", error);
        }
        Ok(health::health(self).await)
    }

    async fn capture_diagnostics(&self, reason: &str) -> Result<serde_json::Value, String> {
        health::capture_diagnostics(self, reason).await
    }

    async fn start_audio_capture(&self, sink: AudioSink) -> Result<serde_json::Value, String> {
        audio::start_audio_capture(self, sink).await
    }

    async fn stop_audio_capture(&self) {
        audio::stop_audio_capture(self).await;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::Value;

    use crate::collector::comments::handle_comment_payload;
    use crate::util::md5_hex;

    fn empty_inner() -> Inner {
        Inner {
            browser: None,
            page: None,
            handler_task: None,
            binding_task: None,
            flush_task: None,
            comment_sink: None,
            audio_sink: None,
            audio_active: false,
            seen_keys: HashSet::new(),
            pending: Vec::new(),
            last_diagnostics_path: None,
        }
    }

    #[test]
    fn comment_payload_deduplicates_and_fills_timestamp() {
        let mut inner = empty_inner();
        let payload = r#"[
            {"nickname":"小明","content":"666"},
            {"nickname":"小明","content":"666"},
            {"nickname":"","content":"   "}
        ]"#;
        handle_comment_payload(&mut inner, payload);
        assert_eq!(inner.pending.len(), 1);
        assert_eq!(inner.pending[0].nickname, "小明");
        assert_eq!(inner.pending[0].content, "666");
        assert_eq!(inner.pending[0].id, md5_hex("小明|666"));
        assert!(!inner.pending[0].timestamp.is_empty());

        handle_comment_payload(&mut inner, payload);
        assert_eq!(inner.pending.len(), 1);

        handle_comment_payload(&mut inner, r#"[{"nickname":"小红","content":"666"}]"#);
        assert_eq!(inner.pending.len(), 2);
        assert_ne!(inner.pending[0].id, inner.pending[1].id);
        assert_eq!(inner.seen_keys.len(), 2);
    }

    #[test]
    fn malformed_payload_is_ignored() {
        let mut inner = empty_inner();
        handle_comment_payload(&mut inner, "not-json");
        assert!(inner.pending.is_empty());
    }

    #[tokio::test]
    async fn empty_health_has_full_shape() {
        let dir = tempfile::tempdir().expect("临时目录");
        let config = Arc::new(Config::load(dir.path()));
        let collector = DouyinCollector::new(config);
        let health = collector.health().await;
        assert_eq!(health["browser_open"], false);
        assert_eq!(health["monitoring"], false);
        assert_eq!(health["login"]["logged_in"], Value::Null);
        assert_eq!(health["page"]["title"], Value::Null);
        assert_eq!(health["live_status"], "unknown");
        assert_eq!(health["selectors"]["item_count"], 0);
        assert_eq!(health["error"], Value::Null);
        assert!(health["checked_at"]
            .as_str()
            .unwrap_or_default()
            .len()
            > 10);
    }
}
