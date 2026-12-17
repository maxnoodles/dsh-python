"""53.2 比对审批结论、处理器次数及真实文件。"""

from practice.agent_host import AgentHost
from practice.approval_broker import ApprovalBroker
from practice.approval_state import project_approvals
from practice.session_store import JsonlStore
from practice.tests.approval_test_support import (
    CALL_ID,
    WRITE_TOOL,
    install_note,
    writing_model,
)
from practice.tests.reference_support import wait_for_approval


async def approval_effects(root):
    broker = ApprovalBroker()
    store = JsonlStore(root)
    host = AgentHost(store)
    for session_id, decision, expected in (
        ("allow", True, "approved"),
        ("deny", False, "denied"),
        ("cancel", None, "cancelled"),
    ):
        calls: list[str] = []
        target = root / f"{session_id}.txt"
        handle = host.create(session_id, writing_model(WRITE_TOOL))
        handle.agent.ctx.plugin(
            lambda ctx, handle=handle, target=target, calls=calls: install_note(
                ctx, handle, broker, target, calls
            )
        )
        try:
            host.send(session_id, "写入")
            await wait_for_approval(broker, session_id, CALL_ID)
            assert not target.exists()
            if decision is None:
                host.abort(session_id)
            else:
                delivered = broker.answer(session_id, CALL_ID, approved=decision)
                assert delivered
            await handle.agent.wait_idle()
        finally:
            await host.close(session_id)
        state = project_approvals(store.read(session_id))[(session_id, CALL_ID)]
        assert state == expected and target.exists() == (decision is True)
        assert len(calls) == int(decision is True)
        print(f"{session_id} {state} 文件={target.exists()} 次数={len(calls)}")
