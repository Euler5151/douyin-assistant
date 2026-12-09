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

# ---------------------------------------------------------------------------
# 路径常量
# ---------------------------------------------------------------------------
BROWSER_DATA_DIR: Path = BASE_DIR / "browser_data"   # Playwright 持久化用户数据目录
DATA_DIR: Path = BASE_DIR / "data"                  # 评论 JSONL 落盘目录
COMMENTS_FILE: Path = DATA_DIR / "comments.jsonl"

# ---------------------------------------------------------------------------
# 采集配置
# ---------------------------------------------------------------------------
FLUSH_INTERVAL_MS: int = 200          # Collector 批量 flush 间隔（毫秒）
MAX_FRONTEND_COMMENTS: int = 500      # 前端保留的最大 DOM 评论条数

# AI 上下文阈值（字符数估算），超过则保留最近 N 条并提示已截断
AI_CONTEXT_MAX_CHARS: int = 24_000

# 抖音弹幕区候选选择器（2026-10-12 经真实直播间 DOM 实测验证，见 spec/001）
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

# ---------------------------------------------------------------------------
# 测试样例直播间（用户提供的验证地址；功能支持任意直播间 URL）
# ---------------------------------------------------------------------------
SAMPLE_LIVE_URL: str = (
    "https://live.douyin.com/4847296588"
    "?anchor_id=80697682835978&category_name=all&is_vs=0&page_type=main_category_page"
    "&vs_ep_group_id=&vs_episode_id=&vs_episode_stage=&vs_season_id="
)
