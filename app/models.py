"""Pydantic 数据契约：评论、请求体、响应体。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Comment(BaseModel):
    """一条观众评论。"""

    id: str = Field(description="去重 key 的哈希（昵称+内容+出现序号）")
    nickname: str = Field(default="", description="观众昵称")
    content: str = Field(description="评论内容")
    timestamp: str = Field(description="采集时间（ISO 格式）")


class Evidence(BaseModel):
    """AI 回答引用的来源评论片段（由服务端检索，不信任模型自报引用）。"""

    id: str = Field(description="来源评论 id，可用于前端定位")
    nickname: str = Field(default="", description="观众昵称")
    content: str = Field(description="评论内容片段")
    timestamp: str = Field(description="采集时间（ISO 格式）")


class TranscriptSegment(BaseModel):
    """一段主播语音转写文本。"""

    id: str = Field(description="转写片段 id（时间与文本哈希）")
    text: str = Field(description="识别出的文本")
    started_at: str = Field(description="音频片段开始时间（ISO 格式）")
    ended_at: str = Field(description="音频片段结束时间（ISO 格式）")
    created_at: str = Field(description="转写完成时间（ISO 格式）")
    source: str = Field(default="qwen3-asr-flash", description="识别模型")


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


class ActionRequest(BaseModel):
    """POST /api/actions 请求体。"""

    target_type: Literal["comment", "insight"] = Field(description="标记对象类型")
    target_id: str = Field(min_length=1, description="评论 id 或洞察 id")
    status: Literal["pending", "answered", "ignored", "important"] = Field(
        description="待回答、已回答、已忽略、重点"
    )


class ReportRequest(BaseModel):
    """POST /api/report 请求体。"""

    format: Literal["markdown", "html"] = Field(default="markdown", description="报告格式")


class ExportRequest(BaseModel):
    """POST /api/export 请求体。"""

    kind: Literal["comments", "actions"] = Field(description="导出评论或行动 CSV")
