import asyncio

from practice.agent import Agent
from practice.model import echo_reply
from practice.plugins import echo_tool_plugin, tool_display_plugin


def route_line(agent: Agent, line: str) -> bool:
    text = line.strip()
    if not text:
        return False
    if agent.status == "running":
        agent.steer(text)
    else:
        agent.send(text)
    return True


async def read_chat(agent: Agent, read_lint=input):
    agent.start()
    try:
        while True:
            try:
                line = await asyncio.to_thread(read_lint)
            except EOFError:
                break
            route_line(agent, line)
        await agent.wait_idle()
    finally:
        await agent.close()


async def main():
    agent = Agent(model=echo_reply)
    agent.ctx.plugin(echo_tool_plugin)
    agent.ctx.plugin(tool_display_plugin)
    print("Echo 已就绪。输入 echo hello 试试看，Ctrl+D 退出。")
    try:
        await read_chat(agent)
    finally:
        agent.ctx.dispose()


if __name__ == "__main__":
    asyncio.run(main())
