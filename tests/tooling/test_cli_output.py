"""本地查询与评测 CLI 文本输出特征测试。

锁定：默认（非 --json）输出格式与非法日期返回码。
"""

from __future__ import annotations

import re

import pytest

from app import config
from app.cli import main
from app.models import Comment


def write_comments(path, comments: list[Comment]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(comment.model_dump_json() for comment in comments) + "\n",
        encoding="utf-8",
    )


@pytest.fixture()
def cli_env(tmp_path, monkeypatch):
    comments_file = tmp_path / "comments.jsonl"
    write_comments(
        comments_file,
        [
            Comment(id="c0", nickname="小明", content="这个价格有点贵",
                    timestamp="2026-12-09T10:00:00+08:00"),
            Comment(id="c1", nickname="小红", content="讲得很清楚",
                    timestamp="2026-12-09T10:01:00+08:00"),
        ],
    )
    monkeypatch.setattr(config, "COMMENTS_FILE", comments_file)
    monkeypatch.setattr(config, "SEARCH_DB", tmp_path / "search.db")
    return tmp_path


class TestQueryTextOutput:
    def test_lists_comments_with_time_and_intents(self, cli_env, capsys):
        assert main(["query", "--q", "价格"]) == 0
        out = capsys.readouterr().out
        assert "共 1 条" in out
        assert "小明 | 这个价格有点贵 | price" in out
        assert re.search(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", out)

    def test_without_intents_uses_dash(self, cli_env, capsys):
        assert main(["query", "--q", "清楚"]) == 0
        assert "小红 | 讲得很清楚 | -" in capsys.readouterr().out

    def test_invalid_start_returns_2(self, cli_env, capsys):
        assert main(["query", "--start", "bad-time"]) == 2
        captured = capsys.readouterr()
        assert "无法解析时间：bad-time" in captured.err
        assert captured.out == ""


class TestInsightsTextOutput:
    def test_prints_summary_and_rules(self, cli_env, capsys):
        assert main(["insights", "--intent", "price"]) == 0
        out = capsys.readouterr().out
        assert "共 1 条评论，1 条洞察" in out
        assert "[price] 价格/优惠：1 条" in out

    def test_invalid_time_returns_2(self, cli_env, capsys):
        assert main(["insights", "--end", "bad-time"]) == 2
        assert "无法解析时间：bad-time" in capsys.readouterr().err


class TestEvalTextOutput:
    def test_prints_metrics_lines(self, capsys):
        assert main(["eval"]) == 0
        out = capsys.readouterr().out
        assert "黄金集：intent-evidence-v1" in out
        assert "意图案例：20；完全匹配准确率：1.0" in out
        assert "意图 micro：precision=1.0 recall=1.0 f1=1.0" in out
        assert "证据命中：" in out
        assert "命中率=1.0" in out


class TestModuleEntrypoint:
    def test_python_dash_m_entrypoint_exits_zero(self, capsys, monkeypatch):
        import runpy
        import sys

        monkeypatch.setattr(sys, "argv", ["app.cli", "eval", "--json"])
        with pytest.raises(SystemExit) as excinfo:
            runpy.run_module("app.cli", run_name="__main__")
        assert excinfo.value.code == 0
        assert '"version"' in capsys.readouterr().out
