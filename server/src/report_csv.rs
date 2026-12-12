//! 报告 CSV 导出。

use crate::actions::ActionRecord;
use crate::models::Comment;
use crate::util::{csv_cell, csv_line};

/// 评论 CSV（带 BOM，便于 Excel 打开）。
pub fn build_comments_csv(comments: &[Comment]) -> String {
    let mut output = String::from("\u{feff}");
    output.push_str(&csv_line(&[
        "id".to_string(),
        "nickname".to_string(),
        "content".to_string(),
        "timestamp".to_string(),
    ]));
    output.push_str("\r\n");
    for comment in comments {
        output.push_str(&csv_line(&[
            csv_cell(&comment.id),
            csv_cell(&comment.nickname),
            csv_cell(&comment.content),
            csv_cell(&comment.timestamp),
        ]));
        output.push_str("\r\n");
    }
    output
}

/// 行动清单 CSV（带 BOM）。
pub fn build_actions_csv(actions: &[ActionRecord]) -> String {
    let mut output = String::from("\u{feff}");
    output.push_str(&csv_line(&[
        "target_type".to_string(),
        "target_id".to_string(),
        "status".to_string(),
        "label".to_string(),
        "nickname".to_string(),
        "content".to_string(),
        "source_ids".to_string(),
        "updated_at".to_string(),
    ]));
    output.push_str("\r\n");
    for action in actions {
        output.push_str(&csv_line(&[
            csv_cell(&action.target_type),
            csv_cell(&action.target_id),
            csv_cell(&action.status),
            csv_cell(&action.label),
            csv_cell(&action.nickname),
            csv_cell(&action.content),
            csv_cell(&action.source_ids.join("|")),
            csv_cell(&action.updated_at),
        ]));
        output.push_str("\r\n");
    }
    output
}
