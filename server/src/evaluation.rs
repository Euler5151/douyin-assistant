//! 规则与证据检索评测。
//!
//! 黄金集为合成评论，只用于可复现的规则回归和证据命中率记录，
//! 不代表真实直播间的模型效果或线上分布。

use std::collections::HashSet;
use std::path::{Path, PathBuf};

use serde::{Deserialize, Serialize};

use crate::evidence::select_evidence;
use crate::insights::classify_intents;
use crate::models::Comment;
use crate::util::round4;

/// 意图标签顺序。
pub const INTENT_LABELS: &[&str] = &["price", "stock", "order", "product", "negative"];

/// 默认黄金集路径。
pub fn default_golden_path(base_dir: &Path) -> PathBuf {
    base_dir
        .join("course_materials")
        .join("golden_set_intent_evidence.json")
}

#[derive(Debug, Deserialize)]
pub struct GoldenComment {
    pub id: String,
    #[serde(default)]
    pub nickname: String,
    #[serde(default)]
    pub content: String,
    #[serde(default)]
    pub timestamp: String,
}

#[derive(Debug, Deserialize)]
pub struct IntentCase {
    #[serde(default)]
    pub text: String,
    #[serde(default)]
    pub intents: Vec<String>,
}

#[derive(Debug, Deserialize)]
pub struct EvidenceCase {
    #[serde(default)]
    pub question: String,
    #[serde(default)]
    pub expected_ids: Vec<String>,
}

#[derive(Debug, Deserialize)]
pub struct GoldenSet {
    #[serde(default)]
    pub version: String,
    #[serde(default)]
    pub note: String,
    #[serde(default)]
    pub comments: Vec<GoldenComment>,
    #[serde(default)]
    pub intent_cases: Vec<IntentCase>,
    #[serde(default)]
    pub evidence_cases: Vec<EvidenceCase>,
}

/// 单标签指标。
#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct LabelMetrics {
    pub tp: usize,
    pub fp: usize,
    #[serde(rename = "fn")]
    pub false_negatives: usize,
    pub precision: f64,
    pub recall: f64,
    pub f1: f64,
}

impl Default for LabelMetrics {
    fn default() -> Self {
        Self {
            tp: 0,
            fp: 0,
            false_negatives: 0,
            precision: 0.0,
            recall: 0.0,
            f1: 0.0,
        }
    }
}

/// 分标签指标。
#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct PerLabel {
    pub price: LabelMetrics,
    pub stock: LabelMetrics,
    pub order: LabelMetrics,
    pub product: LabelMetrics,
    pub negative: LabelMetrics,
}

/// micro 指标。
#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct MicroMetrics {
    pub precision: f64,
    pub recall: f64,
    pub f1: f64,
}

/// 意图未命中明细。
#[derive(Debug, Clone, Serialize, PartialEq, Eq)]
pub struct IntentMiss {
    pub text: String,
    pub expected: Vec<String>,
    pub predicted: Vec<String>,
}

/// 意图评测结果。
#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct IntentResult {
    pub cases: usize,
    pub accuracy: f64,
    pub micro: MicroMetrics,
    pub per_label: PerLabel,
    pub misses: Vec<IntentMiss>,
}

/// 证据命中明细。
#[derive(Debug, Clone, Serialize, PartialEq, Eq)]
pub struct EvidenceDetail {
    pub question: String,
    pub expected: Vec<String>,
    pub returned: Vec<String>,
    pub sufficient: bool,
    pub hit: bool,
}

/// 证据评测结果。
#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct EvidenceResult {
    pub cases: usize,
    pub hits: usize,
    pub hit_rate: f64,
    pub details: Vec<EvidenceDetail>,
}

/// 完整评测结果。
#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct EvaluationResult {
    pub version: String,
    pub note: String,
    pub intents: IntentResult,
    pub evidence: EvidenceResult,
}

fn ratio(numerator: usize, denominator: usize) -> f64 {
    if denominator == 0 {
        0.0
    } else {
        round4(numerator as f64 / denominator as f64)
    }
}

fn f1_score(precision: f64, recall: f64) -> f64 {
    if precision + recall == 0.0 {
        0.0
    } else {
        round4(2.0 * precision * recall / (precision + recall))
    }
}

