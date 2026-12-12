//! 直播评论洞察规则引擎。
//!
//! 规则优先：重复问题、价格/优惠、库存/补货、下单/购买、商品/规格、负面反馈
//! 与高频词。所有洞察都附带来源评论，AI 不参与计数。

use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;

use chrono::{DateTime, FixedOffset, Duration};
use regex::Regex;
use serde::{Deserialize, Serialize};

use crate::config;
use crate::models::Comment;
use crate::util::{iso_seconds, md5_prefix, parse_timestamp};

/// 判断评论是否像问题：问号或常见疑问词。
pub const QUESTION_MARKERS: &[&str] = &[
    "?", "？", "吗", "呢", "多少", "怎么", "什么", "哪", "能不能", "可不可以",
    "有没有", "是不是", "什么时候", "几天", "包邮",
];

/// 高频词统计时忽略的功能字。
pub const FREQ_FUNCTION_CHARS: &str =
    "的了着过吗呢吧啊呀哦嗯是我你他她它你们这那个可以就还没有在和与也都太不要会把被给让对么什怎样";

/// 规则顺序。
pub const RULE_ORDER: &[&str] = &[
    "duplicate_question",
    "price",
    "stock",
    "order",
    "product",
    "negative",
];

/// 返回规则标题。
pub fn rule_title(rule: &str) -> &'static str {
    match rule {
        "duplicate_question" => "重复问题",
        "price" => "价格/优惠",
        "stock" => "库存/补货",
        "order" => "下单/购买",
        "product" => "商品/规格",
        "negative" => "负面反馈",
        "high_frequency" => "高频词",
        _ => "",
    }
}

/// 来源评论片段。
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct InsightSource {
    pub id: String,
    pub nickname: String,
    pub content: String,
    pub timestamp: String,
}

/// 一条规则洞察。
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct Insight {
    pub id: String,
    pub rule: String,
    pub title: String,
    pub count: usize,
    pub keywords: Vec<String>,
    pub sources: Vec<InsightSource>,
}

/// 窗口元信息。
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct WindowMeta {
    pub mode: String,
    pub label: String,
    pub since: Option<String>,
    pub until: String,
    pub comment_count: usize,
}

/// 洞察分析结果。
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct Analysis {
    pub window: WindowMeta,
    pub insights: Vec<Insight>,
}

fn punct_regex() -> &'static Regex {
    static VALUE: OnceLock<Regex> = OnceLock::new();
    VALUE.get_or_init(|| {
        Regex::new(r#"[\s，。！？、；：,.!?;:~～…\-—"'“”‘’（）()【】\[\]\{\}]+"#)
            .expect("标点正则")
    })
}

fn cjk_regex() -> &'static Regex {
    static VALUE: OnceLock<Regex> = OnceLock::new();
    VALUE.get_or_init(|| Regex::new(r"[\x{4e00}-\x{9fff}]+").expect("中文正则"))
}

fn ascii_regex() -> &'static Regex {
    static VALUE: OnceLock<Regex> = OnceLock::new();
    VALUE.get_or_init(|| Regex::new(r"[a-zA-Z0-9]{2,}").expect("英文正则"))
}

fn excluded_frequency_terms() -> &'static HashSet<&'static str> {
    static VALUE: OnceLock<HashSet<&'static str>> = OnceLock::new();
    VALUE.get_or_init(|| {
        let mut excluded: HashSet<&'static str> =
            config::INSIGHT_FREQ_STOPWORDS.iter().copied().collect();
        for rule in ["price", "stock", "order", "product", "negative"] {
            excluded.extend(config::insight_keywords(rule).iter().copied());
        }
        excluded
    })
}

fn functional_chars() -> &'static HashSet<char> {
    static VALUE: OnceLock<HashSet<char>> = OnceLock::new();
    VALUE.get_or_init(|| FREQ_FUNCTION_CHARS.chars().collect())
}

/// 归一化问题文本：去标点、去常见称呼前缀。
pub fn normalize_question(text: &str) -> String {
    let lowered = text.to_lowercase();
    let mut normalized = punct_regex().replace_all(&lowered, "").to_string();
    for prefix in ["请问", "主播", "老师", "宝宝", "大佬", "老板"] {
        if normalized.starts_with(prefix) {
            normalized = normalized[prefix.len()..].to_string();
        }
    }
    normalized
}

