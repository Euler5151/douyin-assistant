//! WebSocket 连接管理：注册连接并广播 JSON 消息。

use std::sync::atomic::{AtomicU64, Ordering};

use serde_json::Value;
use tokio::sync::mpsc::{unbounded_channel, UnboundedReceiver, UnboundedSender};
use tokio::sync::Mutex;

/// WebSocket 连接管理器：广播新评论与状态事件。
#[derive(Default)]
pub struct ConnectionManager {
    next_id: AtomicU64,
    connections: Mutex<Vec<(u64, UnboundedSender<String>)>>,
}

impl ConnectionManager {
    pub fn new() -> Self {
        Self::default()
    }

    /// 注册连接，返回连接 id 与用于发送广播的接收端。
    pub async fn connect(&self) -> (u64, UnboundedReceiver<String>) {
        let (sender, receiver) = unbounded_channel();
        let id = self.next_id.fetch_add(1, Ordering::SeqCst) + 1;
        self.connections.lock().await.push((id, sender));
        (id, receiver)
    }

    pub async fn disconnect(&self, id: u64) {
        self.connections
            .lock()
            .await
            .retain(|(connection_id, _)| *connection_id != id);
    }

    pub async fn count(&self) -> usize {
        self.connections.lock().await.len()
    }

    /// 广播 JSON 消息给所有连接，失效连接静默移除。
    pub async fn broadcast(&self, message: &Value) {
        let payload = match serde_json::to_string(message) {
            Ok(value) => value,
            Err(_) => return,
        };
        self.broadcast_text(payload).await;
    }

    /// 广播已序列化的 JSON 文本。
    pub async fn broadcast_text(&self, payload: String) {
        let mut guard = self.connections.lock().await;
        guard.retain(|(_, sender)| sender.send(payload.clone()).is_ok());
    }
}
