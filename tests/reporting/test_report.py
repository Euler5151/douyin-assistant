"""直播报告测试：数据统计、Markdown/HTML 渲染、CSV 与本地下载。"""

from __future__ import annotations

from pathlib import Path

from app.actions import ActionStore
from app.models import Comment
from app.report import (
    ReportService,
    build_actions_csv,
    build_comments_csv,
    build_report_data,
    render_html,
    render_markdown,
)


def make_comment(i: int, nickname: str, content: str) -> Comment:
    return Comment(
        id=f"c{i}",
        nickname=nickname,
        content=content,
        timestamp=f"2026-12-09T18:00:{i:02d}+08:00",
    )


def sample_comments() -> list[Comment]:
    return [
        make_comment(0, "小明", "这个价格有点贵"),
        make_comment(1, "小红", "有没有优惠"),
        make_comment(2, "小刚", "库存还有吗"),
        make_comment(3, "小芳", "质量不好，想退货"),
    ]


def sample_actions(tmp_path) -> list[dict]:
    store = ActionStore(tmp_path / "actions.db")
    store.set_status("comment", "c0", "pending", label="这个价格有点贵", nickname="小明",
                     content="这个价格有点贵", source_ids=["c0"])
    store.set_status("insight", "price:1", "answered", label="价格/优惠", content="价格/优惠",
                     source_ids=["c0", "c1"])
    return store.all()


class TestReportData:
    def test_overview_and_counts(self, tmp_path):
        actions = sample_actions(tmp_path)
        data = build_report_data(sample_comments(), actions)
        assert data["overview"]["comment_count"] == 4
        assert data["overview"]["participant_count"] == 4
        assert data["action_counts"]["pending"] == 1
        assert data["action_counts"]["answered"] == 1
        assert any(item["rule"] == "price" for item in data["insights"])

    def test_dedup_by_comment_id(self):
        comments = [make_comment(0, "小明", "多少钱"), make_comment(0, "小明", "多少钱")]
        data = build_report_data(comments, [])
        assert data["overview"]["comment_count"] == 1

    def test_unverified_note_present(self):
        data = build_report_data(sample_comments(), [])
        assert any("未验证" in note for note in data["coverage_notes"])


class TestTimestampEscaping:
    def test_html_escapes_timestamp(self):
        bad = Comment(
            id="c0", nickname="小明", content="多少钱",
            timestamp="<script>alert(1)</script>",
        )
        data = build_report_data([bad], [])
        html = render_html(data)
        # spec：洞察卡片与证据区的 timestamp 与其他字段一样转义
        assert "<script>alert(1)</script>" not in html


class TestReportRender:
    def test_markdown_contains_sections_and_evidence(self, tmp_path):
        data = build_report_data(sample_comments(), sample_actions(tmp_path))
        text = render_markdown(data)
        for section in ["直播概览", "高频问题", "价格", "负面反馈", "行动清单", "证据引用", "覆盖范围"]:
            assert section in text, section
        assert "这个价格有点贵" in text
        assert "待回答" in text

    def test_html_escapes_user_content(self):
        comments = [make_comment(0, "<b>昵称</b>", "<script>alert(1)</script> 多少钱")]
        data = build_report_data(comments, [])
        html = render_html(data)
        assert "<script>alert(1)</script>" not in html
        assert "&lt;script&gt;" in html
        assert "<b>昵称</b>" not in html

    def test_csv_exports(self, tmp_path):
        comments = sample_comments()
        actions = sample_actions(tmp_path)
        comments_csv = build_comments_csv(comments)
        actions_csv = build_actions_csv(actions)
        assert comments_csv.startswith("\ufeff")
        assert "id,nickname,content,timestamp" in comments_csv
        assert "这个价格有点贵" in comments_csv
        assert "target_type,target_id,status" in actions_csv
        assert "pending" in actions_csv


class TestCsvFormulaInjection:
    def test_comment_cells_starting_with_formula_chars_are_prefixed(self):
        comments = [make_comment(0, "=1+1", "@SUM(A1)"), make_comment(1, "-2", "+3")]
        csv_text = build_comments_csv(comments)
        # spec：以 = + - @ 开头的单元格加单引号前缀，避免 Excel 当公式执行
        assert "'=1+1" in csv_text
        assert "'@SUM(A1)" in csv_text
        assert "'-2" in csv_text
        assert "'+3" in csv_text

    def test_action_cells_starting_with_formula_chars_are_prefixed(self, tmp_path):
        store = ActionStore(tmp_path / "actions.db")
        store.set_status(
            "comment",
            "c0",
            "pending",
            label="=cmd|'/c calc'!A0",
            nickname="@user",
            content="-1+1",
            source_ids=["c0"],
        )
        csv_text = build_actions_csv(store.all())
        assert "'=cmd|'/c calc'!A0" in csv_text
        assert "'@user" in csv_text
        assert "'-1+1" in csv_text


class TestReportService:
    def test_generate_saves_file(self, tmp_path):
        service = ReportService(tmp_path / "reports")
        path = service.generate("markdown", sample_comments(), [])
        assert path.exists()
        assert path.suffix == ".md"
        assert path.parent == tmp_path / "reports"

    def test_export_saves_file(self, tmp_path):
        service = ReportService(tmp_path / "reports")
        path = service.export("comments", sample_comments(), [])
        assert path.exists()
        assert path.suffix == ".csv"

    def test_resolve_rejects_path_traversal(self, tmp_path):
        service = ReportService(tmp_path / "reports")
        service.output_dir.mkdir(parents=True)
        outside = tmp_path / "secret.txt"
        outside.write_text("secret", encoding="utf-8")
        try:
            service.resolve("../secret.txt")
        except FileNotFoundError:
            pass
        else:
            raise AssertionError("应拒绝目录穿越")


class TestReportApi:
    def test_generate_report_and_download(self, client):
        client.portal.call(
            client.test_store.add_many,
            [make_comment(0, "小明", "这个价格有点贵")],
        )
        body = client.post("/api/report", json={"format": "markdown"}).json()
        assert body["ok"] is True
        assert Path(body["path"]).exists()
        download = client.get(body["download"])
        assert download.status_code == 200
        assert "text/markdown" in download.headers["content-type"]
        assert "attachment" in download.headers["content-disposition"]

    def test_generate_html_report(self, client):
        client.portal.call(client.test_store.add_many, sample_comments())
        body = client.post("/api/report", json={"format": "html"}).json()
        assert body["ok"] is True
        text = Path(body["path"]).read_text(encoding="utf-8")
        assert "<!DOCTYPE html>" in text

    def test_export_comments_and_actions(self, client):
        client.portal.call(client.test_store.add_many, sample_comments())
        client.post(
            "/api/actions",
            json={"target_type": "comment", "target_id": "c0", "status": "pending"},
        )
        comments_body = client.post("/api/export", json={"kind": "comments"}).json()
        actions_body = client.post("/api/export", json={"kind": "actions"}).json()
        assert comments_body["ok"] is True
        assert actions_body["ok"] is True
        assert Path(comments_body["path"]).exists()
        assert Path(actions_body["path"]).exists()

    def test_download_missing_file_404(self, client):
        assert client.get("/api/download/missing.md").status_code == 404

    def test_download_traversal_404(self, client):
        assert client.get("/api/download/..%2Fapp%2Fmain.py").status_code == 404
