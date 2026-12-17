"""55.1–55.2 运行真实文档检查和项目门禁，并观察失败出口。"""

import asyncio

from practice.agent_host import AgentHost
from practice.event_names import AGENT_REQUEST
from practice.model import echo_reply
from practice.session_store import JsonlStore
from practice.tests.project_gates import GUIDE, check_event_docs, exit_code, run_gates
from practice.tests.reference_support import run_message


async def docs_sync(root):
    check_event_docs()
    calls = []
    host = AgentHost(JsonlStore(root))
    handle = host.create("A", echo_reply)

    async def observe(request, next_handler):
        calls.append(AGENT_REQUEST)
        return await next_handler()

    handle.agent.ctx.on(AGENT_REQUEST, observe)
    try:
        await run_message(host, "A", "检查入口")
    finally:
        await host.close("A")
    assert calls == [AGENT_REQUEST]
    changed = root / "changed.md"
    changed.write_text(
        GUIDE.read_text(encoding="utf-8").replace(AGENT_REQUEST, "agent/request-old"),
        encoding="utf-8",
    )
    try:
        check_event_docs(changed)
    except ValueError as error:
        print(error)
    else:
        raise RuntimeError("文档改成旧名后应明确失败")


async def aggregate_gates(_):
    statuses = await asyncio.to_thread(run_gates)
    assert exit_code(statuses) == 0
    broken = await asyncio.to_thread(
        run_gates, (("故意失败入口", ("-c", "raise SystemExit(7)")),)
    )
    assert exit_code(broken) == 1
    print("四项正常时汇总为 0，加入失败入口后汇总为 1")
