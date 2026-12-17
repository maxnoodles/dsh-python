"""DSH Python 实作课的短验收。请从 agent-loop-python 根目录运行。"""

import asyncio
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from practice.agent import Agent
from practice.context import Context
from practice.deepseek_serialize import serialize_messages
from practice.event_names import (
    ASSISTANT_MESSAGE,
    STEERING_MESSAGE,
    STEP_END,
    STEP_START,
    TOOL_RESULT,
    TOOLS_EXECUTE,
    TURN_END,
    TURN_START,
)
from practice.session import Session
from practice.session_jsonl import load_session, session_jsonl_plugin
from practice.turn import MAX_MODEL_STEPS, run_step, run_turn


def recorded(session, event_type):
    return [event["data"] for event in session.events if event["type"] == event_type]


def run_module(module, *, input_text=None):
    return subprocess.run(
        [sys.executable, "-m", module],
        cwd=Path(__file__).resolve().parents[2],
        input=input_text,
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    ).stdout


def verify_display_plugin():
    assert "39.1 通过" in run_module("practice.tests.case_tool_display")
    print("39.1 通过：Echo 调用和结果均显示")


def verify_official_entry():
    output = run_module("practice")
    lines = (
        '[tool call] echo({"text": "hello"})',
        "实际执行工具： echo",
        "[tool result] ECHO: HELLO",
        "Agent status: closing",
    )
    assert all(output.splitlines().count(line) == 1 for line in lines), output
    assert sorted(output.index(line) for line in lines) == [
        output.index(line) for line in lines
    ], output
    print("39.2 通过：正式入口显示工具调用、实际执行、工具结果并正常关闭")


async def verify_fanout(*, uninstall=False):
    from practice.fanout_demo import observe_fanout

    with TemporaryDirectory() as directory:
        output_dir = Path(directory)
        if uninstall:
            before, displayed, saved = await observe_fanout(output_dir, uninstall_display=True)
        else:
            before, displayed, saved = await observe_fanout(output_dir)

    assert before == (2, False), before
    assert displayed == [
        '[tool call] echo({"text": "alpha"})',
        "[tool result] ECHO: ALPHA",
    ], displayed
    calls = [event["data"]["name"] for event in saved.events if event["type"] == "tool/call"]
    results = [entry["result"] for entry in recorded(saved, TOOL_RESULT)]
    if uninstall:
        assert calls == ["echo", "echo"], calls
        assert results == ["ECHO: ALPHA", "ECHO: BETA"], results
        print("40.2 通过：显示留在第一轮，JSONL 记录了 ALPHA 和 BETA 两轮")
    else:
        assert calls == ["echo"], calls
        assert results == ["ECHO: ALPHA"], results
        print("40.1 通过：turn/end 时已显示 2 行，flush 后 JSONL 已保存工具事件")


async def verify_input_routing():
    from practice.terminal_chat import route_line

    model_started = asyncio.Event()
    release_model = asyncio.Event()
    requests = []

    async def model(messages):
        requests.append(deepcopy(messages))
        if len(requests) == 1:
            model_started.set()
            await release_model.wait()
        return {"type": "text", "text": "收到"}

    agent = Agent(model=model)
    agent.start()
    try:
        assert route_line(agent, "  ") is False
        assert route_line(agent, " 请解释 Turn ") is True
        await asyncio.wait_for(model_started.wait(), 3)
        assert route_line(agent, " 用 Echo 举例 ") is True
        release_model.set()
        await asyncio.wait_for(agent.wait_idle(), 3)

        assert len(recorded(agent.session, TURN_START)) == 1
        assert len(requests) == 2, requests
        assert requests[0][-1]["text"] == "请解释 Turn"
        assert requests[1][-1]["text"] == '<steering source="user">用 Echo 举例</steering>'
        assert recorded(agent.session, STEERING_MESSAGE) == [{"text": "用 Echo 举例"}]
    finally:
        release_model.set()
        await asyncio.wait_for(agent.close(), 3)
        agent.ctx.dispose()

    print("41.1 通过：空输入忽略，普通消息加补充共 1 轮 2 步")


