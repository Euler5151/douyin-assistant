"""洞察与行动 API 测试：来源状态、标记、筛选与删除。"""

from __future__ import annotations

from tests.utils import make_comment


def seed(client) -> None:
    client.portal.call(
        client.test_store.add_many,
        [
            make_comment(nickname="小明", content="这个价格有点贵", i=0),
            make_comment(nickname="小红", content="有没有优惠", i=1),
            make_comment(nickname="小刚", content="库存还有吗", i=2),
        ],
    )


def get_insights(client, window: str = "all") -> dict:
    resp = client.get(f"/api/insights?window={window}")
    assert resp.status_code == 200
    return resp.json()


class TestInsightsApi:
    def test_returns_insights_and_window(self, client):
        seed(client)
        body = get_insights(client)
        assert body["window"]["comment_count"] == 3
        rules = {item["rule"] for item in body["insights"]}
        assert "price" in rules
        assert "stock" in rules

    def test_source_action_status_attached(self, client):
        seed(client)
        body = get_insights(client)
        source = next(
            item for insight in body["insights"] if insight["rule"] == "price"
            for item in insight["sources"] if item["id"] == "key-0"
        )
        assert source["action_status"] is None
        resp = client.post(
            "/api/actions",
            json={"target_type": "comment", "target_id": "key-0", "status": "pending"},
        ).json()
        assert resp["ok"] is True
        body = get_insights(client)
        source = next(
            item for insight in body["insights"] if insight["rule"] == "price"
            for item in insight["sources"] if item["id"] == "key-0"
        )
        assert source["action_status"] == "pending"

    def test_invalid_window_422(self, client):
        assert client.get("/api/insights?window=bad").status_code == 422


class TestActionsApi:
    def test_mark_comment_uses_server_fields(self, client):
        seed(client)
        body = client.post(
            "/api/actions",
            json={"target_type": "comment", "target_id": "key-0", "status": "answered"},
        ).json()
        assert body["ok"] is True
        action = body["action"]
        assert action["nickname"] == "小明"
        assert action["label"] == "这个价格有点贵"
        assert action["source_ids"] == ["key-0"]

    def test_mark_insight(self, client):
        seed(client)
        insight = next(
            item for item in get_insights(client)["insights"] if item["rule"] == "price"
        )
        body = client.post(
            "/api/actions",
            json={"target_type": "insight", "target_id": insight["id"], "status": "important"},
        ).json()
        assert body["ok"] is True
        assert body["action"]["label"] == insight["title"]
        assert set(body["action"]["source_ids"]) == {source["id"] for source in insight["sources"]}
        listed = client.get("/api/actions?target_type=insight").json()
        assert listed["actions"][0]["status"] == "important"
        assert listed["counts"]["important"] == 1

    def test_action_status_attached_to_insight(self, client):
        seed(client)
        insight = next(
            item for item in get_insights(client)["insights"] if item["rule"] == "stock"
        )
        client.post(
            "/api/actions",
            json={"target_type": "insight", "target_id": insight["id"], "status": "pending"},
        )
        body = get_insights(client)
        updated = next(item for item in body["insights"] if item["id"] == insight["id"])
        assert updated["action_status"] == "pending"

    def test_invalid_status_422(self, client):
        seed(client)
        resp = client.post(
            "/api/actions",
            json={"target_type": "comment", "target_id": "key-0", "status": "done"},
        )
        assert resp.status_code == 422

    def test_missing_comment_rejected(self, client):
        body = client.post(
            "/api/actions",
            json={"target_type": "comment", "target_id": "missing", "status": "pending"},
        ).json()
        assert body["ok"] is False
        assert "评论" in body["error"]

    def test_missing_insight_rejected(self, client):
        seed(client)
        body = client.post(
            "/api/actions",
            json={"target_type": "insight", "target_id": "missing", "status": "pending"},
        ).json()
        assert body["ok"] is False
        assert "洞察" in body["error"]

    def test_filter_actions(self, client):
        seed(client)
        client.post("/api/actions", json={"target_type": "comment", "target_id": "key-0", "status": "pending"})
        client.post("/api/actions", json={"target_type": "comment", "target_id": "key-2", "status": "answered"})
        assert len(client.get("/api/actions?status=pending").json()["actions"]) == 1
        assert len(client.get("/api/actions?nickname=小红").json()["actions"]) == 0
        assert len(client.get("/api/actions?keyword=库存").json()["actions"]) == 1

    def test_delete_action(self, client):
        seed(client)
        client.post("/api/actions", json={"target_type": "comment", "target_id": "key-0", "status": "pending"})
        body = client.delete("/api/actions/comment/key-0").json()
        assert body["ok"] is True
        assert body["removed"] is True
        assert client.get("/api/actions").json()["actions"] == []
