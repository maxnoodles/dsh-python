import asyncio
import json

from practice.context import Context
from practice.deepseek_serialize import serialize_request
from practice.deepseek_stream import translate_text
from practice.model import collect_model_reply
from practice.plugins import echo_tool_plugin
from practice.session import Session
from practice.turn import run_turn

MODEL_NAME = "lesson-model"
USER_TEXT = "echo hello"
CALL_ID = "call_echo_1"
EXPECTED_REPLY = "ECHO: HELLO"


def payload(delta):
    return json.dumps({"choices": [{"delta": delta}]}, ensure_ascii=False)


async def mock_payloads(body):
    last = body["messages"][-1]
    print("模拟服务收到", last["role"], last["content"])
    if last["role"] == "user":
        names = [tool["function"]["name"] for tool in body.get("tools", [])]
        assert "echo" in names and last["content"] == USER_TEXT
        for fragment in (
            {
                "index": 0,
                "id": CALL_ID,
                "function": {"name": "echo", "arguments": '{"text":"hel'},
            },
            {"index": 0, "function": {"arguments": 'lo"}'}},
        ):
            yield payload({"tool_calls": [fragment]})
    else:
        assert [msg["role"] for msg in body["messages"]] == ["user", "assistant", "tool"]
        (call,) = body["messages"][-2]["tool_calls"]
        assert call["id"] == last["tool_call_id"] == CALL_ID
        assert last["content"] == EXPECTED_REPLY
        yield payload({"content": "ECHO: "})
        yield payload({"content": "HELLO"})
    yield "[DONE]"


async def main():
    ctx = Context()
    ctx.plugin(echo_tool_plugin)

    # 27.1 把请求交给模拟服务，再把响应流交给翻译器。
    def stream(messages):
        body = serialize_request(MODEL_NAME, messages, tools=ctx.tools.schemas())
        return translate_text(mock_payloads(body))

    # 27.2 每个模型步骤收集一次流，把完整回复还给 run_step。
    async def model(messages):
        reply = await collect_model_reply(messages, stream_model=stream)
        print("交回 Agent", reply["type"])
        return reply

    try:
        session = Session()
        answer = await run_turn(ctx, USER_TEXT, session, model)
        assert answer == EXPECTED_REPLY
        assert [msg["type"] for msg in session.derive_message()] == [
            "user_text",
            "tool_call",
            "tool_result",
            "text",
        ]
        print("最终回答", answer)
    finally:
        ctx.dispose()


if __name__ == "__main__":
    asyncio.run(main())