/// 判断评论是否像提问。
pub fn is_question(text: &str) -> bool {
    QUESTION_MARKERS.iter().any(|marker| text.contains(marker))
}

/// 返回评论命中的意图标签（价格、库存、下单、商品、负面）。
pub fn classify_intents(content: &str) -> Vec<String> {
    let mut intents = Vec::new();
    for rule in &RULE_ORDER[1..] {
        let keywords = config::insight_keywords(rule);
        if keywords.iter().any(|keyword| content.contains(keyword)) {
            intents.push((*rule).to_string());
        }
    }
    intents
}

/// 按 id 去重，保留首次出现顺序。
pub fn dedup_comments(comments: &[Comment]) -> Vec<Comment> {
    let mut seen = HashSet::new();
    let mut unique = Vec::new();
    for comment in comments {
        if seen.contains(&comment.id) {
            continue;
        }
        seen.insert(comment.id.clone());
        unique.push(comment.clone());
    }
    unique
}

fn filter_window(
    comments: &[Comment],
    window: &str,
    now: DateTime<FixedOffset>,
) -> Result<(Vec<Comment>, WindowMeta), String> {
    if window != "15m" && window != "all" {
        return Err("window 只支持 15m 或 all".to_string());
    }
    let since = if window == "15m" {
        Some(now - Duration::minutes(config::INSIGHT_WINDOW_MINUTES))
    } else {
        None
    };
    let mut selected = Vec::new();
    for comment in comments {
        match since {
            None => selected.push(comment.clone()),
            Some(boundary) => {
                if let Some(parsed) = parse_timestamp(&comment.timestamp) {
                    if parsed >= boundary {
                        selected.push(comment.clone());
                    }
                }
            }
        }
    }
    let meta = WindowMeta {
        mode: window.to_string(),
        label: if window == "15m" {
            format!("最近 {} 分钟", config::INSIGHT_WINDOW_MINUTES)
        } else {
            "全场".to_string()
        },
        since: since.map(|value| iso_seconds(&value)),
        until: iso_seconds(&now),
        comment_count: selected.len(),
    };
    Ok((selected, meta))
}

/// 来源评论片段；最多 5 条，优先最近的评论。
fn source_payload(comments: &[Comment]) -> Vec<InsightSource> {
    let start = comments.len().saturating_sub(config::INSIGHT_SOURCE_LIMIT);
    comments[start..]
        .iter()
        .map(|comment| InsightSource {
            id: comment.id.clone(),
            nickname: comment.nickname.clone(),
            content: comment.content.clone(),
            timestamp: comment.timestamp.clone(),
        })
        .collect()
}

fn match_keywords(content: &str, keywords: &[&str]) -> Vec<String> {
    keywords
        .iter()
        .filter(|keyword| content.contains(**keyword))
        .map(|keyword| (*keyword).to_string())
        .collect()
}

fn category_insights(comments: &[Comment]) -> Vec<Insight> {
    let mut insights = Vec::new();
    for rule in &RULE_ORDER[1..] {
        let keywords = config::insight_keywords(rule);
        let mut matched_comments: Vec<Comment> = Vec::new();
        let mut matched_keywords: Vec<String> = Vec::new();
        for comment in comments {
            let hits = match_keywords(&comment.content, keywords);
            if hits.is_empty() {
                continue;
            }
            matched_comments.push(comment.clone());
            for hit in hits {
                if !matched_keywords.contains(&hit) {
                    matched_keywords.push(hit);
                }
            }
        }
        if matched_comments.is_empty() {
            continue;
        }
        insights.push(Insight {
            id: (*rule).to_string(),
            rule: (*rule).to_string(),
            title: rule_title(rule).to_string(),
            count: matched_comments.len(),
            keywords: matched_keywords,
            sources: source_payload(&matched_comments),
        });
    }
    insights
}

