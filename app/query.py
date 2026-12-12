"""本地评论索引与查询。

使用 SQLite 普通表保存评论、时间戳、意图标签与房间号，支持关键词、昵称、
时间范围、意图与房间号筛选。SQLite FTS5 的 trigram 分词对两字中文查询
不可用，因此这里使用 LIKE + 索引字段，保证中文子串查询的正确性。
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from pathlib import Path

from app import config
from app.insights import classify_intents, parse_timestamp
from app.models import Comment

_SCHEMA = """
CREATE TABLE IF NOT EXISTS comment_index (
    id TEXT PRIMARY KEY,
    nickname TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL,
    timestamp TEXT NOT NULL DEFAULT '',
    ts_utc REAL,
    intents TEXT NOT NULL DEFAULT '[]',
    room_id TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_comment_nickname ON comment_index(nickname);
CREATE INDEX IF NOT EXISTS idx_comment_ts ON comment_index(ts_utc);
CREATE INDEX IF NOT EXISTS idx_comment_room ON comment_index(room_id);
CREATE TABLE IF NOT EXISTS index_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

_ROOM_PATTERN = re.compile(r"live\.douyin\.com/(\d+)")


def extract_room_id(url: str | None) -> str:
    """从直播间地址提取房间号；无法识别时返回 unknown。"""
    match = _ROOM_PATTERN.search(url or "")
    return match.group(1) if match else "unknown"


def timestamp_to_epoch(value: str) -> float | None:
    """把 ISO 时间转为 UTC 时间戳，供时间范围过滤。"""
    parsed = parse_timestamp(value)
    return parsed.timestamp() if parsed else None


class SearchIndex:
    """线程安全的本地评论查询索引。"""

    def __init__(self, db_path: Path | None = None) -> None:
        self._path = Path(db_path or config.SEARCH_DB)
        self._lock = threading.Lock()
        self._initialized = False

    @property
    def path(self) -> Path:
        return self._path

    def _prepare(self) -> None:
        if self._initialized:
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._path) as conn:
            conn.executescript(_SCHEMA)
        self._initialized = True

    def rebuild(self, comments: list[Comment], room_id: str = "") -> int:
        """清空索引并重建，用于启动或 CLI 离线查询。"""
        with self._lock:
            self._prepare()
            with sqlite3.connect(self._path) as conn:
                conn.execute("DELETE FROM comment_index")
                self._insert_many(conn, comments, room_id)
        return len(comments)

    def add_many(self, comments: list[Comment], room_id: str = "") -> int:
        """增量写入评论索引。"""
        if not comments:
            return 0
        with self._lock:
            self._prepare()
            with sqlite3.connect(self._path) as conn:
                self._insert_many(conn, comments, room_id)
        return len(comments)

    def _insert_many(
        self, conn: sqlite3.Connection, comments: list[Comment], room_id: str
    ) -> None:
        rows = [
            (
                comment.id,
                comment.nickname,
                comment.content,
                comment.timestamp,
                timestamp_to_epoch(comment.timestamp),
                json.dumps(classify_intents(comment.content), ensure_ascii=False),
                room_id,
            )
            for comment in comments
        ]
        conn.executemany(
            """
            INSERT OR REPLACE INTO comment_index
                (id, nickname, content, timestamp, ts_utc, intents, room_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )

    def rebuild_if_needed(self, comments: list[Comment], fingerprint: str) -> bool:
        """指纹一致时跳过全量重建，返回是否真正执行了重建。"""
        with self._lock:
            self._prepare()
            with sqlite3.connect(self._path) as conn:
                row = conn.execute(
                    "SELECT value FROM index_meta WHERE key = 'fingerprint'"
                ).fetchone()
                if row and row[0] == fingerprint:
                    return False
        self.rebuild(comments)
        with self._lock:
            with sqlite3.connect(self._path) as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO index_meta(key, value) VALUES('fingerprint', ?)",
                    (fingerprint,),
                )
        return True

    def search(
        self,
        q: str | None = None,
        nickname: str | None = None,
        start_epoch: float | None = None,
        end_epoch: float | None = None,
        intent: str | None = None,
        room_id: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[dict], int]:
        """按条件查询评论，返回 (当前页, 总数)。"""
        clauses: list[str] = []
        params: list[object] = []
        if q:
            clauses.append("(content LIKE ? OR nickname LIKE ?)")
            like = f"%{q}%"
            params.extend([like, like])
        if nickname:
            clauses.append("nickname = ?")
            params.append(nickname)
        if start_epoch is not None:
            clauses.append("ts_utc >= ?")
            params.append(start_epoch)
        if end_epoch is not None:
            clauses.append("ts_utc < ?")
            params.append(end_epoch)
        if room_id:
            clauses.append("room_id = ?")
            params.append(room_id)
        if intent:
            # intents 列为 JSON 数组文本，元素带引号，LIKE 匹配带引号元素即可精确过滤
            clauses.append("intents LIKE ?")
            params.append(f'%"{intent}"%')
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = (
            "SELECT id, nickname, content, timestamp, intents, room_id "
            f"FROM comment_index {where} "
            "ORDER BY ts_utc IS NULL, ts_utc DESC, id DESC"
        )
        with self._lock:
            self._prepare()
            with sqlite3.connect(self._path) as conn:
                # total 为满足条件的总条数；分页下推到 SQL，避免全量取回内存切片
                total = int(
                    conn.execute(
                        f"SELECT COUNT(*) FROM comment_index {where}", params
                    ).fetchone()[0]
                )
                rows = conn.execute(
                    f"{sql} LIMIT ? OFFSET ?", [*params, limit, offset]
                ).fetchall()
        items = []
        for row in rows:
            items.append(
                {
                    "id": row[0],
                    "nickname": row[1],
                    "content": row[2],
                    "timestamp": row[3],
                    "intents": json.loads(row[4] or "[]"),
                    "room_id": row[5],
                }
            )
        return items, total

    def count(self) -> int:
        with self._lock:
            self._prepare()
            with sqlite3.connect(self._path) as conn:
                return int(conn.execute("SELECT COUNT(*) FROM comment_index").fetchone()[0])


def to_comments(items: list[dict]) -> list[Comment]:
    """把查询结果转为 Comment 模型，供洞察规则复用。"""
    return [
        Comment(
            id=item["id"],
            nickname=item.get("nickname", ""),
            content=item.get("content", ""),
            timestamp=item.get("timestamp", ""),
        )
        for item in items
    ]


def format_time(value: str) -> str:
    """用于 CLI 展示的时间格式。"""
    parsed = parse_timestamp(value)
    return parsed.astimezone().strftime("%Y-%m-%d %H:%M:%S") if parsed else value


def ensure_utc(value: str | None) -> float | None:
    """解析 API/CLI 传入的时间字符串。"""
    if not value:
        return None
    parsed = parse_timestamp(value)
    if parsed is None:
        raise ValueError(f"无法解析时间：{value}")
    return parsed.timestamp()
