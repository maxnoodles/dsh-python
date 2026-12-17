import asyncio

from practice import turn
from practice.agent import Agent
from practice.event_names import SESSION_FLUSH

TIMEOUT = 2
ABORT_REASON = "用户按下停止"
FIRST_QUESTION = "先写一份长文"
FOLLOW_UP = "改成一段话"
NEXT_QUESTION = "现在只给我一句摘要"
NEXT_REPLY = "这是一句摘要。"


async def verify_step():
    started = asyncio.Event()
    agent = Agent()

    async def model(messages):
        started.set()
        await asyncio.Event().wait()

    step_waiter = asyncio.create_task(
        agent.run_cancellable_step(agent.ctx, agent.session, model),
    )
    try:
        await asyncio.wait_for(started.wait(), TIMEOUT)
        agent.abort(ABORT_REASON)
        try:
            await asyncio.wait_for(step_waiter, TIMEOUT)
        except turn.StepAborted as error:
            assert str(error) == ABORT_REASON
        else:
            raise AssertionError("取消单步后应抛出 StepAborted")
        assert agent.current_step is None
        print("33.1 通过：当前 Step 已停止，取消原因传回调用方")
    finally:
        if not step_waiter.done():
            step_waiter.cancel()
        await asyncio.gather(step_waiter, return_exceptions=True)


async def verify_turn():
    first_request_started = asyncio.Event()
    release_first_request = asyncio.Event()
    requests = []
    flushed_event_types = []

    async def model(messages):
        requests.append(messages)
        if len(requests) == 1:
            first_request_started.set()
            await release_first_request.wait()
        return {"type": "text", "text": NEXT_REPLY}

    def record_flush(session):
        flushed_event_types.append(abort_events(session)[-1]["type"])

    agent = Agent(model=model)
    agent.ctx.on(SESSION_FLUSH, record_flush)
    agent.start()
    try:
        agent.abort()  # 空闲时无需处理。
        agent.send(FIRST_QUESTION)
        await asyncio.wait_for(first_request_started.wait(), TIMEOUT)
        assert agent.current_step is not None, "请接入 run_turn() 的 step_runner 参数"
        agent.steer(FOLLOW_UP)
        agent.send(NEXT_QUESTION)
        agent.abort(ABORT_REASON)
        await asyncio.wait_for(agent.wait_idle(), TIMEOUT)

        assert len(requests) == 2, "取消后应运行队列里的下一轮"
        assert requests[1][-1] == {"type": "user_text", "text": NEXT_QUESTION}
        events = abort_events(agent.session)
        assert [event["type"] for event in events] == [
            "user/message",
            "step/start",
            "steering/message",
            "turn/end",
            "user/message",
            "step/start",
            "assistant/message",
        ], "应先记录当前轮取消，再开始下一轮"
        reason = events[3]["data"]["reason"]
        assert reason == {"kind": "aborted", "reason": ABORT_REASON}
        assert flushed_event_types == ["turn/end", "assistant/message"]
        assert events[-1]["data"]["text"] == NEXT_REPLY
        print("33.2 通过：当前轮以 aborted 结束，队列里的下一轮照常完成")
        print("取消原因", reason["reason"])
    finally:
        release_first_request.set()
        await asyncio.wait_for(agent.close(), TIMEOUT)


def abort_events(session):
    return [
        event
        for event in session.events
        if event["type"]
        in {"user/message", "step/start", "steering/message", "assistant/message"}
        or (event["type"] == "turn/end" and event["data"]["reason"]["kind"] == "aborted")
    ]


async def main():
    assert callable(getattr(Agent, "abort", None)), "请先完成 33.1 的 Agent.abort()"
    await verify_step()
    await verify_turn()


if __name__ == "__main__":
    asyncio.run(main())
