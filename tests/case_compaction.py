"""52.1 跑超长请求。52.2 检查工具配对、存档和重开。"""

from copy import deepcopy

from practice.agent_host import AgentHost
from practice.compaction import (
    SUMMARY,
    compact_if_needed,
    install_compaction,
    message_size,
    safe_cuts,
)
from practice.context import Context
from practice.event_names import ASSISTANT_MESSAGE, TOOL_RESULT
from practice.plugins import echo_tool_plugin
from practice.session import Session
from practice.session_store import JsonlStore
from practice.tests.reference_support import echo_with_id, run_message
from practice.tools import execute_tool


async def prepare_echo(root):
    host = AgentHost(JsonlStore(root), (echo_tool_plugin,))
    handle = host.create("A", echo_with_id)
    await run_message(host, "A", "echo hello")
    return host, handle


async def compact_request(root):
    budget = 150
    latest_question = "纸桥能用胶水吗？"
    host = AgentHost(JsonlStore(root))
    received = []

    async def reply(messages):
        received.append(deepcopy(messages))
        return {"type": "text", "text": "不能用胶水"}

    handle = host.create("A", reply)
    session = handle.agent.session
    try:
        await run_message(host, "A", "纸桥不能用胶水。" + "先聊纸桥的装饰。" * 30)
        assert not compact_if_needed(session, 1, lambda messages: "装不下")
        assert not any(event["type"] == SUMMARY for event in session.events)

        def summarize(old_messages):
            assert old_messages[0]["text"].startswith("纸桥不能用胶水。")
            assert all(message["text"] != latest_question for message in old_messages)
            return "纸桥不能用胶水。"

        handle.agent.ctx.plugin(
            lambda ctx: install_compaction(
                ctx,
                session,
                input_budget=budget,
                summarize=summarize,
            )
        )
        await run_message(host, "A", latest_question)
        assert message_size(received[0]) > budget >= message_size(received[1])
        assert [message["text"] for message in received[1]] == [
            "会话摘要：纸桥不能用胶水。",
            latest_question,
        ]
        assert sum(event["type"] == SUMMARY for event in session.events) == 1
        print("原请求超预算。下一次模型收到摘要和原样保留的新问题，大小回到预算内。")
    finally:
        await host.close("A")


async def check_tool_pairs():
    session = Session(session_id="two-echoes")
    ctx = Context()
    ctx.plugin(echo_tool_plugin)
    calls = [
        {"type": "tool_call", "call_id": call_id, "name": "echo", "args": {"text": call_id}}
        for call_id in ("a", "b")
    ]
    try:
        for call in calls:
            session.record_event(ASSISTANT_MESSAGE, call)
        for call in reversed(calls):
            result = await execute_tool(ctx, call)
            session.record_event(
                TOOL_RESULT,
                {"type": "tool_result", "result": result, "call_id": call["call_id"]},
            )
    finally:
        ctx.dispose()
    assert safe_cuts(session.events) == [0, 4]
    print("a、b 先发出，b、a 依次返回；两次结果全部到齐后才能切分")


async def compaction_restore(root):
    await check_tool_pairs()
    host, handle = await prepare_echo(root)
    events = handle.agent.session.events
    result_index = next(i for i, event in enumerate(events) if event["type"] == TOOL_RESULT)
    cuts = safe_cuts(events)
    assert result_index not in cuts and result_index + 1 in cuts
    session = handle.agent.session

    def summarize(old_messages):
        assert any(message["type"] == "tool_result" for message in old_messages)
        return "echo-1 返回 ECHO: HELLO"

    budget = message_size(session.derive_message()) - 1
    assert compact_if_needed(session, budget, summarize)
    await host.close("A")
    seen = []

    async def reply(messages):
        seen.extend(deepcopy(messages))
        return {"type": "text", "text": "继续"}

    restored = await host.resume("A", reply)
    restored.agent.ctx.plugin(lambda ctx: install_compaction(ctx, restored.agent.session))
    try:
        await run_message(host, "A", "后续问题")
        assert [message["text"] for message in seen] == [
            "会话摘要：echo-1 返回 ECHO: HELLO",
            "ECHO: HELLO",
            "后续问题",
        ]
        assert any(event["type"] == TOOL_RESULT for event in restored.agent.session.events)
        print("模型收到已保存摘要、原样保留的回复和后续问题，原工具结果仍在")
    finally:
        await host.close("A")
