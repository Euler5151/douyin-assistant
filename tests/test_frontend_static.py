"""前端静态页面契约测试（spec：视觉设计与前端行为约定）。"""

from __future__ import annotations

from app.config import MAX_FRONTEND_COMMENTS


def get_index(client) -> str:
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    return resp.text


class TestIndexPageServed:
    def test_index_served_at_root(self, client):
        get_index(client)


class TestControlBar:
    def test_control_elements_present(self, client):
        html = get_index(client)
        # URL 输入框、开始/停止按钮、连接状态与评论计数
        for el in ["liveUrl", "toggleBtn", "wsDot", "wsText", "commentCount"]:
            assert f'id="{el}"' in html, el

    def test_default_sample_url_prefilled(self, client):
        html = get_index(client)
        # spec：URL 输入框默认预填测试样例
        assert "https://live.douyin.com/4847296588" in html


class TestCommentStream:
    def test_stream_elements_present(self, client):
        html = get_index(client)
        # 弹幕流容器、自动滚动开关、空状态引导
        for el in ["stream", "scrollToggle", "emptyState"]:
            assert f'id="{el}"' in html, el

    def test_dom_cap_matches_config(self, client):
        html = get_index(client)
        # spec：前端 DOM 插入超过 500 条时移除最早节点
        assert f"const MAX_DOM = {MAX_FRONTEND_COMMENTS};" in html

    def test_autoscroll_toggle_logic_present(self, client):
        html = get_index(client)
        assert "autoScroll" in html


class TestAIPanel:
    def test_ai_panel_elements_present(self, client):
        html = get_index(client)
        # AI 对话面板：对话区、问题输入、发送按钮
        for el in ["aiCard", "aiBody", "question", "askBtn"]:
            assert f'id="{el}"' in html, el


class TestFeedbackAndEndpoints:
    def test_toast_container(self, client):
        assert 'id="toasts"' in get_index(client)

    def test_all_api_endpoints_referenced(self, client):
        html = get_index(client)
        for ep in ["/api/start", "/api/stop", "/api/status", "/api/comments", "/api/ask"]:
            assert ep in html, ep

    def test_websocket_endpoint_referenced(self, client):
        html = get_index(client)
        assert "/ws/comments" in html

    def test_reconnect_backoff_present(self, client):
        html = get_index(client)
        # spec：WebSocket 断线指数退避重连
        assert "retryDelay" in html
