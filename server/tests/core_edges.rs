//! 数据层边界测试：评论存储、查询索引、行动队列、转写存储。

use douyin_assistant::actions::ActionStore;
use douyin_assistant::models::{Comment, TranscriptSegment};
use douyin_assistant::query::{SearchIndex, SearchParams};
use douyin_assistant::storage::CommentStore;
use douyin_assistant::transcript::TranscriptStore;

fn fixtures() -> Vec<Comment> {
    let text = std::fs::read_to_string(format!(
        "{}/tests/fixtures/comments.json",
        env!("CARGO_MANIFEST_DIR")
    ))
    .expect("评论夹具");
    serde_json::from_str(&text).expect("解析评论夹具")
}

fn sample_comment(id: &str, content: &str, nickname: &str, timestamp: &str) -> Comment {
    Comment {
        id: id.to_string(),
        nickname: nickname.to_string(),
        content: content.to_string(),
        timestamp: timestamp.to_string(),
    }
}

#[tokio::test]
async fn comment_store_persists_restores_and_queries() {
    let dir = tempfile::tempdir().expect("临时目录");
    let path = dir.path().join("comments.jsonl");
    let store = CommentStore::new(path.clone());
    let comments = vec![
        sample_comment("a", "第一条", "小明", "2026-10-12T10:00:00"),
        sample_comment("b", "第二条", "小红", "2026-10-12T10:00:01"),
    ];
    assert_eq!(store.add_many(comments.clone()).await, 2);
    assert_eq!(store.count().await, 2);
    assert_eq!(store.get_recent(1).await[0].id, "b");
    assert_eq!(store.get_all().await.len(), 2);
    assert_eq!(store.get_by_id("a").await.unwrap().content, "第一条");

    let lines = std::fs::read_to_string(&path).expect("读取落盘文件");
    assert_eq!(lines.lines().count(), 2);
    assert!(lines.contains("第一条"));

    let restored = CommentStore::new(path);
    restored.restore(comments).await;
    assert_eq!(restored.count().await, 2);
}

#[tokio::test]
async fn ai_prompt_truncates_from_recent_comments() {
    let dir = tempfile::tempdir().expect("临时目录");
    let store = CommentStore::new(dir.path().join("comments.jsonl"));
    let long_text = "内容".repeat(100);
    let comments: Vec<Comment> = (0..300)
        .map(|index| {
            sample_comment(
                &format!("c{index}"),
                &long_text,
                "主播",
                "2026-10-12T10:00:00",
            )
        })
        .collect();
    store.add_many(comments).await;
    let (text, truncated) = store.for_ai_prompt().await;
    assert!(truncated);
    assert!(text.starts_with("[注意：共 300 条评论，仅保留最近 "));
    assert!(text.contains("较早的 "));
    assert!(text.contains("主播: 内容"));
    assert!(text.chars().count() <= 24_050);
}

#[test]
fn search_index_filters_orders_and_reuses_fingerprint() {
    let dir = tempfile::tempdir().expect("临时目录");
    let index = SearchIndex::new(dir.path().join("search.db"));
    let comments = fixtures();
    assert_eq!(index.rebuild(&comments, "room-a").unwrap(), 13);

    let (items, total) = index
        .search(&SearchParams {
            q: Some("价格".to_string()),
            limit: 100,
            ..Default::default()
        })
        .unwrap();
    assert_eq!(total, 3);
    assert_eq!(items[0].id, "c11");
    assert!(items[0].intents.iter().any(|item| item == "price"));

    let (_, total) = index
        .search(&SearchParams {
            intent: Some("price".to_string()),
            limit: 100,
            ..Default::default()
        })
        .unwrap();
    assert_eq!(total, 7);

    let (_, total) = index
        .search(&SearchParams {
            nickname: Some("小红".to_string()),
            limit: 100,
            ..Default::default()
        })
        .unwrap();
    assert_eq!(total, 3);

    let start = douyin_assistant::query::ensure_utc(Some("2026-10-12T09:50:00"))
        .unwrap()
        .unwrap();
    let end = douyin_assistant::query::ensure_utc(Some("2026-10-12T09:55:00"))
        .unwrap()
        .unwrap();
    let (items, total) = index
        .search(&SearchParams {
            start_epoch: Some(start),
            end_epoch: Some(end),
            limit: 100,
            ..Default::default()
        })
        .unwrap();
    assert_eq!(total, 5);
    assert_eq!(items[0].id, "c4");

    let (page_one, total) = index
        .search(&SearchParams {
            limit: 2,
            offset: 1,
            ..Default::default()
        })
        .unwrap();
    assert_eq!(total, 13);
    assert_eq!(page_one[0].id, "c11");

    let (_, total) = index
        .search(&SearchParams {
            room_id: Some("room-a".to_string()),
            limit: 100,
            ..Default::default()
        })
        .unwrap();
    assert_eq!(total, 13);

    assert!(index.rebuild_if_needed(&comments, "v1").unwrap());
    assert!(!index.rebuild_if_needed(&comments, "v1").unwrap());
    assert!(index.rebuild_if_needed(&comments, "v2").unwrap());
    assert_eq!(index.count().unwrap(), 13);
}

