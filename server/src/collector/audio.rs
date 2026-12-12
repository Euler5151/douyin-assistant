//! 主播音频采集：启动、停止与分片回调绑定。

use std::sync::atomic::Ordering;

use serde_json::{json, Value};
use tracing::{info, warn};

use super::browser::call_params;
use super::cdp::DouyinCollector;
use super::scripts::{AUDIO_START_JS, AUDIO_STOP_JS};
use super::AudioSink;
use crate::config;

/// 开始从直播 video 元素采集音频，分片通过 CDP binding 回调。
pub(crate) async fn start_audio_capture(
    collector: &DouyinCollector,
    sink: AudioSink,
) -> Result<Value, String> {
    let page = {
        let inner = collector.inner.lock().await;
        if !collector.running.load(Ordering::SeqCst) || inner.page.is_none() {
            return Err("请先开始监听直播间".to_string());
        }
        inner.page.clone().expect("页面存在")
    };
    let options = json!({
        "videoSelector": config::AUDIO_VIDEO_SELECTOR,
        "sampleRate": config::AUDIO_SAMPLE_RATE,
        "chunkSeconds": config::AUDIO_CHUNK_SECONDS,
        "silenceRms": config::AUDIO_SILENCE_RMS
    });
    let result = page
        .evaluate_function(call_params(AUDIO_START_JS, &[options]))
        .await
        .map_err(|error| error.to_string())?
        .into_value::<Value>()
        .map_err(|error| error.to_string())?;
    if result.get("ok").and_then(Value::as_bool) != Some(true) {
        let message = result
            .get("error")
            .and_then(Value::as_str)
            .unwrap_or("启动音频采集失败")
            .to_string();
        return Err(message);
    }
    {
        let mut inner = collector.inner.lock().await;
        inner.audio_sink = Some(sink);
        inner.audio_active = true;
    }
    info!("主播音频采集已启动：{}", result);
    Ok(result)
}

/// 停止页面内音频采集；页面已关闭时静默返回。
pub(crate) async fn stop_audio_capture(collector: &DouyinCollector) {
    {
        let mut inner = collector.inner.lock().await;
        inner.audio_active = false;
        inner.audio_sink = None;
    }
    let Some(page) = collector.current_page().await else {
        return;
    };
    if let Err(error) = page
        .evaluate_function(call_params(AUDIO_STOP_JS, &[]))
        .await
    {
        warn!("停止音频采集失败：{}", error);
    }
}
