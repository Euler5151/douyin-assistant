"""采集器生命周期与副作用特征测试（不启动真实浏览器）。

锁定：启动/停止状态机、错误文案、健康状态分支、登录窗口、诊断快照与音频采集回调。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app import config
from app.collector import DouyinCollector


class FakePage:
    """按调用顺序返回预设结果的页面替身。"""

    def __init__(self, results=None, raise_on_evaluate: Exception | None = None):
        self.results = list(results or [])
        self.raise_on_evaluate = raise_on_evaluate
        self.calls: list[tuple[str, object]] = []
        self.closed = False
        self.style_tags: list[str] = []
        self.url: str | None = None
        self.html = "<html>stub</html>"

    def is_closed(self) -> bool:
        return self.closed

    async def evaluate(self, script, arg=None):
        self.calls.append((script, arg))
        if self.raise_on_evaluate:
            raise self.raise_on_evaluate
        if self.results:
            return self.results.pop(0)
        return None

    async def goto(self, url, **kwargs):
        self.url = url

    async def bring_to_front(self):
        return None

    async def add_style_tag(self, content):
        self.style_tags.append(content)

    async def content(self):
        return self.html


async def _noop_batch(batch):
    return None


async def _noop_chunk(data):
    return None


@pytest.fixture()
def col() -> DouyinCollector:
    return DouyinCollector()


class TestStartGuards:
    async def test_start_twice_raises(self, col):
        col._running = True
        with pytest.raises(RuntimeError, match="采集器已在运行中"):
            await col.start("https://live.douyin.com/1", on_batch=_noop_batch)

    async def test_start_wraps_unexpected_error(self, col, monkeypatch):
        async def boom():
            raise ValueError("浏览器崩了")

        monkeypatch.setattr(col, "_ensure_browser", boom)
        with pytest.raises(RuntimeError, match="启动采集失败：浏览器崩了"):
            await col.start("https://live.douyin.com/1", on_batch=_noop_batch)
        assert col.running is False

    async def test_container_missing_reports_diagnostics_path(self, col, monkeypatch):
        page = FakePage()

        async def ensure():
            return page

        async def no_op():
            return None

        async def no_container(timeout_ms):
            return None

        async def diagnostics(reason="manual"):
            return {"path": "data/diagnostics/x/report.json", "report": {"reason": reason}}

        monkeypatch.setattr(col, "_ensure_browser", ensure)
        monkeypatch.setattr(col, "_hide_login_masks", no_op)
        monkeypatch.setattr(col, "_wait_for_chat_container", no_container)
        monkeypatch.setattr(col, "capture_diagnostics", diagnostics)
        with pytest.raises(RuntimeError) as excinfo:
            await col.start("https://live.douyin.com/1", on_batch=_noop_batch)
        message = str(excinfo.value)
        assert "未找到弹幕列表容器" in message
        assert "诊断快照已保存：data/diagnostics/x/report.json" in message
        assert col.running is False

    async def test_start_success_returns_selector_and_stop_cleans(self, col, monkeypatch):
        page = FakePage()

        async def ensure():
            return page

        async def no_op():
            return None

        async def selector(timeout_ms):
            return "sel"

        monkeypatch.setattr(col, "_ensure_browser", ensure)
        monkeypatch.setattr(col, "_hide_login_masks", no_op)
        monkeypatch.setattr(col, "_wait_for_chat_container", selector)
        assert await col.start("https://live.douyin.com/1", on_batch=_noop_batch) == "sel"
        assert col.running is True
        assert col._flush_task is not None
        await col.stop()
        assert col.running is False
        assert col._flush_task is None


class TestHealthBranches:
    async def test_health_without_page(self, col):
        state = await col.health()
        assert state["browser_open"] is False
        assert state["monitoring"] is False
        assert state["selectors"]["item_count"] == 0

    async def test_health_evaluate_error_is_reported(self, col):
        col._page = FakePage(raise_on_evaluate=RuntimeError("页面报错"))
        state = await col.health()
        assert state["browser_open"] is True
        assert state["error"] == "页面报错"

    async def test_health_formats_page_state(self, col):
        col._page = FakePage(
            results=[
                {
                    "url": "https://live.douyin.com/1",
                    "title": "直播",
                    "login": {"logged_in": True, "hint": None},
                    "live_status": "live",
                    "container_selector": "sel",
                    "item_selector": "item",
                    "item_count": 3,
                    "container_candidates": [],
                    "item_candidates": [],
                }
            ]
        )
        state = await col.health()
        assert state["page"]["title"] == "直播"
        assert state["selectors"]["item_count"] == 3
        assert state["error"] is None


class TestLoginWindow:
    async def test_blocked_while_running(self, col):
        col._running = True
        with pytest.raises(RuntimeError, match="采集中，请先停止监听再打开登录窗口"):
            await col.open_login()

    async def test_navigates_and_returns_health(self, col, monkeypatch):
        page = FakePage(results=[{"url": config.LOGIN_URL, "title": "抖音"}])

        async def ensure():
            return page

        monkeypatch.setattr(col, "_ensure_browser", ensure)
        col._page = page
        state = await col.open_login()
        assert page.url == config.LOGIN_URL
        assert state["browser_open"] is True


class TestDiagnostics:
    async def test_requires_open_page(self, col):
        with pytest.raises(RuntimeError, match="浏览器未打开"):
            await col.capture_diagnostics()

    async def test_writes_html_and_report(self, col, monkeypatch, tmp_path):
        monkeypatch.setattr(config, "DIAGNOSTICS_DIR", tmp_path)
        col._page = FakePage(results=[{"url": "u", "title": "t", "item_count": 2}])
        result = await col.capture_diagnostics("manual")
        report_path = Path(result["path"])
        assert report_path.exists()
        assert (report_path.parent / "page.html").exists()
        assert result["report"]["reason"] == "manual"
        assert result["report"]["item_count"] == 2


class TestAudioCapture:
    async def test_requires_monitoring(self, col):
        with pytest.raises(RuntimeError, match="请先开始监听直播间"):
            await col.start_audio_capture(_noop_chunk)

    async def test_start_failure_clears_callback(self, col):
        col._running = True
        col._page = FakePage(results=[{"ok": False, "error": "没有音频轨道"}])
        with pytest.raises(RuntimeError, match="没有音频轨道"):
            await col.start_audio_capture(_noop_chunk)
        assert col._audio_callback is None

    async def test_start_success_stores_callback(self, col):
        col._running = True
        col._page = FakePage(results=[{"ok": True, "sampleRate": 16000}])
        result = await col.start_audio_capture(_noop_chunk)
        assert result["ok"] is True
        assert col._audio_callback is not None

    async def test_stop_without_page_is_silent(self, col):
        await col.stop_audio_capture()
        assert col._audio_callback is None

    async def test_handle_page_audio_forwards_payload(self, col):
        received = []

        async def callback(data):
            received.append(data)

        col._audio_callback = callback
        await col._handle_page_audio('{"rms": 0.5}')
        assert received == [{"rms": 0.5}]

    async def test_handle_page_audio_ignores_invalid_json(self, col):
        received = []

        async def callback(data):
            received.append(data)

        col._audio_callback = callback
        await col._handle_page_audio("{bad")
        assert received == []


class TestWaitForChatContainer:
    async def test_timeout_returns_none(self, col):
        col._page = FakePage()
        assert await col._wait_for_chat_container(timeout_ms=0) is None

    async def test_first_hit_installs_observer(self, col):
        page = FakePage(results=["sel", "installed", None])
        col._page = page
        assert await col._wait_for_chat_container(timeout_ms=100) == "sel"
        assert len(page.calls) == 3


class TestStartDiagnosticsFailure:
    async def test_start_omits_path_when_diagnostics_cannot_be_saved(self, col, monkeypatch):
        page = FakePage()

        async def ensure():
            return page

        async def no_op():
            return None

        async def no_container(timeout_ms):
            return None

        async def diagnostics(reason="manual"):
            raise OSError("磁盘不可写")

        monkeypatch.setattr(col, "_ensure_browser", ensure)
        monkeypatch.setattr(col, "_hide_login_masks", no_op)
        monkeypatch.setattr(col, "_wait_for_chat_container", no_container)
        monkeypatch.setattr(col, "capture_diagnostics", diagnostics)
        with pytest.raises(RuntimeError) as excinfo:
            await col.start("https://live.douyin.com/1", on_batch=_noop_batch)
        message = str(excinfo.value)
        assert "未找到弹幕列表容器" in message
        assert "诊断快照已保存" not in message
        assert col.running is False


class TestStopResourceErrors:
    async def test_stop_swallows_close_and_playwright_errors(self, col):
        class BadContext:
            async def close(self):
                raise RuntimeError("context 关闭失败")

        class BadPlaywright:
            async def stop(self):
                raise RuntimeError("playwright 停止失败")

        col._context = BadContext()
        col._playwright = BadPlaywright()
        await col.stop()
        assert col.running is False
        assert col._context is None
        assert col._playwright is None


class TestLoginWindowBringToFront:
    async def test_tolerates_bring_to_front_error(self, col, monkeypatch):
        page = FakePage(results=[{"url": config.LOGIN_URL, "title": "抖音"}])

        async def boom():
            raise RuntimeError("无法置前")

        async def ensure():
            return page

        page.bring_to_front = boom
        monkeypatch.setattr(col, "_ensure_browser", ensure)
        col._page = page
        state = await col.open_login()
        assert page.url == config.LOGIN_URL
        assert state["browser_open"] is True


class TestAudioExtraBranches:
    async def test_stop_audio_capture_swallows_evaluate_error(self, col):
        col._page = FakePage(raise_on_evaluate=RuntimeError("页面已关闭"))
        await col.stop_audio_capture()
        assert col._audio_callback is None

    async def test_handle_page_audio_without_callback_is_noop(self, col):
        assert col._audio_callback is None
        await col._handle_page_audio('{"rms": 0.5}')


class TestHideLoginMasks:
    async def test_injects_style_tag_and_timer(self, col):
        page = FakePage()
        col._page = page
        await col._hide_login_masks()
        assert page.style_tags
        assert "display: none !important" in page.style_tags[0]
        assert len(page.calls) == 1


class TestWaitForChatContainerExtra:
    async def test_observer_already_installed_returns_hit(self, col):
        page = FakePage(results=["sel", "already", None])
        col._page = page
        assert await col._wait_for_chat_container(timeout_ms=100) == "sel"

    async def test_no_container_retries_until_timeout(self, col):
        page = FakePage(results=["sel", "no-container"])
        col._page = page
        assert await col._wait_for_chat_container(timeout_ms=1) is None
        assert len(page.calls) == 2