#[test]
fn action_store_lifecycle() {
    let dir = tempfile::tempdir().expect("临时目录");
    let store = ActionStore::new(dir.path().join("actions.db"));
    let created = store
        .set_status(
            "comment",
            "c0",
            "pending",
            "这个价格有点贵",
            "小明",
            "这个价格有点贵",
            &["c0".to_string()],
        )
        .expect("写入行动");
    assert_eq!(created.status, "pending");
    assert_eq!(created.source_ids, vec!["c0"]);

    let counts = store.counts().expect("计数");
    assert_eq!(counts.pending, 1);
    assert_eq!(counts.total, 1);

    let listed = store.list(Some("comment"), Some("pending"), None, None).unwrap();
    assert_eq!(listed.len(), 1);
    let keyword = store.list(None, None, None, Some("价格")).unwrap();
    assert_eq!(keyword.len(), 1);

    let updated = store
        .set_status(
            "comment",
            "c0",
            "answered",
            "这个价格有点贵",
            "小明",
            "这个价格有点贵",
            &["c0".to_string()],
        )
        .expect("更新行动");
    assert_eq!(updated.status, "answered");
    assert_eq!(store.counts().unwrap().answered, 1);
    assert!(store.remove("comment", "c0").unwrap());
    assert!(!store.remove("comment", "c0").unwrap());
    assert_eq!(store.counts().unwrap().total, 0);
    assert!(store
        .set_status("comment", "c1", "unknown", "", "", "", &[])
        .is_err());
}

#[tokio::test]
async fn transcript_store_appends_and_restores() {
    let dir = tempfile::tempdir().expect("临时目录");
    let path = dir.path().join("transcripts.jsonl");
    let store = TranscriptStore::new(path.clone());
    let segment = TranscriptSegment {
        id: "t0".to_string(),
        text: "欢迎来到直播间".to_string(),
        started_at: "2026-10-12T09:49:00".to_string(),
        ended_at: "2026-10-12T09:49:06".to_string(),
        created_at: "2026-10-12T09:49:07".to_string(),
        source: "qwen3-asr-flash".to_string(),
    };
    store.add(segment.clone()).await;
    assert_eq!(store.count().await, 1);
    assert_eq!(store.get_recent(1).await[0].text, "欢迎来到直播间");
    let lines = std::fs::read_to_string(&path).expect("读取转写文件");
    assert_eq!(lines.lines().count(), 1);

    let restored = TranscriptStore::new(path);
    restored.restore(vec![segment]).await;
    assert_eq!(restored.get_all().await.len(), 1);
}

#[test]
fn jsonl_skips_bad_lines() {
    let dir = tempfile::tempdir().expect("临时目录");
    let path = dir.path().join("comments.jsonl");
    std::fs::write(
        &path,
        "{\"id\":\"a\",\"nickname\":\"小明\",\"content\":\"ok\",\"timestamp\":\"t\"}\n\
         not-json\n\
         \n",
    )
    .expect("写入");
    let items: Vec<Comment> = douyin_assistant::jsonl::load_jsonl(&path, "评论");
    assert_eq!(items.len(), 1);
    assert_eq!(items[0].id, "a");
}

#[test]
fn reads_python_written_index() {
    let dir = tempfile::tempdir().expect("临时目录");
    let path = dir.path().join("search.db");
    std::fs::copy(
        format!(
            "{}/tests/fixtures/search_python.db",
            env!("CARGO_MANIFEST_DIR")
        ),
        &path,
    )
    .expect("复制 Python 索引夹具");
    let index = SearchIndex::new(path);
    let (_, total) = index
        .search(&SearchParams {
            q: Some("价格".to_string()),
            limit: 100,
            ..Default::default()
        })
        .unwrap();
    assert_eq!(total, 3);
    let (_, total) = index
        .search(&SearchParams {
            intent: Some("price".to_string()),
            limit: 100,
            ..Default::default()
        })
        .unwrap();
    assert_eq!(total, 7);
    let (_, total) = index
        .search(&SearchParams {
            room_id: Some("room-a".to_string()),
            limit: 100,
            ..Default::default()
        })
        .unwrap();
    assert_eq!(total, 13);
}

#[test]
fn report_service_rejects_traversal() {
    let dir = tempfile::tempdir().expect("临时目录");
    let service = douyin_assistant::report::ReportService::new(dir.path().join("reports"));
    std::fs::create_dir_all(dir.path().join("reports")).unwrap();
    std::fs::write(dir.path().join("outside.txt"), b"x").unwrap();
    assert!(service.resolve("outside.txt").is_none());
    assert!(service.resolve("missing.md").is_none());
}

#[test]
fn evaluation_rounding_matches_python() {
    assert_eq!(douyin_assistant::util::round4(0.03125), 0.0312);
    assert_eq!(douyin_assistant::util::round4(0.0625), 0.0625);
}
