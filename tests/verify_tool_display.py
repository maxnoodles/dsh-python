import asyncio

from practice import plugins
from practice.agent import Agent
from practice.model import echo_reply


QUESTION = "echo hello"
TIMEOUT = 2


async def main():
    assert hasattr(plugins, "tool_display_plugin"), (
        "请先完成 39.1 的 tool_display_plugin()"
    )
    lines = []
    agent = Agent(model=echo_reply)
    agent.ctx.plugin(plugins.echo_tool_plugin)
    agent.ctx.plugin(lambda ctx: plugins.tool_display_plugin(ctx, write=lines.append))

    agent.start()
    try:
        agent.send(QUESTION)
        await asyncio.wait_for(agent.wait_idle(), TIMEOUT)
        assert lines == [
            '[tool call] echo({"text": "hello"})',
            "[tool result] ECHO: HELLO",
        ], lines
        print(*lines, sep="\n")
        print("39.1 通过：显示插件按顺序收到了工具调用和结果")
    finally:
        await asyncio.wait_for(agent.close(), TIMEOUT)
        agent.ctx.dispose()


if __name__ == "__main__":
    asyncio.run(main())
