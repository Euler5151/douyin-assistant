//! 报告公共结构与分组辅助：章节标题、状态顺序与按规则/状态分组。

use std::collections::HashMap;

use crate::actions::ActionRecord;
use crate::config;
use crate::insights::Insight;

/// 分类洞察的章节标题。
pub const RULE_SECTION_TITLES: &[(&str, &str)] = &[
    ("price", "价格与优惠"),
    ("stock", "库存与补货"),
    ("order", "下单与购买"),
    ("product", "商品与规格"),
    ("negative", "负面反馈"),
];

/// 行动状态顺序。
pub const STATUS_ORDER: &[&str] = config::ACTION_STATUSES;

pub fn by_rule<'a>(insights: &'a [Insight], rule: &str) -> Vec<&'a Insight> {
    insights
        .iter()
        .filter(|item| item.rule == rule)
        .collect()
}

pub fn actions_by_status<'a>(
    actions: &'a [ActionRecord],
) -> HashMap<&'a str, Vec<&'a ActionRecord>> {
    let mut grouped: HashMap<&str, Vec<&ActionRecord>> = HashMap::new();
    for status in STATUS_ORDER {
        grouped.insert(status, Vec::new());
    }
    for action in actions {
        if let Some(items) = grouped.get_mut(action.status.as_str()) {
            items.push(action);
        }
    }
    grouped
}

/// 行动状态的展示文案。
pub fn status_label(status: &str) -> &'static str {
    config::ACTION_STATUS_LABELS
        .iter()
        .find(|(key, _)| *key == status)
        .map(|(_, label)| *label)
        .unwrap_or("")
}

/// 规则名对应的行动状态文案；未匹配时返回 None。
pub fn rule_status_label(rule: &str) -> Option<&'static str> {
    config::ACTION_STATUS_LABELS
        .iter()
        .find(|(key, _)| *key == rule)
        .map(|(_, label)| *label)
}
