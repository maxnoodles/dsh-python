import asyncio

from practice.agent import Agent
from practice.llm import ModelRegistry
from practice.model import collect_model_reply, echo_reply
from practice.plugins import (
    echo_tool_plugin,
    tool_cache_plugin,
    tool_display_plugin,
)

MODEL_NAME = "mock-echo"


async def main():
    models = ModelRegistry()
    models.register("multiply", collect_model_reply)
    models.register("mock-echo", echo_reply)
    agent = Agent(model=models.resolve(MODEL_NAME))
    ctx = agent.ctx
    ctx.plugin(tool_display_plugin)
    ctx.plugin(tool_cache_plugin)
    ctx.plugin(echo_tool_plugin)

    agent.start()
    print(f"Agent status: {agent.status}")

    agent.send("第一个任务")
    await agent.wait_idle()
    print(f"Agent status: {agent.status}")

    agent.send("echo hello")

    await agent.wait_idle()
    print(f"Agent status: {agent.status}")

    await agent.close()
    print(f"Agent status: {agent.status}")


if __name__ == "__main__":
    asyncio.run(main())
