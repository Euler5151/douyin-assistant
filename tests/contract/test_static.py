"""静态前端契约：单页页面可访问，未知路径不抢占 API。"""

from __future__ import annotations


class TestStaticFrontend:
    def test_root_serves_index(self, api):
        response = api.get("/")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/html")
        assert "抖音" in response.text

    def test_index_direct(self, api):
        response = api.get("/index.html")
        assert response.status_code == 200
        assert "抖音" in response.text

    def test_unknown_static_path(self, api):
        assert api.get("/not-exists.html").status_code == 404
