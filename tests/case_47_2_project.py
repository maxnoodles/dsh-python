"""用第 17–19 课的 JSONL 插件验收 47.2，运行 python3 -m practice.tests.case_47_2_project。"""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from practice.approval_state import project_approvals, recover_approvals
from practice.context import Context
from practice.event_names import SESSION_EVENT, SESSION_FLUSH
from practice.session import Session
from practice.session_jsonl import load_session, session_jsonl_plugin

SESSION_ID = "A"
OLD_CALL = "old-call"
INTERRUPTED_CALL = "call-1"


def attach_jsonl(ctx, session, directory):
    """为刚从磁盘加载的 Session 重新接上记账和保存回调。"""
    session_jsonl_plugin(ctx, directory)

    def notify(event):
        ctx.emit(SESSION_EVENT, session, event)

    async def checkpoint():
        await ctx.parallel(SESSION_FLUSH, session)

    session.on_event_recorded = notify
    return checkpoint


async def recover_from_disk(log):
    session = load_session(log)
    ctx = Context()
    try:
        checkpoint = attach_jsonl(ctx, session, log.parent)
        return await recover_approvals(session, checkpoint)
    finally:
        ctx.dispose()


async def verify(directory):
    log = directory / f"{SESSION_ID}.jsonl"
    session = Session(session_id=SESSION_ID)
    ctx = Context()
    try:
        checkpoint = attach_jsonl(ctx, session, directory)
        old = {"session_id": SESSION_ID, "call_id": OLD_CALL}
        pending = {"session_id": SESSION_ID, "call_id": INTERRUPTED_CALL}
        session.record_event("approval/requested", old)
        session.record_event("approval/resolved", {**old, "outcome": "denied"})
        session.record_event("approval/requested", pending)
        # 先落盘旧记录，之后每次恢复都从真正的 JSONL 读回。
        await checkpoint()
    finally:
        ctx.dispose()

    before = load_session(log).events
    assert project_approvals(before)[(SESSION_ID, INTERRUPTED_CALL)] == "pending"

    first = await recover_from_disk(log)
    reopened = load_session(log)
    cancellation = {**pending, "outcome": "cancelled", "reason": "interrupted"}
    assert first == 1
    assert reopened.events == [*before, {"type": "approval/resolved", "data": cancellation}]
    print(f"首次恢复：新增 {first} 条，JSONL {len(before)} → {len(reopened.events)} 行")

    saved = log.read_bytes()
    second = await recover_from_disk(log)
    assert second == 0 and log.read_bytes() == saved
    states = project_approvals(reopened.events)
    assert states == {
        (SESSION_ID, OLD_CALL): "denied",
        (SESSION_ID, INTERRUPTED_CALL): "cancelled",
    }
    print(f"再次恢复：新增 {second} 条，JSONL 仍为 {len(reopened.events)} 行")
    print("旧审批：denied；中断审批：cancelled（interrupted）")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        asyncio.run(verify(Path(directory)))
