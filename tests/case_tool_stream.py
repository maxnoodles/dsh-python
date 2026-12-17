import asyncio
import json

from practice.context import Context
from practice.deepseek_stream import translate_text
from practice.event_names import STEP_START, TOOL_RESULT
from practice.model import collect_model_reply
from practice.plugins import echo_tool_plugin
from practice.session import Session
from practice.turn import run_turn

USER_TEXT = "echo hello"
CALL_ID = "call_echo_1"
EXPECTED_REPLY = "ECHO: HELLO"
FRAGMENTS = (
    {"index": 0, "id": CALL_ID, "function": {"name": "echo", "arguments": '{"text":"hel'}},
    {"index": 0, "function": {"arguments": 'lo"}'}},
)


async def payloads(messages):
    last = messages[-1]
    if last["type"] == "user_text":
        for fragment in FRAGMENTS:
            yield json.dumps({"choices": [{"delta": {"tool_calls": [fragment]}}]})
    else:
        assert last == {"type": "tool_result", "call_id": CALL_ID, "result": EXPECTED_REPLY}
        yield json.dumps({"choices": [{"delta": {"content": last["result"]}}]})
    yield "[DONE]"


def stream(messages):
    return translate_text(payloads(messages))


async def model(messages):
    return await collect_model_reply(messages, stream_model=stream)


async def main():
    call = await model([{"type": "user_text", "text": USER_TEXT}])
    assert call == {
        "type": "tool_call",
        "call_id": CALL_ID,
        "name": "echo",
        "args": {"text": "hello"},
    }, call
    print("拼好的工具请求", call)

    ctx = Context()
    session = Session()
    ctx.plugin(echo_tool_plugin)
    try:
        reply = await run_turn(ctx, USER_TEXT, session, model)
        assert reply == EXPECTED_REPLY
        assert sum(event["type"] == STEP_START for event in session.events) == 2
        results = [event["data"] for event in session.events if event["type"] == TOOL_RESULT]
        assert results == [
            {"type": "tool_result", "call_id": CALL_ID, "result": EXPECTED_REPLY}
        ]
        print("工具结果", results[0])
        print("最终回复", reply)
    finally:
        ctx.dispose()


if __name__ == "__main__":
    asyncio.run(main())
