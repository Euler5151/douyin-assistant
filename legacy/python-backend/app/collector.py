"""抖音直播间评论采集器。

用 Playwright 持久化上下文打开直播间页面，注入 MutationObserver 监听弹幕列表
子节点变化，解析新评论并批量回调。选择器采用候选列表容错。
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime

from playwright.async_api import async_playwright

from app import config
from app.collector_scripts import (
    AUDIO_START_JS,
    AUDIO_STOP_JS,
    EXTRACT_JS,
    LAUNCH_ARGS,
    OBSERVER_JS,
    PAGE_STATE_JS,
)
from app.models import Comment

logger = logging.getLogger(__name__)


class DouyinCollector:
    """管理 Playwright 浏览器生命周期与弹幕采集。"""

    def __init__(self) -> None:
        self._playwright = None
        self._context = None
        self._page = None
        self._running = False
        self._seen_keys: set[str] = set()
        self._pending: list[Comment] = []
        self._flush_task: asyncio.Task | None = None
        self._seq = 0
        self._last_diagnostics_path: str | None = None
        self._last_page_state: dict | None = None
        self._audio_callback = None

    @property
    def running(self) -> bool:
        return self._running

    async def start(
        self,
        live_url: str,
        on_batch: Callable[[list[Comment]], Awaitable[None]],
    ) -> str:
        """启动采集。返回命中的容器选择器；失败抛异常（含明确错误信息）。"""
        if self._running:
            raise RuntimeError("采集器已在运行中")

        try:
            page = await self._ensure_browser()

            logger.info("打开直播间：%s", live_url)
            await page.goto(live_url, wait_until="domcontentloaded", timeout=30_000)
            await self._hide_login_masks()

            # 等待弹幕容器出现（最多 20s）
            selector = await self._wait_for_chat_container(timeout_ms=20_000)
            if selector is None:
                # 失败时先保存 DOM 快照与命中结果，便于离线校准选择器
                diagnostics_path = None
                try:
                    result = await self.capture_diagnostics("container_not_found")
                    diagnostics_path = result["path"]
                except Exception as exc:  # noqa: BLE001
                    logger.warning("保存诊断快照失败：%s", exc)
                await self.stop()
                message = (
                    "未找到弹幕列表容器：页面可能未加载完成、直播间不存在、未登录，"
                    "或抖音页面结构已变更。请确认直播间地址有效；"
                    "若直播间正常但一直失败，请打开页面健康面板保存诊断快照后重新校准选择器。"
                )
                if diagnostics_path:
                    message += f" 诊断快照已保存：{diagnostics_path}"
                raise RuntimeError(message)
        except RuntimeError:
            raise
        except Exception as exc:  # noqa: BLE001
            # 页面被手动关闭或加载异常时清理浏览器，便于用户重新启动
            await self.stop()
            raise RuntimeError(f"启动采集失败：{exc}") from exc

        self._running = True
        self._flush_task = asyncio.create_task(self._flush_loop(on_batch))
        logger.info("采集已启动，容器选择器：%s", selector)
        return selector

    async def stop(self) -> None:
        """优雅关闭浏览器与采集任务。"""
        self._running = False
        await self.stop_audio_capture()
        if self._flush_task:
            self._flush_task.cancel()
            try:
                await self._flush_task
            except asyncio.CancelledError:
                pass
            self._flush_task = None
        if self._context:
            try:
                await self._context.close()
            except Exception as exc:  # noqa: BLE001
                logger.warning("关闭浏览器资源异常：%s", exc)
        if self._playwright:
            try:
                await self._playwright.stop()
            except Exception as exc:  # noqa: BLE001
                logger.warning("停止 Playwright 异常：%s", exc)
        self._context = None
        self._page = None
        self._playwright = None
        logger.info("采集已停止，浏览器已关闭")

    # ------------------------------------------------------------------
    # 健康状态、登录与诊断
    # ------------------------------------------------------------------
    async def health(self) -> dict:
        """读取当前页面健康状态；不读取 Cookie 或任何登录凭证。"""
        if self._page is None or self._page.is_closed():
            return self._empty_health()
        try:
            state = await self._page.evaluate(PAGE_STATE_JS, self._page_state_candidates())
        except Exception as exc:  # noqa: BLE001
            logger.warning("读取页面健康状态失败：%s", exc)
            return self._empty_health(error=str(exc), browser_open=True)
        self._last_page_state = state
        return self._format_health(state)

    async def open_login(self) -> dict:
        """打开抖音登录窗口，登录态由 browser_data 持久化，应用不读取凭证。"""
        if self._running:
            raise RuntimeError("采集中，请先停止监听再打开登录窗口")
        page = await self._ensure_browser()
        logger.info("打开登录窗口：%s", config.LOGIN_URL)
        await page.goto(config.LOGIN_URL, wait_until="domcontentloaded", timeout=30_000)
        try:
            await page.bring_to_front()
        except Exception as exc:  # noqa: BLE001
            logger.warning("置前登录窗口失败：%s", exc)
        return await self.health()

    async def capture_diagnostics(self, reason: str = "manual") -> dict:
        """保存当前页面 DOM 快照与选择器命中结果，返回诊断路径与报告。"""
        if self._page is None or self._page.is_closed():
            raise RuntimeError("浏览器未打开，无法保存诊断快照")

        state = await self._page.evaluate(PAGE_STATE_JS, self._page_state_candidates())
        self._last_page_state = state
        captured_at = datetime.now()
        stamp = captured_at.strftime("%Y%m%d-%H%M%S-%f")
        folder = config.DIAGNOSTICS_DIR / f"diagnostic-{stamp}"
        folder.mkdir(parents=True, exist_ok=True)

        html_path = folder / "page.html"
        html_path.write_text(await self._page.content(), encoding="utf-8")

        report = {
            "captured_at": captured_at.isoformat(timespec="seconds"),
            "reason": reason,
            "url": state.get("url"),
            "title": state.get("title"),
            "login": state.get("login"),
            "live_status": state.get("live_status"),
            "unavailable_hint": state.get("unavailable_hint"),
            "container_candidates": state.get("container_candidates", []),
            "item_candidates": state.get("item_candidates", []),
            "container_selector": state.get("container_selector"),
            "item_selector": state.get("item_selector"),
            "item_count": state.get("item_count", 0),
            "chat_text_sample": state.get("chat_text_sample", ""),
        }
        report_path = folder / "report.json"
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        self._last_diagnostics_path = str(report_path)
        logger.info("诊断快照已保存：%s（原因：%s）", report_path, reason)
        return {"path": str(report_path), "report": report}

    # ------------------------------------------------------------------
    # 主播音频采集
    # ------------------------------------------------------------------
    async def start_audio_capture(self, on_chunk) -> dict:
        """开始从直播 video 元素采集音频，分片回调到 on_chunk。"""
        if not self._running or self._page is None or self._page.is_closed():
            raise RuntimeError("请先开始监听直播间")
        self._audio_callback = on_chunk
        result = await self._page.evaluate(
            AUDIO_START_JS,
            {
                "videoSelector": config.AUDIO_VIDEO_SELECTOR,
                "sampleRate": config.AUDIO_SAMPLE_RATE,
                "chunkSeconds": config.AUDIO_CHUNK_SECONDS,
                "silenceRms": config.AUDIO_SILENCE_RMS,
            },
        )
        if not result.get("ok"):
            self._audio_callback = None
            raise RuntimeError(result.get("error") or "启动音频采集失败")
        logger.info("主播音频采集已启动：%s", result)
        return result

    async def stop_audio_capture(self) -> None:
        """停止页面内音频采集；页面已关闭时静默返回。"""
        self._audio_callback = None
        if self._page is None or self._page.is_closed():
            return
        try:
            await self._page.evaluate(AUDIO_STOP_JS)
        except Exception as exc:  # noqa: BLE001
            logger.warning("停止音频采集失败：%s", exc)

    async def _handle_page_audio(self, payload: str) -> None:
        """页面音频分片回调：解析 JSON 后交给转写服务。"""
        if self._audio_callback is None:
            return
        try:
            data = json.loads(payload)
        except json.JSONDecodeError:
            logger.warning("页面音频回调 JSON 解析失败")
            return
        await self._audio_callback(data)

    def _health_snapshot(
        self,
        *,
        browser_open: bool,
        login: dict | None,
        page: dict,
        live_status: str,
        unavailable_hint: str | None,
        selectors: dict,
        error: str | None,
    ) -> dict:
        """组装健康状态公共字段，保证空状态与页面状态的字段结构一致。"""
        return {
            "browser_open": browser_open,
            "monitoring": self._running,
            "login": login or {"logged_in": None, "hint": None},
            "page": page,
            "live_status": live_status,
            "unavailable_hint": unavailable_hint,
            "selectors": {
                "container_selector": selectors.get("container_selector"),
                "item_selector": selectors.get("item_selector"),
                "item_count": selectors.get("item_count", 0),
                "container_candidates": selectors.get("container_candidates", []),
                "item_candidates": selectors.get("item_candidates", []),
            },
            "diagnostics_path": self._last_diagnostics_path,
            "checked_at": datetime.now().isoformat(timespec="seconds"),
            "error": error,
        }

    def _empty_health(self, error: str | None = None, browser_open: bool = False) -> dict:
        """浏览器未打开或页面读取失败时的健康状态。"""
        return self._health_snapshot(
            browser_open=browser_open,
            login={"logged_in": None, "hint": None},
            page={"title": None, "url": None},
            live_status="unknown",
            unavailable_hint=None,
            selectors={},
            error=error,
        )

    def _format_health(self, state: dict) -> dict:
        """把页面诊断结果整理为 API 健康状态。"""
        return self._health_snapshot(
            browser_open=True,
            login=state.get("login") or {"logged_in": None, "hint": None},
            page={"title": state.get("title"), "url": state.get("url")},
            live_status=state.get("live_status", "unknown"),
            unavailable_hint=state.get("unavailable_hint"),
            selectors=state,
            error=None,
        )

    def _page_state_candidates(self) -> dict:
        """页面诊断脚本需要的选择器与提示文案。"""
        return {
            "containerSelectors": config.CHAT_CONTAINER_SELECTORS,
            "itemSelectors": config.CHAT_ITEM_SELECTORS,
            "loginHints": config.LOGIN_HINT_TEXTS,
            "avatarSelectors": config.LOGIN_AVATAR_SELECTORS,
            "unavailableHints": config.LIVE_UNAVAILABLE_TEXTS,
        }

    async def _ensure_browser(self):
        """启动或复用持久化浏览器上下文，返回采集页面。"""
        if self._context is not None:
            if self._page is None or self._page.is_closed():
                self._page = await self._context.new_page()
                await self._page.expose_function("__onNewComments", self._handle_page_comments)
                await self._page.expose_function("__onAudioChunk", self._handle_page_audio)
            return self._page

        self._playwright = await async_playwright().start()
        config.BROWSER_DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._context = await self._playwright.chromium.launch_persistent_context(
            user_data_dir=str(config.BROWSER_DATA_DIR),
            channel="msedge",  # 复用系统已安装的 Microsoft Edge，无需下载 Chromium
            headless=False,  # 必须有头：实测无头模式（HeadlessChrome UA）下抖音不渲染弹幕
            locale="zh-CN",
            viewport={"width": 1600, "height": 900},
            args=LAUNCH_ARGS,
        )
        # 掩码自动化特征：抖音检测 navigator.webdriver 时会限制弹幕渲染
        await self._context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
        )
        self._page = (
            self._context.pages[0]
            if self._context.pages
            else await self._context.new_page()
        )
        # 绑定页面回调：批量评论 JSON 字符串
        await self._page.expose_function("__onNewComments", self._handle_page_comments)
        # 绑定主播音频分片回调
        await self._page.expose_function("__onAudioChunk", self._handle_page_audio)
        return self._page

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------
    async def _hide_login_masks(self) -> None:
        """注入 CSS 隐藏登录遮罩（登录弹窗由用户主动处理，遮罩仅避免挡住页面）。"""
        css_parts = []
        for sel in config.LOGIN_MASK_SELECTORS:
            css_parts.append(f"{sel} {{ display: none !important; }}")
        css = "\n".join(css_parts)
        await self._page.add_style_tag(content=f"/* hide masks */\n{css}")
        # 动态创建的遮罩用定时器兜底（仅在页面存活期间有效）
        await self._page.evaluate(
            """(css) => {
                if (!window.__maskStyleTimer) {
                    window.__maskStyleTimer = setInterval(() => {
                        let style = document.getElementById('__hide_masks');
                        if (!style) {
                            style = document.createElement('style');
                            style.id = '__hide_masks';
                            style.textContent = css;
                            document.head.appendChild(style);
                        }
                    }, 1000);
                }
            }""",
            css,
        )

    async def _wait_for_chat_container(self, timeout_ms: int) -> str | None:
        """轮询等待候选选择器命中，返回命中的选择器。"""
        deadline = asyncio.get_event_loop().time() + timeout_ms / 1000
        while asyncio.get_event_loop().time() < deadline:
            hit = await self._page.evaluate(
                """(candidates) => {
                    for (const sel of candidates) {
                        if (document.querySelector(sel)) return sel;
                    }
                    return null;
                }""",
                config.CHAT_CONTAINER_SELECTORS,
            )
            if hit:
                # 安装 MutationObserver 与提取函数
                installed = await self._page.evaluate(OBSERVER_JS, config.CHAT_CONTAINER_SELECTORS)
                if installed == "already" or installed not in ("no-container",):
                    # 把评论项选择器绑定进提取函数，供 MutationObserver 无参调用
                    await self._page.evaluate(
                        """(payload) => {
                            const fn = new Function('return (' + payload.src + ')')();
                            window.__extractChatItems = () => fn(payload.selectors);
                        }""",
                        {"src": EXTRACT_JS.strip(), "selectors": config.CHAT_ITEM_SELECTORS},
                    )
                    return hit
            await asyncio.sleep(1.0)
        return None

    def _make_comment(self, nickname: str, content: str) -> Comment | None:
        """构造 Comment 并去重；返回 None 表示重复或空。"""
        nickname = nickname.strip()
        content = content.strip()
        if not content:
            return None
        self._seq += 1
        key = hashlib.md5(f"{nickname}|{content}".encode("utf-8")).hexdigest()
        if key in self._seen_keys:
            return None
        self._seen_keys.add(key)
        return Comment(nickname=nickname, content=content, timestamp="", id=key)

    async def _handle_page_comments(self, payload: str) -> None:
        """页面回调：解析 JSON 数组并入队。"""
        import json
        from datetime import datetime

        try:
            items = json.loads(payload)
        except json.JSONDecodeError:
            logger.warning("页面评论回调 JSON 解析失败")
            return
        now = datetime.now().isoformat(timespec="seconds")
        for item in items:
            comment = self._make_comment(
                str(item.get("nickname", "")), str(item.get("content", ""))
            )
            if comment:
                comment.timestamp = now
                self._pending.append(comment)

    async def _flush_loop(self, on_batch: Callable[[list[Comment]], Awaitable[None]]) -> None:
        """定期把队列中的新评论批量回调（避免逐条 WebSocket 洪泛）。"""
        while True:
            await asyncio.sleep(config.FLUSH_INTERVAL_MS / 1000)
            if not self._pending:
                continue
            batch, self._pending = self._pending, []
            try:
                await on_batch(batch)
            except Exception as exc:  # noqa: BLE001
                logger.warning("评论批次回调失败：%s", exc)
