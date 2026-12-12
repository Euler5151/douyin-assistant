//! 采集器测试替身：不启动真实浏览器，可注入失败与健康状态。

use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::Mutex;

use async_trait::async_trait;
use serde_json::{json, Value};

use super::{AudioSink, CollectorControl, CommentSink};
use crate::models::Comment;

/// DouyinCollector 替身。
pub struct FakeCollector {
    running: AtomicBool,
    start_calls: Mutex<Vec<String>>,
    stop_calls: AtomicUsize,
    fail_error: Mutex<Option<String>>,
    selector: Mutex<String>,
    health_state: Mutex<Value>,
    login_calls: AtomicUsize,
    login_error: Mutex<Option<String>>,
    diagnostics_calls: Mutex<Vec<String>>,
    diagnostics_error: Mutex<Option<String>>,
    audio_start_calls: AtomicUsize,
    audio_stop_calls: AtomicUsize,
    audio_error: Mutex<Option<String>>,
    comment_sink: Mutex<Option<CommentSink>>,
    audio_sink: Mutex<Option<AudioSink>>,
}

impl Default for FakeCollector {
    fn default() -> Self {
        Self::new()
    }
}

impl FakeCollector {
    pub fn new() -> Self {
        Self {
            running: AtomicBool::new(false),
            start_calls: Mutex::new(Vec::new()),
            stop_calls: AtomicUsize::new(0),
            fail_error: Mutex::new(None),
            selector: Mutex::new(
                "[class*='webcast-chatroom'] [class*='chat-list']".to_string(),
            ),
            health_state: Mutex::new(json!({
                "browser_open": false,
                "monitoring": false,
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
                "diagnostics_path": null,
                "checked_at": null,
                "error": null
            })),
            login_calls: AtomicUsize::new(0),
            login_error: Mutex::new(None),
            diagnostics_calls: Mutex::new(Vec::new()),
            diagnostics_error: Mutex::new(None),
            audio_start_calls: AtomicUsize::new(0),
            audio_stop_calls: AtomicUsize::new(0),
            audio_error: Mutex::new(None),
            comment_sink: Mutex::new(None),
            audio_sink: Mutex::new(None),
        }
    }

    pub fn set_fail_error(&self, message: Option<&str>) {
        *self.fail_error.lock().expect("失败注入") = message.map(str::to_string);
    }

    pub fn set_login_error(&self, message: Option<&str>) {
        *self.login_error.lock().expect("登录失败注入") = message.map(str::to_string);
    }

    pub fn set_diagnostics_error(&self, message: Option<&str>) {
        *self.diagnostics_error.lock().expect("诊断失败注入") = message.map(str::to_string);
    }

    pub fn set_audio_error(&self, message: Option<&str>) {
        *self.audio_error.lock().expect("音频失败注入") = message.map(str::to_string);
    }

    pub fn start_calls(&self) -> Vec<String> {
        self.start_calls.lock().expect("启动记录").clone()
    }

    pub fn stop_calls(&self) -> usize {
        self.stop_calls.load(Ordering::SeqCst)
    }

    pub fn login_calls(&self) -> usize {
        self.login_calls.load(Ordering::SeqCst)
    }

    pub fn diagnostics_calls(&self) -> Vec<String> {
        self.diagnostics_calls.lock().expect("诊断记录").clone()
    }

    pub fn audio_start_calls(&self) -> usize {
        self.audio_start_calls.load(Ordering::SeqCst)
    }

    pub fn audio_stop_calls(&self) -> usize {
        self.audio_stop_calls.load(Ordering::SeqCst)
    }

    /// 测试中模拟采集器推送一批评论。
    pub fn emit_comments(&self, comments: Vec<Comment>) {
        if let Some(sink) = self.comment_sink.lock().expect("评论接收端").as_ref() {
            let _ = sink.send(comments);
        }
    }

    /// 测试中模拟页面音频分片。
    pub fn emit_audio(&self, payload: Value) {
        if let Some(sink) = self.audio_sink.lock().expect("音频接收端").as_ref() {
            let _ = sink.send(payload);
        }
    }

    pub fn set_health(&self, value: Value) {
        *self.health_state.lock().expect("健康状态") = value;
    }
}

#[async_trait]
impl CollectorControl for FakeCollector {
    fn running(&self) -> bool {
        self.running.load(Ordering::SeqCst)
    }

    async fn start(&self, live_url: &str, sink: CommentSink) -> Result<String, String> {
        self.start_calls
            .lock()
            .expect("启动记录")
            .push(live_url.to_string());
        if let Some(error) = self.fail_error.lock().expect("失败注入").clone() {
            return Err(error);
        }
        *self.comment_sink.lock().expect("评论接收端") = Some(sink);
        self.running.store(true, Ordering::SeqCst);
        let selector = self.selector.lock().expect("选择器").clone();
        let mut health = self.health_state.lock().expect("健康状态");
        health["browser_open"] = json!(true);
        health["page"] = json!({"title": "抖音直播", "url": live_url});
        health["selectors"]["container_selector"] = json!(selector);
        Ok(selector)
    }

    async fn stop(&self) {
        self.stop_calls.fetch_add(1, Ordering::SeqCst);
        self.running.store(false, Ordering::SeqCst);
        let mut health = self.health_state.lock().expect("健康状态");
        health["browser_open"] = json!(false);
        health["page"] = json!({"title": null, "url": null});
    }

    async fn health(&self) -> Value {
        let mut value = self.health_state.lock().expect("健康状态").clone();
        value["monitoring"] = json!(self.running());
        value
    }

    async fn open_login(&self) -> Result<Value, String> {
        self.login_calls.fetch_add(1, Ordering::SeqCst);
        if let Some(error) = self.login_error.lock().expect("登录失败注入").clone() {
            return Err(error);
        }
        {
            let mut health = self.health_state.lock().expect("健康状态");
            health["browser_open"] = json!(true);
            health["page"] = json!({"title": "抖音", "url": "https://www.douyin.com/"});
        }
        Ok(self.health().await)
    }

    async fn capture_diagnostics(&self, reason: &str) -> Result<Value, String> {
        self.diagnostics_calls
            .lock()
            .expect("诊断记录")
            .push(reason.to_string());
        if let Some(error) = self
            .diagnostics_error
            .lock()
            .expect("诊断失败注入")
            .clone()
        {
            return Err(error);
        }
        Ok(json!({
            "path": "data/diagnostics/demo/report.json",
            "report": {"reason": reason}
        }))
    }

    async fn start_audio_capture(&self, sink: AudioSink) -> Result<Value, String> {
        self.audio_start_calls.fetch_add(1, Ordering::SeqCst);
        if let Some(error) = self.audio_error.lock().expect("音频失败注入").clone() {
            return Err(error);
        }
        *self.audio_sink.lock().expect("音频接收端") = Some(sink);
        Ok(json!({"ok": true, "sampleRate": 16000}))
    }

    async fn stop_audio_capture(&self) {
        self.audio_stop_calls.fetch_add(1, Ordering::SeqCst);
        *self.audio_sink.lock().expect("音频接收端") = None;
    }
}
