//! 时间、哈希、转义与舍入等通用工具，语义对齐 Python 现状。

use chrono::{
    DateTime, FixedOffset, Local, LocalResult, NaiveDate, NaiveDateTime, SecondsFormat, TimeZone,
};
use md5::{Digest, Md5};

/// 当前本地时间（带时区偏移）。
pub fn now_local() -> DateTime<FixedOffset> {
    Local::now().fixed_offset()
}

/// 当前本地时间，ISO 秒级、无时区后缀（用于写入数据文件）。
pub fn now_local_iso() -> String {
    Local::now().format("%Y-%m-%dT%H:%M:%S").to_string()
}

/// 把带时区时间格式化为 ISO 秒级（保留偏移）。
pub fn iso_seconds(value: &DateTime<FixedOffset>) -> String {
    value.to_rfc3339_opts(SecondsFormat::Secs, false)
}

/// 解析 ISO 时间；无时区按本地时区处理，解析失败返回 None。
pub fn parse_timestamp(value: &str) -> Option<DateTime<FixedOffset>> {
    if value.is_empty() {
        return None;
    }
    if let Ok(parsed) = DateTime::parse_from_rfc3339(value) {
        return Some(parsed);
    }
    let naive_formats = [
        "%Y-%m-%dT%H:%M:%S%.f%z",
        "%Y-%m-%d %H:%M:%S%.f%z",
        "%Y-%m-%dT%H:%M:%S%.f",
        "%Y-%m-%d %H:%M:%S%.f",
        "%Y-%m-%dT%H:%M",
        "%Y-%m-%d %H:%M",
    ];
    for format in naive_formats {
        if format.ends_with("%z") {
            if let Ok(parsed) = DateTime::parse_from_str(value, format) {
                return Some(parsed);
            }
            continue;
        }
        if let Ok(naive) = NaiveDateTime::parse_from_str(value, format) {
            return localize(naive);
        }
    }
    if let Ok(date) = NaiveDate::parse_from_str(value, "%Y-%m-%d") {
        if let Some(naive) = date.and_hms_opt(0, 0, 0) {
            return localize(naive);
        }
    }
    None
}

fn localize(naive: NaiveDateTime) -> Option<DateTime<FixedOffset>> {
    match Local.from_local_datetime(&naive) {
        LocalResult::Single(value) => Some(value.fixed_offset()),
        LocalResult::Ambiguous(first, _) => Some(first.fixed_offset()),
        LocalResult::None => None,
    }
}

/// CLI 展示时间：本地时区 `YYYY-MM-DD HH:MM:SS`，解析失败原样返回。
pub fn format_cli_time(value: &str) -> String {
    match parse_timestamp(value) {
        Some(parsed) => parsed
            .with_timezone(&Local)
            .format("%Y-%m-%d %H:%M:%S")
            .to_string(),
        None => value.to_string(),
    }
}

/// 生成文件名用的本地时间戳（含 6 位微秒）。
pub fn file_stamp() -> String {
    let now = Local::now();
    format!(
        "{}-{:06}",
        now.format("%Y%m%d-%H%M%S"),
        now.timestamp_subsec_micros()
    )
}

/// MD5 十六进制摘要。
pub fn md5_hex(value: &str) -> String {
    let mut hasher = Md5::new();
    hasher.update(value.as_bytes());
    let digest = hasher.finalize();
    let mut output = String::with_capacity(32);
    for byte in digest.iter() {
        output.push_str(&format!("{byte:02x}"));
    }
    output
}

/// MD5 摘要前 N 位。
pub fn md5_prefix(value: &str, len: usize) -> String {
    md5_hex(value).chars().take(len).collect()
}

/// 四舍五入到 4 位小数，使用银行家舍入（对齐 Python round）。
pub fn round4(value: f64) -> f64 {
    (value * 10_000.0).round_ties_even() / 10_000.0
}

/// 压缩空白为单个空格。
pub fn collapse_whitespace(value: &str) -> String {
    value.split_whitespace().collect::<Vec<_>>().join(" ")
}

/// 等价于 Python `html.escape(text, quote=True)`。
pub fn html_escape(value: &str) -> String {
    let mut output = String::with_capacity(value.len());
    for ch in value.chars() {
        match ch {
            '&' => output.push_str("&amp;"),
            '<' => output.push_str("&lt;"),
            '>' => output.push_str("&gt;"),
            '"' => output.push_str("&quot;"),
            '\'' => output.push_str("&#x27;"),
            _ => output.push(ch),
        }
    }
    output
}

/// 安全 Markdown 文本：压缩空白并转义 HTML。
pub fn safe_markdown(value: &str) -> String {
    html_escape(&collapse_whitespace(value))
}

/// CSV 单元格：公式字符开头时加单引号前缀。
pub fn csv_cell(value: &str) -> String {
    if value
        .chars()
        .next()
        .is_some_and(|ch| matches!(ch, '=' | '+' | '-' | '@' | '\t' | '\r'))
    {
        format!("'{value}")
    } else {
        value.to_string()
    }
}

/// 按 Python csv QUOTE_MINIMAL 规则编码一行（不含行尾换行）。
pub fn csv_line(cells: &[String]) -> String {
    cells
        .iter()
        .map(|cell| {
            if cell.contains(',') || cell.contains('"') || cell.contains('\n') || cell.contains('\r')
            {
                format!("\"{}\"", cell.replace('"', "\"\""))
            } else {
                cell.clone()
            }
        })
        .collect::<Vec<_>>()
        .join(",")
}

/// 字符数（按 Unicode 标量计算，等价于 Python len）。
pub fn char_len(value: &str) -> usize {
    value.chars().count()
}
