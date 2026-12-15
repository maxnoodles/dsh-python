"""观察并发 flush 的确认顺序，再读取一份历史格式的档案。"""

import asyncio
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


FIRST_BATCH = ["u1"]
SECOND_EVENT = "u2"
CURRENT_VERSION = 2


class Store:
    def __init__(self, connection):
        self.connection = connection
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.ack_lost = True
        connection.execute("CREATE TABLE events (seq INTEGER PRIMARY KEY, text TEXT NOT NULL)")

    async def commit(self, batch):
        if self.ack_lost:
            self.started.set()
            await self.release.wait()
        with self.connection:
            self.connection.executemany(
                "INSERT INTO events VALUES (?, ?) ON CONFLICT(seq) DO NOTHING", batch
            )
            for seq, text in batch:
                (saved,) = self.connection.execute(
                    "SELECT text FROM events WHERE seq = ?", (seq,)
                ).fetchone()
                if saved != text:
                    raise ValueError(f"序号 {seq} 已用于不同内容")
        if self.ack_lost:
            self.ack_lost = False
            raise OSError("模拟事务已提交，但确认丢失")

    def read(self):
        return self.connection.execute("SELECT seq, text FROM events ORDER BY seq").fetchall()


class Writer:
    def __init__(self, store):
        self.store = store
        self.pending = []
        self.next_seq = 1
        self.lock = asyncio.Lock()

    def add(self, text):
        self.pending.append((self.next_seq, text))
        self.next_seq += 1

    async def flush(self):
        async with self.lock:
            batch = self.pending[:]
            if batch:
                await self.store.commit(batch)
                del self.pending[:len(batch)]


async def explain_flush(connection):
    store = Store(connection)
    writer = Writer(store)
    second_started = asyncio.Event()

    async def flush_second():
        second_started.set()
        await writer.flush()

    for text in FIRST_BATCH:
        writer.add(text)
    first = asyncio.create_task(writer.flush())
    await store.started.wait()
    writer.add(SECOND_EVENT)
    second = asyncio.create_task(flush_second())
    await second_started.wait()
    print(f"第一次 flush 等待时，第二次已结束：{second.done()}")
    assert not second.done()
    store.release.set()
    try:
        await first
    except OSError as error:
        print(f"第一次 flush：{error}")
    else:
        raise AssertionError("第一次 flush 应丢失确认")
    await second
    print(f"第二次 flush 完成：{store.read()}；剩余缓冲 {len(writer.pending)}")
    assert store.read() == [(1, "u1"), (2, SECOND_EVENT)] and not writer.pending


def read_archive(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    version = data["version"]
    if version == 1:
        return [{"type": row["kind"], "data": row["payload"]} for row in data["records"]]
    if version == CURRENT_VERSION:
        return data["events"]
    raise ValueError(f"不支持的版本 {version}")


def explain_versions(directory):
    legacy = directory / "old.json"
    current = directory / "new.json"
    unknown = directory / "future.json"
    legacy.write_text('{"version":1,"records":[{"kind":"turn/end","payload":{"turn":7}}]}',
                      encoding="utf-8")
    before = sha256(legacy.read_bytes()).digest()
    events = read_archive(legacy)
    current.write_text(json.dumps({"version": CURRENT_VERSION, "events": events}),
                       encoding="utf-8")
    print(f"迁移后读回：{read_archive(current)}")
    print(f"原文件内容一致：{sha256(legacy.read_bytes()).digest() == before}")
    assert read_archive(current) == events and sha256(legacy.read_bytes()).digest() == before
    unknown.write_text('{"version":99}', encoding="utf-8")
    try:
        read_archive(unknown)
    except ValueError as error:
        print(error)
    else:
        raise AssertionError("未知版本必须报错")


if __name__ == "__main__":
    print("50.1 写入确认")
    with closing(sqlite3.connect(":memory:")) as connection:
        asyncio.run(explain_flush(connection))
    print("\n50.2 版本读取")
    with TemporaryDirectory() as directory:
        explain_versions(Path(directory))
