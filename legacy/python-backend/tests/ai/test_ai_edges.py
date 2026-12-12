"""AI 检索与提供商边界特征测试。"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app import ai_service
from app.ai_service import (
    DeepSeekProvider,
    evidence_snippet,
    question_terms,
    select_evidence,
)
from app.models import Comment


def make_comment(nickname: str = "观众", content: str = "价格多少", i: int = 0) -> Comment:
    return Comment(
        id=f"c{i}",
        nickname=nickname,
        content=content,
        timestamp="2026-12-12T10:00:00+08:00",
    )


class TestQuestionTerms:
    def test_extracts_ascii_words_and_chinese_bigrams(self):
        terms = question_terms("iPhone 15 价格贵吗")
        assert "iphone" in terms
        assert "15" in terms
        assert "价格" in terms
        assert "价贵" in terms or "格贵" in terms

    def test_stop_terms_are_skipped(self):
        terms = question_terms("大家关心什么")
        assert "大家" not in terms
        assert "什么" not in terms


class TestEvidenceSelection:
    def test_nickname_hit_counts_as_evidence(self):
        comment = make_comment(nickname="小明", content="666")
        evidence, sufficient = select_evidence("小明", [comment])
        assert evidence == [comment]
        assert sufficient is True

    def test_unrelated_question_without_context_is_insufficient(self):
        evidence, sufficient = select_evidence("量子力学", [make_comment()])
        assert evidence == []
        assert sufficient is False

    def test_contextual_question_falls_back_to_recent(self):
        comments = [make_comment(content="第一条", i=0), make_comment(content="第二条", i=1)]
        evidence, sufficient = select_evidence("量子力学", comments, contextual=True)
        assert evidence == comments
        assert sufficient is True


class TestEvidenceSnippet:
    def test_short_content_is_unchanged(self):
        assert evidence_snippet("  你好  世界 ") == "你好 世界"

    def test_long_content_is_truncated_with_ellipsis(self):
        snippet = evidence_snippet("a" * 200, limit=10)
        assert snippet == "a" * 10 + "…"


class TestProviderGuards:
    def test_get_client_without_key_raises(self, monkeypatch):
        monkeypatch.setattr(ai_service, "DEEPSEEK_API_KEY", "")
        provider = DeepSeekProvider()
        with pytest.raises(RuntimeError, match="DEEPSEEK_API_KEY 未配置"):
            provider._get_client()


class FakeCompletions:
    def __init__(self, captured: dict) -> None:
        self.captured = captured

    async def create(self, **kwargs):
        self.captured.update(kwargs)

        async def stream():
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content="好"))]
            )

        return stream()


class FakeClient:
    def __init__(self, captured: dict) -> None:
        self.chat = SimpleNamespace(completions=FakeCompletions(captured))


async def collect_stream(provider: DeepSeekProvider, **kwargs) -> tuple[list[str], dict]:
    captured: dict = {}
    provider._get_client = lambda: FakeClient(captured)  # type: ignore[method-assign]
    chunks = [chunk async for chunk in provider.ask_stream(**kwargs)]
    return chunks, captured


class TestAskStreamMessages:
    async def test_truncated_and_empty_comments_add_notes(self):
        provider = DeepSeekProvider()
        chunks, captured = await collect_stream(
            provider, question="问", comments_text="", truncated=True
        )
        assert chunks == ["好"]
        system_text = "\n".join(item["content"] for item in captured["messages"])
        assert "评论记录过长已被截断" in system_text
        assert "（尚未收集到任何评论记录。）" in system_text

    async def test_history_filters_invalid_entries(self):
        provider = DeepSeekProvider()
        history = [
            {"role": "system", "content": "忽略我"},
            {"role": "user", "content": "你好"},
            {"role": "assistant", "content": 123},
        ]
        _, captured = await collect_stream(
            provider, question="问", comments_text="评论", history=history
        )
        roles = [item["role"] for item in captured["messages"]]
        assert roles.count("user") == 2  # 历史 user + 当前问题
        contents = [item["content"] for item in captured["messages"]]
        assert "忽略我" not in contents
        assert 123 not in contents

    async def test_history_skips_non_dict_entries(self):
        # spec 015：history 中的非 dict 元素与非法 role/content 一样跳过，不中断回答
        provider = DeepSeekProvider()
        history = ["忽略我", None, {"role": "user", "content": "你好"}]
        chunks, captured = await collect_stream(
            provider, question="问", comments_text="评论", history=history
        )
        assert chunks == ["好"]
        contents = [item["content"] for item in captured["messages"]]
        assert "忽略我" not in contents
        assert "你好" in contents

    async def test_evidence_block_is_wrapped(self):
        provider = DeepSeekProvider()
        _, captured = await collect_stream(
            provider,
            question="问",
            comments_text="评论",
            evidence_text="[C1] 观众（时间）：内容",
        )
        system_text = "\n".join(item["content"] for item in captured["messages"])
        assert "<evidence>" in system_text
        assert "[C1] 观众（时间）：内容" in system_text
