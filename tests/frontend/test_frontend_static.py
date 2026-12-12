"""前端静态页面契约测试（spec：视觉设计与前端行为约定）。"""

from __future__ import annotations

from app.config import MAX_FRONTEND_COMMENTS, MAX_FRONTEND_TRANSCRIPTS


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
        assert "https://live.douyin.com/278228793217" in html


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

    def test_evidence_contract_referenced(self, client):
        html = get_index(client)
        # 来源卡片由服务端 SSE meta 提供，前端负责渲染与定位
        assert "evidence-list" in html
        assert "evidence_sufficient" in html
        assert "data-cid" in html


class TestHealthPanel:
    def test_health_elements_present(self, client):
        html = get_index(client)
        for el in ["healthBtn", "healthPanel", "loginBtn", "diagBtn",
                   "healthLogin", "healthRoom", "healthSelector", "healthError", "healthPath"]:
            assert f'id="{el}"' in html, el

    def test_health_endpoints_referenced(self, client):
        html = get_index(client)
        for ep in ["/api/health", "/api/login", "/api/diagnostics"]:
            assert ep in html, ep


class TestTranscriptView:
    def test_elements_present(self, client):
        html = get_index(client)
        for el in ["tabTranscript", "transcriptView", "transcriptList", "transcriptToggle",
                   "transcriptStatus", "transcriptEmpty", "transcriptBadge", "transcriptError"]:
            assert f'id="{el}"' in html, el

    def test_endpoints_referenced(self, client):
        html = get_index(client)
        for ep in ["/api/transcript", "/api/transcript/start", "/api/transcript/stop"]:
            assert ep in html, ep


class TestTranscriptDomCap:
    def test_transcript_dom_cap_matches_config(self, client):
        html = get_index(client)
        # spec：转写片段与评论一致设置前端上限，长时间直播不会无限增长
        assert f"const MAX_TRANSCRIPT = {MAX_FRONTEND_TRANSCRIPTS};" in html


class TestBatch3Polish:
    def test_cancel_toast_reflects_removed_flag(self, client):
        html = get_index(client)
        # spec：removed=false 时提示此前未标记，而不是“已取消标记”
        assert "d.removed === false" in html

    def test_chat_history_capped(self, client):
        html = get_index(client)
        # spec：chatHistory 超出上限裁剪最旧对话
        assert "MAX_CHAT_HISTORY" in html

    def test_insight_action_map_cleared_on_reload(self, client):
        html = get_index(client)
        # spec：重新拉取洞察前清空旧的洞察标记映射
        assert "insightActionMap.clear()" in html

    def test_tabs_and_panels_aria_wiring(self, client):
        html = get_index(client)
        # spec：tab 关联面板，面板具备 tabpanel 语义，提示可被读屏朗读
        assert 'aria-controls="transcriptView"' in html
        assert 'role="tabpanel"' in html
        assert 'aria-live="polite"' in html

    def test_tablist_arrow_key_navigation(self, client):
        html = get_index(client)
        # spec：标签列表支持左右方向键切换
        assert "ArrowLeft" in html
        assert "ArrowRight" in html


class TestBatch2Hardening:
    def test_user_filter_rebuild_guard(self, client):
        html = get_index(client)
        # spec：昵称集合未变化时跳过 option 重建
        assert "userFilterSignature" in html

    def test_transcript_merge_by_id(self, client):
        html = get_index(client)
        # spec：切视图时历史与 WS 片段按 id 合并，不再整体覆盖
        assert "function mergeTranscripts" in html
        assert "mergeTranscripts(transcriptSegments" in html

    def test_stream_paint_throttled_and_cancelled(self, client):
        html = get_index(client)
        # spec：流式渲染按帧节流，结束时取消未执行帧避免光标残留
        assert "paintFrame" in html
        assert "cancelAnimationFrame" in html

    def test_form_controls_have_accessible_names(self, client):
        html = get_index(client)
        # spec：输入控件具备可访问名称
        assert 'id="liveUrl" aria-label=' in html
        assert 'id="question" aria-label=' in html
        assert 'id="actionKeyword" aria-label=' in html


class TestSampleCommentHidden:
    def test_sample_detection_present(self, client):
        html = get_index(client)
        # spec：示例评论按 id 前缀与昵称前缀识别，写入时丢弃
        assert "function isSampleComment" in html
        assert "demo-" in html
        assert "示例" in html

    def test_add_comment_drops_sample(self, client):
        html = get_index(client)
        # spec：示例评论不进入渲染列表与下拉
        assert "if(isSampleComment(comment)) return;" in html

    def test_server_count_excludes_samples(self, client):
        html = get_index(client)
        # spec：页头计数扣除已加载的示例条数
        assert "function setServerCount" in html
        assert "sampleCommentCount" in html
        assert "setServerCount(d.total)" in html
        assert "setServerCount(s.comment_count)" in html


class TestOrientationLayout:
    def test_landscape_media_query_present(self, client):
        html = get_index(client)
        # spec：横屏矮视口单独一套两栏布局
        assert "(orientation: landscape) and (max-height: 560px)" in html

    def test_landscape_ai_panel_is_in_flow(self, client):
        html = get_index(client)
        # spec：横屏下 AI 面板不再使用固定底部抽屉
        assert "inset:auto" in html
        assert "position:static" in html

    def test_portrait_default_collapse_keeps_orientation(self, client):
        html = get_index(client)
        # spec：仅竖屏窄宽度自动收起 AI 面板，横屏保持展开
        assert "'(max-width: 767px) and (orientation: portrait)'" in html


class TestInsightAndActionViews:
    def test_view_tabs_and_lists_present(self, client):
        html = get_index(client)
        for el in ["tabComments", "tabInsights", "tabActions",
                   "insightView", "insightList", "actionView", "actionList",
                   "refreshInsights", "refreshActions", "actionMenu"]:
            assert f'id="{el}"' in html, el

    def test_insight_and_action_endpoints_referenced(self, client):
        html = get_index(client)
        for ep in ["/api/insights", "/api/actions", "/api/report", "/api/export", "/api/download/"]:
            assert ep in html, ep

    def test_report_buttons_present(self, client):
        html = get_index(client)
        for el in ["reportMdBtn", "reportHtmlBtn", "exportActionsBtn"]:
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


class TestCommentDedupe:
    def test_comment_dedupe_by_id_present(self, client):
        html = get_index(client)
        # spec：WS 实时推送与 /api/comments 回填可能包含同一条评论，按 id 去重
        assert "const seenCommentIds = new Set();" in html
        assert "seenCommentIds.has(comment.id)" in html

    def test_dedupe_set_pruned_after_dom_cap(self, client):
        html = get_index(client)
        # spec：评论列表裁剪到 MAX_DOM 后，去重集合同步裁剪，避免无限增长
        assert "seenCommentIds.clear();" in html


class TestAIAccessibility:
    def test_ai_head_is_keyboard_focusable(self, client):
        html = get_index(client)
        # spec：AI 面板折叠头必须可聚焦，键盘用户才能展开/收起
        assert '<button type="button" class="ai-head" id="aiHead"' in html

    def test_ai_head_exposes_expanded_state(self, client):
        html = get_index(client)
        # spec：折叠头暴露展开状态，供读屏朗读
        assert 'aria-expanded="true"' in html
        assert 'aria-controls="aiBody"' in html
