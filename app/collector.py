"""抖音直播间评论采集器。

用 Playwright 持久化上下文打开直播间页面，注入 MutationObserver 监听弹幕列表
子节点变化，解析新评论并批量回调。选择器采用候选列表容错。
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from collections.abc import Awaitable, Callable

from playwright.async_api import async_playwright

from app import config
from app.models import Comment

logger = logging.getLogger(__name__)

# 注入页面的 MutationObserver 脚本：
# - 找到弹幕列表容器（候选选择器，首个命中的生效）
# - 监听子节点新增，解析每条消息的昵称/内容节点
# - 通过 window.__onNewComments 回调（由 Playwright expose_function 绑定）
OBSERVER_JS = """
(candidates) => {
    if (window.__douyinObserverInstalled) return 'already';
    function findContainer() {
        for (const sel of candidates) {
            const el = document.querySelector(sel);
            if (el) return { sel, el };
        }
        return null;
    }
    const found = findContainer();
    if (!found) return 'no-container';
    const container = found.el;
    window.__chatContainerSelector = found.sel;

    // 滚动容器通常是其最近的可滚动祖先，观察其子树变化
    const target = container;
    const observer = new MutationObserver(() => {
        const items = window.__extractChatItems
            ? window.__extractChatItems()
            : [];
        if (items.length) {
            try { window.__onNewComments(JSON.stringify(items)); } catch (e) {}
        }
    });
    observer.observe(target, { childList: true, subtree: true });
    window.__douyinObserverInstalled = true;
    window.__douyinChatObserver = observer;
    return found.sel;
}
"""

# 解析弹幕项的提取脚本：返回 [{nickname, content}]
# 2026-10-12 经真实直播间 DOM 实测校准（见 spec/002）：
#   容器: .webcast-chatroom___list（虚拟化列表，项由 [data-index] 包裹）
#   评论项: .webcast-chatroom___item[_new]
#   昵称: 内容容器(.cL385mHb)的前一个兄弟 span，文本以"："结尾
#   内容: [class*=content-with-emoji-text] 文本 + 表情 img 的 alt（如 [赞]）
EXTRACT_JS = """
() => {
    const results = [];
    const seen = new Set();
    const items = document.querySelectorAll('.webcast-chatroom___item_new, .webcast-chatroom___item');
    for (const item of items) {
        let nickname = '';
        let content = '';
        // 方式一：昵称 span 以冒号结尾，其下一个兄弟节点为内容容器
        for (const s of item.querySelectorAll('span')) {
            const t = s.textContent.trim();
            if ((t.endsWith('：') || t.endsWith(':')) && s.nextElementSibling) {
                nickname = t.replace(/[：:]\\s*$/, '');
                const cs = s.nextElementSibling;
                content = cs.textContent.trim();
                // 附加表情（取 alt 文本，最多 5 个，如 "[赞]"）
                const emojiImgs = cs.querySelectorAll('img[alt]');
                if (emojiImgs.length) {
                    const alts = [...emojiImgs].map(i => i.alt).filter(Boolean).slice(0, 5);
                    if (alts.length) content = (content + ' ' + alts.join('')).trim();
                }
                break;
            }
        }
        // 方式二：兜底直接取 content-with-emoji-text 文本
        if (!content) {
            const cEl = item.querySelector('[class*="content-with-emoji-text"]');
            if (cEl) content = cEl.textContent.trim();
        }
        const key = nickname + '|' + content;
        if (!content || seen.has(key)) continue;
        seen.add(key);
        results.push({ nickname, content });
    }
    return results;
}
"""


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

        self._playwright = await async_playwright().start()
        config.BROWSER_DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._context = await self._playwright.chromium.launch_persistent_context(
            user_data_dir=str(config.BROWSER_DATA_DIR),
            channel="msedge",  # 复用系统已安装的 Microsoft Edge，无需下载 Chromium
            headless=False,  # 必须有头：实测无头模式（HeadlessChrome UA）下抖音不渲染弹幕
            locale="zh-CN",
            viewport={"width": 1600, "height": 900},
            args=["--disable-blink-features=AutomationControlled"],
        )
        # 掩码自动化特征：抖音检测 navigator.webdriver 时会限制弹幕渲染
        await self._context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
        )
        self._page = self._context.pages[0] if self._context.pages else await self._context.new_page()

        # 绑定页面回调：批量评论 JSON 字符串
        await self._page.expose_function("__onNewComments", self._handle_page_comments)

        logger.info("打开直播间：%s", live_url)
        await self._page.goto(live_url, wait_until="domcontentloaded", timeout=30_000)
        await self._hide_login_masks()

        # 等待弹幕容器出现（最多 20s）
        selector = await self._wait_for_chat_container(timeout_ms=20_000)
        if selector is None:
            await self.stop()
            raise RuntimeError(
                "未找到弹幕列表容器：页面可能未加载完成、直播间不存在，或抖音页面结构已变更。"
                "请确认直播间地址有效；若直播间正常但一直失败，可能需要更新选择器配置。"
            )

        self._running = True
        self._flush_task = asyncio.create_task(self._flush_loop(on_batch))
        logger.info("采集已启动，容器选择器：%s", selector)
        return selector

    async def stop(self) -> None:
        """优雅关闭浏览器与采集任务。"""
        self._running = False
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
                    await self._page.evaluate(
                        """(src) => { window.__extractChatItems = new Function('return (' + src + ')')(); }""",
                        EXTRACT_JS.strip(),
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
