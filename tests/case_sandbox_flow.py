"""54.1 验证 Agent 的审批、工具入口与真实 macOS 沙箱。"""

import sys
from pathlib import Path

from practice.agent_host import AgentHost
from practice.approval_broker import ApprovalBroker
from practice.event_names import TOOL_RESULT
from practice.guarded_tools import TOOL_NAME, install_guarded_tool
from practice.model import echo_reply
from practice.plugins import echo_tool_plugin
from practice.sandbox_probe import sandboxed_touch
from practice.session_store import JsonlStore
from practice.tests.approval_test_support import CALL_ID, writing_model
from practice.tests.reference_support import run_message, wait_for_approval


def require_macos_sandbox(root: Path) -> None:
    """先确认探针能真正运行，避免把启动失败误判成区外拒绝。"""
    if sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").is_file():
        raise RuntimeError("本节需要可运行 sandbox-exec 的 macOS")
    probe = root / "probe.txt"
    result = sandboxed_touch(root, probe)
    if result.returncode or not probe.is_file():
        raise RuntimeError(f"沙箱未启动：{result.stderr.strip()}")
    probe.unlink()


async def sandbox_flow(root):
    work = root / "work"
    work.mkdir()
    require_macos_sandbox(work)
    targets = {
        "inside": work / "notes.txt",
        "outside": root / "outside.txt",
        "deny": work / "denied.txt",
    }
    broker = ApprovalBroker()
    store = JsonlStore(root / "sessions")
    host = AgentHost(store, (echo_tool_plugin,))
    for label, approved in (("inside", True), ("outside", True), ("deny", False)):
        handle = host.create(label, writing_model(TOOL_NAME, lambda text: {"target": text}))
        handle.agent.ctx.plugin(
            lambda ctx, handle=handle: install_guarded_tool(
                ctx,
                session=handle.agent.session,
                broker=broker,
                writer=handle.writer,
                root=work,
                targets=targets,
            )
        )
        try:
            host.send(label, label)
            await wait_for_approval(broker, label, CALL_ID)
            assert not targets[label].exists()
            delivered = broker.answer(label, CALL_ID, approved=approved)
            assert delivered
            await handle.agent.wait_idle()
        finally:
            await host.close(label)
        result = next(
            event["data"] for event in store.read(label) if event["type"] == TOOL_RESULT
        )
        assert targets[label].exists() == (label == "inside")
        assert bool(result.get("is_error")) == (label != "inside")
        print(f"{label} 批准={approved} 文件={targets[label].exists()}")
    host.create("echo", echo_reply)
    try:
        response = await run_message(host, "echo", "echo hello")
        assert response["text"] == "ECHO: HELLO"
    finally:
        await host.close("echo")
