"""采集器页面脚本与 Edge 启动参数。

集中存放注入页面的 JS 与浏览器启动参数，便于页面结构变化时统一校准；
app.collector 重导出 LAUNCH_ARGS 等符号，保持既有导入路径可用。
"""

from __future__ import annotations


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
