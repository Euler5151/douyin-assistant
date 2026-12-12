"""评论证据检索：问题分词、来源筛选与片段生成。"""

from __future__ import annotations

import re

from app.config import EVIDENCE_LIMIT
from app.models import Comment


# 问题分词时忽略的高频虚词（避免把“大家”“什么”当成检索关键词）
STOP_TERMS: set[str] = {
    "大家", "观众", "直播", "评论", "什么", "哪些", "怎么", "怎么样", "多少",
    "有没有", "可以", "我想", "请问", "一下", "这个", "那个", "今天", "现在",
    "时候", "觉得", "继续", "问个", "我们", "你们", "他们", "就是", "还是",
}

# 意图同义词组：问题命中任一词语时，扩展整组用于检索评论
INTENT_TERMS: list[tuple[str, ...]] = [
    ("价格", "多少钱", "优惠", "便宜", "贵", "减"),
    ("库存", "有货", "补货", "现货", "缺货"),
    ("下单", "链接", "购买", "怎么买", "购物车", "小黄车"),
    ("商品", "规格", "尺码", "颜色", "型号", "款式"),
    ("发货", "物流", "快递", "退货", "售后", "质量"),
]

# 概览类问题：没有关键词命中时，用最近评论作为来源样本
OVERVIEW_KEYWORDS: tuple[str, ...] = (
    "总结", "氛围", "整体", "概况", "关心", "讨论", "聊", "哪些", "什么",
    "高频", "热点", "评价", "感受", "反馈", "问题",
)

_CHINESE_RUN = re.compile(r"[\u4e00-\u9fff]+")
_ASCII_WORD = re.compile(r"[a-z0-9]{2,}")


def question_terms(question: str) -> list[str]:
    """从问题中提取检索词：中文二元组、英文数字词与意图同义词。"""
    text = (question or "").lower()
    terms: list[str] = []
    seen: set[str] = set()

    def add(term: str) -> None:
        if term and term not in STOP_TERMS and term not in seen:
            terms.append(term)
            seen.add(term)

    for word in _ASCII_WORD.findall(text):
        add(word)

    for run in _CHINESE_RUN.findall(text):
        if 2 <= len(run) <= 4:
            add(run)
        for i in range(len(run) - 1):
            add(run[i : i + 2])

    for group in INTENT_TERMS:
        if any(word in text for word in group):
            for word in group:
                add(word)
    return terms


def is_overview_question(question: str) -> bool:
    """判断是否为总结、氛围、高频等概览类问题。"""
    text = question or ""
    return any(keyword in text for keyword in OVERVIEW_KEYWORDS)


def select_evidence(
    question: str,
    comments: list[Comment],
    limit: int = EVIDENCE_LIMIT,
    contextual: bool = False,
) -> tuple[list[Comment], bool]:
    """从评论记录中检索来源评论。

    关键词命中的评论优先；概览类问题或带对话上下文的追问在没有命中时，
    回退到最近评论作为来源。完全无关且无上下文的问题返回空列表，
    由调用方明确提示“证据不足”。

    Returns:
        (来源评论列表, 证据是否充分)
    """
    if not comments:
        return [], False

    terms = question_terms(question)
    scored: list[tuple[int, int, Comment]] = []
    for index, comment in enumerate(comments):
        content = comment.content.lower()
        nickname = comment.nickname.lower()
        score = 0
        for term in terms:
            if term in content:
                score += min(len(term), 4)
            elif term in nickname:
                score += 1
        if score > 0:
            scored.append((score, index, comment))

    if scored:
        # 分数高的优先；同分时较新的评论优先
        scored.sort(key=lambda item: (-item[0], -item[1]))
        return [item[2] for item in scored[:limit]], True

    if is_overview_question(question) or contextual:
        return list(comments[-limit:]), True

    return [], False


def build_evidence_text(evidence: list[Comment]) -> str:
    """把来源评论序列化为模型可引用的编号列表。"""
    lines = []
    for index, comment in enumerate(evidence, 1):
        content = " ".join(comment.content.split())
        lines.append(f"[C{index}] {comment.nickname or '匿名'}（{comment.timestamp}）：{content}")
    return "\n".join(lines)


def evidence_snippet(content: str, limit: int = 160) -> str:
    """生成来源卡片展示用的内容片段。"""
    cleaned = " ".join((content or "").split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit] + "…"
