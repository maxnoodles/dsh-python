"""将审批、记录与 macOS 写边界接到 TOOLS_EXECUTE。"""

from practice.approval_policy import Decision, ToolAction, decide
from practice.event_names import TOOLS_EXECUTE
from practice.sandbox_probe import sandboxed_touch
from practice.tools import ToolExecutionError

TOOL_NAME = "guarded_touch"


def install_guarded_tool(ctx, *, session, broker, writer, root, targets):
    """注册工具和审批拦截器。只有批准后才会调用沙箱执行器。"""
    # targets 由宿主创建。模型只能选择标签，无法在这个工具里传入任意绝对路径。
    targets = dict(targets)

    def touch(target):
        result = sandboxed_touch(root, targets[target])
        if result.returncode:
            raise OSError(result.stderr.strip())
        return "文件已创建"

    async def guard(execution, next_handler):
        if execution["name"] != TOOL_NAME:
            return await next_handler()
        args = execution["args"]
        label = args.get("target") if isinstance(args, dict) else None
        if not isinstance(label, str) or label not in targets:
            raise ToolExecutionError("目标必须由宿主登记")
        call_id = execution.get("call_id")
        if not isinstance(call_id, str) or not call_id:
            raise ToolExecutionError("有副作用的调用需要 call_id")
        action = ToolAction(session.id, call_id, "write", str(targets[label]))
        if decide(action, writable=True) is not Decision.ASK:
            raise ToolExecutionError("策略未授予写入审批")
        try:
            approved = await broker.request(action, session=session, checkpoint=writer.flush)
            # 先保存审批结果，后面的 next_handler 才会真正启动写入。
            await writer.flush()
        except ValueError as error:
            raise ToolExecutionError(str(error)) from error
        if not approved:
            raise ToolExecutionError("用户拒绝")
        return await next_handler()

    ctx.on(TOOLS_EXECUTE, guard)
    ctx.tools.register(
        TOOL_NAME,
        touch,
        schema={
            "parameters": {
                "type": "object",
                "properties": {
                    "target": {"type": "string", "enum": sorted(targets)},
                },
                "required": ["target"],
                "additionalProperties": False,
            },
        },
    )
