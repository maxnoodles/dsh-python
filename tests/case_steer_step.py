import asyncio

from practice.agent import Agent
from practice.deepseek_serialize import serialize_request

MODEL_NAME = "mock-steer"
QUESTION = "帮我解释 DSH 的 Session"
FOLLOW_UP = "用记账本举例"
FIRST_REPLY = "Session 保存会话事件。"
SECOND_REPLY = "Session 像记账本，每次发生的事都记一笔。"
TIMEOUT = 2


async def main():
    first_request_started = asyncio.Event()
    finish_first_reply = asyncio.Event()
    requests = []

    async def model(messages):
        request = serialize_request(MODEL_NAME, messages)
        requests.append(request["messages"])
        if len(requests) == 1:
            first_request_started.set()
            await finish_first_reply.wait()
            return {"type": "text", "text": FIRST_REPLY}
        return {"type": "text", "text": SECOND_REPLY}

    agent = Agent(model=model)
    agent.start()
    try:
        agent.send(QUESTION)
        await asyncio.wait_for(first_request_started.wait(), TIMEOUT)
        agent.steer(FOLLOW_UP)
        event_types = steer_event_types(agent.session)
        assert event_types == ["user/message", "step/start"], "第一步结束前，补充应留在队列里"

        finish_first_reply.set()
        await asyncio.wait_for(agent.wait_idle(), TIMEOUT)

        assert len(requests) == 2, f"同一轮应调用模型两次，实际调用了 {len(requests)} 次"
        assert requests[0] == [{"role": "user", "content": QUESTION}], "第一步只应收到原问题"
        assert requests[1] == [
            {"role": "user", "content": QUESTION},
            {"role": "assistant", "content": FIRST_REPLY},
            {"role": "user", "content": f'<steering source="user">{FOLLOW_UP}</steering>'},
        ], "第二步应依次收到原问题、第一步回复和带标记的补充"

        event_types = steer_event_types(agent.session)
        assert event_types == [
            "user/message",
            "step/start",
            "assistant/message",
            "steering/message",
            "step/start",
            "assistant/message",
        ], f"Session 事件顺序有误：{event_types}"
        print("31.2 通过：同一轮调用了两次模型")
        print("第二次请求最后一条", requests[1][-1]["content"])
    finally:
        finish_first_reply.set()
        await asyncio.wait_for(agent.close(), TIMEOUT)


def steer_event_types(session):
    return [
        event["type"]
        for event in session.events
        if event["type"]
        in {"user/message", "step/start", "assistant/message", "steering/message"}
    ]


if __name__ == "__main__":
    asyncio.run(main())
