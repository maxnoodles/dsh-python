import asyncio

from practice import plugins
from practice.context import Context
from practice.event_names import USER_MESSAGE
from practice.session import Session
from practice.turn import run_step

QUESTION = "2 乘 3 等于多少？"
CALL_ID = "multiply-1"


async def main():
    ctx = Context()
    session = Session()
    session.record_event(USER_MESSAGE, {"type": "user_text", "text": QUESTION})
    order = []

    async def model(messages):
        order.append("model")
        return {
            "type": "tool_call",
            "name": "multiply",
            "args": {"a": "2", "b": 3},
            "call_id": CALL_ID,
        }

    async def observe_result(reply, next_handler):
        order.append("step-result")
        return await next_handler()

    async def observe_tool(execution, next_handler):
        order.append("tool")
        return await next_handler()

    ctx.on("agent/step-result", observe_result)
    ctx.on("tools/execute", observe_tool)
    if hasattr(plugins, "normalize_multiply_args_plugin"):
        ctx.plugin(plugins.normalize_multiply_args_plugin)

    outcome = await run_step(ctx, session, model)
    assert order == ["model", "step-result", "tool"], f"请核对 37.1 的调用顺序，实际为 {order}"
    print("37.1 通过：model → step-result → tool")

    assert outcome["value"] == 6, f"请核对 37.2 的参数转换，实际工具返回 {outcome['value']!r}"
    _, call, result = session.derive_message()
    # 第 38 课接入后，实际分发的参数由 tool/call 单独记录。
    dispatched_call = next(
        (event["data"] for event in session.events if event["type"] == "tool/call"),
        call,
    )
    assert dispatched_call["args"] == {"a": 2, "b": 3}
    assert call["call_id"] == result["call_id"] == CALL_ID
    print("37.2 通过：工具返回 6，历史中的调用和结果仍共用同一个 call_id")


if __name__ == "__main__":
    asyncio.run(main())
