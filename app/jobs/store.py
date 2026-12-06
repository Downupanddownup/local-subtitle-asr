# -*- coding: utf-8 -*-
"""任务落盘：SQLite 单文件，进程重启后任务状态还在。"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    stored_path TEXT NOT NULL,
    status TEXT NOT NULL,
    stage TEXT DEFAULT '',
    processed INTEGER DEFAULT 0,
    total INTEGER DEFAULT 0,
    elapsed REAL DEFAULT 0,
    error_code TEXT DEFAULT '',
    error_message TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    srt_path TEXT DEFAULT '',
    json_path TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS IX_jobs_created ON jobs(created_at);
"""


class JobStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def create(self, job_id: str, filename: str, stored_path: str) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        self.conn.execute(
            "INSERT INTO jobs (id, filename, stored_path, status, created_at, updated_at) "
            "VALUES (?, ?, ?, 'queued', ?, ?)",
            (job_id, filename, stored_path, now, now),
        )
        self.conn.commit()

    def update(self, job_id: str, **fields: Any) -> None:
        if not fields:
            return
        fields["updated_at"] = datetime.now().isoformat(timespec="seconds")
        keys = ", ".join(f"{k}=?" for k in fields)
        self.conn.execute(
            f"UPDATE jobs SET {keys} WHERE id=?", (*fields.values(), job_id)
        )
        self.conn.commit()

    def get(self, job_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return dict(row) if row else None

    def list(self, limit: int = 20) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def mark_interrupted(self) -> int:
        """服务启动时调用：上次没跑完的任务一律标记中断。"""
        cursor = self.conn.execute(
            "UPDATE jobs SET status='interrupted', error_code='interrupted', "
            "error_message='服务重启，任务中断', updated_at=? "
            "WHERE status IN ('running','queued')",
            (datetime.now().isoformat(timespec="seconds"),),
        )
        self.conn.commit()
        return cursor.rowcount
