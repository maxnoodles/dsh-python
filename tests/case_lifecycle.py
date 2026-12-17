import asyncio

from practice.agent import Agent
from practice.event_names import SESSION_FLUSH

FIRST_QUESTION = "2 乘 3 等于多少？"
SECOND_QUESTION = "写一份长文"
ABORT_REASON = "用户按下停止"
TIMEOUT = 2


async def main():
    second_request_started = asyncio.Event()
    release_second_request = asyncio.Event()
    observed: list[tuple] = []

    async def model(messages):
        last = messages[-1]
        if last["type"] == "tool_result":
            return {"type": "text", "text": f"结果是 {last['result']}"}
        if last["text"] == FIRST_QUESTION:
            return {
                "type": "tool_call",
                "call_id": "mul-1",
                "name": "multiply",
                "args": {"a": 2, "b": 3},
            }

        assert last["text"] == SECOND_QUESTION
        second_request_started.set()
        await release_second_request.wait()
        return {"type": "text", "text": "长文完成"}

    agent = Agent(model=model)
    ctx = agent.ctx
    ctx.on("agent/turn-start", lambda turn: observed.append(("turn-start", turn)))
    ctx.on("agent/turn-end", lambda turn, reason: observed.append(("turn-end", turn, reason)))
    ctx.on("agent/step-start", lambda turn, step: observed.append(("step-start", turn, step)))
    ctx.on("agent/step-end", lambda turn, step: observed.append(("step-end", turn, step)))
    ctx.on(SESSION_FLUSH, lambda session: observed.append(("flush",)))

    agent.start()
    try:
        agent.send(FIRST_QUESTION)
        await asyncio.wait_for(agent.wait_idle(), TIMEOUT)

        agent.send(SECOND_QUESTION)
        await asyncio.wait_for(second_request_started.wait(), TIMEOUT)
        agent.abort(ABORT_REASON)
        await asyncio.wait_for(agent.wait_idle(), TIMEOUT)
    finally:
        release_second_request.set()
        await asyncio.wait_for(agent.close(), TIMEOUT)

    first_start = ("turn-start", 1)
    first_end = ("turn-end", 1, {"kind": "completed"})
    second_start = ("turn-start", 2)
    second_end = ("turn-end", 2, {"kind": "aborted", "reason": ABORT_REASON})
    turns_and_flush = [event for event in observed if not event[0].startswith("step-")]
    assert turns_and_flush == [
        first_start,
        first_end,
        ("flush",),
        second_start,
        second_end,
        ("flush",),
    ], f"请核对 34.1 的 Turn 通知和 flush 顺序，实际收到 {turns_and_flush}"
    print("34.1 通过：Turn 1 completed，Turn 2 aborted，均先通知再 flush")

    assert observed == [
        first_start,
        ("step-start", 1, 1),
        ("step-end", 1, 1),
        ("step-start", 1, 2),
        ("step-end", 1, 2),
        first_end,
        ("flush",),
        second_start,
        ("step-start", 2, 1),
        ("step-end", 2, 1),
        second_end,
        ("flush",),
    ], f"请核对 34.2 的 Step 通知和编号，实际收到 {observed}"
    print("34.2 通过：Turn 1 有 Step 1、2，Turn 2 从 Step 1 重新编号")


if __name__ == "__main__":
    asyncio.run(main())
