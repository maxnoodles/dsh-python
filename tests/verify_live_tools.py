import asyncio

from practice.context import Context
from practice.deepseek_serialize import serialize_request
from practice.session import Session
from practice.turn import run_turn
from practice.plugins import echo_tool_plugin


MODEL_NAME = "lesson-model"
USER_TEXT = "echo hello"
EXPECTED_ARGS = {"text": {"type": "string"}}


async def main():
    ctx = Context()
    requests = []

    async def inspect_model(messages):
        body = serialize_request(MODEL_NAME, messages, tools=ctx.tools.schemas())
        requests.append(body)
        return {"type": "text", "text": "已检查请求"}

    async def check_request(stage, expected_names):
        await run_turn(ctx, USER_TEXT, Session(), inspect_model)
        body = requests[-1]
        assert body["messages"] == [{"role": "user", "content": USER_TEXT}]
        names = [tool["function"]["name"] for tool in body.get("tools", [])]
        assert names == expected_names, (stage, names)
        if expected_names:
            function = body["tools"][0]["function"]
            assert function["parameters"]["properties"] == EXPECTED_ARGS
            assert function["parameters"]["required"] == ["text"]
        else:
            assert "tools" not in body
        print(stage, names)

    try:
        assert ctx.tools.resolve("multiply")(2, 3) == 6
        await check_request("安装前", [])
        scope = ctx.plugin(echo_tool_plugin)
        assert ctx.tools.resolve("echo")("hello") == "ECHO: HELLO"
        await check_request("安装后", ["echo"])
        scope.dispose()
        await check_request("卸载后", [])
        assert requests[1]["tools"][0]["function"]["name"] == "echo"
    finally:
        ctx.dispose()


if __name__ == "__main__":
    asyncio.run(main())
