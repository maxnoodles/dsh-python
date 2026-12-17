"""参考项目验收共用的运行辅助函数和受控模型。"""

import asyncio

from practice.session import Session
from practice.session_writer import SessionWriter

SCENARIO_TIMEOUT = 15


async def run_message(host, session_id, text):
    host.send(session_id, text)
    handle = host.handles[session_id]
    await handle.agent.wait_idle()
    return handle.agent.session.derive_message()[-1]


async def wait_for_approval(broker, session_id, call_id):
    async def pending():
        while (session_id, call_id) not in broker.pending:
            await asyncio.sleep(0.002)

    await asyncio.wait_for(pending(), SCENARIO_TIMEOUT)


async def echo_with_id(messages):
    latest = messages[-1]
    if latest["type"] == "tool_result":
        return {"type": "text", "text": latest["result"]}
    return {
        "type": "tool_call",
        "name": "echo",
        "call_id": "echo-1",
        "args": {"text": latest["text"].removeprefix("echo ")},
    }


def journal(session_id, store):
    """独立 Session 验收中，把事件直接交给写入器。"""
    session = Session(session_id=session_id, seed=store.read(session_id))
    writer = SessionWriter(session, store)
    session.on_event_recorded = writer.record
    return session, writer
