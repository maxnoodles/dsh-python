import asyncio
import json

from practice.context import Context
from practice.plugins import echo_tool_plugin
from practice.session import Session
from practice.turn import run_turn
from practice.tests.verify_tool_stream import CALL_ID, EXPECTED_REPLY, USER_TEXT, model


EXPECTED_TYPES = ["user_text", "tool_call", "tool_result"]
EXPECTED_ARGS = {"text": "hello"}


async def inspect_model(messages):
    if messages[-1]["type"] == "tool_result":
        types = [message["type"] for message in messages]
        print("第二次模型调用收到", types)
        assert types == EXPECTED_TYPES, "23.1 检查 run_step 写入的助手工具调用"
        assert messages[1]["call_id"] == messages[2]["call_id"] == CALL_ID
        print("23.1 通过")

        from practice.deepseek_serialize import serialize_messages

        wire = serialize_messages(messages)
        print(json.dumps(wire, ensure_ascii=False, indent=2))
        assert [entry["role"] for entry in wire] == ["user", "assistant", "tool"]
        user, assistant, tool = wire
        assert user["content"] == USER_TEXT
        assert assistant["content"] == ""
        call, = assistant["tool_calls"]
        assert call["id"] == tool["tool_call_id"] == CALL_ID
        assert call["type"] == "function" and call["function"]["name"] == "echo"
        assert json.loads(call["function"]["arguments"]) == EXPECTED_ARGS
        assert tool["content"] == EXPECTED_REPLY
        print("23.2 通过")
    return await model(messages)


async def main():
    ctx = Context()
    ctx.plugin(echo_tool_plugin)
    try:
        reply = await run_turn(ctx, USER_TEXT, Session(), inspect_model)
        assert reply == EXPECTED_REPLY
        print("最终回复", reply)
    finally:
        ctx.dispose()


if __name__ == "__main__":
    asyncio.run(main())
