"""评论历史回填 API 测试（spec：前端刷新时通过 GET /api/comments 回填历史）。"""

from __future__ import annotations

from tests.utils import make_comment


def seed(client, n: int) -> list:
    comments = [make_comment(nickname=f"用户{i}", content=f"评论{i}", i=i) for i in range(n)]
    client.portal.call(client.test_store.add_many, comments)
    return comments


class TestGetComments:
    def test_empty(self, client):
        resp = client.get("/api/comments")
        assert resp.status_code == 200
        assert resp.json() == {"total": 0, "comments": []}

    def test_returns_all_within_default_limit(self, client):
        seed(client, 3)
        body = client.get("/api/comments").json()
        assert body["total"] == 3
        assert [c["content"] for c in body["comments"]] == ["评论0", "评论1", "评论2"]

    def test_comment_fields(self, client):
        seed(client, 1)
        c = client.get("/api/comments").json()["comments"][0]
        assert set(c) == {"id", "nickname", "content", "timestamp"}
        assert c["nickname"] == "用户0"
        assert c["id"] == "key-0"

    def test_limit_returns_most_recent(self, client):
        seed(client, 5)
        body = client.get("/api/comments", params={"limit": 2}).json()
        assert body["total"] == 5
        assert [c["content"] for c in body["comments"]] == ["评论3", "评论4"]

    def test_limit_clamped_to_minimum_one(self, client):
        seed(client, 3)
        for limit in [0, -10]:
            body = client.get("/api/comments", params={"limit": limit}).json()
            assert len(body["comments"]) == 1
            assert body["comments"][0]["content"] == "评论2"
            assert body["total"] == 3

    def test_limit_clamped_to_maximum_2000(self, client):
        seed(client, 2501)
        body = client.get("/api/comments", params={"limit": 99999}).json()
        assert body["total"] == 2501
        assert len(body["comments"]) == 2000
        # 最早的 501 条被裁掉，保留最近 2000 条
        assert body["comments"][0]["content"] == "评论501"
        assert body["comments"][-1]["content"] == "评论2500"

    def test_history_backfill_matches_pushed_format(self, client):
        # 回填数据与 WebSocket 推送的评论结构完全一致
        client.post("/api/start", json={"url": "https://live.douyin.com/1"})
        from tests.conftest import push_comments

        push_comments(client, [make_comment(nickname="小明", content="666", i=0)])
        backfilled = client.get("/api/comments").json()["comments"][0]
        assert backfilled == {
            "id": "key-0",
            "nickname": "小明",
            "content": "666",
            "timestamp": "2026-10-12T10:00:00",
        }
