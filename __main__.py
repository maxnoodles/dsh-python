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
    # agent = Agent(model=collect_model_reply)
    # agent = Agent(model=echo_reply)
    agent = Agent(model=models.resolve(MODEL_NAME))
    ctx = agent.ctx
    ctx.plugin(tool_display_plugin)
    ctx.plugin(tool_cache_plugin)
    ctx.plugin(echo_tool_plugin)
    # from practice.plugins import stop_after_tool_plugin
    # ctx.plugin(stop_after_tool_plugin)

    # from practice.event_names import TEXT
    # from practice.plugins import display_plugin, save_plugin
    # ctx.plugin(display_plugin)
    # ctx.plugin(save_plugin)
    # await ctx.parallel(TEXT, ["一条历史消息"])
    # # 最后清理整个 Context
    # ctx.dispose()

    # from practice.event_names import REQUEST
    # from practice.model import call_model
    # from practice.plugins import change_model, log_plugin
    # request = {"model": "mock-a"}
    # ctx.on(REQUEST, change_model)
    # ctx.on(REQUEST, log_request)

    # async def fallback(request):
    #     return await call_model(request)

    # reply = await ctx.waterfall(REQUEST, request, fallback)
    # print("回复：", reply)
    # ctx.dispose()

    agent.start()
    print(f"Agent status: {agent.status}")

    agent.send("第一个任务")
    await asyncio.sleep(0.1)
    print(f"Agent status: {agent.status}")

    agent.send("echo hello")
    await asyncio.sleep(0.1)

    await agent.wait_idle()
    print(f"Agent status: {agent.status}")

    await agent.close()
    print(f"Agent status: {agent.status}")


if __name__ == "__main__":
    asyncio.run(main())