/// 计算意图识别的 precision/recall/F1 与完全匹配准确率。
pub fn evaluate_intents(cases: &[IntentCase]) -> IntentResult {
    let mut metrics = PerLabel {
        price: LabelMetrics::default(),
        stock: LabelMetrics::default(),
        order: LabelMetrics::default(),
        product: LabelMetrics::default(),
        negative: LabelMetrics::default(),
    };
    let mut misses = Vec::new();
    let mut exact = 0usize;
    for case in cases {
        let expected: HashSet<&str> = case.intents.iter().map(String::as_str).collect();
        let predicted_list = classify_intents(&case.text);
        let predicted: HashSet<&str> = predicted_list.iter().map(String::as_str).collect();
        if expected == predicted {
            exact += 1;
        } else {
            let mut expected_sorted: Vec<String> =
                expected.iter().map(|item| (*item).to_string()).collect();
            expected_sorted.sort();
            let mut predicted_sorted = predicted_list.clone();
            predicted_sorted.sort();
            misses.push(IntentMiss {
                text: case.text.clone(),
                expected: expected_sorted,
                predicted: predicted_sorted,
            });
        }
        for (label, target) in [
            ("price", &mut metrics.price),
            ("stock", &mut metrics.stock),
            ("order", &mut metrics.order),
            ("product", &mut metrics.product),
            ("negative", &mut metrics.negative),
        ] {
            let in_expected = expected.contains(label);
            let in_predicted = predicted.contains(label);
            if in_expected && in_predicted {
                target.tp += 1;
            } else if in_predicted {
                target.fp += 1;
            } else if in_expected {
                target.false_negatives += 1;
            }
        }
    }

    let mut total_tp = 0usize;
    let mut total_fp = 0usize;
    let mut total_fn = 0usize;
    for target in [
        &mut metrics.price,
        &mut metrics.stock,
        &mut metrics.order,
        &mut metrics.product,
        &mut metrics.negative,
    ] {
        target.precision = ratio(target.tp, target.tp + target.fp);
        target.recall = ratio(target.tp, target.tp + target.false_negatives);
        target.f1 = f1_score(target.precision, target.recall);
        total_tp += target.tp;
        total_fp += target.fp;
        total_fn += target.false_negatives;
    }
    let micro_precision = ratio(total_tp, total_tp + total_fp);
    let micro_recall = ratio(total_tp, total_tp + total_fn);

    IntentResult {
        cases: cases.len(),
        accuracy: ratio(exact, cases.len()),
        micro: MicroMetrics {
            precision: micro_precision,
            recall: micro_recall,
            f1: f1_score(micro_precision, micro_recall),
        },
        per_label: metrics,
        misses,
    }
}

/// 计算问题到来源评论的命中率。
pub fn evaluate_evidence(
    comments: &[Comment],
    cases: &[EvidenceCase],
    limit: usize,
) -> EvidenceResult {
    let mut details = Vec::new();
    let mut hits = 0usize;
    for case in cases {
        let expected: HashSet<String> = case.expected_ids.iter().cloned().collect();
        let (evidence, sufficient) = select_evidence(&case.question, comments, limit, false);
        let returned: Vec<String> = evidence.iter().map(|item| item.id.clone()).collect();
        let returned_set: HashSet<String> = returned.iter().cloned().collect();
        let hit = !expected.is_disjoint(&returned_set);
        if hit {
            hits += 1;
        }
        let mut expected_sorted: Vec<String> = expected.into_iter().collect();
        expected_sorted.sort();
        details.push(EvidenceDetail {
            question: case.question.clone(),
            expected: expected_sorted,
            returned,
            sufficient,
            hit,
        });
    }
    EvidenceResult {
        cases: cases.len(),
        hits,
        hit_rate: ratio(hits, cases.len()),
        details,
    }
}

/// 读取黄金集 JSON。
pub fn load_golden_set(path: &Path) -> Result<GoldenSet, String> {
    let content = std::fs::read_to_string(path)
        .map_err(|error| format!("读取黄金集失败：{error}"))?;
    serde_json::from_str(&content).map_err(|error| format!("解析黄金集失败：{error}"))
}

/// 运行意图与证据两部分评测。
pub fn run_evaluation(path: &Path) -> Result<EvaluationResult, String> {
    let data = load_golden_set(path)?;
    let comments: Vec<Comment> = data
        .comments
        .iter()
        .map(|item| Comment {
            id: item.id.clone(),
            nickname: item.nickname.clone(),
            content: item.content.clone(),
            timestamp: item.timestamp.clone(),
        })
        .collect();
    Ok(EvaluationResult {
        version: data.version,
        note: data.note,
        intents: evaluate_intents(&data.intent_cases),
        evidence: evaluate_evidence(&comments, &data.evidence_cases, 3),
    })
}
