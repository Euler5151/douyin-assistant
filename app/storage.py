"""评论存储：内存列表（asyncio 锁保护）+ JSONL 追加落盘。

职责：
- 追加新评论并落盘
- 分页/全量读取
- 为 AI Prompt 序列化评论记录（超长时保留最近 N 条并返回提示）
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from pydantic import ValidationError

from app.config import AI_CONTEXT_MAX_CHARS, COMMENTS_FILE, DATA_DIR
from app.models import Comment

logger = logging.getLogger(__name__)


class CommentStore:
    """线程安全的评论仓库（单事件循环内使用）。"""

    def __init__(self, file_path: Path = COMMENTS_FILE) -> None:
        self._comments: list[Comment] = []
        self._lock = asyncio.Lock()
        self._file_path = file_path
        self._file_path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def file_path(self) -> Path:
        return self._file_path

    async def add_many(self, comments: list[Comment]) -> int:
        """批量写入新评论，返回实际新增条数。"""
        if not comments:
            return 0
        async with self._lock:
            self._comments.extend(comments)
            total = len(self._comments)
        # 落盘（追加写，写失败不影响内存数据）
        try:
            with self._file_path.open("a", encoding="utf-8") as f:
                for c in comments:
                    f.write(c.model_dump_json() + "\n")
        except OSError as exc:
            logger.warning("评论落盘失败：%s", exc)
        if total % 50 < len(comments):
            logger.info("已收集评论累计 %d 条", total)
        return len(comments)

    def restore(self, comments: list[Comment]) -> None:
        """启动时恢复历史评论：只写内存，不重复落盘、不广播。"""
        self._comments.extend(comments)

    async def count(self) -> int:
        async with self._lock:
            return len(self._comments)

    async def get_all(self) -> list[Comment]:
        async with self._lock:
            return list(self._comments)

    async def get_recent(self, n: int) -> list[Comment]:
        """返回最近 n 条评论（时间正序）。"""
        async with self._lock:
            return list(self._comments[-n:])

    async def get_by_id(self, comment_id: str) -> Comment | None:
        """按评论 id 查找；重复 id 时返回最后一条。"""
        async with self._lock:
            for comment in reversed(self._comments):
                if comment.id == comment_id:
                    return comment
        return None

    async def clear(self) -> None:
        async with self._lock:
            self._comments.clear()
        logger.info("评论存储已清空（文件 %s 保留）", self._file_path)

    async def for_ai_prompt(self) -> tuple[str, bool]:
        """序列化评论记录供 AI Prompt 使用。

        返回 (文本, 是否截断)。超过 AI_CONTEXT_MAX_CHARS 时保留最近的评论。
        """
        async with self._lock:
            comments = list(self._comments)
        if not comments:
            return "", False

        lines = [f"{c.nickname or '匿名'}: {c.content}" for c in comments]
        text = "\n".join(lines)
        if len(text) <= AI_CONTEXT_MAX_CHARS:
            return text, False

        # 超长：从最近往前保留
        kept: list[str] = []
        used = 0
        for line in reversed(lines):
            cost = len(line) + 1
            if used + cost > AI_CONTEXT_MAX_CHARS:
                break
            kept.append(line)
            used += cost
        kept.reverse()
        omitted = len(lines) - len(kept)
        header = f"[注意：共 {len(lines)} 条评论，仅保留最近 {len(kept)} 条，较早的 {omitted} 条已省略]\n"
        return header + "\n".join(kept), True


def load_history_from_file(file_path: Path = COMMENTS_FILE) -> list[Comment]:
    """启动时从 JSONL 文件恢复历史评论（容错解析）。"""
    if not file_path.exists():
        return []
    comments: list[Comment] = []
    try:
        with file_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    comments.append(Comment.model_validate_json(line))
                except (ValidationError, json.JSONDecodeError):
                    logger.warning("跳过无法解析的评论行：%s", line[:80])
    except OSError as exc:
        logger.warning("读取评论文件失败：%s", exc)
    logger.info("从 %s 恢复 %d 条历史评论", file_path, len(comments))
    return comments
