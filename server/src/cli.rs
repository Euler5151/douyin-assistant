//! 本地查询、洞察与评测命令行工具。

use std::path::PathBuf;
use std::time::UNIX_EPOCH;

use clap::{Args, Parser, Subcommand};
use serde_json::{json, Value};

use crate::config::Config;
use crate::evaluation::{default_golden_path, run_evaluation};
use crate::insights::analyze_insights;
use crate::query::{ensure_utc, to_comments, SearchIndex, SearchParams};
use crate::storage::load_history_from_file;
use crate::util::{format_cli_time, now_local};

/// 命令行参数。
#[derive(Debug, Parser)]
#[command(name = "douyin-assistant", about = "抖音直播助手 Rust 后端")]
pub struct Cli {
    /// 项目基准目录，默认当前工作目录。
    #[arg(long, global = true)]
    pub base_dir: Option<PathBuf>,
    #[command(subcommand)]
    pub command: Commands,
}

#[derive(Debug, Subcommand)]
pub enum Commands {
    /// 启动 Web 服务。
    Serve(ServeArgs),
    /// 查询本地评论。
    Query(QueryArgs),
    /// 对查询结果生成洞察。
    Insights(QueryArgs),
    /// 运行黄金集评测。
    Eval(EvalArgs),
}

#[derive(Debug, Args)]
pub struct ServeArgs {
    #[arg(long, default_value = "127.0.0.1")]
    pub host: String,
    #[arg(long, default_value_t = 8765)]
    pub port: u16,
    #[arg(long)]
    pub no_open: bool,
}

#[derive(Debug, Args, Clone)]
pub struct QueryArgs {
    #[arg(long)]
    pub q: Option<String>,
    #[arg(long)]
    pub nickname: Option<String>,
    #[arg(long)]
    pub start: Option<String>,
    #[arg(long)]
    pub end: Option<String>,
    #[arg(long)]
    pub intent: Option<String>,
    #[arg(long)]
    pub room_id: Option<String>,
    #[arg(long)]
    pub json: bool,
    #[arg(long, default_value_t = 50)]
    pub limit: i64,
    #[arg(long, default_value_t = 0)]
    pub offset: i64,
}

#[derive(Debug, Args)]
pub struct EvalArgs {
    #[arg(long)]
    pub file: Option<PathBuf>,
    #[arg(long)]
    pub json: bool,
}

/// 执行命令，返回退出码。
pub async fn run(cli: Cli) -> i32 {
    let base_dir = match cli.base_dir {
        Some(path) => path,
        None => match std::env::current_dir() {
            Ok(path) => path,
            Err(error) => {
                eprintln!("无法确定基准目录：{error}");
                return 1;
            }
        },
    };
    let config = Config::load(&base_dir);
    match cli.command {
        Commands::Serve(args) => match crate::server::serve(config, &args.host, args.port, args.no_open).await {
            Ok(()) => 0,
            Err(error) => {
                eprintln!("{error}");
                1
            }
        },
        Commands::Query(args) => query(&config, &args),
        Commands::Insights(args) => insights(&config, &args),
        Commands::Eval(args) => eval(&config, &args),
    }
}

fn index_for(config: &Config) -> Result<SearchIndex, String> {
    let path = &config.comments_file;
    let fingerprint = if path.exists() {
        let metadata = std::fs::metadata(path).map_err(|error| error.to_string())?;
        let modified = metadata
            .modified()
            .map_err(|error| error.to_string())?
            .duration_since(UNIX_EPOCH)
            .map_err(|error| error.to_string())?
            .as_nanos();
        format!("{modified}:{}", metadata.len())
    } else {
        "empty".to_string()
    };
    let comments = load_history_from_file(path);
    let index = SearchIndex::new(config.search_db.clone());
    index
        .rebuild_if_needed(&comments, &fingerprint)
        .map_err(|error| format!("重建查询索引失败：{error}"))?;
    Ok(index)
}

