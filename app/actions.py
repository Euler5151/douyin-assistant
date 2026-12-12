"""行动队列存储：SQLite 本地持久化评论/洞察的处理状态。

状态：pending（待回答）、answered（已回答）、ignored（已忽略）、
important（重点）。应用只记录状态，不代替用户发送回复。
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from app import config

ACTION_STATUSES: tuple[str, ...] = tuple(config.ACTION_STATUS_LABELS.keys())

_SCHEMA = """
CREATE TABLE IF NOT EXISTS actions (
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    status TEXT NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    nickname TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL DEFAULT '',
    source_ids TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (target_type, target_id)
);
CREATE INDEX IF NOT EXISTS idx_actions_status ON actions(status);
CREATE INDEX IF NOT EXISTS idx_actions_type ON actions(target_type);
"""


class ActionStore:
    """线程安全的行动状态仓库（单进程内使用）。"""

    def __init__(self, db_path: Path = config.ACTIONS_DB) -> None:
        self._path = Path(db_path)
        self._lock = threading.Lock()
        self._initialized = False

    @property
    def path(self) -> Path:
        return self._path

    def _prepare(self) -> None:
        """首次使用时建库建表，避免测试或未使用时产生文件。"""
        if self._initialized:
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._path) as conn:
            conn.executescript(_SCHEMA)
        self._initialized = True

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path)

    def set_status(
        self,
        target_type: str,
        target_id: str,
        status: str,
        label: str,
        nickname: str = "",
        content: str = "",
        source_ids: list[str] | None = None,
    ) -> dict:
        """写入或更新一条行动状态，返回最新记录。"""
        if status not in ACTION_STATUSES:
            raise ValueError(f"不支持的行动状态：{status}")
        updated_at = datetime.now().isoformat(timespec="seconds")
        source_json = json.dumps(source_ids or [], ensure_ascii=False)
        with self._lock:
            self._prepare()
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO actions
                        (target_type, target_id, status, label, nickname, content, source_ids, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(target_type, target_id) DO UPDATE SET
                        status = excluded.status,
                        label = excluded.label,
                        nickname = excluded.nickname,
                        content = excluded.content,
                        source_ids = excluded.source_ids,
                        updated_at = excluded.updated_at
                    """,
                    (target_type, target_id, status, label, nickname, content, source_json, updated_at),
                )
                row = conn.execute(
                    "SELECT * FROM actions WHERE target_type = ? AND target_id = ?",
                    (target_type, target_id),
                ).fetchone()
                columns = _columns(conn)
        return _row_to_dict(row, columns)

    def get(self, target_type: str, target_id: str) -> dict | None:
        with self._lock:
            self._prepare()
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT * FROM actions WHERE target_type = ? AND target_id = ?",
                    (target_type, target_id),
                ).fetchone()
                if row is None:
                    return None
                return _row_to_dict(row, _columns(conn))

    def list(
        self,
        target_type: str | None = None,
        status: str | None = None,
        nickname: str | None = None,
        keyword: str | None = None,
    ) -> list[dict]:
        """按类型、状态、昵称与关键词筛选行动记录。"""
        clauses: list[str] = []
        params: list[str] = []
        if target_type:
            clauses.append("target_type = ?")
            params.append(target_type)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if nickname:
            clauses.append("nickname = ?")
            params.append(nickname)
        if keyword:
            clauses.append("(label LIKE ? OR content LIKE ? OR nickname LIKE ?)")
            like = f"%{keyword}%"
            params.extend([like, like, like])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM actions {where} ORDER BY updated_at DESC, target_id ASC"
        with self._lock:
            self._prepare()
            with self._connect() as conn:
                rows = conn.execute(sql, params).fetchall()
                columns = _columns(conn)
                return [_row_to_dict(row, columns) for row in rows]

    def remove(self, target_type: str, target_id: str) -> bool:
        with self._lock:
            self._prepare()
            with self._connect() as conn:
                cursor = conn.execute(
                    "DELETE FROM actions WHERE target_type = ? AND target_id = ?",
                    (target_type, target_id),
                )
                conn.commit()
                return cursor.rowcount > 0

    def counts(self) -> dict:
        """返回各状态计数与总数。"""
        result = {status: 0 for status in ACTION_STATUSES}
        with self._lock:
            self._prepare()
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT status, COUNT(*) FROM actions GROUP BY status"
                ).fetchall()
        for status, count in rows:
            if status in result:
                result[status] = count
        result["total"] = sum(result[status] for status in ACTION_STATUSES)
        return result

    def all(self) -> list[dict]:
        return self.list()


def _columns(conn: sqlite3.Connection) -> list[str]:
    return [item[0] for item in conn.execute("SELECT * FROM actions LIMIT 0").description]


def _row_to_dict(row: tuple, columns: list[str]) -> dict:
    """把 SQLite 行转换为带 source_ids 列表的字典。"""
    item = dict(zip(columns, row))
    item["source_ids"] = json.loads(item.get("source_ids") or "[]")
    return item
