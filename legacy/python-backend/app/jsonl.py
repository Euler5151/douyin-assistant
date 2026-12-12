"""JSONL 历史文件读取：逐行解析 Pydantic 模型，坏行与读取失败只记录日志。"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


def load_jsonl(
    path: Path,
    model: type[T],
    *,
    label: str,
    item_label: str,
    logger: logging.Logger,
) -> list[T]:
    """读取 JSONL 文件并解析为模型列表。

    文件不存在返回空列表；空行跳过；无法解析的行与读取失败只记录日志，
    不中断恢复，与评论、转写原有的容错行为一致。
    """
    if not path.exists():
        return []
    items: list[T] = []
    try:
        with path.open("r", encoding="utf-8") as file:
            for line in file:
                line = line.strip()
                if not line:
                    continue
                try:
                    items.append(model.model_validate_json(line))
                except (ValidationError, json.JSONDecodeError):
                    logger.warning("跳过无法解析的%s行：%s", item_label, line[:80])
    except OSError as exc:
        logger.warning("读取%s文件失败：%s", item_label, exc)
    logger.info("从 %s 恢复 %d 条%s", path, len(items), label)
    return items
