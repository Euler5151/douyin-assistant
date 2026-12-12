"""AI 问答路由：基于评论记录检索来源并以 SSE 流式返回。"""

from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.ai_service import AIService, build_evidence_text, evidence_snippet, select_evidence
from app.config import EVIDENCE_SNIPPET_CHARS
from app.models import AskRequest, Evidence
from app.storage import CommentStore

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/api/ask")
async def ask(req: AskRequest, request: Request) -> StreamingResponse:
    """基于评论记录向 AI 提问，SSE 流式返回。"""
    store: CommentStore = request.app.state.store
    ai: AIService = request.app.state.ai

    async def event_stream():
        # SSE 事件序列：meta（含来源）-> delta* -> done / error
        comments_text, truncated = await store.for_ai_prompt()
        if not comments_text:
            yield f"event: error\ndata: {json.dumps({'message': '尚未监听到任何评论，请先开始监听'}, ensure_ascii=False)}\n\n"
            return
        if not ai.ready:
            yield f"event: error\ndata: {json.dumps({'message': 'DEEPSEEK_API_KEY 未配置，请在 .env 中设置后重启'}, ensure_ascii=False)}\n\n"
            return

        # 来源由服务端从评论记录检索，不信任模型自报的引用；
        # 全量扫描放到工作线程，避免评论量大时阻塞事件循环
        comments = await store.get_all()
        evidence, sufficient = await asyncio.to_thread(
            select_evidence, req.question, comments, contextual=bool(req.history)
        )
        evidence_payload = [
            Evidence(
                id=comment.id,
                nickname=comment.nickname,
                content=evidence_snippet(comment.content, EVIDENCE_SNIPPET_CHARS),
                timestamp=comment.timestamp,
            ).model_dump()
            for comment in evidence
        ]
        meta = {
            "truncated": truncated,
            "evidence": evidence_payload,
            "evidence_sufficient": sufficient,
        }
        yield f"event: meta\ndata: {json.dumps(meta, ensure_ascii=False)}\n\n"

        if not sufficient:
            # 无可靠来源时不调用模型，避免生成无依据结论
            message = "证据不足：评论记录中没有找到与问题相关的来源，暂不生成结论。"
            yield f"event: delta\ndata: {json.dumps({'text': message}, ensure_ascii=False)}\n\n"
            yield "event: done\ndata: {}\n\n"
            return

        try:
            async for delta in ai.ask_stream(
                req.question,
                comments_text,
                req.history,
                truncated=truncated,
                evidence_text=build_evidence_text(evidence),
            ):
                yield f"event: delta\ndata: {json.dumps({'text': delta}, ensure_ascii=False)}\n\n"
        except Exception as exc:  # noqa: BLE001
            logger.exception("AI 请求失败")
            yield f"event: error\ndata: {json.dumps({'message': f'AI 请求失败：{exc}'}, ensure_ascii=False)}\n\n"
            return
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
