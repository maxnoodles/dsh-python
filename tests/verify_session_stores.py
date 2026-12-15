"""49.1–49.2 用 JSONL 和 SQLite 运行相同的恢复与分支场景。"""

import json

from practice.agent_host import AgentHost
from practice.model import echo_reply
from practice.session_store import JsonlStore, SqliteStore
from practice.tests.reference_support import run_message


LEGACY_EVENT = {"type": "user/message", "data": {"type": "user_text", "text": "旧记录"}}


async def run_store(store):
    host = AgentHost(store)
    branch = await host.fork("A", echo_reply)
    branch_id = branch.agent.session.id
    resumed = await host.resume("A", echo_reply)
    assert resumed.agent.session.events == [LEGACY_EVENT]
    try:
        await run_message(host, "A", "只续写 A")
        await run_message(host, branch_id, "只续写 B")
    finally:
        await host.close("A")
        await host.close(branch_id)

    a, b = store.read("A"), store.read(branch_id)
    assert a[0] == b[0] == LEGACY_EVENT
    assert a[1]["data"]["text"] == "只续写 A"
    assert b[1]["data"]["text"] == "只续写 B"
    print("恢复 A 沿用 ID，B 从相同历史分支，续写独立")


async def jsonl_store(root):
    store = JsonlStore(root)
    store.path("A").write_text(json.dumps(LEGACY_EVENT) + "\n", encoding="utf-8")
    await run_store(store)


async def sqlite_store(root):
    store = SqliteStore(root / "sessions.db")
    store.append("A", 0, [LEGACY_EVENT])
    await run_store(store)
    before = store.read("A")
    try:
        store.append("A", len(before), [LEGACY_EVENT, {"data": object()}])
    except TypeError:
        assert store.read("A") == before
    else:
        raise RuntimeError("预期不可序列化的第二条导致事务回滚")
    print("SQLite 第二条失败，原提交前缀完整")
