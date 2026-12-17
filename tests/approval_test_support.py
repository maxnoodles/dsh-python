"""只用于验收的写笔记工具和受控模型。"""

from practice.approval_broker import run_action
from practice.approval_policy import ToolAction
from practice.event_names import TOOLS_EXECUTE
from practice.tools import ToolExecutionError

CALL_ID = "write-1"
WRITE_TOOL = "write_note"


def writing_model(tool_name, args=None):
    async def model(messages):
        last = messages[-1]
        if last["type"] == "tool_result":
            return {"type": "text", "text": last["result"]}
        return {
            "type": "tool_call",
            "name": tool_name,
            "call_id": CALL_ID,
            "args": {} if args is None else args(last["text"]),
        }

    return model


def install_note(ctx, handle, broker, target, calls):
    session = handle.agent.session

    def write(action):
        calls.append(action.call_id)
        try:
            with target.open("x", encoding="utf-8") as file:
                file.write("已批准\n")
        except OSError as error:
            raise ToolExecutionError(str(error)) from error
        return "已保存"

    async def intercept(execution, next_handler):
        if execution["name"] != WRITE_TOOL:
            return await next_handler()
        action = ToolAction(session.id, execution["call_id"], "write", str(target))
        try:
            return await run_action(
                action,
                writable=True,
                broker=broker,
                execute=write,
                session=session,
                checkpoint=handle.writer.flush,
            )
        except PermissionError as error:
            raise ToolExecutionError(str(error)) from error

    ctx.on(TOOLS_EXECUTE, intercept)
