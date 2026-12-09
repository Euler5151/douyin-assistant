"""Pydantic 数据契约：评论、请求体、响应体。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class Comment(BaseModel):
    """一条观众评论。"""

    id: str = Field(description="去重 key 的哈希（昵称+内容+出现序号）")
    nickname: str = Field(default="", description="观众昵称")
    content: str = Field(description="评论内容")
    timestamp: str = Field(description="采集时间（ISO 格式）")


class StartRequest(BaseModel):
    """POST /api/start 请求体。"""

    url: str = Field(min_length=1, description="抖音直播间地址，如 https://live.douyin.com/<房间号>")


class StopRequest(BaseModel):
    """POST /api/stop 请求体（预留）。"""

    pass


class AskRequest(BaseModel):
    """POST /api/ask 请求体。"""

    question: str = Field(min_length=1, description="用户关于评论记录的问题")
    history: list[dict] = Field(default_factory=list, description="历史对话 [{role, content}]")


class StatusResponse(BaseModel):
    """GET /api/status 响应。"""

    monitoring: bool = Field(description="是否正在监听")
    live_url: str | None = Field(default=None, description="当前监听的直播间地址")
    comment_count: int = Field(description="已收集评论条数")
    ai_ready: bool = Field(description="DeepSeek API Key 是否已配置")
    error: str | None = Field(default=None, description="最近一次错误信息")
