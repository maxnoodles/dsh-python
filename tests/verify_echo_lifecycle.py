import asyncio

from practice.context import Context
from practice.plugins import echo_tool_plugin, tool_cache_plugin
from practice.tools import exceute_tool


REQUEST = {"name": "echo", "args": {"text": "hello"}}
EXPECTED_REPLY = "ECHO: HELLO"


async def expect_missing(ctx):
    try:
        await exceute_tool(ctx, REQUEST)
    except KeyError as error:
        assert error.args == (REQUEST["name"],)
    else:
        raise AssertionError("未安装 Echo 时，相同请求仍然返回了结果")


async def main():
    first = Context()
    second = Context()
    try:
        first.plugin(tool_cache_plugin)
        second.plugin(tool_cache_plugin)
        echo_scope = first.plugin(echo_tool_plugin)
        assert await exceute_tool(first, REQUEST) == EXPECTED_REPLY
        assert await exceute_tool(first, REQUEST) == EXPECTED_REPLY
        await expect_missing(second)
        print("只在 first 安装 Echo 时，second 查不到它")

        second.plugin(echo_tool_plugin)
        echo_scope.dispose()
        await expect_missing(first)
        assert await exceute_tool(second, REQUEST) == EXPECTED_REPLY
        print("卸载 first 的 Echo 后，相同输入报 KeyError，second 仍能执行")
    finally:
        first.dispose()
        second.dispose()


if __name__ == "__main__":
    asyncio.run(main())
