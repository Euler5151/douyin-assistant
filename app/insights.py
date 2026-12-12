"""直播评论洞察规则引擎。

规则优先：重复问题、价格/优惠、库存/补货、下单/购买、商品/规格、负面反馈
与高频词。所有洞察都附带来源评论，AI 不参与计数。
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from datetime import datetime, timedelta

from app import config
from app.models import Comment

# 判断评论是否像问题：问号或常见疑问词
QUESTION_MARKERS: tuple[str, ...] = (
    "?", "？", "吗", "呢", "多少", "怎么", "什么", "哪", "能不能",
    "可不可以", "有没有", "是不是", "什么时候", "几天", "包邮",
)

# 高频词统计时忽略的功能字：候选词只要包含这些字就跳过，避免“个可”一类噪声
FREQ_FUNCTION_CHARS: set[str] = set(
    "的了着过吗呢吧啊呀哦嗯是我你他她它你们这那个可以就还没有在和与也都太不要会把被给让对么什怎样"
)

_PUNCT_RE = re.compile(r"[\s，。！？、；：,.!?;:~～…\-—\"'“”‘’（）()【】\[\]{}]+")
_CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")
_ASCII_WORD = re.compile(r"[a-zA-Z0-9]{2,}")

RULE_TITLES: dict[str, str] = {
    "duplicate_question": "重复问题",
    "price": "价格/优惠",
    "stock": "库存/补货",
    "order": "下单/购买",
    "product": "商品/规格",
    "negative": "负面反馈",
    "high_frequency": "高频词",
}

RULE_ORDER: tuple[str, ...] = ("duplicate_question", "price", "stock", "order", "product", "negative")


def parse_timestamp(value: str) -> datetime | None:
    """解析 ISO 时间；无时区按本地时区处理，解析失败返回 None。"""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=datetime.now().astimezone().tzinfo)
    return parsed.astimezone()


def normalize_question(text: str) -> str:
    """归一化问题文本：去标点、去常见称呼前缀。"""
    normalized = _PUNCT_RE.sub("", (text or "").lower())
    for prefix in ("请问", "主播", "老师", "宝宝", "大佬", "老板"):
        if normalized.startswith(prefix):
            normalized = normalized[len(prefix):]
    return normalized


def is_question(text: str) -> bool:
    """判断评论是否像提问，避免把刷屏口号归为重复问题。"""
    return any(marker in (text or "") for marker in QUESTION_MARKERS)


def classify_intents(content: str) -> list[str]:
    """返回评论命中的意图标签（价格、库存、下单、商品、负面）。"""
    text = content or ""
    intents: list[str] = []
    for rule in RULE_ORDER[1:]:
        keywords = config.NEGATIVE_KEYWORDS if rule == "negative" else config.INSIGHT_KEYWORDS[rule]
        if any(keyword in text for keyword in keywords):
            intents.append(rule)
    return intents


def dedup_comments(comments: list[Comment]) -> list[Comment]:
    """按 id 去重，保留首次出现顺序。"""
    seen: set[str] = set()
    unique: list[Comment] = []
    for comment in comments:
        if comment.id in seen:
            continue
        seen.add(comment.id)
        unique.append(comment)
    return unique


def _dedup(comments: list[Comment]) -> list[Comment]:
    """内部旧入口，保留给洞察流程调用。"""
    return dedup_comments(comments)


def _filter_window(
    comments: list[Comment], window: str, now: datetime
) -> tuple[list[Comment], dict]:
    """按时间窗口过滤评论，返回评论与窗口元信息。"""
    if window == "15m":
        since = now - timedelta(minutes=config.INSIGHT_WINDOW_MINUTES)
    else:
        since = None

    selected: list[Comment] = []
    for comment in comments:
        parsed = parse_timestamp(comment.timestamp)
        if since is None:
            selected.append(comment)
        elif parsed is not None and parsed >= since:
            selected.append(comment)

    meta = {
        "mode": window,
        "label": f"最近 {config.INSIGHT_WINDOW_MINUTES} 分钟" if window == "15m" else "全场",
        "since": since.isoformat(timespec="seconds") if since else None,
        "until": now.isoformat(timespec="seconds"),
        "comment_count": len(selected),
    }
    return selected, meta


def _source_payload(comments: list[Comment]) -> list[dict]:
    """来源评论片段；最多 INSIGHT_SOURCE_LIMIT 条，优先最近的评论。"""
    selected = comments[-config.INSIGHT_SOURCE_LIMIT:]
    return [
        {
            "id": comment.id,
            "nickname": comment.nickname,
            "content": comment.content,
            "timestamp": comment.timestamp,
        }
        for comment in selected
    ]


def _match_keywords(content: str, keywords: list[str]) -> list[str]:
    """返回评论命中的关键词。"""
    return [keyword for keyword in keywords if keyword in content]


def _category_insights(comments: list[Comment]) -> list[dict]:
    """按关键词规则生成价格、库存、下单、商品与负面反馈洞察。"""
    insights: list[dict] = []
    keyword_groups = dict(config.INSIGHT_KEYWORDS)
    keyword_groups["negative"] = config.NEGATIVE_KEYWORDS

    for rule in RULE_ORDER[1:]:
        keywords = keyword_groups[rule]
        matched_comments: list[Comment] = []
        matched_keywords: list[str] = []
        for comment in comments:
            hits = _match_keywords(comment.content, keywords)
            if hits:
                matched_comments.append(comment)
                for hit in hits:
                    if hit not in matched_keywords:
                        matched_keywords.append(hit)
        if not matched_comments:
            continue
        insights.append(
            {
                "id": rule,
                "rule": rule,
                "title": RULE_TITLES[rule],
                "count": len(matched_comments),
                "keywords": matched_keywords,
                "sources": _source_payload(matched_comments),
            }
        )
    return insights


def _duplicate_insights(comments: list[Comment]) -> list[dict]:
    """按归一化问题文本聚合同一问题的重复提问。"""
    clusters: dict[str, list[Comment]] = {}
    for comment in comments:
        if not is_question(comment.content):
            continue
        key = normalize_question(comment.content)
        if not key:
            continue
        clusters.setdefault(key, []).append(comment)

    insights: list[dict] = []
    for key, items in clusters.items():
        if len(items) < config.DUPLICATE_MIN_COUNT:
            continue
        representative = Counter(comment.content.strip() for comment in items).most_common(1)[0][0]
        digest = hashlib.md5(key.encode("utf-8")).hexdigest()[:10]
        insights.append(
            {
                "id": f"duplicate:{digest}",
                "rule": "duplicate_question",
                "title": representative,
                "count": len(items),
                "keywords": [],
                "sources": _source_payload(items),
            }
        )
    insights.sort(key=lambda item: item["count"], reverse=True)
    return insights


def _high_frequency_insights(comments: list[Comment]) -> list[dict]:
    """统计重复出现的双字词；过滤虚词、规则关键词与功能字。"""
    excluded = set(config.INSIGHT_FREQ_STOPWORDS)
    for keywords in config.INSIGHT_KEYWORDS.values():
        excluded.update(keywords)
    excluded.update(config.NEGATIVE_KEYWORDS)

    counts: Counter[str] = Counter()
    sources: dict[str, list[Comment]] = {}
    for comment in comments:
        text = comment.content.lower()
        terms: set[str] = set()
        for run in _CJK_RUN.findall(text):
            for i in range(len(run) - 1):
                term = run[i : i + 2]
                if term in excluded:
                    continue
                if any(char in FREQ_FUNCTION_CHARS for char in term):
                    continue
                terms.add(term)
        for word in _ASCII_WORD.findall(text):
            if word not in excluded:
                terms.add(word)
        for term in terms:
            counts[term] += 1
            sources.setdefault(term, []).append(comment)

    insights: list[dict] = []
    for term, count in counts.most_common(config.HIGH_FREQ_LIMIT):
        if count < config.HIGH_FREQ_MIN_COUNT:
            continue
        digest = hashlib.md5(term.encode("utf-8")).hexdigest()[:10]
        insights.append(
            {
                "id": f"freq:{digest}",
                "rule": "high_frequency",
                "title": term,
                "count": count,
                "keywords": [term],
                "sources": _source_payload(sources[term]),
            }
        )
    return insights


def analyze_insights(
    comments: list[Comment], window: str = "all", now: datetime | None = None
) -> dict:
    """生成洞察结果。

    Args:
        comments: 评论列表（可包含重复 id，内部会去重）。
        window: "15m" 或 "all"。
        now: 计算窗口的基准时间，默认当前本地时间（便于测试注入）。
    """
    if window not in ("15m", "all"):
        raise ValueError("window 只支持 15m 或 all")
    base_time = now or datetime.now().astimezone()
    unique = _dedup(comments)
    selected, meta = _filter_window(unique, window, base_time)

    duplicate = _duplicate_insights(selected)
    categories = _category_insights(selected)
    high_frequency = _high_frequency_insights(selected)

    return {
        "window": meta,
        "insights": duplicate + categories + high_frequency,
    }
