//! 服务流程集成测试：假采集器驱动启动、评论推送、WebSocket 与停止。

use std::sync::Arc;
use std::time::Duration;

use douyin_assistant::collector::fake::FakeCollector;
use douyin_assistant::collector::CollectorControl;
use douyin_assistant::config::Config;
use douyin_assistant::models::Comment;
use douyin_assistant::server::build_router;
use douyin_assistant::state::AppState;
use futures_util::StreamExt;
use serde_json::{json, Value};
use tempfile::TempDir;
use tokio::net::TcpListener;
use tokio_tungstenite::tungstenite::Message;
use tokio_tungstenite::{connect_async, MaybeTlsStream, WebSocketStream};

struct TestServer {
    base_url: String,
    ws_url: String,
    handle: tokio::task::JoinHandle<()>,
    fake: Arc<FakeCollector>,
    _dir: TempDir,
}

async fn start_server() -> TestServer {
    let dir = tempfile::tempdir().expect("临时目录");
    let mut config = Config::load(dir.path());
    config.deepseek_api_key = "test-key".to_string();
    config.deepseek_base_url = "http://127.0.0.1:9".to_string();
    config.dashscope_api_key = String::new();
    let config = Arc::new(config);
    let fake = Arc::new(FakeCollector::new());
    let collector: Arc<dyn CollectorControl> = fake.clone();
    let state = AppState::new(config, collector).await.expect("应用状态");
    let app = build_router(state);
    let listener = TcpListener::bind("127.0.0.1:0").await.expect("监听端口");
    let address = listener.local_addr().expect("本地地址");
    let handle = tokio::spawn(async move {
        let _ = axum::serve(listener, app).await;
    });
    TestServer {
        base_url: format!("http://{address}"),
        ws_url: format!("ws://{address}/ws/comments"),
        handle,
        fake,
        _dir: dir,
    }
}

impl TestServer {
    fn client(&self) -> reqwest::Client {
        reqwest::Client::builder()
            .no_proxy()
            .build()
            .expect("HTTP 客户端")
    }
}

async fn recv_json(ws: &mut WebSocketStream<MaybeTlsStream<tokio::net::TcpStream>>) -> Value {
    let message = tokio::time::timeout(Duration::from_secs(5), ws.next())
        .await
        .expect("等待 WebSocket 消息超时")
        .expect("连接已关闭")
        .expect("WebSocket 错误");
    match message {
        Message::Text(text) => serde_json::from_str(&text).expect("JSON 文本"),
        other => panic!("非文本消息：{other:?}"),
    }
}

fn sample_comment(id: &str, content: &str) -> Comment {
    Comment {
        id: id.to_string(),
        nickname: "小明".to_string(),
        content: content.to_string(),
        timestamp: "2026-10-12T10:00:00".to_string(),
    }
}

