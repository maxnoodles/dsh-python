import asyncio

from practice import plugins
from practice.context import Context
from practice.event_names import USER_MESSAGE
from practice.session import Session
from practice.turn import run_step

QUESTION = "解释什么是 Session。"
HINT = "请用一句话回答。"
REPLY = "Session 记录 Agent 的交互历史。"


async def main():
    ctx = Context()
    session = Session()
    session.record_event(USER_MESSAGE, {"type": "user_text", "text": QUESTION})
    order = []
    model_inputs = []

    async def observe_request(request, next_handler):
        order.append("plugin")
        return await next_handler()

    async def model(messages):
        order.append("model")
        model_inputs.append([message["text"] for message in messages])
        return {"type": "text", "text": REPLY}

    ctx.on("agent/request", observe_request)
    await run_step(ctx, session, model)
    assert order == ["plugin", "model"], f"36.1 应先运行插件，再调用模型，实际为 {order}"
    assert model_inputs[0] == [QUESTION]
    print("36.1 通过：plugin → model")

    assert hasattr(plugins, "request_hint_plugin"), "请先完成 36.2 的 request_hint_plugin()"
    ctx.plugin(plugins.request_hint_plugin)
    await run_step(ctx, session, model)
    assert model_inputs[1] == [HINT, QUESTION, REPLY], model_inputs[1]
    assert [message["text"] for message in session.derive_message()] == [
        QUESTION,
        REPLY,
        REPLY,
    ]
    print("36.2 通过：模型收到提示，Session 历史只记录实际交互")


if __name__ == "__main__":
    asyncio.run(main())
