//! 集中配置：等价于 Python 版 `app/config.py`。
//!
//! 从基准目录的 `.env` 加载配置，环境变量优先；所有路径与规则常量保持
//! 与原实现一致，避免迁移后行为漂移。

use std::path::{Path, PathBuf};

/// 采集器批量 flush 间隔（毫秒）。
pub const FLUSH_INTERVAL_MS: u64 = 200;
/// 前端保留的最大 DOM 评论条数。
pub const MAX_FRONTEND_COMMENTS: usize = 500;
/// 前端保留的最大转写片段数。
pub const MAX_FRONTEND_TRANSCRIPTS: usize = 200;
/// AI 上下文阈值（字符数）。
pub const AI_CONTEXT_MAX_CHARS: usize = 24_000;

/// 抖音弹幕区候选选择器（2026-10-12 经真实直播间 DOM 实测验证）。
pub const CHAT_CONTAINER_SELECTORS: &[&str] = &[
    ".webcast-chatroom___list",
    "[class*='webcast-chatroom'] [class*='chat-list']",
    "[class*='webcast-chatroom___']",
    ".webcast-chatroom",
];

/// 单条评论项选择器。
pub const CHAT_ITEM_SELECTORS: &[&str] = &[
    ".webcast-chatroom___item_new",
    ".webcast-chatroom___item",
    "[class*='webcast-chatroom___message']",
];

/// 登录遮罩候选选择器。
pub const LOGIN_MASK_SELECTORS: &[&str] = &[
    "[class*='login-mask']",
    "[class*='login-panel']",
    "div[id*='login-clip']",
    "[class*='dy-account-close']",
];

/// 登录窗口地址。
pub const LOGIN_URL: &str = "https://www.douyin.com/";

/// 登录要求提示文案。
pub const LOGIN_HINT_TEXTS: &[&str] = &[
    "需先登录",
    "请先登录",
    "登录后参与",
    "登录后查看",
    "登录后才能",
    "登录即可",
];

/// 已登录头像候选选择器。
pub const LOGIN_AVATAR_SELECTORS: &[&str] = &[
    "[data-e2e='user-avatar']",
    "[data-e2e='user-info']",
    "[class*='user-avatar']",
];

/// 直播间不可用提示文案。
pub const LIVE_UNAVAILABLE_TEXTS: &[&str] = &[
    "直播已结束",
    "直播间已结束",
    "页面不存在",
    "内容不存在",
];

/// 单次回答最多返回的来源评论数。
pub const EVIDENCE_LIMIT: usize = 6;
/// 来源卡片展示的内容片段长度。
pub const EVIDENCE_SNIPPET_CHARS: usize = 160;

/// 最近窗口视图的分钟数。
pub const INSIGHT_WINDOW_MINUTES: i64 = 15;
/// 每条洞察最多附带的来源评论数。
pub const INSIGHT_SOURCE_LIMIT: usize = 5;
/// 重复问题最少出现次数。
pub const DUPLICATE_MIN_COUNT: usize = 2;
/// 高频词最少出现评论数。
pub const HIGH_FREQ_MIN_COUNT: usize = 3;
/// 高频词最多展示数量。
pub const HIGH_FREQ_LIMIT: usize = 10;

/// 价格意图关键词。
pub const INSIGHT_KEYWORDS_PRICE: &[&str] = &[
    "价格", "多少钱", "优惠", "便宜", "贵", "减", "折扣", "券", "福利",
    "秒杀", "原价", "到手价", "划算",
];
/// 库存意图关键词。
pub const INSIGHT_KEYWORDS_STOCK: &[&str] = &[
    "库存", "有货", "补货", "现货", "缺货", "没货", "加库存", "还有吗",
];
/// 下单意图关键词。
pub const INSIGHT_KEYWORDS_ORDER: &[&str] = &[
    "下单", "链接", "购买", "怎么买", "购物车", "小黄车", "订单", "付款",
    "支付", "拍一", "拍下",
];
/// 商品意图关键词。
pub const INSIGHT_KEYWORDS_PRODUCT: &[&str] = &[
    "商品", "规格", "尺码", "颜色", "型号", "款式", "面料", "材质", "成分",
];

/// 负面反馈关键词。
pub const NEGATIVE_KEYWORDS: &[&str] = &[
    "太贵", "不好", "差评", "失望", "退货", "退款", "骗", "假货", "垃圾",
    "难用", "没效果", "不行", "坑", "投诉", "翻车", "质量差", "不划算",
    "难看", "难吃", "难喝", "尺码不准", "不值",
];

