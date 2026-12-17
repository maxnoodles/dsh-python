import asyncio

from practice.context import Context
from practice.event_names import USER_MESSAGE
from practice.plugins import normalize_multiply_args_plugin
from practice.session import Session
from practice.turn import run_step

QUESTION = "2 乘 3 等于多少？"
CALL_ID = "multiply-1"


async def model(messages):
    return {
        "type": "tool_call",
        "name": "multiply",
        "args": {"a": "2", "b": 3},
        "call_id": CALL_ID,
    }


async def main():
    ctx = Context()
    ctx.plugin(normalize_multiply_args_plugin)
    session = Session()
    session.record_event(USER_MESSAGE, {"type": "user_text", "text": QUESTION})
    await run_step(ctx, session, model)

    event_types = [event["type"] for event in session.events]
    assert event_types == ["user/message", "assistant/message", "tool/call", "tool/result"], (
        event_types
    )
    _, assistant_event, call_event, result_event = session.events
    assert call_event["data"] == {
        "type": "tool_call",
        "name": "multiply",
        "args": {"a": 2, "b": 3},
        "call_id": CALL_ID,
    }
    assert result_event["data"]["result"] == 6
    assert result_event["data"]["call_id"] == CALL_ID
    print("38.1 通过：工具日志记录了整数 2，工具返回 6")

    normalized_args = assistant_event["data"]["args"]
    assert normalized_args == {"a": 2, "b": 3}, (
        f"应记录插件处理后的调用，实际为 {normalized_args}"
    )
    messages = session.derive_message()
    assert messages == [
        session.events[0]["data"],
        assistant_event["data"],
        result_event["data"],
    ]
    assert messages[1]["call_id"] == CALL_ID
    print("38.2 通过：助手历史和工具日志都记录转换后的整数 2")


if __name__ == "__main__":
    asyncio.run(main())