fn search(
    config: &Config,
    args: &QueryArgs,
    limit: usize,
    offset: usize,
) -> Result<(Vec<crate::query::SearchItem>, usize), String> {
    let start_epoch = ensure_utc(args.start.as_deref())?;
    let end_epoch = ensure_utc(args.end.as_deref())?;
    let index = index_for(config)?;
    index
        .search(&SearchParams {
            q: args.q.clone(),
            nickname: args.nickname.clone(),
            start_epoch,
            end_epoch,
            intent: args.intent.clone(),
            room_id: args.room_id.clone(),
            limit,
            offset,
        })
        .map_err(|error| format!("查询失败：{error}"))
}

fn query(config: &Config, args: &QueryArgs) -> i32 {
    let limit = args.limit.clamp(1, 1000) as usize;
    let offset = args.offset.max(0) as usize;
    let (items, total) = match search(config, args, limit, offset) {
        Ok(value) => value,
        Err(error) => {
            eprintln!("{error}");
            return 2;
        }
    };
    if args.json {
        let payload = json!({"total": total, "comments": items});
        println!("{}", serde_json::to_string_pretty(&payload).unwrap_or_default());
        return 0;
    }
    println!("共 {total} 条");
    for item in items {
        let intents = if item.intents.is_empty() {
            "-".to_string()
        } else {
            item.intents.join(",")
        };
        let nickname = if item.nickname.is_empty() {
            "匿名"
        } else {
            item.nickname.as_str()
        };
        println!(
            "{} | {} | {} | {}",
            format_cli_time(&item.timestamp),
            nickname,
            item.content,
            intents
        );
    }
    0
}

fn insights(config: &Config, args: &QueryArgs) -> i32 {
    let (items, total) = match search(config, args, 5000, 0) {
        Ok(value) => value,
        Err(error) => {
            eprintln!("{error}");
            return 2;
        }
    };
    let analysis = match analyze_insights(&to_comments(&items), "all", now_local()) {
        Ok(value) => value,
        Err(error) => {
            eprintln!("{error}");
            return 2;
        }
    };
    let payload: Value = json!({
        "total": total,
        "truncated": total > items.len(),
        "window": analysis.window,
        "insights": analysis.insights
    });
    if args.json {
        println!("{}", serde_json::to_string_pretty(&payload).unwrap_or_default());
        return 0;
    }
    let count = payload["insights"].as_array().map(Vec::len).unwrap_or(0);
    println!("共 {total} 条评论，{count} 条洞察");
    if let Some(insights) = payload["insights"].as_array() {
        for item in insights {
            println!(
                "- [{}] {}：{} 条",
                item["rule"].as_str().unwrap_or_default(),
                item["title"].as_str().unwrap_or_default(),
                item["count"].as_u64().unwrap_or(0)
            );
        }
    }
    0
}

fn eval(config: &Config, args: &EvalArgs) -> i32 {
    let path = args
        .file
        .clone()
        .unwrap_or_else(|| default_golden_path(&config.base_dir));
    let result = match run_evaluation(&path) {
        Ok(value) => value,
        Err(error) => {
            eprintln!("{error}");
            return 1;
        }
    };
    if args.json {
        let payload = serde_json::to_value(&result).unwrap_or(Value::Null);
        println!("{}", serde_json::to_string_pretty(&payload).unwrap_or_default());
        return 0;
    }
    println!("黄金集：{}", result.version);
    println!(
        "意图案例：{}；完全匹配准确率：{}",
        result.intents.cases,
        py_float(result.intents.accuracy)
    );
    println!(
        "意图 micro：precision={} recall={} f1={}",
        py_float(result.intents.micro.precision),
        py_float(result.intents.micro.recall),
        py_float(result.intents.micro.f1)
    );
    println!(
        "证据命中：{}/{}，命中率={}",
        result.evidence.hits,
        result.evidence.cases,
        py_float(result.evidence.hit_rate)
    );
    0
}

fn py_float(value: f64) -> String {
    format!("{value:?}")
}
