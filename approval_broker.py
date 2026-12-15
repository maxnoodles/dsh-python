import asyncio
from collections.abc import Callable

from practice.approval_policy import Decision, ToolAction, decide
from practice.approval_state import project_approvals
from practice.session import Session


class ApprovalBroker:
    def __init__(self):
        self.pending: dict[tuple[str, str], asyncio.Future[bool]] = {}

    async def request(
        self, action: ToolAction, *, session: Session | None = None, checkpoint=None
    ) -> bool:
        key = (action.session_id, action.call_id, checkpoint)
        if session is not None and session.id != action.session_id:
            raise ValueError("审批和 Session 的身份不一致")
        if key in self.pending:
            raise ValueError("审批请求已经存在")
        if session is not None and key in project_approvals(session.events):
            raise ValueError("该调用 ID 已有审批记录")
        reply = asyncio.get_running_loop().create_future()
        self.pending[key] = reply
        try:
            data = {"session_id": action.session_id, "call_id": action.call_id}
            if session is not None:
                session.record_event("approval/requested", data)
            try:
                if checkpoint is not None:
                    await checkpoint()
                approved = await reply
            except asyncio.CancelledError:
                if session is not None:
                    session.record_event(
                        "approval/resolved", {**data, "outcome": "cancelled"}
                    )
                raise
            if session is not None:
                outcome = "approved" if approved else "denied"
                session.record_event("approval/resolved", {**data, "outcome": outcome})
            return approved
        finally:
            self.pending.pop(key, None)

    def answer(self, session_id: str, call_id: str, *, approved: bool) -> bool:
        reply = self.pending.get((session_id, call_id))
        if reply is None or reply.done():
            return False
        reply.set_result(approved)
        return True


async def run_action(
    action: ToolAction,
    *,
    writable: bool,
    broker: ApprovalBroker,
    execute: Callable[[ToolAction], str],
    session: Session | None = None,
    checkpoint=None,
) -> str:
    decision = decide(action, writable=writable)
    if decision == Decision.DENY:
        raise PermissionError("策略拒绝这项操作")
    if decision is Decision.ASK:
        if session is None and checkpoint is None:
            approved = await broker.request(action)
        else:
            approved = await broker.request(
                action, session=session, checkpoint=checkpoint
            )
        if not approved:
            raise PermissionError("用户拒绝这项操作")
    return execute(action)
