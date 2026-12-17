"""54.2 在外部事务之后中断，再按证据恢复执行结果。"""

import sqlite3
from contextlib import closing

from practice.session_store import JsonlStore
from practice.tests.reference_support import journal
from practice.tool_recovery import execute_effect, record_intent, recover_effects


class EffectProvider:
    """本课的本地外部服务。执行证据和真实效果由同一行表达。"""

    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS effects (id TEXT PRIMARY KEY, content TEXT)"
            )

    def apply(self, operation_id, content):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "INSERT INTO effects VALUES (?, ?) ON CONFLICT(id) DO NOTHING",
                (operation_id, content),
            )
            (saved,) = db.execute(
                "SELECT content FROM effects WHERE id = ?", (operation_id,)
            ).fetchone()
            if saved != content:
                raise ValueError("同一操作 ID 对应的内容不同")
        return content

    def proof(self, operation_id):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT content FROM effects WHERE id = ?", (operation_id,)
            ).fetchone()
        return None if row is None else row[0]

    def count(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT COUNT(*) FROM effects").fetchone()[0]


async def tool_outcome(root):
    store = JsonlStore(root)
    provider = EffectProvider(root / "external.db")
    session, writer = journal("A", store)

    class StoppedAfterCommit(Exception):
        pass

    def stop():
        raise StoppedAfterCommit

    await record_intent(session, writer, "unknown-id", "暂无法核对")
    try:
        await execute_effect(
            session, writer, provider, "committed-id", "一份副作用", after_commit=stop
        )
    except StoppedAfterCommit:
        pass

    restored, new_writer = journal("A", store)
    reopened_provider = EffectProvider(root / "external.db")
    recovered = await recover_effects(restored, new_writer, reopened_provider)
    assert recovered == {"unknown-id": "unknown", "committed-id": "confirmed"}
    recovered_again = await recover_effects(restored, new_writer, reopened_provider)
    assert recovered_again == {}
    assert reopened_provider.count() == 1
    print(recovered, "外部事务只提交一次")
