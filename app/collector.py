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
from app.models import Comment

logger = logging.getLogger(__name__)

# Edge 启动参数：不强制静音，直播间声音按页面播放器与系统音量正常播放；
# 自动化规避参数保留，避免抖音限制弹幕渲染
LAUNCH_ARGS = [
    "--disable-blink-features=AutomationControlled",
]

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
# 评论项选择器由配置传入，便于页面结构变化后集中调整。
EXTRACT_JS = """
(selectors) => {
    const results = [];
    const seen = new Set();
    const items = selectors.length
        ? document.querySelectorAll(selectors.join(', '))
        : [];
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

# 页面健康诊断脚本：只读取 DOM 状态，不读取 Cookie 或任何凭证。
# 返回登录提示、直播间状态、容器/评论项选择器命中数与聊天区文本样本。
PAGE_STATE_JS = """
(options) => {
    const containerSelectors = options.containerSelectors || [];
    const itemSelectors = options.itemSelectors || [];
    function countAll(selectors) {
        return selectors.map(sel => {
            let count = 0;
            try { count = document.querySelectorAll(sel).length; } catch (e) { count = -1; }
            return { selector: sel, count: count };
        });
    }
    const containerCandidates = countAll(containerSelectors);
    const itemCandidates = countAll(itemSelectors);
    const containerHit = containerCandidates.find(c => c.count > 0) || null;
    const itemHit = itemCandidates.find(c => c.count > 0) || null;
    const containerEl = containerHit ? document.querySelector(containerHit.selector) : null;

    const bodyText = document.body ? (document.body.innerText || '') : '';
    const loginHint = (options.loginHints || []).find(text => bodyText.includes(text)) || '';
    let hasAvatar = false;
    for (const sel of (options.avatarSelectors || [])) {
        try {
            if (document.querySelector(sel)) { hasAvatar = true; break; }
        } catch (e) {}
    }
    let loggedIn = null;
    if (loginHint) loggedIn = false;
    else if (hasAvatar) loggedIn = true;

    const unavailableHint = (options.unavailableHints || []).find(text => bodyText.includes(text)) || '';
    let liveStatus = 'unknown';
    if (unavailableHint) liveStatus = 'unavailable';
    else if (containerHit) liveStatus = 'available';

    return {
        url: location.href,
        title: document.title,
        login: { logged_in: loggedIn, hint: loginHint || null, has_avatar: hasAvatar },
        live_status: liveStatus,
        unavailable_hint: unavailableHint || null,
        container_candidates: containerCandidates,
        item_candidates: itemCandidates,
        container_selector: containerHit ? containerHit.selector : null,
        item_selector: itemHit ? itemHit.selector : null,
        item_count: itemHit ? itemHit.count : 0,
        chat_text_sample: containerEl ? (containerEl.innerText || '').slice(0, 800) : ''
    };
}
"""

# 主播音频采集脚本：从 video.captureStream() 取音频，重采样为 16kHz 单声道，
# 按固定窗口编码 WAV 并通过 window.__onAudioChunk 回调发送。
# 浏览器不强制静音，直播间声音正常播放；音频同时被捕获用于转写。
AUDIO_START_JS = """
async (options) => {
    if (window.__streamerAudio && window.__streamerAudio.active) {
        return { ok: true, already: true, sampleRate: window.__streamerAudio.sampleRate };
    }
    const video = document.querySelector(options.videoSelector) || document.querySelector('video');
    if (!video) return { ok: false, error: '未找到直播视频元素' };

    try {
        video.muted = false;
        video.volume = 1;
        video.play().catch(() => {});
    } catch (e) {}

    let stream = null;
    try {
        stream = video.captureStream ? video.captureStream() : null;
    } catch (e) {
        return { ok: false, error: '捕获视频流失败：' + e.message };
    }
    if (!stream || !stream.getAudioTracks().length) {
        return { ok: false, error: '视频没有可用的音频轨道' };
    }

    function encodeWav(samples, sampleRate) {
        const buffer = new ArrayBuffer(44 + samples.length * 2);
        const view = new DataView(buffer);
        const writeString = (offset, text) => {
            for (let i = 0; i < text.length; i += 1) view.setUint8(offset + i, text.charCodeAt(i));
        };
        writeString(0, 'RIFF');
        view.setUint32(4, 36 + samples.length * 2, true);
        writeString(8, 'WAVE');
        writeString(12, 'fmt ');
        view.setUint32(16, 16, true);
        view.setUint16(20, 1, true);
        view.setUint16(22, 1, true);
        view.setUint32(24, sampleRate, true);
        view.setUint32(28, sampleRate * 2, true);
        view.setUint16(32, 2, true);
        view.setUint16(34, 16, true);
        writeString(36, 'data');
        view.setUint32(40, samples.length * 2, true);
        let offset = 44;
        for (let i = 0; i < samples.length; i += 1) {
            const value = Math.max(-1, Math.min(1, samples[i]));
            view.setInt16(offset, value < 0 ? value * 0x8000 : value * 0x7FFF, true);
            offset += 2;
        }
        const bytes = new Uint8Array(buffer);
        let binary = '';
        const chunk = 0x8000;
        for (let i = 0; i < bytes.length; i += chunk) {
            binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
        }
        return btoa(binary);
    }

    try {
        const ctx = new AudioContext({ sampleRate: options.sampleRate });
        await ctx.resume();
        const source = ctx.createMediaStreamSource(stream);
        const processor = ctx.createScriptProcessor(4096, 1, 1);
        const gain = ctx.createGain();
        gain.gain.value = 0;
        const chunkSamples = Math.round(options.sampleRate * options.chunkSeconds);
        let buffer = [];
        let pending = Promise.resolve();

        processor.onaudioprocess = event => {
            const data = event.inputBuffer.getChannelData(0);
            for (let i = 0; i < data.length; i += 1) buffer.push(data[i]);
            while (buffer.length >= chunkSamples) {
                const chunk = buffer.splice(0, chunkSamples);
                let sum = 0;
                for (const value of chunk) sum += value * value;
                const rms = Math.sqrt(sum / chunk.length);
                if (rms < options.silenceRms) continue;
                const duration = chunk.length / options.sampleRate;
                const payload = {
                    wav: encodeWav(chunk, options.sampleRate),
                    rms: rms,
                    duration: duration,
                    started_at: new Date(Date.now() - duration * 1000).toISOString(),
                    ended_at: new Date().toISOString()
                };
                pending = pending
                    .then(() => window.__onAudioChunk(JSON.stringify(payload)))
                    .catch(() => {});
            }
        };

        source.connect(processor);
        processor.connect(gain);
        gain.connect(ctx.destination);
        window.__streamerAudio = {
            active: true,
            ctx: ctx,
            source: source,
            processor: processor,
            gain: gain,
            stream: stream,
            sampleRate: options.sampleRate
        };
        return { ok: true, sampleRate: options.sampleRate, audioTracks: stream.getAudioTracks().length };
    } catch (e) {
        return { ok: false, error: '启动音频采集失败：' + e.message };
    }
}
"""

AUDIO_STOP_JS = """
() => {
    const state = window.__streamerAudio;
    if (!state) return { ok: true };
    try {
        state.active = false;
        state.processor.disconnect();
        state.source.disconnect();
        state.gain.disconnect();
        state.ctx.close();
    } catch (e) {}
    window.__streamerAudio = null;
    return { ok: true };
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

    def _empty_health(self, error: str | None = None, browser_open: bool = False) -> dict:
        """浏览器未打开或页面读取失败时的健康状态。"""
        return {
            "browser_open": browser_open,
            "monitoring": self._running,
            "login": {"logged_in": None, "hint": None},
            "page": {"title": None, "url": None},
            "live_status": "unknown",
            "unavailable_hint": None,
            "selectors": {
                "container_selector": None,
                "item_selector": None,
                "item_count": 0,
                "container_candidates": [],
                "item_candidates": [],
            },
            "diagnostics_path": self._last_diagnostics_path,
            "checked_at": datetime.now().isoformat(timespec="seconds"),
            "error": error,
        }

    def _format_health(self, state: dict) -> dict:
        """把页面诊断结果整理为 API 健康状态。"""
        return {
            "browser_open": True,
            "monitoring": self._running,
            "login": state.get("login") or {"logged_in": None, "hint": None},
            "page": {"title": state.get("title"), "url": state.get("url")},
            "live_status": state.get("live_status", "unknown"),
            "unavailable_hint": state.get("unavailable_hint"),
            "selectors": {
                "container_selector": state.get("container_selector"),
                "item_selector": state.get("item_selector"),
                "item_count": state.get("item_count", 0),
                "container_candidates": state.get("container_candidates", []),
                "item_candidates": state.get("item_candidates", []),
            },
            "diagnostics_path": self._last_diagnostics_path,
            "checked_at": datetime.now().isoformat(timespec="seconds"),
            "error": None,
        }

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
