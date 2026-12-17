"""51.1–51.2 验证关闭期间的存档和双会话独立推进。"""

import asyncio

from practice.agent_host import AgentHost
from practice.approval_broker import ApprovalBroker
from practice.approval_state import project_approvals
from practice.event_names import USER_MESSAGE
from practice.model import echo_reply
from practice.plugins import echo_tool_plugin
from practice.session_store import JsonlStore
from practice.tests.approval_test_support import (
    CALL_ID,
    WRITE_TOOL,
    install_note,
    writing_model,
)
from practice.tests.reference_support import run_message, wait_for_approval


async def agent_lifecycle(root):
    entered, leave = asyncio.Event(), asyncio.Event()

    async def model(_):
        entered.set()
        await leave.wait()
        return {"type": "text", "text": "完成"}

    host = AgentHost(JsonlStore(root))
    host.create("A", model)
    host.send("A", "第一次对话")
    await entered.wait()
    closing = asyncio.create_task(host.close("A"))
    await asyncio.sleep(0)
    assert not closing.done()
    print("模型等待期间，关闭尚未完成")
    leave.set()
    await closing
    reopened = await host.resume("A", model)
    try:
        assert reopened.agent.session.derive_message()[0]["text"] == "第一次对话"
        print("关闭等待当前轮次与 flush，恢复读到第一次对话")
    finally:
        await host.close("A")


def user_inputs(events):
    return [event["data"]["text"] for event in events if event["type"] == USER_MESSAGE]


async def two_sessions(root, *, approve):
    store = JsonlStore(root)
    host = AgentHost(store, (echo_tool_plugin,))
    broker = ApprovalBroker()
    calls: list[str] = []
    note = root / "notes.txt"
    a = host.create("A", writing_model(WRITE_TOOL))
    host.create("B", echo_reply)
    a.agent.ctx.plugin(lambda ctx: install_note(ctx, a, broker, note, calls))
    try:
        host.send("A", "写入笔记")
        await wait_for_approval(broker, "A", CALL_ID)
        b_reply = await run_message(host, "B", "echo hello")
        assert b_reply["text"] == "ECHO: HELLO"
        assert ("A", CALL_ID) in broker.pending and not note.exists()
        print("B 先完成，A 仍待审批，笔记还不存在")
        if approve:
            delivered = broker.answer("A", CALL_ID, approved=True)
            assert delivered
        else:
            host.abort("A")
        await a.agent.wait_idle()
        assert not broker.pending
    finally:
        await host.close("A")
        await host.close("B")
    assert user_inputs(store.read("A")) == ["写入笔记"]
    assert user_inputs(store.read("B")) == ["echo hello"]
    expected = "approved" if approve else "cancelled"
    assert project_approvals(store.read("A"))[("A", CALL_ID)] == expected
    assert len(calls) == int(approve) and note.exists() == approve
    print(f"A 的审批状态 {expected}，工具执行 {len(calls)} 次")
    return host, store


async def session_routing(root):
    await two_sessions(root, approve=False)
