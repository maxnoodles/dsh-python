"""50.1–50.2 验证并发保存、提交确认丢失，以及归档兼容。"""

import asyncio
import json
from threading import Event

from practice.session_archive import load_archive, write_archive
from practice.session_store import SqliteStore
from practice.tests.reference_support import journal


async def coordinated_flush(root):
    base = SqliteStore(root / "sessions.db")
    started, release = Event(), Event()

    class LostAckStore:
        attempts = 0

        def read(self, session_id):
            return base.read(session_id)

        def append(self, session_id, offset, events):
            self.attempts += 1
            if self.attempts == 1:
                raise OSError("提交前失败")
            losing_ack = self.attempts == 2
            if losing_ack:
                started.set()
                if not release.wait(5):
                    raise TimeoutError("未放行第一次提交")
            base.append(session_id, offset, events)
            if losing_ack:
                raise OSError("已提交，确认丢失")

    session, writer = journal("A", LostAckStore())
    session.record_event("note", {"text": "u1"})
    try:
        await writer.flush()
    except OSError as error:
        print(error, "，存档无新事件，缓冲仍有 u1")
        assert not base.read("A") and len(writer.pending) == 1
    first = asyncio.create_task(writer.flush())
    first_started = await asyncio.to_thread(started.wait, 5)
    assert first_started
    session.record_event("note", {"text": "u2"})
    entered = asyncio.Event()

    async def next_flush():
        entered.set()
        await writer.flush()

    second = asyncio.create_task(next_flush())
    await entered.wait()
    assert writer.lock.locked() and not second.done()
    release.set()
    try:
        await first
    except OSError as error:
        print(error)
    await second
    persisted = [event["data"]["text"] for event in base.read("A")]
    assert persisted == ["u1", "u2"] and not writer.pending
    print("第二次提交", persisted, "待写缓冲 0")


async def archive_migration(root):
    legacy = root / "old.json"
    modern = root / "new.json"
    sample = {
        "version": 1,
        "session_id": "A",
        "records": [{"kind": "turn/end", "payload": {"turn": 7}}],
    }
    legacy.write_text(json.dumps(sample), encoding="utf-8")
    before = legacy.read_bytes()
    session = load_archive(legacy)
    write_archive(session, modern)
    restored = load_archive(modern)
    assert restored.id == "A" and restored.events == session.events
    assert legacy.read_bytes() == before
    print("旧归档的 A / Turn 7 保留，v2 可重载，旧字节保持一致")
    future = root / "future.json"
    future.write_text('{"version":99}', encoding="utf-8")
    try:
        load_archive(future)
    except ValueError as error:
        print(error)
    else:
        raise RuntimeError("未知版本应报错")
