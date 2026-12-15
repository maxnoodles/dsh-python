"""同一组会话操作使用 JSONL 和 SQLite，比较顺序和事务。"""

from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory


SESSION_ID = "A"
BRANCH_ID = "B"


def event(text):
    return {"type": "user/message", "data": {"text": text}}


class JsonlStore:
    def __init__(self, directory):
        self.directory = Path(directory)

    def path_for(self, session_id):
        if re.fullmatch(r"[A-Za-z0-9_-]+", session_id) is None:
            raise ValueError("无效的会话 ID")
        return self.directory / f"{session_id}.jsonl"

    def read(self, session_id):
        path = self.path_for(session_id)
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def append(self, session_id, events):
        lines = "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in events)
        with self.path_for(session_id).open("a", encoding="utf-8") as file:
            file.write(lines)


class SqliteStore:
    def __init__(self, connection):
        self.connection = connection
        self.connection.execute("""
            CREATE TABLE events (
                session_id TEXT NOT NULL,
                seq INTEGER NOT NULL,
                body TEXT NOT NULL,
                PRIMARY KEY (session_id, seq)
            )
        """)

    def read(self, session_id):
        rows = self.connection.execute(
            "SELECT body FROM events WHERE session_id = ? ORDER BY seq", (session_id,)
        )
        return [json.loads(body) for (body,) in rows]

    def append(self, session_id, events):
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            (last_seq,) = self.connection.execute(
                "SELECT COALESCE(MAX(seq), 0) FROM events WHERE session_id = ?", (session_id,)
            ).fetchone()
            rows = ((session_id, seq, json.dumps(item, ensure_ascii=False))
                    for seq, item in enumerate(events, start=last_seq + 1))
            self.connection.executemany("INSERT INTO events VALUES (?, ?, ?)", rows)


def exercise_store(label, store):
    print(f"{label}：恢复 A → {[row['data']['text'] for row in store.read(SESSION_ID)]}")
    store.append(BRANCH_ID, store.read(SESSION_ID))
    store.append(SESSION_ID, [event("只续写 A")])
    store.append(BRANCH_ID, [event("只续写 B")])
    for session_id in (SESSION_ID, BRANCH_ID):
        print(f"{label} {session_id} → {[row['data']['text'] for row in store.read(session_id)]}")
    print(f"{label} 缺失会话 → {store.read('missing')}")
    assert store.read(SESSION_ID) == [event("旧记录"), event("只续写 A")]
    assert store.read(BRANCH_ID) == [event("旧记录"), event("只续写 B")]
    assert store.read("missing") == []


def main():
    with TemporaryDirectory() as directory:
        # 旧项目的 JSONL 没有专用头部，第一行就是事件。
        (Path(directory) / "A.jsonl").write_text(
            '{"type":"user/message","data":{"text":"旧记录"}}\n', encoding="utf-8"
        )
        exercise_store("JSONL", JsonlStore(directory))
        with closing(sqlite3.connect(Path(directory) / "sessions.db")) as connection:
            store = SqliteStore(connection)
            store.append(SESSION_ID, [event("旧记录")])
            exercise_store("SQLite", store)
            # 第一条 INSERT 已尝试执行，第二条在序列化时失败。
            try:
                store.append(SESSION_ID, [event("本批第一条"), event(object())])
            except TypeError:
                print("SQLite 批次失败：序列化错误")
            else:
                raise AssertionError("第二条事件不能序列化，事务应回滚")
            print(f"回滚后 A → {[row['data']['text'] for row in store.read(SESSION_ID)]}")
            assert store.read(SESSION_ID) == [event("旧记录"), event("只续写 A")]


if __name__ == "__main__":
    main()
