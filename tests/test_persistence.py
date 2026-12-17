import asyncio
from threading import Event

import pytest

from practice import session_store
from practice.agent_host import AgentHost
from practice.context import Context
from practice.event_names import SESSION_EVENT, SESSION_FLUSH
from practice.model import echo_reply
from practice.session import Session
from practice.session_store import JsonlStore, SqliteStore
from practice.tests.case_tool_recovery import EffectProvider
from practice.tests.reference_support import journal
from practice.tool_recovery import execute_effect, recover_effects


@pytest.mark.parametrize("backend", [JsonlStore, SqliteStore])
def test_append_consistency(tmp_path, backend):
    store = backend(tmp_path / "store")
    events = [{"id": 1}, {"id": 2}]
    store.append("A", 0, events)
    store.append("A", 0, events)
    with pytest.raises(ValueError, match="位置"):
        store.append("A", 3, events)
    with pytest.raises(ValueError, match="冲突"):
        store.append("A", 0, events[::-1])
    assert store.read("A") == events


def test_jsonl_failure_preserves_previous(tmp_path, monkeypatch):
    store = JsonlStore(tmp_path)
    with pytest.raises(ValueError, match="无效"):
        store.read("../outside")
    store.append("A", 0, [{"id": 1}])
    with pytest.raises(TypeError):
        store.append("A", 1, [{"bad": object()}])

    def full(**kwargs):
        raise OSError("no space")

    monkeypatch.setattr(session_store, "NamedTemporaryFile", full)
    with pytest.raises(OSError):
        store.append("A", 1, [{"id": 2}])
    assert store.read("A") == [{"id": 1}]
    assert list(tmp_path.iterdir()) == [store.path("A")]


async def test_host_concurrent_close(tmp_path):
    host = AgentHost(JsonlStore(tmp_path))
    with pytest.raises(KeyError):
        await host.resume("missing", echo_reply)
    with pytest.raises(KeyError):
        await host.fork("missing", echo_reply)
    entered, release = asyncio.Event(), asyncio.Event()

    async def model(messages):
        entered.set()
        await release.wait()
        return await echo_reply(messages)

    handle = host.create("A", model)
    with pytest.raises(ValueError):
        host.create("A", model)
    host.send("A", "hello")
    await entered.wait()
    first = asyncio.create_task(host.close("A"))
    await asyncio.sleep(0)
    with pytest.raises(RuntimeError):
        host.send("A", "late")
    release.set()
    await asyncio.gather(host.close("A"), first)
    assert handle.agent.status == "closing" and not host.handles
    with pytest.raises(ValueError, match="已有历史"):
        host.create("A", model)


async def test_failed_resume_releases_handle(tmp_path):
    store = JsonlStore(tmp_path)
    data = {"session_id": "A", "call_id": "x"}
    store.append("A", 0, [{"type": "approval/requested", "data": data}] * 2)
    released = []
    host = AgentHost(store, [lambda ctx: ctx.add_cleanup(lambda: released.append(True))])
    with pytest.raises(ValueError, match="重复"):
        await host.resume("A", echo_reply)
    assert released == [True] and not host.handles and not host.opening


async def test_cancel_flush_and_retry(tmp_path, monkeypatch):
    store = JsonlStore(tmp_path)
    session, writer = journal("A", store)
    ctx = Context()
    writer.install(ctx)
    other = Session()
    ctx.emit(SESSION_EVENT, other, {"ignored": True})
    session.record_event("first", {})
    await ctx.parallel(SESSION_FLUSH, other)
    assert writer.pending == session.events and not store.read("A")
    entered, release = Event(), Event()
    append = store.append

    def blocked(*args):
        entered.set()
        assert release.wait(5)
        append(*args)

    monkeypatch.setattr(store, "append", blocked)
    task = asyncio.create_task(writer.flush())
    assert await asyncio.to_thread(entered.wait, 5)
    task.cancel()
    await asyncio.sleep(0)
    assert writer.lock.locked()
    release.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert writer.offset == 0 and store.read("A") == session.events
    session.record_event("second", {})
    await writer.flush()
    assert writer.offset == 2 and not writer.pending and store.read("A") == session.events


async def test_receipt_prevents_repeating_effect(tmp_path):
    session, writer = journal("A", JsonlStore(tmp_path))
    session.record_event("other", {})
    provider = EffectProvider(tmp_path / "effects.db")
    assert await execute_effect(session, writer, provider, "op", "hello") == "hello"
    assert await recover_effects(session, writer, provider) == {}
    assert provider.proof("op") == "hello"
