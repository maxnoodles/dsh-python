import asyncio
import json

import pytest

from practice import model, plugins
from practice.agent import Agent
from practice.context import Context
from practice.deepseek_serialize import serialize_messages
from practice.deepseek_stream import translate_text
from practice.event_names import SESSION_FLUSH, TEXT, TURN_END
from practice.llm import ModelRegistry
from practice.offline_replay import Recorder, Replay
from practice.session import Session
from practice.tools import execute_tool
from practice.turn import run_turn


def test_entry_import(capsys):
    from practice import __main__

    assert callable(__main__.main) and not capsys.readouterr().out
    with pytest.raises(ValueError, match="not found"):
        ModelRegistry().resolve("absent")


async def test_idle_steer_and_close():
    agent = Agent(model.echo_reply)
    await agent.close()
    with pytest.raises(RuntimeError, match="已关闭"):
        agent.start()
    agent = Agent(model.echo_reply)
    agent.start()
    with pytest.raises(RuntimeError, match="已启动"):
        agent.start()
    agent.steer("hello")
    await agent.wait_idle()
    assert agent.session.derive_message()[-1]["text"] == "你说的是：hello"
    await agent.close()
    await agent.close()
    with pytest.raises(RuntimeError):
        agent.send("late")


async def test_flush_error_reaches_waiter():
    agent = Agent(model.echo_reply)

    def fail(_):
        raise OSError("disk full")

    agent.ctx.on(SESSION_FLUSH, fail)
    agent.start()
    agent.send("hello")
    with pytest.raises(RuntimeError, match="存档失败") as exc:
        await agent.wait_idle()
    assert isinstance(exc.value.__cause__, OSError)
    assert str(exc.value.__cause__) == "disk full"
    assert agent.status == "failed"
    with pytest.raises(RuntimeError):
        agent.send("lost")
    with pytest.raises(OSError):
        await agent.close()


async def test_cancel_outer_waiter():
    entered = asyncio.Event()
    stopped = asyncio.Event()

    async def blocked(_):
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    agent = Agent(blocked)
    task = asyncio.create_task(
        run_turn(
            agent.ctx, "wait", agent.session, blocked, step_runner=agent.run_cancellable_step
        )
    )
    await entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert stopped.is_set() and agent.current_step is None
    assert agent.session.events[-1] == {
        "type": TURN_END,
        "data": {"turn": 1, "reason": {"kind": "aborted"}},
    }


def test_dispatch_snapshot_and_setup_rollback():
    ctx = Context()
    calls = []
    off = ctx.on("x", lambda: off())
    ctx.on("x", lambda: calls.append(1))

    def broken(context):
        context.on("x", lambda: calls.append(2))
        context.tools.register("add", sum)

    with pytest.raises(ValueError, match="already registered"):
        ctx.plugin(broken)
    ctx.emit("x")
    off()
    ctx.emit("x")
    assert calls == [1, 1]
    assert ctx.current_scope is ctx.root_scope
    ctx.dispose()


async def test_plugin_flow(monkeypatch, capsys):
    ctx = Context()
    monkeypatch.setattr(plugins, "received_parts", [])
    for setup in (
        plugins.display_plugin,
        plugins.save_plugin,
        plugins.log_plugin,
        plugins.stop_after_tool_plugin,
        plugins.normalize_multiply_args_plugin,
    ):
        ctx.plugin(setup)
    ctx.emit(TEXT, "A")
    assert plugins.received_parts == ["A"]
    ctx.on("request", plugins.change_model)
    ctx.on("request", plugins.log_request)
    request = {"model": "a"}
    reply = await ctx.waterfall("request", request, model.call_model)
    assert request["model"] == "mock-b" and reply["text"] == "模拟回复"
    assert await execute_tool(ctx, {"name": "add", "args": {"a": 4, "b": 3}}) == 7
    monkeypatch.setattr(model, "CHUNK_DELAY_SECONDS", 0)
    assert await run_turn(ctx, "compute", Session(), model.collect_model_reply) == 6
    assert await run_turn(ctx, "hello", Session(), model.echo_reply) == "你说的是：hello"
    log = capsys.readouterr().out
    assert "打印部分回答: A" in log and "执行完成 multiply" in log
    ctx.dispose()
    assert (
        await run_turn(Context(), "compute", Session(), model.collect_model_reply)
        == "计算结果是6"
    )
    monkeypatch.setattr(model, "REPEAT_TOOL_CALL", True)
    assert "上限" in await run_turn(Context(), "repeat", Session(), model.collect_model_reply)


async def test_bad_protocol():
    invalid = [{"type": "unknown"}]
    with pytest.raises(ValueError, match="Unknown message"):
        serialize_messages(invalid)
    with pytest.raises(ValueError, match="Unknown last"):
        await model.collect_model_reply(invalid)

    async def chunks(_):
        yield invalid[0]

    with pytest.raises(ValueError, match="Unknown chunk"):
        await model.collect_model_reply([], stream_model=chunks)

    async def bad(_):
        return invalid[0]

    with pytest.raises(ValueError, match="Unknown reply"):
        await run_turn(Context(), "x", Session(), bad)


@pytest.mark.parametrize("end,error", [(True, "只支持一次"), (False, "流提前结束")])
async def test_invalid_stream(end, error):
    async def stream():
        yield json.dumps(
            {"choices": [{"delta": {"tool_calls": [{"index": 0}, {"index": 1}]}}]}
        )
        if end:
            yield "[DONE]"

    with pytest.raises(ValueError, match=error):
        await anext(translate_text(stream()))


async def test_recording_keeps_original_input(tmp_path):
    async def mutate(messages):
        messages.clear()
        return {"text": "ok"}

    recorder = Recorder(mutate)
    original = [{"text": "hello"}]
    await recorder(original)
    path = tmp_path / "tape"
    recorder.save(path)
    replay = Replay(path)
    with pytest.raises(ValueError, match="未使用"):
        replay.check_complete()
    assert await replay([{"text": "hello"}]) == {"text": "ok"}
    replay.check_complete()
    with pytest.raises(ValueError, match="超出录制"):
        await replay(original)
    with pytest.raises(ValueError, match="超出录制"):
        replay.check_complete()
