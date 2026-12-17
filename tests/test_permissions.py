import asyncio

import pytest

from practice import guarded_tools
from practice.approval_broker import ApprovalBroker, run_action
from practice.approval_policy import Decision, ToolAction
from practice.context import Context
from practice.session import Session
from practice.session_store import JsonlStore
from practice.tests.reference_support import journal
from practice.tool_schema import validate_arguments
from practice.tools import ToolExecutionError, execute_tool


async def test_approval_identity():
    broker = ApprovalBroker()
    session = Session(session_id="A")
    action = ToolAction("A", "1", "write", "notes")
    with pytest.raises(ValueError, match="身份"):
        await broker.request(action, session=Session())
    active = asyncio.create_task(broker.request(action, session=session))
    await asyncio.sleep(0)
    with pytest.raises(ValueError, match="已经存在"):
        await broker.request(action, session=session)
    assert broker.answer("A", "1", approved=True)
    assert await active
    with pytest.raises(ValueError, match="已有审批"):
        await broker.request(action, session=session)
    read = ToolAction("A", "2", "read", "notes")
    assert (
        await run_action(read, writable=False, broker=broker, execute=lambda item: item.path)
        == "notes"
    )


async def test_guard_rejects_before_effect(tmp_path, monkeypatch):
    ctx = Context()
    session, writer = journal("A", JsonlStore(tmp_path))
    target = tmp_path / "file"
    broker = ApprovalBroker()
    guarded_tools.install_guarded_tool(
        ctx,
        session=session,
        broker=broker,
        writer=writer,
        root=tmp_path,
        targets={"ok": target},
    )
    assert await execute_tool(ctx, {"name": "add", "args": {"a": 1, "b": 2}}) == 3
    call = {"name": guarded_tools.TOOL_NAME, "args": {"target": "ok"}}
    with pytest.raises(ToolExecutionError, match="call_id"):
        await execute_tool(ctx, call)
    call["call_id"] = "one"
    with pytest.raises(ToolExecutionError, match="登记"):
        await execute_tool(ctx, {**call, "args": {"target": "other"}})
    session.record_event("approval/requested", {"session_id": "A", "call_id": "one"})
    with pytest.raises(ToolExecutionError, match="已有审批"):
        await execute_tool(ctx, call)
    monkeypatch.setattr(guarded_tools, "decide", lambda *a, **kw: Decision.DENY)
    with pytest.raises(ToolExecutionError, match="策略"):
        await execute_tool(ctx, call)
    assert not broker.pending and not target.exists()


def test_recursive_schema():
    schema = {"items": {"type": "integer", "enum": [1, 2]}}
    validate_arguments(schema, [1, 2])
    validate_arguments({}, {"extra": 1})
    with pytest.raises(ValueError, match="integer"):
        validate_arguments(schema, [True])
    with pytest.raises(ValueError, match="取值"):
        validate_arguments(schema, [3])
    with pytest.raises(ValueError, match="未声明"):
        validate_arguments({"additionalProperties": False}, {"x": 1})
