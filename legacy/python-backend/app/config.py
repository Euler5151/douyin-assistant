"""集中配置：dotenv 加载、路径常量、选择器候选、测试样例 URL。"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# 项目根目录（app/ 的上一级）
BASE_DIR = Path(__file__).resolve().parent.parent

# 加载项目根目录下的 .env（若存在）
load_dotenv(BASE_DIR / ".env")

# ---------------------------------------------------------------------------
# DeepSeek 配置
# ---------------------------------------------------------------------------
DEEPSEEK_API_KEY: str = os.getenv("DEEPSEEK_API_KEY", "").strip()
DEEPSEEK_BASE_URL: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip()
DEEPSEEK_MODEL: str = os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip()

# 文本问答提供商（当前仅支持云端 deepseek；本地模型不作为默认路径）
AI_PROVIDER: str = os.getenv("AI_PROVIDER", "deepseek").strip().lower()

# ---------------------------------------------------------------------------
# DashScope 语音识别配置（主播语音转写）
# ---------------------------------------------------------------------------
DASHSCOPE_API_KEY: str = os.getenv("DASHSCOPE_API_KEY", "").strip()
DASHSCOPE_ASR_MODEL: str = os.getenv("DASHSCOPE_ASR_MODEL", "qwen3-asr-flash").strip()
DASHSCOPE_ASR_LANGUAGE: str = os.getenv("DASHSCOPE_ASR_LANGUAGE", "zh").strip()

# ---------------------------------------------------------------------------
# 路径常量
# ---------------------------------------------------------------------------
BROWSER_DATA_DIR: Path = BASE_DIR / "browser_data"   # Playwright 持久化用户数据目录
DATA_DIR: Path = BASE_DIR / "data"                  # 评论 JSONL 落盘目录
COMMENTS_FILE: Path = DATA_DIR / "comments.jsonl"
DIAGNOSTICS_DIR: Path = DATA_DIR / "diagnostics"    # 选择器诊断快照目录
TRANSCRIPTS_FILE: Path = DATA_DIR / "transcripts.jsonl"  # 主播语音转写文本

# ---------------------------------------------------------------------------
# 采集配置
# ---------------------------------------------------------------------------
FLUSH_INTERVAL_MS: int = 200          # Collector 批量 flush 间隔（毫秒）
MAX_FRONTEND_COMMENTS: int = 500      # 前端保留的最大 DOM 评论条数
MAX_FRONTEND_TRANSCRIPTS: int = 200   # 前端保留的最大转写片段数

# AI 上下文阈值（字符数估算），超过则保留最近 N 条并提示已截断
AI_CONTEXT_MAX_CHARS: int = 24_000

# 抖音弹幕区候选选择器（2026-10-12 经真实直播间 DOM 实测验证，见 spec/002）
# 列表容器：评论区滚动容器，首个命中的生效
CHAT_CONTAINER_SELECTORS: list[str] = [
    ".webcast-chatroom___list",
    "[class*='webcast-chatroom'] [class*='chat-list']",
    "[class*='webcast-chatroom___']",
    ".webcast-chatroom",
]

# 单条评论项选择器（实测：.webcast-chatroom___item_new / ___item，由 [data-index] 包裹）
CHAT_ITEM_SELECTORS: list[str] = [
    ".webcast-chatroom___item_new",
    ".webcast-chatroom___item",
    "[class*='webcast-chatroom___message']",
]

# 登录遮罩候选选择器（注入 CSS 隐藏，避免遮挡页面）
LOGIN_MASK_SELECTORS: list[str] = [
    "[class*='login-mask']",
    "[class*='login-panel']",
    "div[id*='login-clip']",
    "[class*='dy-account-close']",
]

# 登录窗口地址：用户手动完成登录，登录态由 browser_data 持久化
LOGIN_URL: str = "https://www.douyin.com/"

# 登录要求提示文案（只用于判断页面状态，不读取任何凭证）
LOGIN_HINT_TEXTS: list[str] = [
    "需先登录",
    "请先登录",
    "登录后参与",
    "登录后查看",
    "登录后才能",
    "登录即可",
]

# 已登录头像候选选择器（命中即视为已登录，未命中不代表未登录）
LOGIN_AVATAR_SELECTORS: list[str] = [
    "[data-e2e='user-avatar']",
    "[data-e2e='user-info']",
    "[class*='user-avatar']",
]

# 直播间不可用提示文案
LIVE_UNAVAILABLE_TEXTS: list[str] = [
    "直播已结束",
    "直播间已结束",
    "页面不存在",
    "内容不存在",
]

# ---------------------------------------------------------------------------
# AI 证据链配置
# ---------------------------------------------------------------------------
EVIDENCE_LIMIT: int = 6          # 单次回答最多返回的来源评论数
EVIDENCE_SNIPPET_CHARS: int = 160  # 来源卡片展示的内容片段长度

# ---------------------------------------------------------------------------
# 洞察规则配置（规则优先，关键词可在此集中调整）
# ---------------------------------------------------------------------------
INSIGHT_WINDOW_MINUTES: int = 15      # 最近窗口视图的分钟数
INSIGHT_SOURCE_LIMIT: int = 5         # 每条洞察最多附带的来源评论数
DUPLICATE_MIN_COUNT: int = 2          # 重复问题最少出现次数
HIGH_FREQ_MIN_COUNT: int = 3          # 高频词最少出现评论数
HIGH_FREQ_LIMIT: int = 10             # 高频词最多展示数量

INSIGHT_KEYWORDS: dict[str, list[str]] = {
    "price": [
        "价格", "多少钱", "优惠", "便宜", "贵", "减", "折扣", "券", "福利",
        "秒杀", "原价", "到手价", "划算",
    ],
    "stock": [
        "库存", "有货", "补货", "现货", "缺货", "没货", "加库存", "还有吗",
    ],
    "order": [
        "下单", "链接", "购买", "怎么买", "购物车", "小黄车", "订单", "付款",
        "支付", "拍一", "拍下",
    ],
    "product": [
        "商品", "规格", "尺码", "颜色", "型号", "款式", "面料", "材质", "成分",
    ],
}

NEGATIVE_KEYWORDS: list[str] = [
    "太贵", "不好", "差评", "失望", "退货", "退款", "骗", "假货", "垃圾",
    "难用", "没效果", "不行", "坑", "投诉", "翻车", "质量差", "不划算",
    "难看", "难吃", "难喝", "尺码不准", "不值",
]

# 高频词统计时忽略的口语虚词
INSIGHT_FREQ_STOPWORDS: set[str] = {
    "这个", "那个", "可以", "什么", "怎么", "多少", "有没有", "主播", "大家",
    "我们", "你们", "他们", "一个", "不是", "就是", "还是", "真的", "感觉",
    "觉得", "已经", "没有", "现在", "今天", "明天", "时候", "的话", "这么",
    "那么", "为什么", "哪个", "哪些", "一下", "两个", "三个", "知道", "喜欢",
    "谢谢", "支持", "哈哈", "好的", "应该", "可能", "然后", "因为", "所以",
}

# 行动队列状态与展示文案
ACTION_STATUS_LABELS: dict[str, str] = {
    "pending": "待回答",
    "answered": "已回答",
    "ignored": "已忽略",
    "important": "重点",
}
ACTIONS_DB: Path = DATA_DIR / "actions.db"
REPORTS_DIR: Path = DATA_DIR / "reports"
SEARCH_DB: Path = DATA_DIR / "search.db"          # 评论本地查询索引

# ---------------------------------------------------------------------------
# 主播语音采集配置
# ---------------------------------------------------------------------------
AUDIO_SAMPLE_RATE: int = 16000        # 页面内音频重采样率
AUDIO_CHUNK_SECONDS: float = 6.0      # 每个识别分片的时长
AUDIO_SILENCE_RMS: float = 0.003      # 低于该 RMS 视为静音，不送识别
AUDIO_VIDEO_SELECTOR: str = "video"    # 直播间视频元素选择器

# ---------------------------------------------------------------------------
# 测试样例直播间（用户提供的验证地址；功能支持任意直播间 URL）
# ---------------------------------------------------------------------------
SAMPLE_LIVE_URL: str = "https://live.douyin.com/278228793217"
