"""按 Session ID 和事件位置追加。JSONL 兼容旧的逐行事件文件。"""

import json
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from typing import Protocol


class SessionStore(Protocol):
    """宿主通过统一的读写接口使用不同的持久化后端。"""

    def read(self, session_id: str) -> list[dict]: ...

    def append(self, session_id: str, offset: int, events: list[dict]) -> None: ...


def _uncommitted(existing, offset, events):
    if offset < 0 or offset > len(existing):
        raise ValueError(f"写入在不合法的位置 {offset}")
    # 若上一次事务已完成但确认丢失，只写这次批次中尚未存在的后缀。
    common = min(len(events), len(existing) - offset)
    if existing[offset : offset + common] != events[:common]:
        raise ValueError(f"事件在位置 {offset} 发生冲突")
    return events[common:]


class JsonlStore:
    """单宿主内由同一个 Store 实例协调写入，以替换提供完整文件视图。"""

    def __init__(self, directory: Path):
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self.lock = Lock()

    def path(self, session_id: str) -> Path:
        if re.fullmatch(r"[A-Za-z0-9_-]+", session_id) is None:
            raise ValueError("无效的 Session ID")
        return self.directory / f"{session_id}.jsonl"

    def read(self, session_id: str) -> list[dict]:
        path = self.path(session_id)
        try:
            with path.open(encoding="utf-8") as f:
                return [json.loads(line) for line in f]
        except FileNotFoundError:
            return []

    def append(self, session_id, offset, events):
        with self.lock:
            existing = self.read(session_id)
            remaining = _uncommitted(existing, offset, events)
            if not remaining:
                return
            path = self.path(session_id)
            temporary = None
            try:
                with NamedTemporaryFile(
                    mode="w", encoding="utf-8", dir=self.directory, delete=False
                ) as file:
                    temporary = Path(file.name)
                    for event in (*existing, *remaining):
                        file.write(json.dumps(event, ensure_ascii=False) + "\n")
                    file.flush()
                    os.fsync(file.fileno())
                temporary.replace(path)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)


class SqliteStore:
    def __init__(self, path: Path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS session_events (
                    session_id TEXT NOT NULL,
                    seq INTEGER NOT NULL,
                    event TEXT NOT NULL,
                    PRIMARY KEY (session_id, seq)
                )
            """)

    def _read(self, db, session_id):
        rows = db.execute(
            "SELECT event FROM session_events WHERE session_id = ? ORDER BY seq",
            (session_id,),
        )
        return [json.loads(payload) for (payload,) in rows]

    def read(self, session_id):
        with closing(sqlite3.connect(self.path)) as db:
            return self._read(db, session_id)

    def append(self, session_id, offset, events):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = self._read(db, session_id)
            remaining = _uncommitted(existing, offset, events)
            rows = (
                (session_id, index, json.dumps(event, ensure_ascii=False))
                for index, event in enumerate(remaining, start=len(existing))
            )
            db.executemany("INSERT INTO session_events VALUES (?, ?, ?)", rows)
