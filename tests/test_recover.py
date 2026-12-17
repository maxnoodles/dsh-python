"""运行控制：追加输入、中断回执与恢复。"""

import asyncio

import pytest

from practice.agent import Agent
from practice.agent_host import AgentHost
from practice.batch import execute_batch
from practice.context import Context
from practice.event_names import AGENT_TURN_CONTINUATION, TOOLS_EXECUTE
from practice.session import Session
from practice.session_store import JsonlStore


async def test_steer_while_deciding():
    deciding, release = asyncio.Event(), asyncio.Event()
    requests = []

    class Model:
        async def respond(self, request):
            requests.append(request["messages"])
            return {"type": "text", "text": "完成"}

    async def pause(value, next_handler):
        deciding.set()
        await release.wait()
        return await next_handler()

    agent = Agent(Model())
    agent.ctx.on(AGENT_TURN_CONTINUATION, pause)
    agent.start()
    try:
        agent.inject("项目规则")
        assert agent.idle_event.is_set()
        agent.send("读代码")
        await asyncio.wait_for(deciding.wait(), 2)
        agent.steer("只看失败项")
        release.set()
        await asyncio.wait_for(agent.wait_idle(), 2)
        assert len(requests) == 2
        assert "项目规则" in requests[0][0]["text"]
        assert "只看失败项" in requests[1][-1]["text"]
        assert not agent.steering_message
    finally:
        release.set()
        await agent.close()


def read_call(key):
    return dict(type="tool_call", name="read", call_id=key, args={})


@pytest.mark.parametrize("ids", [[], [" "], ["a", "a"]])
async def test_invalid_batch_leaves_no_history(ids):
    session = Session()
    with pytest.raises(ValueError, match="call_id"):
        await execute_batch(Context(), session, [read_call(key) for key in ids])
    assert not session.events


async def test_invalid_limit(monkeypatch):
    ctx = Context()
    monkeypatch.setattr(ctx, "limit", 0, raising=False)
    with pytest.raises(ValueError, match="并发上限"):
        await execute_batch(ctx, Session(), [read_call("a")])


async def test_abort_preserves_finished_result_on_resume(tmp_path, monkeypatch):
    host = AgentHost(JsonlStore(tmp_path))
    waiting = asyncio.Event()

    async def model(messages):
        return dict(type="batch", calls=[read_call("done"), read_call("pending")])

    async def read(call, next_handler):
        if call["call_id"] == "done":
            return "已读取"
        waiting.set()
        await asyncio.Future()

    agent = host.create("a", model).agent
    monkeypatch.setattr(agent.ctx, "parallel_reads", {"read"}, raising=False)
    agent.ctx.on(TOOLS_EXECUTE, read)
    try:
        agent.send("读取")
        await asyncio.wait_for(waiting.wait(), 2)
        agent.abort()
        await asyncio.wait_for(agent.wait_idle(), 2)
        history = agent.session.derive_message()
        _, first, second, done, interrupted = history
        assert done == dict(type="tool_result", call_id=first["call_id"], result="已读取")
        assert interrupted["call_id"] == second["call_id"] == "pending"
        assert interrupted["is_error"] and "中断" in interrupted["result"]
    finally:
        agent.abort()
        await host.close("a")

    resumed = await host.resume("a", model)
    try:
        assert resumed.agent.session.derive_message() == history
    finally:
        await host.close("a")


async def test_parallel_results_follow_call_order(monkeypatch):
    ctx, session = Context(), Session()
    monkeypatch.setattr(ctx, "parallel_reads", {"read"}, raising=False)
    second_done = asyncio.Event()

    async def read(call, next_handler):
        if call["call_id"] == "first":
            await second_done.wait()
            return 1
        second_done.set()
        return 2

    ctx.on(TOOLS_EXECUTE, read)
    calls = [read_call("first"), read_call("second")]
    assert await asyncio.wait_for(execute_batch(ctx, session, calls), 2) == 2
    assert session.derive_message()[2:] == [
        dict(type="tool_result", call_id="first", result=1),
        dict(type="tool_result", call_id="second", result=2),
    ]
