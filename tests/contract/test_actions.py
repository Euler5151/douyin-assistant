"""行动队列契约：标记、筛选、计数、更新与删除。"""

from __future__ import annotations


class TestActionLifecycle:
    def test_comment_action_lifecycle(self, api):
        created = api.post(
            "/api/actions",
            json_body={"target_type": "comment", "target_id": "c0", "status": "pending"},
        ).json()
        assert created["ok"] is True
        action = created["action"]
        assert action["target_type"] == "comment"
        assert action["target_id"] == "c0"
        assert action["status"] == "pending"
        assert action["label"] == "这个价格有点贵"
        assert action["nickname"] == "小明"
        assert action["content"] == "这个价格有点贵"
        assert action["source_ids"] == ["c0"]
        assert isinstance(action["updated_at"], str) and action["updated_at"]

        listing = api.get("/api/actions", target_type="comment", status="pending").json()
        assert listing["counts"] == {
            "pending": 1,
            "answered": 0,
            "ignored": 0,
            "important": 0,
            "total": 1,
        }
        assert [item["target_id"] for item in listing["actions"]] == ["c0"]

        updated = api.post(
            "/api/actions",
            json_body={"target_type": "comment", "target_id": "c0", "status": "answered"},
        ).json()
        assert updated["action"]["status"] == "answered"
        listing = api.get("/api/actions", target_type="comment").json()
        assert listing["counts"]["pending"] == 0
        assert listing["counts"]["answered"] == 1
        assert listing["counts"]["total"] == 1

        keyword = api.get("/api/actions", keyword="价格").json()
        assert [item["target_id"] for item in keyword["actions"]] == ["c0"]

        removed = api.delete("/api/actions/comment/c0").json()
        assert removed == {"ok": True, "removed": True}
        again = api.delete("/api/actions/comment/c0").json()
        assert again == {"ok": True, "removed": False}
        assert api.get("/api/actions").json()["counts"]["total"] == 0

    def test_missing_comment(self, api):
        body = api.post(
            "/api/actions",
            json_body={"target_type": "comment", "target_id": "missing", "status": "pending"},
        ).json()
        assert body == {"ok": False, "error": "评论不存在或已被清理"}

    def test_insight_action(self, api):
        insights = api.get("/api/insights", window="all").json()["insights"]
        price = next(item for item in insights if item["rule"] == "price")
        created = api.post(
            "/api/actions",
            json_body={
                "target_type": "insight",
                "target_id": price["id"],
                "status": "important",
            },
        ).json()
        assert created["ok"] is True
        action = created["action"]
        assert action["target_type"] == "insight"
        assert action["target_id"] == "price"
        assert action["status"] == "important"
        assert action["label"] == "价格/优惠"
        assert action["content"] == "价格/优惠"
        assert action["nickname"] == ""
        assert action["source_ids"] == [source["id"] for source in price["sources"]]

        attached = api.get("/api/insights", window="all").json()["insights"]
        price_after = next(item for item in attached if item["rule"] == "price")
        assert price_after["action_status"] == "important"

        assert api.delete(f"/api/actions/insight/{price['id']}").json()["removed"] is True

    def test_missing_insight(self, api):
        body = api.post(
            "/api/actions",
            json_body={"target_type": "insight", "target_id": "missing", "status": "pending"},
        ).json()
        assert body == {"ok": False, "error": "洞察不存在或已失效，请刷新洞察后重试"}
