"""采集器浏览器初始化特征测试（用替身，不启动真实浏览器）。

锁定：复用已有上下文、页面关闭后重建、首次启动的持久化上下文参数与回调绑定。
"""

from __future__ import annotations

import pytest

from app import collector as collector_module
from app import config
from app.collector import DouyinCollector


class FakeExposedPage:
    """记录 expose_function 与页面状态的最小页面替身。"""

    def __init__(self, closed: bool = False) -> None:
        self.closed = closed
        self.exposed: dict[str, object] = {}

    def is_closed(self) -> bool:
        return self.closed

    async def expose_function(self, name: str, func) -> None:
        self.exposed[name] = func


class FakeContext:
    """持久化上下文替身：可预置页面，记录初始化脚本。"""

    def __init__(self, pages: list[FakeExposedPage] | None = None) -> None:
        self.pages = list(pages or [])
        self.created_pages: list[FakeExposedPage] = []
        self.init_scripts: list[str] = []

    async def new_page(self) -> FakeExposedPage:
        page = FakeExposedPage()
        self.pages.append(page)
        self.created_pages.append(page)
        return page

    async def add_init_script(self, script: str) -> None:
        self.init_scripts.append(script)


class FakeChromium:
    def __init__(self, context: FakeContext) -> None:
        self._context = context
        self.launch_kwargs: dict | None = None

    async def launch_persistent_context(self, **kwargs):
        self.launch_kwargs = kwargs
        return self._context


class FakePlaywright:
    def __init__(self, context: FakeContext) -> None:
        self.chromium = FakeChromium(context)


class FakePlaywrightStarter:
    def __init__(self, playwright: FakePlaywright) -> None:
        self._playwright = playwright

    async def start(self) -> FakePlaywright:
        return self._playwright


@pytest.fixture()
def browser_env(tmp_path, monkeypatch):
    """把浏览器数据目录指向临时目录，返回 (context, playwright, 启动次数记录)。"""
    context = FakeContext()
    playwright = FakePlaywright(context)
    starts: list[int] = []

    def factory():
        starts.append(1)
        return FakePlaywrightStarter(playwright)

    monkeypatch.setattr(collector_module, "async_playwright", factory)
    monkeypatch.setattr(config, "BROWSER_DATA_DIR", tmp_path / "browser_data")
    return context, playwright, starts


class TestReuseContext:
    async def test_returns_open_page_without_relaunch(self, browser_env):
        context, playwright, starts = browser_env
        page = FakeExposedPage()
        context.pages.append(page)
        col = DouyinCollector()
        col._context = context
        col._page = page
        assert await col._ensure_browser() is page
        assert starts == []
        assert playwright.chromium.launch_kwargs is None

    async def test_recreates_page_and_callbacks_when_closed(self, browser_env):
        context, _, _ = browser_env
        col = DouyinCollector()
        col._context = context
        col._page = FakeExposedPage(closed=True)
        page = await col._ensure_browser()
        assert page is context.created_pages[0]
        assert page.exposed["__onNewComments"] == col._handle_page_comments
        assert page.exposed["__onAudioChunk"] == col._handle_page_audio


class TestLaunchContext:
    async def test_launch_options_and_init_script(self, browser_env, tmp_path):
        context, playwright, starts = browser_env
        existing = FakeExposedPage()
        context.pages.append(existing)
        col = DouyinCollector()
        page = await col._ensure_browser()
        assert page is existing
        assert starts == [1]
        kwargs = playwright.chromium.launch_kwargs
        assert kwargs["user_data_dir"] == str(tmp_path / "browser_data")
        assert kwargs["channel"] == "msedge"
        assert kwargs["headless"] is False
        assert kwargs["locale"] == "zh-CN"
        assert kwargs["viewport"] == {"width": 1600, "height": 900}
        assert "--disable-blink-features=AutomationControlled" in kwargs["args"]
        assert (tmp_path / "browser_data").is_dir()
        assert context.init_scripts == [
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
        ]
        assert existing.exposed["__onNewComments"] == col._handle_page_comments
        assert existing.exposed["__onAudioChunk"] == col._handle_page_audio

    async def test_creates_page_when_context_has_none(self, browser_env):
        context, _, _ = browser_env
        col = DouyinCollector()
        page = await col._ensure_browser()
        assert page is context.created_pages[0]
        assert len(context.created_pages) == 1

    async def test_second_call_reuses_launched_context(self, browser_env):
        context, _, starts = browser_env
        col = DouyinCollector()
        first = await col._ensure_browser()
        second = await col._ensure_browser()
        assert first is second
        assert starts == [1]
