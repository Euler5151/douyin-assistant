"""AI 评论助理 API 测试（spec：基于已收集的全部评论记录回答任意问题，SSE 流式返回）。"""

from __future__ import annotations

from tests.utils import make_comment, parse_sse


def seed_comments(client) -> None:
    client.portal.call(
        client.test_store.add_many,
        [
            make_comment(nickname="小明", content="666", i=0),
            make_comment(nickname="小红", content="多少钱", i=1),
        ],
    )


def ask(client, payload: dict) -> list[dict]:
    resp = client.post("/api/ask", json=payload)
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    assert resp.headers["cache-control"] == "no-cache"
    return parse_sse(resp.text)


class TestAskValidation:
    def test_empty_question_422(self, client):
        assert client.post("/api/ask", json={"question": ""}).status_code == 422
        assert client.post("/api/ask", json={}).status_code == 422


class TestEvidenceOffload:
    def test_select_evidence_runs_in_worker_thread(self, client, monkeypatch):
        import asyncio

        import app.main as main_module

        calls: list[str] = []
        real_to_thread = asyncio.to_thread

        async def spy(func, *args, **kwargs):
            calls.append(getattr(func, "__name__", str(func)))
            return await real_to_thread(func, *args, **kwargs)

        monkeypatch.setattr(main_module.asyncio, "to_thread", spy)
        seed_comments(client)
        client.test_ai.chunks = ["回答"]
        events = ask(client, {"question": "大家最关心什么"})
        # spec：证据检索全量扫描移出事件循环，检索结果不变
        assert "select_evidence" in calls
        assert events[0]["data"]["evidence_sufficient"] is True


class TestAskErrors:
    def test_no_comments_yet(self, client):
        events = ask(client, {"question": "大家最关心什么问题"})
        assert [e["event"] for e in events] == ["error"]
        assert "尚未监听到任何评论" in events[0]["data"]["message"]

    def test_ai_not_configured(self, client):
        seed_comments(client)
        client.test_ai._ready = False
        events = ask(client, {"question": "总结一下直播氛围"})
        assert events[0]["event"] == "error"
        assert "DEEPSEEK_API_KEY" in events[0]["data"]["message"]
        assert "delta" not in [e["event"] for e in events]

    def test_ai_stream_error_midway(self, client):
        seed_comments(client)
        client.test_ai.error = RuntimeError("连接超时")
        events = ask(client, {"question": "大家最关心什么"})
        names = [e["event"] for e in events]
        assert names[0] == "meta"
        assert "error" in names
        err = next(e for e in events if e["event"] == "error")
        assert "AI 请求失败" in err["data"]["message"]
        assert "连接超时" in err["data"]["message"]
        assert "done" not in names


class TestAskSuccess:
    def test_sse_event_sequence(self, client):
        seed_comments(client)
        client.test_ai.chunks = ["大家", "最关心", "价格"]
        events = ask(client, {"question": "大家最关心什么问题"})
        assert [e["event"] for e in events] == ["meta", "delta", "delta", "delta", "done"]
        meta = events[0]["data"]
        assert meta["truncated"] is False
        assert meta["evidence_sufficient"] is True
        assert [item["id"] for item in meta["evidence"]] == ["key-0", "key-1"]
        deltas = [e["data"]["text"] for e in events if e["event"] == "delta"]
        assert deltas == ["大家", "最关心", "价格"]
        assert events[-1]["data"] == {}

    def test_ai_receives_question_and_all_comments(self, client):
        seed_comments(client)
        ask(client, {"question": "总结一下直播氛围"})
        assert len(client.test_ai.calls) == 1
        call = client.test_ai.calls[0]
        assert call["question"] == "总结一下直播氛围"
        # 全部评论记录以"昵称: 内容"形式注入
        assert "小明: 666" in call["comments_text"]
        assert "小红: 多少钱" in call["comments_text"]
        assert call["truncated"] is False
        # 候选来源单独注入，编号供模型引用
        assert "[C1]" in call["evidence_text"]
        assert "小红" in call["evidence_text"]

    def test_history_passed_through(self, client):
        seed_comments(client)
        history = [
            {"role": "user", "content": "第一问"},
            {"role": "assistant", "content": "第一答"},
        ]
        ask(client, {"question": "继续问", "history": history})
        assert client.test_ai.calls[0]["history"] == history

    def test_history_defaults_to_empty(self, client):
        seed_comments(client)
        ask(client, {"question": "问个问题"})
        assert client.test_ai.calls[0]["history"] == []

    def test_truncated_flag_propagates(self, client):
        seed_comments(client)

        async def fake_prompt():
            return "[注意：已截断]\n小明: 666", True

        client.test_store.for_ai_prompt = fake_prompt
        events = ask(client, {"question": "大家最关心什么"})
        assert events[0]["event"] == "meta"
        assert events[0]["data"]["truncated"] is True
        assert client.test_ai.calls[0]["truncated"] is True
        assert client.test_ai.calls[0]["comments_text"].startswith("[注意：已截断]")


class TestAskEvidence:
    def test_meta_evidence_has_source_fields(self, client):
        seed_comments(client)
        events = ask(client, {"question": "大家最关心什么"})
        evidence = events[0]["data"]["evidence"]
        assert evidence
        for item in evidence:
            assert set(item) >= {"id", "nickname", "content", "timestamp"}
            assert item["id"].startswith("key-")

    def test_price_question_selects_price_comment(self, client):
        client.portal.call(
            client.test_store.add_many,
            [
                make_comment(nickname="小明", content="666", i=0),
                make_comment(nickname="小红", content="这个价格有点贵", i=1),
                make_comment(nickname="小刚", content="库存还有吗", i=2),
            ],
        )
        events = ask(client, {"question": "价格怎么样"})
        evidence = events[0]["data"]["evidence"]
        assert [item["id"] for item in evidence] == ["key-1"]

    def test_insufficient_evidence_skips_ai(self, client):
        seed_comments(client)
        events = ask(client, {"question": "今天天气怎么样"})
        assert [e["event"] for e in events] == ["meta", "delta", "done"]
        meta = events[0]["data"]
        assert meta["evidence"] == []
        assert meta["evidence_sufficient"] is False
        assert "证据不足" in events[1]["data"]["text"]
        assert client.test_ai.calls == []

    def test_sources_are_server_selected_not_model_reported(self, client):
        # 模型只收到候选来源；SSE 返回的来源列表由服务端从评论记录检索得出
        seed_comments(client)
        client.test_ai.chunks = ["根据 [C9] 的回答"]
        events = ask(client, {"question": "大家最关心什么"})
        returned_ids = [item["id"] for item in events[0]["data"]["evidence"]]
        assert returned_ids == ["key-0", "key-1"]
        assert "[C9]" not in [item["id"] for item in events[0]["data"]["evidence"]]
