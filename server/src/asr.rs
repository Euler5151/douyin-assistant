//! DashScope qwen3-asr-flash 语音识别。

use reqwest::Client;
use serde_json::{json, Value};

use crate::config::Config;

/// 语音识别服务。
pub struct QwenAsr {
    client: Client,
    api_key: String,
    model: String,
    language: String,
    base_url: String,
}

impl QwenAsr {
    pub fn new(config: &Config) -> Self {
        Self {
            client: Client::new(),
            api_key: config.dashscope_api_key.clone(),
            model: config.dashscope_asr_model.clone(),
            language: config.dashscope_asr_language.clone(),
            base_url: config.dashscope_base_url.trim_end_matches('/').to_string(),
        }
    }

    pub fn ready(&self) -> bool {
        !self.api_key.trim().is_empty()
    }

    pub fn model(&self) -> &str {
        &self.model
    }

    /// 识别一段 WAV（16kHz 单声道）音频，返回文本。
    pub async fn transcribe(&self, wav_base64: &str) -> Result<String, String> {
        if !self.ready() {
            return Err("DASHSCOPE_API_KEY 未配置，请在 .env 中设置后重启".to_string());
        }
        let url = format!(
            "{}/api/v1/services/aigc/multimodal-generation/generation",
            self.base_url
        );
        let body = json!({
            "model": self.model,
            "input": {
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"audio": format!("data:audio/wav;base64,{wav_base64}")}
                        ]
                    }
                ]
            },
            "parameters": {
                "asr_options": {"language": self.language}
            }
        });
        let response = self
            .client
            .post(&url)
            .bearer_auth(&self.api_key)
            .json(&body)
            .send()
            .await
            .map_err(|error| format!("语音识别失败：{error}"))?;
        let status = response.status();
        let text = response
            .text()
            .await
            .map_err(|error| format!("语音识别失败：{error}"))?;
        let value: Value = serde_json::from_str(&text).unwrap_or(Value::Null);
        if !status.is_success() {
            let message = value
                .get("message")
                .and_then(Value::as_str)
                .map(str::to_string)
                .unwrap_or_else(|| if text.is_empty() { "未知错误".to_string() } else { text });
            return Err(format!("语音识别失败：{message}"));
        }
        Ok(extract_text(&value))
    }
}

/// 从 qwen3-asr-flash 响应中提取文本。
pub fn extract_text(value: &Value) -> String {
    let Some(choices) = value
        .get("output")
        .and_then(|output| output.get("choices"))
        .and_then(Value::as_array)
    else {
        return String::new();
    };
    let mut texts = String::new();
    for choice in choices {
        let Some(message) = choice.get("message") else {
            continue;
        };
        let Some(content) = message.get("content").and_then(Value::as_array) else {
            continue;
        };
        for item in content {
            if let Some(text) = item.get("text").and_then(Value::as_str) {
                texts.push_str(text);
            }
        }
    }
    texts.trim().to_string()
}
