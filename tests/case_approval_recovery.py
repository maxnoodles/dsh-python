"""47.2 从实际中断的审批记录恢复，重复启动不重复收尾。"""

import asyncio
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from practice.approval_broker import ApprovalBroker
from practice.approval_policy import ToolAction
from practice.approval_state import project_approvals, recover_approvals
from practice.session_store import JsonlStore
from practice.tests.reference_support import journal

DECISION_PROCESS_EXIT = 23
WORKER_DIRECTORY = "DSH_APPROVAL_RECOVERY_DIRECTORY"


async def approval_worker(directory):
    store = JsonlStore(Path(directory))
    session, writer = journal("A", store)
    broker = ApprovalBroker()
    action = ToolAction("A", "call-1", "write", "notes.txt")
    checkpointed = asyncio.Event()

    declined = ToolAction("A", "old-call", "write", "old.txt")
    older = asyncio.create_task(broker.request(declined, session=session))
    await asyncio.sleep(0)
    delivered = broker.answer("A", "old-call", approved=False)
    assert delivered
    approved = await older
    assert approved is False
    await writer.flush()

    async def checkpoint():
        await writer.flush()
        checkpointed.set()

    async def guarded_write():
        if await broker.request(action, session=session, checkpoint=checkpoint):
            (Path(directory) / "notes.txt").write_text("已批准\n", encoding="utf-8")

    task = asyncio.create_task(guarded_write())
    await checkpointed.wait()
    assert not task.done() and ("A", "call-1") in broker.pending
    # 模拟突然退出，跳过取消协程的清理逻辑。此时磁盘上只有审批请求。
    os._exit(DECISION_PROCESS_EXIT)


async def approval_recovery(root):
    child = await asyncio.to_thread(
        subprocess.run,
        [sys.executable, "-B", "-m", "practice.tests.case_approval_recovery"],
        cwd=Path(__file__).resolve().parents[2],
        env={**os.environ, WORKER_DIRECTORY: str(root)},
        timeout=6,
    )
    assert child.returncode == DECISION_PROCESS_EXIT
    store = JsonlStore(root)
    session, writer = journal("A", store)
    print("接手前", project_approvals(session.events))
    first = await recover_approvals(session, writer.flush)
    assert first == 1
    restored, reopened_writer = journal("A", store)
    second = await recover_approvals(restored, reopened_writer.flush)
    assert second == 0
    assert project_approvals(restored.events) == {
        ("A", "old-call"): "denied",
        ("A", "call-1"): "cancelled",
    }
    assert not (root / "notes.txt").exists()
    print("重开后", project_approvals(restored.events), "再次恢复零新增")


if __name__ == "__main__":
    worker_directory = os.environ.get(WORKER_DIRECTORY)
    if worker_directory:
        asyncio.run(approval_worker(worker_directory))
    else:
        with TemporaryDirectory() as directory:
            asyncio.run(approval_recovery(Path(directory)))
