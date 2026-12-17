"""从项目根目录运行各节的权限、沙箱和状态验收。"""

import asyncio
import json
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

DEFAULT_LESSON = "45.1"


@contextmanager
def expect_error(error_type):
    try:
        yield
    except error_type:
        return
    raise AssertionError(f"应当抛出 {error_type.__name__}")


def verify_policy():
    from practice.approval_policy import Decision, ToolAction, decide

    for operation, writable, expected in (
        ("read", False, Decision.ALLOW),
        ("write", True, Decision.ASK),
        ("write", False, Decision.DENY),
        ("unknown", True, Decision.DENY),
    ):
        action = ToolAction("session-A", "call-1", operation, "notes.txt")
        assert decide(action, writable=writable) is expected, action
    print("45.1 通过：读允许，可申请的写入要询问，未知操作拒绝")


async def verify_approval():
    from practice.approval_broker import ApprovalBroker, run_action
    from practice.approval_policy import ToolAction

    broker = ApprovalBroker()
    executed = []

    def execute(action):
        executed.append(action)
        return "写入"

    async def write(session_id, *, writable=True):
        action = ToolAction(session_id, "call-1", "write", "notes.txt")
        return await run_action(action, writable=writable, broker=broker, execute=execute)

    with expect_error(PermissionError):
        await write("disabled", writable=False)
    assert not broker.pending and not executed

    first = asyncio.create_task(write("A"))
    second = asyncio.create_task(write("B"))
    await asyncio.sleep(0)
    assert not executed
    assert not broker.answer("A", "another-call", approved=True)
    assert broker.answer("A", "call-1", approved=True)
    assert not broker.answer("A", "call-1", approved=True)
    assert await first == "写入"
    assert not second.done()
    assert broker.answer("B", "call-1", approved=False)
    with expect_error(PermissionError):
        await second

    cancelled = asyncio.create_task(write("C"))
    await asyncio.sleep(0)
    assert ("C", "call-1") in broker.pending
    cancelled.cancel()
    with expect_error(asyncio.CancelledError):
        await cancelled
    assert not broker.answer("C", "call-1", approved=True)
    assert not broker.pending
    assert [action.session_id for action in executed] == ["A"]
    print("45.2 通过：A 写入一次，B 拒绝，取消后的答复被忽略")


def verify_workspace():
    from practice.workspace import workspace_path

    with TemporaryDirectory() as directory:
        base = Path(directory).resolve()
        first, second = base / "A", base / "B"
        first.mkdir()
        second.mkdir()
        outside = second / "notes.txt"
        outside.write_text("B", encoding="utf-8")
        (first / "link.txt").symlink_to(outside)
        assert workspace_path(first, "notes.txt") == first / "notes.txt"
        assert workspace_path(second, "notes.txt") == outside
        for bad_target in (str(outside), "../B/notes.txt", "link.txt"):
            with expect_error(PermissionError):
                workspace_path(first, bad_target)
    print("46.1 通过：两个会话路径独立，三个越界目标被拒绝")


def verify_sandbox():
    from practice.sandbox_probe import sandboxed_touch

    if sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").is_file():
        raise SystemExit("46.2 需要提供 sandbox-exec 的 macOS 环境")
    with TemporaryDirectory() as directory:
        base = Path(directory).resolve()
        root = base / "work"
        root.mkdir()
        inside, outside = root / "allowed.txt", base / "outside.txt"
        allowed = sandboxed_touch(root, inside)
        assert allowed.returncode == 0 and inside.is_file(), allowed.stderr
        denied = sandboxed_touch(root, outside)
        assert denied.returncode != 0 and not outside.exists(), denied
    print("46.2 通过：工作区内实际写入，工作区外实际拦截")


def approval_event(kind, session_id, *, outcome=None):
    data = {"session_id": session_id, "call_id": "call-1"}
    if outcome is not None:
        data["outcome"] = outcome
    return {"type": f"approval/{kind}", "data": data}


def verify_projection():
    from practice.approval_state import project_approvals

    requested_a = approval_event("requested", "A")
    approved_a = approval_event("resolved", "A", outcome="approved")
    events = [
        requested_a,
        approval_event("requested", "B"),
        approved_a,
        approval_event("resolved", "B", outcome="denied"),
    ]
    expected = {("A", "call-1"): "approved", ("B", "call-1"): "denied"}
    assert project_approvals(events) == expected
    assert project_approvals(json.loads(json.dumps(events))) == expected
    for corrupt in ([approved_a], [requested_a, approved_a, approved_a]):
        with expect_error(ValueError):
            project_approvals(corrupt)
    print("47.1 通过：JSON 往返状态一致，非法跳转被拒绝")


def verify_recovery():
    from practice.approval_state import interrupted_approvals, project_approvals
    from practice.session import Session

    prefix = [
        approval_event("requested", "A"),
        approval_event("requested", "B"),
        approval_event("resolved", "A", outcome="approved"),
    ]
    session = Session(seed=prefix)
    recovery = interrupted_approvals(session.events)
    assert len(recovery) == 1 and recovery[0]["data"]["session_id"] == "B"
    assert session.events == prefix
    for event in recovery:
        session.record_event(event["type"], event["data"])
    assert project_approvals(session.events) == {
        ("A", "call-1"): "approved",
        ("B", "call-1"): "cancelled",
    }
    assert session.events[: len(prefix)] == prefix
    assert interrupted_approvals(session.events) == []
    print("47.2 通过：挂起审批变为 cancelled，第二次恢复无新增")


CHECKS = {
    "45.1": verify_policy,
    "45.2": lambda: asyncio.run(asyncio.wait_for(verify_approval(), 3)),
    "46.1": verify_workspace,
    "46.2": verify_sandbox,
    "47.1": verify_projection,
    "47.2": verify_recovery,
}


if __name__ == "__main__":
    lesson = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_LESSON
    if lesson not in CHECKS:
        raise SystemExit(f"可验收的小节：{', '.join(CHECKS)}")
    CHECKS[lesson]()
