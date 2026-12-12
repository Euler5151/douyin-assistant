"""报告渲染分支特征测试。

锁定：高频词章节、行动行、无证据文案与不支持格式的错误。
"""

from __future__ import annotations

import pytest

from app.models import Comment
from app.report import ReportService, build_report_data, render_html, render_markdown


def make_comment(i: int, content: str) -> Comment:
    return Comment(
        id=f"b{i}",
        nickname=f"观众{i}",
        content=content,
        timestamp=f"2026-12-09T19:00:{i:02d}+08:00",
    )


def frequency_comments() -> list[Comment]:
    # “羽绒”“绒服”不在停用词与规则关键词中，连续出现 3 条即可进入高频词
    return [
        make_comment(0, "羽绒服保暖"),
        make_comment(1, "羽绒服轻便"),
        make_comment(2, "羽绒服好看"),
    ]


class TestHighFrequencyRender:
    def test_markdown_lists_terms(self):
        data = build_report_data(frequency_comments(), [])
        text = render_markdown(data)
        assert "- **羽绒**：3 条" in text
        assert "暂无高频词。" not in text

    def test_html_renders_chips_and_action_rows(self):
        actions = [
            {
                "target_type": "insight",
                "target_id": "price:1",
                "status": "pending",
                "label": "价格/优惠",
                "nickname": "",
                "content": "",
                "source_ids": ["b0", "b1"],
            }
        ]
        data = build_report_data(frequency_comments(), actions)
        html = render_html(data)
        assert '<span class="chip">羽绒 · 3</span>' in html
        assert "<strong>价格/优惠</strong>" in html
        assert "洞察" in html
        assert "来源 2 条" in html


class TestEmptyEvidence:
    def test_markdown_reports_no_evidence(self):
        data = build_report_data([], [])
        text = render_markdown(data)
        assert "暂无可用证据。" in text
        assert "暂无高频词。" in text
        assert "采集起止：未知 至 未知" in text

    def test_html_reports_no_evidence(self):
        data = build_report_data([], [])
        html = render_html(data)
        assert "暂无可用证据。" in html
        assert "暂无高频词。" in html


class TestUnsupportedFormats:
    def test_generate_rejects_unknown_format(self, tmp_path):
        service = ReportService(tmp_path / "reports")
        with pytest.raises(ValueError, match="不支持的报告格式：pdf"):
            service.generate("pdf", [], [])

    def test_export_rejects_unknown_kind(self, tmp_path):
        service = ReportService(tmp_path / "reports")
        with pytest.raises(ValueError, match="不支持的导出类型：videos"):
            service.export("videos", [], [])
