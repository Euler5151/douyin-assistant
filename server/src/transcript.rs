//! 主播语音转写：音频分片识别、文本存储与状态管理。
//!
//! 音频只在内存与 DashScope 请求体中存在，不落盘；本地只保存转写文本。

use std::path::{Path, PathBuf};
use std::sync::Arc;

use serde_json::{json, Value};
use tokio::sync::mpsc::unbounded_channel;
use tokio::sync::Mutex;
use tokio::task::JoinHandle;
use tracing::warn;

use crate::asr::QwenAsr;
use crate::collector::CollectorControl;
use crate::config;
use crate::connection::ConnectionManager;
use crate::jsonl::load_jsonl;
use crate::models::TranscriptSegment;
use crate::util::{md5_prefix, now_local_iso};

/// 转写文本的内存列表 + JSONL 追加存储。
pub struct TranscriptStore {
    segments: Mutex<Vec<TranscriptSegment>>,
    write_lock: Mutex<()>,
    file_path: PathBuf,
}

impl TranscriptStore {
    pub fn new(file_path: PathBuf) -> Self {
        if let Some(parent) = file_path.parent() {
            let _ = std::fs::create_dir_all(parent);
        }
        Self {
            segments: Mutex::new(Vec::new()),
            write_lock: Mutex::new(()),
            file_path,
        }
    }

    pub fn file_path(&self) -> &Path {
        &self.file_path
    }

    pub async fn add(&self, segment: TranscriptSegment) {
        let _write_guard = self.write_lock.lock().await;
        self.segments.lock().await.push(segment.clone());
        match tokio::fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(&self.file_path)
            .await
        {
            Ok(mut file) => {
                use tokio::io::AsyncWriteExt;
                if let Ok(line) = serde_json::to_string(&segment) {
                    if let Err(error) = file.write_all(format!("{line}\n").as_bytes()).await {
                        warn!("转写落盘失败：{}", error);
                    }
                }
            }
            Err(error) => warn!("转写落盘失败：{}", error),
        }
    }

    /// 启动时恢复历史转写：只写内存，不重复落盘。
    pub async fn restore(&self, segments: Vec<TranscriptSegment>) {
        self.segments.lock().await.extend(segments);
    }

    pub async fn get_recent(&self, n: usize) -> Vec<TranscriptSegment> {
        let guard = self.segments.lock().await;
        let start = guard.len().saturating_sub(n);
        guard[start..].to_vec()
    }

    pub async fn get_all(&self) -> Vec<TranscriptSegment> {
        self.segments.lock().await.clone()
    }

    pub async fn count(&self) -> usize {
        self.segments.lock().await.len()
    }
}

/// 启动时从 JSONL 恢复转写文本。
pub fn load_transcript_history(file_path: &Path) -> Vec<TranscriptSegment> {
    load_jsonl(file_path, "转写")
}

struct TranscriptInner {
    state: String,
    last_error: Option<String>,
    started_at: Option<String>,
    updated_at: String,
}

/// 管理主播音频识别生命周期与状态。
pub struct TranscriptService {
    store: Arc<TranscriptStore>,
    collector: Arc<dyn CollectorControl>,
    asr: Arc<QwenAsr>,
    manager: Arc<ConnectionManager>,
    inner: Mutex<TranscriptInner>,
    audio_task: Mutex<Option<JoinHandle<()>>>,
}

impl TranscriptService {
    pub fn new(
        store: Arc<TranscriptStore>,
        collector: Arc<dyn CollectorControl>,
        asr: Arc<QwenAsr>,
        manager: Arc<ConnectionManager>,
    ) -> Self {
        Self {
            store,
            collector,
            asr,
            manager,
            inner: Mutex::new(TranscriptInner {
                state: "idle".to_string(),
                last_error: None,
                started_at: None,
                updated_at: now_local_iso(),
            }),
            audio_task: Mutex::new(None),
        }
    }

    fn status_from(inner: &TranscriptInner, model: &str) -> Value {
        json!({
            "state": inner.state,
            "model": model,
            "last_error": inner.last_error,
            "started_at": inner.started_at,
            "updated_at": inner.updated_at
        })
    }

    pub async fn status(&self) -> Value {
        let inner = self.inner.lock().await;
        Self::status_from(&inner, self.asr.model())
    }

