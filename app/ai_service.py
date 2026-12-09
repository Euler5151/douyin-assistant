"""DeepSeek AI 服务：基于评论记录的流式问答。

使用 openai SDK 指向 DeepSeek 官方 OpenAI 兼容接口。
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator

from openai import AsyncOpenAI

from app.config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "你是一个抖音直播间的评论分析助理。下面提供了直播期间收集到的观众评论记录，"
    "请基于这些记录回答用户的任何问题，例如：大家最关心什么问题、总结直播氛围、"
    "观众提到了哪些商品或需求、有哪些高频词等。\n"
    "要求：\n"
    "1. 回答必须基于评论记录本身，不要编造记录中不存在的内容；\n"
    "2. 如果记录信息不足以回答，请如实说明；\n"
    "3. 用简洁的中文回答，适当使用要点列表。\n"
)


class AIService:
    """DeepSeek 流式问答服务。"""

    def __init__(self) -> None:
        self._client: AsyncOpenAI | None = None

    @property
    def ready(self) -> bool:
        return bool(DEEPSEEK_API_KEY)

    def _get_client(self) -> AsyncOpenAI:
        if not self.ready:
            raise RuntimeError("DEEPSEEK_API_KEY 未配置，请在项目根目录 .env 中设置")
        if self._client is None:
            self._client = AsyncOpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)
        return self._client

    async def ask_stream(
        self,
        question: str,
        comments_text: str,
        history: list[dict] | None = None,
        truncated: bool = False,
    ) -> AsyncIterator[str]:
        """流式生成回答，逐段 yield 文本增量。

        Args:
            question: 用户问题。
            comments_text: 序列化后的评论记录（来自 CommentStore.for_ai_prompt）。
            history: 之前的对话 [{role, content}]。
            truncated: 评论记录是否被截断（用于在提示中告知模型）。
        """
        client = self._get_client()

        system_content = SYSTEM_PROMPT
        if truncated:
            system_content += "\n（评论记录过长已被截断，仅包含最近部分，请据此回答并适当提示用户。）"

        messages: list[dict] = [{"role": "system", "content": system_content}]
        if comments_text:
            messages.append({"role": "system", "content": f"以下是评论记录：\n\n{comments_text}"})
        else:
            messages.append({"role": "system", "content": "（尚未收集到任何评论记录。）"})
        for item in history or []:
            role = item.get("role")
            content = item.get("content")
            if role in ("user", "assistant") and isinstance(content, str):
                messages.append({"role": role, "content": content})
        messages.append({"role": "user", "content": question})

        logger.info("AI 请求：question=%r, messages=%d 条", question[:50], len(messages))
        stream = await client.chat.completions.create(
            model=DEEPSEEK_MODEL,
            messages=messages,  # type: ignore[arg-type]
            stream=True,
            temperature=0.7,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta.content if chunk.choices else None
            if delta:
                yield delta