#[tokio::test]
async fn start_comment_push_and_stop_flow() {
    let server = start_server().await;
    let client = server.client();
    let (mut ws, _) = connect_async(&server.ws_url).await.expect("连接 WebSocket");
    let initial = recv_json(&mut ws).await;
    assert_eq!(initial["type"], "status");
    assert_eq!(initial["data"]["monitoring"], false);
    assert_eq!(initial["data"]["comment_count"], 0);

    let response = client
        .post(format!("{}/api/start", server.base_url))
        .json(&json!({"url": "https://live.douyin.com/123"}))
        .send()
        .await
        .expect("启动请求");
    let body: Value = response.json().await.expect("启动响应");
    assert_eq!(body["ok"], true);
    assert_eq!(body["selector"], "[class*='webcast-chatroom'] [class*='chat-list']");
    assert_eq!(body["comment_count"], 0);
    assert_eq!(server.fake.start_calls(), vec!["https://live.douyin.com/123"]);

    let status_event = recv_json(&mut ws).await;
    assert_eq!(
        status_event,
        json!({"type": "status", "data": {"monitoring": true, "url": "https://live.douyin.com/123"}})
    );

    server.fake.emit_comments(vec![
        sample_comment("k0", "这个价格有点贵"),
        sample_comment("k1", "库存还有吗"),
    ]);
    let message = recv_json(&mut ws).await;
    assert_eq!(message["type"], "comments");
    assert_eq!(message["data"][0]["id"], "k0");
    assert_eq!(message["data"][1]["id"], "k1");

    let comments: Value = client
        .get(format!("{}/api/comments", server.base_url))
        .send()
        .await
        .expect("评论请求")
        .json()
        .await
        .expect("评论响应");
    assert_eq!(comments["total"], 2);

    let query: Value = client
        .get(format!(
            "{}/api/query/comments?room_id=123&intent=price",
            server.base_url
        ))
        .send()
        .await
        .expect("查询请求")
        .json()
        .await
        .expect("查询响应");
    assert_eq!(query["total"], 1);
    assert_eq!(query["comments"][0]["id"], "k0");

    let stop: Value = client
        .post(format!("{}/api/stop", server.base_url))
        .send()
        .await
        .expect("停止请求")
        .json()
        .await
        .expect("停止响应");
    assert_eq!(stop, json!({"ok": true, "error": null}));
    assert_eq!(server.fake.stop_calls(), 1);
    let stopped = recv_json(&mut ws).await;
    assert_eq!(
        stopped,
        json!({"type": "status", "data": {"monitoring": false}})
    );

    let _ = ws.close(None).await;
    server.handle.abort();
}

#[tokio::test]
async fn failed_start_does_not_broadcast_monitoring_true() {
    let server = start_server().await;
    let client = server.client();
    let (mut ws, _) = connect_async(&server.ws_url).await.expect("连接 WebSocket");
    let _initial = recv_json(&mut ws).await;

    server.fake.set_fail_error(Some("boom"));
    let failed: Value = client
        .post(format!("{}/api/start", server.base_url))
        .json(&json!({"url": "https://live.douyin.com/1"}))
        .send()
        .await
        .expect("启动请求")
        .json()
        .await
        .expect("启动响应");
    assert_eq!(failed["ok"], false);
    assert!(failed["error"].as_str().unwrap_or_default().contains("启动失败：boom"));
    let status: Value = client
        .get(format!("{}/api/status", server.base_url))
        .send()
        .await
        .expect("状态请求")
        .json()
        .await
        .expect("状态响应");
    assert_eq!(status["monitoring"], false);
    assert!(status["error"].as_str().unwrap_or_default().contains("boom"));

    server.fake.set_fail_error(None);
    let started: Value = client
        .post(format!("{}/api/start", server.base_url))
        .json(&json!({"url": "https://live.douyin.com/1"}))
        .send()
        .await
        .expect("启动请求")
        .json()
        .await
        .expect("启动响应");
    assert_eq!(started["ok"], true);
    let event = recv_json(&mut ws).await;
    assert_eq!(
        event,
        json!({"type": "status", "data": {"monitoring": true, "url": "https://live.douyin.com/1"}})
    );

    let _ = ws.close(None).await;
    server.handle.abort();
}

#[tokio::test]
async fn stop_when_idle_is_idempotent() {
    let server = start_server().await;
    let client = server.client();
    let body: Value = client
        .post(format!("{}/api/stop", server.base_url))
        .send()
        .await
        .expect("停止请求")
        .json()
        .await
        .expect("停止响应");
    assert_eq!(body, json!({"ok": true, "error": null}));
    assert_eq!(server.fake.stop_calls(), 0);
    server.handle.abort();
}

#[tokio::test]
async fn transcript_start_requires_monitoring() {
    let server = start_server().await;
    let client = server.client();
    let body: Value = client
        .post(format!("{}/api/transcript/start", server.base_url))
        .send()
        .await
        .expect("转写启动请求")
        .json()
        .await
        .expect("转写启动响应");
    assert_eq!(body["ok"], false);
    assert_eq!(body["error"], "请先开始监听直播间");
    assert_eq!(body["status"]["state"], "idle");
    server.handle.abort();
}
