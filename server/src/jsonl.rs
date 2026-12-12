//! JSONL 历史文件读取：逐行解析，坏行与读取失败只记录日志。

use std::path::Path;

use serde::de::DeserializeOwned;
use tracing::{info, warn};

/// 读取 JSONL 文件并解析为模型列表。
///
/// 文件不存在返回空列表；空行跳过；无法解析的行与读取失败只记录日志，
/// 不中断恢复，与 Python 版评论、转写原有的容错行为一致。
pub fn load_jsonl<T: DeserializeOwned>(path: &Path, item_label: &str) -> Vec<T> {
    if !path.exists() {
        return Vec::new();
    }
    let content = match std::fs::read_to_string(path) {
        Ok(value) => value,
        Err(error) => {
            warn!("读取{}文件失败：{}", item_label, error);
            return Vec::new();
        }
    };
    let mut items = Vec::new();
    for line in content.lines() {
        let line = line.trim();
        if line.is_empty() {
            continue;
        }
        match serde_json::from_str::<T>(line) {
            Ok(item) => items.push(item),
            Err(_) => {
                let sample: String = line.chars().take(80).collect();
                warn!("跳过无法解析的{}行：{}", item_label, sample);
            }
        }
    }
    info!("从 {} 恢复 {} 条{}", path.display(), items.len(), item_label);
    items
}