async def verify_async_input():
    from practice.terminal_chat import read_chat

    model_replied = Event()
    incoming = iter(["测试输入"])

    async def model(_messages):
        model_replied.set()
        return {"type": "text", "text": "收到"}

    def read_line():
        line = next(incoming, None)
        if line is not None:
            return line
        assert model_replied.wait(3), "读取第二行时 Agent 未得到执行机会"
        raise EOFError

    agent = Agent(model=model)
    try:
        await read_chat(agent, read_line)
        assert len(recorded(agent.session, TURN_END)) == 1
    finally:
        agent.ctx.dispose()

    output = await asyncio.to_thread(
        run_module, "practice.terminal_chat", input_text="echo hello\n"
    )
    assert "[tool result] ECHO: HELLO" in output, output
    print("41.2 通过：等待输入时 Agent 能执行，EOF 后入口正常退出")


def tool_reply(name):
    return {"type": "tool_call", "name": name, "args": {}, "call_id": "call_test"}


async def verify_tool_errors():
    ctx = Context()

    def broken():
        raise ValueError("参数不可用")

    def install(context):
        context.tools.register("broken", broken)

    ctx.plugin(install)
    try:
        for name, reason in (
            ("missing", "UnknownToolError: 'missing'"),
            ("broken", "ToolExecutionError: broken: 参数不可用"),
        ):
            session = Session()

            async def model(_messages, name=name):
                return tool_reply(name)

            outcome = await run_step(ctx, session, model)
            assert outcome["had_tool_calls"] is True
            assert recorded(session, TOOL_RESULT) == [
                {
                    "type": "tool_result",
                    "result": reason,
                    "call_id": "call_test",
                    "is_error": True,
                }
            ], session.events
            assert recorded(session, ASSISTANT_MESSAGE)[0]["call_id"] == "call_test"

        async def bad_hook(_execution, _next_handler):
            raise RuntimeError("拦截器自身故障")

        ctx.on(TOOLS_EXECUTE, bad_hook)
        hook_session = Session()
        await run_step(ctx, hook_session, model)
        assert recorded(hook_session, TOOL_RESULT) == [
            dict(
                type="tool_result",
                call_id="call_test",
                is_error=True,
                result="RuntimeError: 拦截器自身故障",
            )
        ]
    finally:
        ctx.dispose()

    print("42.1 通过：未知工具和执行失败形成配对结果；拦截器故障也形成配对结果")


async def verify_failed_tool_continuation():
    from practice.model import explain_tool_failure

    requests = []

    async def model(messages):
        requests.append(deepcopy(messages))
        return await explain_tool_failure(messages)

    agent = Agent(model=model)
    agent.start()
    try:
        agent.send("请调用课程工具")
        await asyncio.wait_for(agent.wait_idle(), 3)
        assert len(requests) == 2, requests
        assert len(recorded(agent.session, TURN_START)) == 1
        assert recorded(agent.session, TURN_END)[0]["reason"]["kind"] == "completed"
        assert recorded(agent.session, ASSISTANT_MESSAGE)[-1]["text"].startswith("工具失败")
        assistant, tool = serialize_messages(requests[-1])[-2:]
        assert assistant["role"] == "assistant" and tool["role"] == "tool"
        assert assistant["tool_calls"][0]["id"] == tool["tool_call_id"]
        assert "UnknownToolError" in tool["content"]
    finally:
        await asyncio.wait_for(agent.close(), 3)
        agent.ctx.dispose()

    print("42.2 通过：一个 Turn，两次请求，工具错误已交回模型")


async def verify_step_limit():
    async def run_case(answer_on_last_step):
        calls = 0

        async def model(_messages):
            nonlocal calls
            calls += 1
            if answer_on_last_step and calls == MAX_MODEL_STEPS:
                return {"type": "text", "text": "最后一步完成"}
            return {
                "type": "tool_call",
                "name": "add",
                "args": {"a": 1, "b": 2},
                "call_id": f"call_limit_{calls}",
            }

        ctx = Context()
        session = Session()
        try:
            answer = await run_turn(ctx, "重复使用工具", session, model)
        finally:
            ctx.dispose()
        assert calls == MAX_MODEL_STEPS
        assert len(recorded(session, STEP_END)) == MAX_MODEL_STEPS
        return answer, recorded(session, TURN_END)[0]["reason"]

    answer, reason = await run_case(False)
    assert "模型调用上限" in answer
    assert reason == {"kind": "step_limit", "limit": MAX_MODEL_STEPS}, reason
    answer, reason = await run_case(True)
    assert answer == "最后一步完成" and reason["kind"] == "completed", reason
    print("43.1 通过：重复工具记为 step_limit，最后允许的一步回答记为 completed")


