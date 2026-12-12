"""AI 问答 SSE 契约：事件序列、证据来源、历史透传与短路。"""

from __future__ import annotations

from tests.contract.conftest import parse_sse


class TestAskSuccess:
    def test_price_question_event_sequence(self, api, server):
        server.mock.reset()
        response = api.stream_sse("/api/ask", {"question": "价格怎么样"})
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        assert response.headers["cache-control"] == "no-cache"
        assert response.headers["x-accel-buffering"] == "no"
        events = parse_sse(response)
        response.close()

        assert [event["event"] for event in events] == [
            "meta",
            "delta",
            "delta",
            "delta",
            "done",
        ]
        meta = events[0]["data"]
        assert meta["truncated"] is False
        assert meta["evidence_sufficient"] is True
        assert [item["id"] for item in meta["evidence"]] == [
            "c7",
            "c6",
            "c5",
            "c0",
            "c12",
            "c11",
        ]
        for item in meta["evidence"]:
            assert set(item) == {"id", "nickname", "content", "timestamp"}
        assert [event["data"]["text"] for event in events if event["event"] == "delta"] == [
            "大家",
            "最关心",
            "价格",
        ]
        assert events[-1]["data"] == {}

    def test_ai_request_contains_comments_and_evidence(self, api, server):
        server.mock.reset()
        response = api.stream_sse("/api/ask", {"question": "价格怎么样"})
        parse_sse(response)
        response.close()
        requests = server.mock.snapshot()
        assert len(requests) == 1
        body = requests[0]["body"]
        assert body["stream"] is True
        assert body["temperature"] == 0.7
        assert body["model"] == "deepseek-chat"
        messages = body["messages"]
        assert messages[0]["role"] == "system"
        joined = "\n".join(item["content"] for item in messages if item["role"] == "system")
        assert "<comments>" in joined
        assert "小明: 这个价格有点贵" in joined
        assert "<evidence>" in joined
        assert "[C1]" in joined
        assert messages[-1] == {"role": "user", "content": "价格怎么样"}

    def test_overview_question_falls_back_to_recent(self, api, server):
        server.mock.reset()
        response = api.stream_sse("/api/ask", {"question": "大家最关心什么"})
        events = parse_sse(response)
        response.close()
        meta = events[0]["data"]
        assert meta["evidence_sufficient"] is True
        assert [item["id"] for item in meta["evidence"]] == [
            "c7",
            "c8",
            "c9",
            "c10",
            "c11",
            "c12",
        ]

    def test_history_is_forwarded(self, api, server):
        server.mock.reset()
        history = [
            {"role": "user", "content": "第一问"},
            {"role": "assistant", "content": "第一答"},
        ]
        response = api.stream_sse(
            "/api/ask",
            {"question": "继续问", "history": history},
        )
        events = parse_sse(response)
        response.close()
        assert events[0]["event"] == "meta"
        messages = server.mock.snapshot()[0]["body"]["messages"]
        assert {"role": "user", "content": "第一问"} in messages
        assert {"role": "assistant", "content": "第一答"} in messages
        assert messages[-1] == {"role": "user", "content": "继续问"}


class TestAskShortCircuit:
    def test_insufficient_evidence_skips_model(self, api, server):
        server.mock.reset()
        response = api.stream_sse("/api/ask", {"question": "今天天气怎么样"})
        events = parse_sse(response)
        response.close()
        assert [event["event"] for event in events] == ["meta", "delta", "done"]
        assert events[0]["data"]["evidence"] == []
        assert events[0]["data"]["evidence_sufficient"] is False
        assert "证据不足" in events[1]["data"]["text"]
        assert server.mock.snapshot() == []

    def test_no_comments(self, empty_api):
        response = empty_api.stream_sse("/api/ask", {"question": "大家最关心什么"})
        events = parse_sse(response)
        response.close()
        assert [event["event"] for event in events] == ["error"]
        assert "尚未监听到任何评论" in events[0]["data"]["message"]