fn duplicate_insights(comments: &[Comment]) -> Vec<Insight> {
    let mut clusters: Vec<(String, Vec<Comment>)> = Vec::new();
    let mut index: HashMap<String, usize> = HashMap::new();
    for comment in comments {
        if !is_question(&comment.content) {
            continue;
        }
        let key = normalize_question(&comment.content);
        if key.is_empty() {
            continue;
        }
        if let Some(position) = index.get(&key) {
            clusters[*position].1.push(comment.clone());
        } else {
            index.insert(key.clone(), clusters.len());
            clusters.push((key, vec![comment.clone()]));
        }
    }

    let mut insights = Vec::new();
    for (key, items) in clusters {
        if items.len() < config::DUPLICATE_MIN_COUNT {
            continue;
        }
        // 代表文案：出现次数最多；同分取首次出现的原文。
        let mut counts: HashMap<String, usize> = HashMap::new();
        let mut order: Vec<String> = Vec::new();
        for comment in &items {
            let text = comment.content.trim().to_string();
            if !counts.contains_key(&text) {
                order.push(text.clone());
            }
            *counts.entry(text).or_insert(0) += 1;
        }
        let mut representative = String::new();
        let mut best = 0;
        for text in order {
            let count = counts.get(&text).copied().unwrap_or(0);
            if count > best {
                best = count;
                representative = text;
            }
        }
        insights.push(Insight {
            id: format!("duplicate:{}", md5_prefix(&key, 10)),
            rule: "duplicate_question".to_string(),
            title: representative,
            count: items.len(),
            keywords: Vec::new(),
            sources: source_payload(&items),
        });
    }
    insights.sort_by(|left, right| right.count.cmp(&left.count));
    insights
}

fn high_frequency_insights(comments: &[Comment]) -> Vec<Insight> {
    let excluded = excluded_frequency_terms();
    let functions = functional_chars();
    let mut counts: HashMap<String, usize> = HashMap::new();
    let mut order: Vec<String> = Vec::new();
    let mut sources: HashMap<String, Vec<Comment>> = HashMap::new();

    for comment in comments {
        let text = comment.content.to_lowercase();
        let mut terms: Vec<String> = Vec::new();
        let mut seen: HashSet<String> = HashSet::new();
        for run in cjk_regex().find_iter(&text) {
            let chars: Vec<char> = run.as_str().chars().collect();
            for pair in chars.windows(2) {
                let term: String = pair.iter().collect();
                if excluded.contains(term.as_str()) {
                    continue;
                }
                if term.chars().any(|ch| functions.contains(&ch)) {
                    continue;
                }
                if seen.insert(term.clone()) {
                    terms.push(term);
                }
            }
        }
        for word in ascii_regex().find_iter(&text) {
            let term = word.as_str().to_string();
            if excluded.contains(term.as_str()) {
                continue;
            }
            if seen.insert(term.clone()) {
                terms.push(term);
            }
        }
        for term in terms {
            if !counts.contains_key(&term) {
                order.push(term.clone());
            }
            *counts.entry(term.clone()).or_insert(0) += 1;
            sources.entry(term).or_default().push(comment.clone());
        }
    }

    order.sort_by(|left, right| {
        counts
            .get(right)
            .copied()
            .unwrap_or(0)
            .cmp(&counts.get(left).copied().unwrap_or(0))
    });
    let mut insights = Vec::new();
    for term in order.into_iter().take(config::HIGH_FREQ_LIMIT) {
        let count = counts.get(&term).copied().unwrap_or(0);
        if count < config::HIGH_FREQ_MIN_COUNT {
            continue;
        }
        let items = sources.get(&term).cloned().unwrap_or_default();
        insights.push(Insight {
            id: format!("freq:{}", md5_prefix(&term, 10)),
            rule: "high_frequency".to_string(),
            title: term.clone(),
            count,
            keywords: vec![term],
            sources: source_payload(&items),
        });
    }
    insights
}

/// 生成洞察结果。
pub fn analyze_insights(
    comments: &[Comment],
    window: &str,
    now: DateTime<FixedOffset>,
) -> Result<Analysis, String> {
    let unique = dedup_comments(comments);
    let (selected, meta) = filter_window(&unique, window, now)?;
    let mut insights = duplicate_insights(&selected);
    insights.extend(category_insights(&selected));
    insights.extend(high_frequency_insights(&selected));
    Ok(Analysis {
        window: meta,
        insights,
    })
}
