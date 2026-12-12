//! 评论证据检索：问题分词、来源筛选与片段生成。

use std::sync::OnceLock;

use regex::Regex;

use crate::config;
use crate::models::Comment;
use crate::util::char_len;

/// 问题分词时忽略的高频虚词。
pub const STOP_TERMS: &[&str] = &[
    "大家", "观众", "直播", "评论", "什么", "哪些", "怎么", "怎么样", "多少",
    "有没有", "可以", "我想", "请问", "一下", "这个", "那个", "今天", "现在",
    "时候", "觉得", "继续", "问个", "我们", "你们", "他们", "就是", "还是",
];

/// 意图同义词组：问题命中任一词语时，扩展整组用于检索评论。
pub const INTENT_TERMS: &[&[&str]] = &[
    &["价格", "多少钱", "优惠", "便宜", "贵", "减"],
    &["库存", "有货", "补货", "现货", "缺货"],
    &["下单", "链接", "购买", "怎么买", "购物车", "小黄车"],
    &["商品", "规格", "尺码", "颜色", "型号", "款式"],
    &["发货", "物流", "快递", "退货", "售后", "质量"],
];

/// 概览类问题关键词。
pub const OVERVIEW_KEYWORDS: &[&str] = &[
    "总结", "氛围", "整体", "概况", "关心", "讨论", "聊", "哪些", "什么", "高频",
    "热点", "评价", "感受", "反馈", "问题",
];

fn chinese_run_regex() -> &'static Regex {
    static VALUE: OnceLock<Regex> = OnceLock::new();
    VALUE.get_or_init(|| Regex::new(r"[\x{4e00}-\x{9fff}]+").expect("中文正则"))
}

fn ascii_word_regex() -> &'static Regex {
    static VALUE: OnceLock<Regex> = OnceLock::new();
    VALUE.get_or_init(|| Regex::new(r"[a-z0-9]{2,}").expect("英文正则"))
}

/// 从问题中提取检索词：中文二元组、英文数字词与意图同义词。
pub fn question_terms(question: &str) -> Vec<String> {
    let text = question.to_lowercase();
    let mut terms: Vec<String> = Vec::new();
    let mut seen: std::collections::HashSet<String> = std::collections::HashSet::new();

    let add = |term: &str, terms: &mut Vec<String>, seen: &mut std::collections::HashSet<String>| {
        if term.is_empty() || STOP_TERMS.contains(&term) || seen.contains(term) {
            return;
        }
        terms.push(term.to_string());
        seen.insert(term.to_string());
    };

    for word in ascii_word_regex().find_iter(&text) {
        add(word.as_str(), &mut terms, &mut seen);
    }
    for run in chinese_run_regex().find_iter(&text) {
        let chars: Vec<char> = run.as_str().chars().collect();
        if (2..=4).contains(&chars.len()) {
            let whole: String = chars.iter().collect();
            add(&whole, &mut terms, &mut seen);
        }
        for pair in chars.windows(2) {
            let term: String = pair.iter().collect();
            add(&term, &mut terms, &mut seen);
        }
    }
    for group in INTENT_TERMS {
        if group.iter().any(|word| text.contains(word)) {
            for word in *group {
                add(word, &mut terms, &mut seen);
            }
        }
    }
    terms
}

/// 判断是否为总结、氛围、高频等概览类问题。
pub fn is_overview_question(question: &str) -> bool {
    OVERVIEW_KEYWORDS
        .iter()
        .any(|keyword| question.contains(keyword))
}

/// 从评论记录中检索来源评论，返回 (来源列表, 证据是否充分)。
pub fn select_evidence(
    question: &str,
    comments: &[Comment],
    limit: usize,
    contextual: bool,
) -> (Vec<Comment>, bool) {
    if comments.is_empty() {
        return (Vec::new(), false);
    }
    let terms = question_terms(question);
    let mut scored: Vec<(usize, usize, Comment)> = Vec::new();
    for (index, comment) in comments.iter().enumerate() {
        let content = comment.content.to_lowercase();
        let nickname = comment.nickname.to_lowercase();
        let mut score = 0usize;
        for term in &terms {
            if content.contains(term) {
                score += char_len(term).min(4);
            } else if nickname.contains(term) {
                score += 1;
            }
        }
        if score > 0 {
            scored.push((score, index, comment.clone()));
        }
    }
    if !scored.is_empty() {
        scored.sort_by(|left, right| {
            right
                .0
                .cmp(&left.0)
                .then_with(|| right.1.cmp(&left.1))
        });
        let selected = scored.into_iter().take(limit).map(|item| item.2).collect();
        return (selected, true);
    }
    if is_overview_question(question) || contextual {
        let selected = if limit == 0 {
            comments.to_vec()
        } else {
            let start = comments.len().saturating_sub(limit);
            comments[start..].to_vec()
        };
        return (selected, true);
    }
    (Vec::new(), false)
}

/// 把来源评论序列化为模型可引用的编号列表。
pub fn build_evidence_text(evidence: &[Comment]) -> String {
    evidence
        .iter()
        .enumerate()
        .map(|(index, comment)| {
            let content = comment.content.split_whitespace().collect::<Vec<_>>().join(" ");
            let nickname = if comment.nickname.is_empty() {
                "匿名"
            } else {
                comment.nickname.as_str()
            };
            format!(
                "[C{}] {}（{}）：{}",
                index + 1,
                nickname,
                comment.timestamp,
                content
            )
        })
        .collect::<Vec<_>>()
        .join("\n")
}

/// 生成来源卡片展示用的内容片段。
pub fn evidence_snippet(content: &str, limit: usize) -> String {
    let cleaned = content.split_whitespace().collect::<Vec<_>>().join(" ");
    if char_len(&cleaned) <= limit {
        return cleaned;
    }
    let snippet: String = cleaned.chars().take(limit).collect();
    format!("{snippet}…")
}

/// 默认来源数量。
pub fn default_limit() -> usize {
    config::EVIDENCE_LIMIT
}
