"""FastAPI 应用装配：生命周期、采集回调、路由注册与静态前端。

REST 路由按领域拆分在 app/api 下，这里只负责组装与共享对象初始化。
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.actions import ActionStore
from app.ai_service import AIService
from app.api import ROUTERS
from app.api_utils import _collector_warning, on_comments_batch
from app.collector import DouyinCollector
from app.config import BASE_DIR
from app.connection import ConnectionManager
from app.models import Comment
from app.query import SearchIndex
from app.report import ReportService
from app.storage import CommentStore, load_history_from_file
from app.transcript import (
    QwenASRService,
    TranscriptService,
    TranscriptStore,
    load_transcript_history,
)

logger = logging.getLogger(__name__)

# _collector_warning 由 app.main 重导出，保持既有导入路径可用
__all__ = [
    "app",
    "lifespan",
    "ConnectionManager",
    "_collector_warning",
    "_on_comments_batch",
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：初始化共享对象，退出时确保浏览器关闭。"""
    app.state.store = CommentStore()
    app.state.collector = DouyinCollector()
    app.state.ai = AIService()
    app.state.manager = ConnectionManager()
    app.state.actions = ActionStore()
    app.state.reports = ReportService()
    app.state.search = SearchIndex()
    app.state.transcripts = TranscriptStore()
    app.state.transcript_asr = QwenASRService()
    app.state.transcript = TranscriptService(
        store=app.state.transcripts,
        collector=app.state.collector,
        asr=app.state.transcript_asr,
        broadcast=app.state.manager.broadcast,
    )
    app.state.live_url: str | None = None
    app.state.last_error: str | None = None
    app.state.current_room_id: str | None = None

    # 恢复历史评论与主播转写
    history = load_history_from_file(app.state.store.file_path)
    if history:
        app.state.store.restore(history)
    transcript_history = load_transcript_history(app.state.transcripts.file_path)
    if transcript_history:
        app.state.transcripts.restore(transcript_history)
    app.state.search.rebuild(await app.state.store.get_all())
    yield
    if app.state.collector.running:
        await app.state.collector.stop()


app = FastAPI(title="抖音直播间评论助手", lifespan=lifespan)


async def _on_comments_batch(comments: list[Comment]) -> None:
    """采集器回调：写存储 + 本地索引 + 广播。"""
    await on_comments_batch(app, comments)


for router in ROUTERS:
    app.include_router(router)

# 静态前端挂在最后，避免抢占 API 路径
app.mount("/", StaticFiles(directory=BASE_DIR / "app" / "static", html=True), name="static")
