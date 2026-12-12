"""本地查询 CLI 测试。"""

from __future__ import annotations

import json

from app import config
from app.cli import main
from app.models import Comment


def write_comments(path, comments: list[Comment]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(comment.model_dump_json() for comment in comments) + "\n",
        encoding="utf-8",
    )


def sample() -> list[Comment]:
    return [
        Comment(id="c0", nickname="小明", content="这个价格有点贵",
                timestamp="2026-12-09T10:00:00+08:00"),
        Comment(id="c1", nickname="小红", content="库存还有吗",
                timestamp="2026-12-09T10:01:00+08:00"),
    ]


class TestCli:
    def test_query_json(self, tmp_path, monkeypatch, capsys):
        comments_file = tmp_path / "comments.jsonl"
        write_comments(comments_file, sample())
        monkeypatch.setattr(config, "COMMENTS_FILE", comments_file)
        monkeypatch.setattr(config, "SEARCH_DB", tmp_path / "search.db")

        assert main(["query", "--q", "价格", "--json"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["total"] == 1
        assert payload["comments"][0]["content"] == "这个价格有点贵"

    def test_insights_json(self, tmp_path, monkeypatch, capsys):
        comments_file = tmp_path / "comments.jsonl"
        write_comments(comments_file, sample())
        monkeypatch.setattr(config, "COMMENTS_FILE", comments_file)
        monkeypatch.setattr(config, "SEARCH_DB", tmp_path / "search.db")

        assert main(["insights", "--intent", "price", "--json"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["total"] == 1
        assert any(item["rule"] == "price" for item in payload["insights"])

    def test_eval_json(self, capsys):
        assert main(["eval", "--json"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["intents"]["accuracy"] == 1.0
        assert payload["evidence"]["hit_rate"] == 1.0