/// 高频词统计时忽略的口语虚词。
pub const INSIGHT_FREQ_STOPWORDS: &[&str] = &[
    "这个", "那个", "可以", "什么", "怎么", "多少", "有没有", "主播", "大家",
    "我们", "你们", "他们", "一个", "不是", "就是", "还是", "真的", "感觉",
    "觉得", "已经", "没有", "现在", "今天", "明天", "时候", "的话", "这么",
    "那么", "为什么", "哪个", "哪些", "一下", "两个", "三个", "知道", "喜欢",
    "谢谢", "支持", "哈哈", "好的", "应该", "可能", "然后", "因为", "所以",
];

/// 行动状态顺序与展示文案。
pub const ACTION_STATUSES: &[&str] = &["pending", "answered", "ignored", "important"];
pub const ACTION_STATUS_LABELS: &[(&str, &str)] = &[
    ("pending", "待回答"),
    ("answered", "已回答"),
    ("ignored", "已忽略"),
    ("important", "重点"),
];

/// 主播语音采集配置。
pub const AUDIO_SAMPLE_RATE: u32 = 16_000;
pub const AUDIO_CHUNK_SECONDS: f64 = 6.0;
pub const AUDIO_SILENCE_RMS: f64 = 0.003;
pub const AUDIO_VIDEO_SELECTOR: &str = "video";

/// 测试样例直播间。
pub const SAMPLE_LIVE_URL: &str = "https://live.douyin.com/278228793217";

/// 返回某条规则对应的关键词列表。
pub fn insight_keywords(rule: &str) -> &'static [&'static str] {
    match rule {
        "price" => INSIGHT_KEYWORDS_PRICE,
        "stock" => INSIGHT_KEYWORDS_STOCK,
        "order" => INSIGHT_KEYWORDS_ORDER,
        "product" => INSIGHT_KEYWORDS_PRODUCT,
        "negative" => NEGATIVE_KEYWORDS,
        _ => &[],
    }
}

/// 运行时配置。
#[derive(Debug, Clone)]
pub struct Config {
    pub base_dir: PathBuf,
    pub deepseek_api_key: String,
    pub deepseek_base_url: String,
    pub deepseek_model: String,
    pub ai_provider: String,
    pub dashscope_api_key: String,
    pub dashscope_asr_model: String,
    pub dashscope_asr_language: String,
    pub dashscope_base_url: String,
    pub browser_data_dir: PathBuf,
    pub data_dir: PathBuf,
    pub comments_file: PathBuf,
    pub diagnostics_dir: PathBuf,
    pub transcripts_file: PathBuf,
    pub actions_db: PathBuf,
    pub reports_dir: PathBuf,
    pub search_db: PathBuf,
}

impl Config {
    /// 按基准目录加载配置；`.env` 不覆盖已存在的环境变量。
    pub fn load(base_dir: impl AsRef<Path>) -> Self {
        let base_dir = base_dir.as_ref().to_path_buf();
        let _ = dotenvy::from_path(base_dir.join(".env"));
        let data_dir = base_dir.join("data");
        Self {
            deepseek_api_key: env("DEEPSEEK_API_KEY", ""),
            deepseek_base_url: env("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            deepseek_model: env("DEEPSEEK_MODEL", "deepseek-chat"),
            ai_provider: env("AI_PROVIDER", "deepseek").to_lowercase(),
            dashscope_api_key: env("DASHSCOPE_API_KEY", ""),
            dashscope_asr_model: env("DASHSCOPE_ASR_MODEL", "qwen3-asr-flash"),
            dashscope_asr_language: env("DASHSCOPE_ASR_LANGUAGE", "zh"),
            dashscope_base_url: env(
                "DASHSCOPE_BASE_URL",
                "https://dashscope.aliyuncs.com",
            ),
            browser_data_dir: base_dir.join("browser_data"),
            comments_file: data_dir.join("comments.jsonl"),
            diagnostics_dir: data_dir.join("diagnostics"),
            transcripts_file: data_dir.join("transcripts.jsonl"),
            actions_db: data_dir.join("actions.db"),
            reports_dir: data_dir.join("reports"),
            search_db: data_dir.join("search.db"),
            data_dir,
            base_dir,
        }
    }

    /// AI 问答是否就绪。
    pub fn ai_ready(&self) -> bool {
        !self.deepseek_api_key.trim().is_empty()
    }

    /// 语音识别是否就绪。
    pub fn asr_ready(&self) -> bool {
        !self.dashscope_api_key.trim().is_empty()
    }
}

fn env(key: &str, default: &str) -> String {
    std::env::var(key)
        .map(|value| value.trim().to_string())
        .unwrap_or_else(|_| default.to_string())
}
