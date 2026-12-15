"""56.2 验证两个会话、真实审批、存档恢复和独立分支。"""

from copy import deepcopy

from practice.event_names import TOOL_RESULT
from practice.model import echo_reply
from practice.tests.reference_support import run_message
from practice.tests.verify_agent_lifecycle import two_sessions


async def capstone(root):
    host, store = await two_sessions(root, approve=True)
    saved = deepcopy(store.read("A"))
    assert any(event["type"] == TOOL_RESULT and event["data"]["result"] == "已保存"
               for event in saved)
    resumed = await host.resume("A", echo_reply)
    try:
        assert resumed.agent.session.events == saved
    finally:
        await host.close("A")
    branch = await host.fork("A", echo_reply)
    branch_id = branch.agent.session.id
    try:
        result = await run_message(host, branch_id, "echo branch")
        assert result["text"] == "ECHO: BRANCH"
    finally:
        await host.close(branch_id)
    assert store.read("A") == saved and store.read(branch_id)[:len(saved)] == saved
    print("A 已从落盘结果恢复，分支只追加自己的 Echo")