async def verify_recovery():
    calls = 0

    async def model(_messages):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("课程测试：第一次请求失败")
        return {"type": "text", "text": "第二轮正常"}

    with TemporaryDirectory() as directory:
        output_dir = Path(directory)
        agent = Agent(model=model)
        agent.ctx.plugin(lambda ctx: session_jsonl_plugin(ctx, output_dir))
        path = output_dir / f"{agent.session.id}.jsonl"
        agent.start()
        try:
            agent.send("第一轮")
            await asyncio.wait_for(agent.wait_idle(), 3)
            first = load_session(path)
            reason = recorded(first, TURN_END)[0]["reason"]
            assert reason["kind"] == "error" and "第一次请求失败" in reason["message"]
            assert len(recorded(first, STEP_START)) == len(recorded(first, STEP_END)) == 1

            assert agent.task is not None and not agent.task.done(), (
                "普通轮次错误后 Agent 应继续接收消息"
            )
            agent.send("第二轮")
            await asyncio.wait_for(agent.wait_idle(), 3)
            saved = load_session(path)
            assert saved.events[: len(first.events)] == first.events
            assert [row["reason"]["kind"] for row in recorded(saved, TURN_END)] == [
                "error",
                "completed",
            ]
            assert len(recorded(saved, STEP_START)) == len(recorded(saved, STEP_END)) == 2
            assert recorded(saved, ASSISTANT_MESSAGE)[-1]["text"] == "第二轮正常"
        finally:
            await asyncio.wait_for(agent.close(), 3)
            agent.ctx.dispose()

    print("43.2 通过：异常回合已保存，Agent 完成下一轮")


async def verify_capstone():
    from practice.course_capstone import run_capstone

    with TemporaryDirectory() as directory:
        prefix, original, branch, displayed = await run_capstone(Path(directory))

    assert prefix.id == original.id and original.id != branch.id
    assert (
        original.events[: len(prefix.events)]
        == branch.events[: len(prefix.events)]
        == prefix.events
    )
    assert [event["turn"] for event in recorded(original, TURN_START)] == [1, 2]
    assert [event["turn"] for event in recorded(branch, TURN_START)] == [1, 2]
    assert [event["result"] for event in recorded(original, TOOL_RESULT)] == [
        "ECHO: ALPHA",
        "ECHO: BETA",
    ]
    assert [event["result"] for event in recorded(branch, TOOL_RESULT)] == [
        "ECHO: ALPHA",
        "ECHO: GAMMA",
    ]
    assert displayed[1::2] == [
        "[tool result] ECHO: ALPHA",
        "[tool result] ECHO: BETA",
        "[tool result] ECHO: GAMMA",
    ]
    print("44.1 通过：原会话 ALPHA → BETA，分支 ALPHA → GAMMA，各自拥有 Turn 2")


CHECKS = {
    "39.1": verify_display_plugin,
    "39.2": verify_official_entry,
    "40.1": lambda: verify_fanout(),
    "40.2": lambda: verify_fanout(uninstall=True),
    "41.1": verify_input_routing,
    "41.2": verify_async_input,
    "42.1": verify_tool_errors,
    "42.2": verify_failed_tool_continuation,
    "43.1": verify_step_limit,
    "43.2": verify_recovery,
    "44.1": verify_capstone,
}


def main(lesson="40.1"):
    if lesson != "all" and lesson not in CHECKS:
        raise SystemExit(f"可验收的小节：{', '.join(CHECKS)}，或 all")

    selected = CHECKS.values() if lesson == "all" else [CHECKS[lesson]]
    for verify in selected:
        result = verify()
        if result is not None:
            asyncio.run(result)

    if lesson == "all":
        for module in (
            "practice.tests.case_tool_call_log",
            "practice.tests.case_echo_lifecycle",
            "practice.tests.case_steer_step",
            "practice.tests.case_inject",
            "practice.tests.case_abort",
            "practice.tests.case_agent_request",
            "practice.tests.case_step_result",
            "practice.tests.case_stream_adapter",
            "practice.tests.case_turn_history",
        ):
            run_module(module)
        output = run_module("practice.course_capstone")
        assert "恢复使用原 ID： True" in output and "分支使用新 ID： True" in output
        print("课程总验收通过")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        main(sys.argv[1])
    else:
        main()
