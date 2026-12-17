import asyncio

from practice.context import Context
from practice.deepseek_stream import translate_text
from practice.model import collect_model_reply
from practice.session import Session
from practice.turn import run_turn

USER_TEXT = "打个招呼"
EXPECTED_REPLY = "你好！"
PAYLOADS = (
    '{"choices":[{"delta":{"role":"assistant"}}]}',
    '{"choices":[{"delta":{"content":"你好"}}]}',
    '{"choices":[{"delta":{"content":"！"}}]}',
    '{"choices":[{"delta":{},"finish_reason":"stop"}]}',
    "[DONE]",
)


async def fixture_payloads():
    for payload in PAYLOADS:
        yield payload


def fixture_stream(_messages):
    return translate_text(fixture_payloads())


async def fixture_model(messages):
    return await collect_model_reply(messages, stream_model=fixture_stream)


async def main():
    chunks = [chunk async for chunk in translate_text(fixture_payloads())]
    assert chunks == [
        {"type": "text_delta", "text": "你好"},
        {"type": "text_delta", "text": "！"},
    ]
    print("翻译出的分片", [chunk["text"] for chunk in chunks])

    ctx = Context()
    session = Session()
    try:
        reply = await run_turn(ctx, USER_TEXT, session, fixture_model)
        assert reply == EXPECTED_REPLY
        assert session.derive_message() == [
            {"type": "user_text", "text": USER_TEXT},
            {"type": "text", "text": EXPECTED_REPLY},
        ]
        print("最终回复", reply)
    finally:
        ctx.dispose()


if __name__ == "__main__":
    asyncio.run(main())
