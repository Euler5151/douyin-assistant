//! 采集器接口、页面脚本与测试替身。

pub mod audio;
pub mod browser;
pub mod cdp;
pub mod comments;
pub mod fake;
pub mod health;
pub mod scripts;

use async_trait::async_trait;
use serde_json::Value;
use tokio::sync::mpsc::UnboundedSender;

use crate::models::Comment;

pub use cdp::DouyinCollector;

/// 评论批次接收端。
pub type CommentSink = UnboundedSender<Vec<Comment>>;
/// 音频分片接收端。
pub type AudioSink = UnboundedSender<Value>;

/// 服务层依赖的采集器控制接口。
#[async_trait]
pub trait CollectorControl: Send + Sync {
    fn running(&self) -> bool;
    async fn start(&self, live_url: &str, sink: CommentSink) -> Result<String, String>;
    async fn stop(&self);
    async fn health(&self) -> Value;
    async fn open_login(&self) -> Result<Value, String>;
    async fn capture_diagnostics(&self, reason: &str) -> Result<Value, String>;
    async fn start_audio_capture(&self, sink: AudioSink) -> Result<Value, String>;
    async fn stop_audio_capture(&self);
}