    async fn broadcast_status(&self) {
        let status = self.status().await;
        self.manager
            .broadcast(&json!({"type": "transcript_status", "data": status}))
            .await;
    }

    /// 开始捕获主播音频并识别。
    pub async fn start(self: &Arc<Self>) -> Result<Value, String> {
        {
            let inner = self.inner.lock().await;
            if inner.state == "running" {
                return Ok(Self::status_from(&inner, self.asr.model()));
            }
        }
        if !self.collector.running() {
            return Err("请先开始监听直播间".to_string());
        }
        if !self.asr.ready() {
            return Err("DASHSCOPE_API_KEY 未配置，请在 .env 中设置后重启".to_string());
        }
        let (sender, mut receiver) = unbounded_channel::<Value>();
        if let Err(error) = self.collector.start_audio_capture(sender).await {
            let mut inner = self.inner.lock().await;
            inner.state = "error".to_string();
            inner.last_error = Some(error.clone());
            inner.updated_at = now_local_iso();
            drop(inner);
            self.broadcast_status().await;
            return Err(error);
        }
        let status = {
            let mut inner = self.inner.lock().await;
            inner.state = "running".to_string();
            inner.last_error = None;
            let started_at = now_local_iso();
            inner.started_at = Some(started_at.clone());
            inner.updated_at = started_at;
            Self::status_from(&inner, self.asr.model())
        };
        let service = Arc::clone(self);
        let task = tokio::spawn(async move {
            while let Some(payload) = receiver.recv().await {
                service.handle_chunk(payload).await;
            }
        });
        *self.audio_task.lock().await = Some(task);
        self.broadcast_status().await;
        Ok(status)
    }

    /// 停止音频采集；未开始时保持空闲，不广播多余状态。
    pub async fn stop(&self) -> Value {
        {
            let inner = self.inner.lock().await;
            if inner.state == "idle" || inner.state == "stopped" {
                return Self::status_from(&inner, self.asr.model());
            }
        }
        self.collector.stop_audio_capture().await;
        let status = {
            let mut inner = self.inner.lock().await;
            inner.state = "stopped".to_string();
            inner.updated_at = now_local_iso();
            Self::status_from(&inner, self.asr.model())
        };
        if let Some(task) = self.audio_task.lock().await.take() {
            task.abort();
        }
        self.broadcast_status().await;
        status
    }

    /// 处理页面音频分片：静音跳过，识别成功写入转写与推送。
    pub async fn handle_chunk(&self, payload: Value) {
        let mut inner = self.inner.lock().await;
        if inner.state != "running" && inner.state != "error" {
            return;
        }
        let rms = payload.get("rms").and_then(Value::as_f64).unwrap_or(0.0);
        if rms < config::AUDIO_SILENCE_RMS {
            return;
        }
        let Some(wav) = payload.get("wav").and_then(Value::as_str) else {
            return;
        };
        if wav.is_empty() {
            return;
        }
        let text = match self.asr.transcribe(wav).await {
            Ok(text) => text,
            Err(error) => {
                warn!("主播语音识别失败：{}", error);
                inner.state = "error".to_string();
                inner.last_error = Some(error);
                inner.updated_at = now_local_iso();
                drop(inner);
                self.broadcast_status().await;
                return;
            }
        };
        if text.is_empty() {
            return;
        }
        let recovered = inner.state == "error";
        let created_at = now_local_iso();
        let started_at = payload
            .get("started_at")
            .and_then(Value::as_str)
            .unwrap_or(&created_at)
            .to_string();
        let ended_at = payload
            .get("ended_at")
            .and_then(Value::as_str)
            .unwrap_or(&created_at)
            .to_string();
        let id = md5_prefix(&format!("{started_at}|{ended_at}|{text}"), 16);
        let segment = TranscriptSegment {
            id,
            text,
            started_at,
            ended_at,
            created_at: created_at.clone(),
            source: self.asr.model().to_string(),
        };
        self.store.add(segment.clone()).await;
        inner.state = "running".to_string();
        inner.last_error = None;
        inner.updated_at = created_at;
        drop(inner);
        self.manager
            .broadcast(&json!({"type": "transcript", "data": segment}))
            .await;
        if recovered {
            self.broadcast_status().await;
        }
    }

    /// 测试与集成使用：直接注入一个音频分片。
    pub async fn inject_audio(&self, payload: Value) {
        self.handle_chunk(payload).await;
    }
}
