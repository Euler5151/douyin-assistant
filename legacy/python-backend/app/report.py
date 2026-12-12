"""直播报告与导出：数据汇总、报告服务与渲染入口。

报告只基于本地评论与行动记录生成；不包含密钥，不访问外部服务。
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from app import config
from app.insights import analyze_insights, dedup_comments, parse_timestamp
from app.models import Comment
from app.report_common import STATUS_ORDER
from app.report_csv import build_actions_csv, build_comments_csv
from app.report_html import render_html
from app.report_markdown import render_markdown


def build_report_data(
    comments: list[Comment], actions: list[dict], now: datetime | None = None
) -> dict:
    """汇总报告所需的评论、洞察、行动与覆盖范围信息。"""
    base_time = now or datetime.now().astimezone()
    unique = dedup_comments(comments)

    analysis = analyze_insights(unique, window="all", now=base_time)
    timestamps = [parsed for parsed in (parse_timestamp(c.timestamp) for c in unique) if parsed]

    action_counts = {status: 0 for status in STATUS_ORDER}
    for action in actions:
        if action.get("status") in action_counts:
            action_counts[action["status"]] += 1
    action_counts["total"] = len(actions)

    return {
        "generated_at": base_time.isoformat(timespec="seconds"),
        "window": analysis["window"],
        "overview": {
            "comment_count": len(unique),
            "participant_count": len({comment.nickname or "匿名" for comment in unique}),
            "started_at": min(timestamps).isoformat(timespec="seconds") if timestamps else "未知",
            "ended_at": max(timestamps).isoformat(timespec="seconds") if timestamps else "未知",
        },
        "insights": analysis["insights"],
        "actions": list(actions),
        "action_counts": action_counts,
        "coverage_notes": [
            "本报告仅基于本地评论记录生成，未验证抖音登录状态与平台数据完整性。",
            "采集覆盖范围以实际监听时段为准；离线历史评论可能包含此前直播场次。",
            "应用不向直播间发送回复或私信，行动状态仅用于本地复盘。",
        ],
    }


class ReportService:
    """报告生成与本地文件保存。"""

    def __init__(self, output_dir: Path = config.REPORTS_DIR) -> None:
        self._output_dir = Path(output_dir)

    @property
    def output_dir(self) -> Path:
        return self._output_dir

    def _save(self, content: str, filename: str) -> Path:
        self._output_dir.mkdir(parents=True, exist_ok=True)
        path = self._output_dir / filename
        with path.open("w", encoding="utf-8", newline="") as file:
            file.write(content)
        return path

    def generate(self, format: str, comments: list[Comment], actions: list[dict]) -> Path:
        """生成 Markdown 或 HTML 报告并保存。"""
        if format not in ("markdown", "html"):
            raise ValueError(f"不支持的报告格式：{format}")
        data = build_report_data(comments, actions)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        if format == "markdown":
            return self._save(render_markdown(data), f"douyin-report-{stamp}.md")
        return self._save(render_html(data), f"douyin-report-{stamp}.html")

    def export(self, kind: str, comments: list[Comment], actions: list[dict]) -> Path:
        """导出评论或行动 CSV 并保存。"""
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        if kind == "comments":
            return self._save(build_comments_csv(comments), f"douyin-comments-{stamp}.csv")
        if kind == "actions":
            return self._save(build_actions_csv(actions), f"douyin-actions-{stamp}.csv")
        raise ValueError(f"不支持的导出类型：{kind}")

    def resolve(self, filename: str) -> Path:
        """解析下载文件，拒绝目录穿越。"""
        base = self._output_dir.resolve()
        target = (base / filename).resolve()
        if target.parent != base or not target.is_file():
            raise FileNotFoundError(filename)
        return target
