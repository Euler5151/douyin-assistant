//! 主播语音转写流程：Mock DashScope + 假采集器音频分片。

use std::sync::Arc;
use std::time::Duration;

use axum::routing::post;
use axum::{Json, Router};
use douyin_assistant::collector::fake::FakeCollector;
use douyin_assistant::collector::CollectorControl;
use douyin_assistant::config::Config;
use douyin_assistant::state::AppState;
use serde_json::{json, Value};
use tokio::net::TcpListener;

async fn mock_dashscope() -> (String, tokio::task::JoinHandle<()>) {
    let app = Router::new().route(
        "/api/v1/services/aigc/multimodal-generation/generation",
        post(|| async {
            Json(json!({
                "output": {
                    "choices": [
                        {"message": {"content": [{"text": "主播你好"}]}}
                    ]
                },
                "usage": {"characters": 4}
            }))
        }),
    );
    let listener = TcpListener::bind("127.0.0.1:0").await.expect("监听 Mock ASR");
    let address = listener.local_addr().expect("Mock ASR 地址");
    let handle = tokio::spawn(async move {
        let _ = axum::serve(listener, app).await;
    });
    (format!("http://{address}"), handle)
}

async fn state_with_mock() -> (
    Arc<AppState>,
    Arc<FakeCollector>,
    tokio::task::JoinHandle<()>,
    tempfile::TempDir,
) {
    let (base_url, mock_handle) = mock_dashscope().await;
    let dir = tempfile::tempdir().expect("临时目录");
    let mut config = Config::load(dir.path());
    config.deepseek_api_key = "test-key".to_string();
    config.dashscope_api_key = "test-key".to_string();
    config.dashscope_base_url = base_url;
    let config = Arc::new(config);
    let fake = Arc::new(FakeCollector::new());
    let (sender, _receiver) = tokio::sync::mpsc::unbounded_channel();
    fake.start("https://live.douyin.com/1", sender)
        .await
        .expect("启动假采集器");
    let collector: Arc<dyn CollectorControl> = fake.clone();
    let state = AppState::new(config, collector).await.expect("应用状态");
    (state, fake, mock_handle, dir)
}

#[tokio::test]
async fn transcript_flow_writes_segment_and_stops() {
    let (state, fake, mock_handle, _dir) = state_with_mock().await;

    let status = state.transcript.start().await.expect("启动转写");
    assert_eq!(status["state"], "running");
    assert_eq!(status["model"], "qwen3-asr-flash");
    assert_eq!(fake.audio_start_calls(), 1);

    fake.emit_audio(json!({
        "rms": 0.001,
        "wav": "QUJD",
        "started_at": "2026-10-12T10:00:00",
        "ended_at": "2026-10-12T10:00:06"
    }));
    tokio::time::sleep(Duration::from_millis(100)).await;
    assert_eq!(state.transcripts.count().await, 0);

    fake.emit_audio(json!({
        "rms": 0.2,
        "wav": "QUJD",
        "started_at": "2026-10-12T10:00:06",
        "ended_at": "2026-10-12T10:00:12"
    }));
    let mut segment: Option<Value> = None;
    for _ in 0..50 {
        let segments = state.transcripts.get_all().await;
        if let Some(first) = segments.first() {
            segment = Some(serde_json::to_value(first).expect("转写序列化"));
            break;
        }
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    let segment = segment.expect("应写入转写片段");
    assert_eq!(segment["text"], "主播你好");
    assert_eq!(segment["source"], "qwen3-asr-flash");
    assert_eq!(segment["id"].as_str().unwrap_or_default().chars().count(), 16);
    assert_eq!(state.transcripts.count().await, 1);

    let status = state.transcript.stop().await;
    assert_eq!(status["state"], "stopped");
    assert_eq!(fake.audio_stop_calls(), 1);
    mock_handle.abort();
}

#[tokio::test]
async fn transcript_requires_asr_key() {
    let dir = tempfile::tempdir().expect("临时目录");
    let mut config = Config::load(dir.path());
    config.deepseek_api_key = "test-key".to_string();
    config.dashscope_api_key = String::new();
    let config = Arc::new(config);
    let fake = Arc::new(FakeCollector::new());
    let (sender, _receiver) = tokio::sync::mpsc::unbounded_channel();
    fake.start("https://live.douyin.com/1", sender)
        .await
        .expect("启动假采集器");
    let collector: Arc<dyn CollectorControl> = fake.clone();
    let state = AppState::new(config, collector).await.expect("应用状态");
    let error = state.transcript.start().await.expect_err("缺少密钥应失败");
    assert_eq!(error, "DASHSCOPE_API_KEY 未配置，请在 .env 中设置后重启");
    assert_eq!(state.transcript.status().await["state"], "idle");
}
