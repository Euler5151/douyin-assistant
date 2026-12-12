"""数据契约测试：Comment / StartRequest / AskRequest / StatusResponse（spec 架构设计）。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.models import AskRequest, Comment, StartRequest, StatusResponse


class TestComment:
    def test_full_fields_round_trip(self):
        c = Comment(id="abc123", nickname="小明", content="主播加油", timestamp="2026-10-12T10:00:00")
        assert c.model_dump() == {
            "id": "abc123",
            "nickname": "小明",
            "content": "主播加油",
            "timestamp": "2026-10-12T10:00:00",
        }

    def test_nickname_defaults_to_empty(self):
        c = Comment(id="k", content="hi", timestamp="2026-10-12T10:00:00")
        assert c.nickname == ""

    def test_missing_required_fields_rejected(self):
        # 缺 id / timestamp
        with pytest.raises(ValidationError):
            Comment(nickname="小明", content="hi")
        # 缺 content
        with pytest.raises(ValidationError):
            Comment(id="k", nickname="小明", timestamp="t")

    def test_json_round_trip(self):
        c = Comment(id="k", nickname="阿明", content="好吃吗", timestamp="2026-10-12T10:00:00")
        assert Comment.model_validate_json(c.model_dump_json()) == c


class TestStartRequest:
    def test_valid_url(self):
        req = StartRequest(url="https://live.douyin.com/278228793217")
        assert req.url.endswith("278228793217")

    def test_url_with_query_params(self):
        url = "https://live.douyin.com/278228793217?anchor_id=80697682835978&is_vs=0"
        assert StartRequest(url=url).url == url

    def test_empty_url_rejected(self):
        with pytest.raises(ValidationError):
            StartRequest(url="")


class TestAskRequest:
    def test_question_required(self):
        assert AskRequest(question="大家最关心什么问题").question == "大家最关心什么问题"

    def test_empty_question_rejected(self):
        with pytest.raises(ValidationError):
            AskRequest(question="")

    def test_history_defaults_to_empty_list(self):
        assert AskRequest(question="q").history == []

    def test_history_accepted(self):
        req = AskRequest(question="q", history=[{"role": "user", "content": "第一问"}])
        assert req.history[0] == {"role": "user", "content": "第一问"}


class TestStatusResponse:
    def test_defaults(self):
        s = StatusResponse(monitoring=False, comment_count=0, ai_ready=True)
        assert s.live_url is None
        assert s.error is None

    def test_full_payload(self):
        s = StatusResponse(
            monitoring=True,
            live_url="https://live.douyin.com/1",
            comment_count=42,
            ai_ready=False,
            error="boom",
        )
        data = s.model_dump()
        assert data == {
            "monitoring": True,
            "live_url": "https://live.douyin.com/1",
            "comment_count": 42,
            "ai_ready": False,
            "error": "boom",
        }
