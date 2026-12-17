import asyncio
from pprint import pprint

from practice import deepseek_serialize
from practice.context import Context
from practice.plugins import echo_tool_plugin
from practice.session import Session
from practice.tests.case_tool_stream import CALL_ID, EXPECTED_REPLY, USER_TEXT, model
from practice.turn import run_turn

FOLLOW_UP = "刚才的结果是什么？"
MODEL_NAME = "lesson-model"
SYSTEM_TEXT = "请简短回答。"


async def check_request(messages):
    print("第三次模型调用收到", [message["type"] for message in messages])
    wire = deepseek_serialize.serialize_messages(messages)
    pprint(wire)
    assert [entry["role"] for entry in wire] == [
        "user",
        "assistant",
        "tool",
        "assistant",
        "user",
    ]
    assert wire[1]["tool_calls"][0]["id"] == wire[2]["tool_call_id"] == CALL_ID
    assert wire[-2:] == [
        {"role": "assistant", "content": EXPECTED_REPLY},
        {"role": "user", "content": FOLLOW_UP},
    ]
    print("24.1 通过，上一轮助手回答为", wire[-2]["content"])

    body = deepseek_serialize.serialize_request(MODEL_NAME, messages, system=SYSTEM_TEXT)
    pprint(body)
    assert body == {
        "model": MODEL_NAME,
        "messages": [{"role": "system", "content": SYSTEM_TEXT}, *wire],
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    plain = deepseek_serialize.serialize_request(MODEL_NAME, messages)
    assert plain["messages"] == wire
    print("24.2 通过，请求角色顺序为", [entry["role"] for entry in body["messages"]])
    return {"type": "text", "text": wire[-2]["content"]}


async def main():
    ctx = Context()
    ctx.plugin(echo_tool_plugin)
    session = Session()
    try:
        assert await run_turn(ctx, USER_TEXT, session, model) == EXPECTED_REPLY
        reply = await run_turn(ctx, FOLLOW_UP, session, check_request)
        assert reply == EXPECTED_REPLY
    finally:
        ctx.dispose()


if __name__ == "__main__":
    asyncio.run(main())
