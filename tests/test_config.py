"""配置契约测试（spec 001 技术决策：选择器候选容错、批量 flush、前端 DOM 上限）。"""

from __future__ import annotations

from app import config


def test_chat_container_selector_candidates():
    # 选择器做成候选列表，增强对抖音改版的容错
    assert len(config.CHAT_CONTAINER_SELECTORS) >= 2
    assert all(isinstance(s, str) and s for s in config.CHAT_CONTAINER_SELECTORS)


def test_chat_item_selector_candidates():
    assert len(config.CHAT_ITEM_SELECTORS) >= 2
    assert all(isinstance(s, str) and s for s in config.CHAT_ITEM_SELECTORS)


def test_login_mask_selectors_nonempty():
    # 自动隐藏登录弹窗遮罩
    assert len(config.LOGIN_MASK_SELECTORS) >= 1


def test_flush_interval_reasonable():
    # 小批量聚合 flush（spec：如每 200ms）
    assert 0 < config.FLUSH_INTERVAL_MS <= 1000


def test_frontend_dom_cap():
    # spec：前端 DOM 插入超过 500 条时移除最早节点
    assert config.MAX_FRONTEND_COMMENTS == 500


def test_ai_context_threshold():
    assert 0 < config.AI_CONTEXT_MAX_CHARS <= 100_000


def test_sample_live_url():
    assert config.SAMPLE_LIVE_URL.startswith("https://live.douyin.com/")


def test_paths():
    assert config.BROWSER_DATA_DIR.name == "browser_data"  # Playwright 持久化用户数据目录
    assert config.COMMENTS_FILE.suffix == ".jsonl"
    assert config.COMMENTS_FILE.parent == config.DATA_DIR
