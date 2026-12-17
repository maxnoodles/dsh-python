import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from practice.agent import Agent
from practice.session_jsonl import encode_event, load_session, session_jsonl_plugin

TIMEOUT = 2
FIRST_QUESTION = "2 乘 3 等于多少？"
FOLLOW_UP = "继续"
PREVIOUS_QUESTION = "上一次的问题"
PREVIOUS_REPLY = "上一次的回复"
PERSISTED_TURN = 7
BOUNDARY_TYPES = {"turn/start", "step/start", "step/end", "turn/end"}


async def run_once(agent, question, directory):
    agent.ctx.plugin(lambda ctx: session_jsonl_plugin(ctx, directory))
    agent.start()
    try:
        agent.send(question)
        await asyncio.wait_for(agent.wait_idle(), TIMEOUT)
    finally:
        await asyncio.wait_for(agent.close(), TIMEOUT)
        agent.ctx.dispose()


async def verify_boundaries(directory):
    async def model(messages):
        last = messages[-1]
        if last["type"] == "tool_result":
            return {"type": "text", "text": f"结果是 {last['result']}"}
        return {
            "type": "tool_call",
            "call_id": "mul-1",
            "name": "multiply",
            "args": {"a": 2, "b": 3},
        }

    agent = Agent(model=model)
    await run_once(agent, FIRST_QUESTION, directory)
    path = directory / f"{agent.session.id}.jsonl"
    restored = load_session(path)
    assert restored.events == agent.session.events
    events = restored.events
    actual = [
        (event["type"], event["data"].get("turn"), event["data"].get("step"))
        for event in events
        if event["type"] in BOUNDARY_TYPES
    ]
    assert actual == [
        ("turn/start", 1, None),
        ("step/start", 1, 1),
        ("step/end", 1, 1),
        ("step/start", 1, 2),
        ("step/end", 1, 2),
        ("turn/end", 1, None),
    ], f"请核对 35.1 的 Session 边界，实际读到 {actual}"
    assert events[-1]["data"]["reason"] == {"kind": "completed"}
    assert restored.derive_message() == [
        {"type": "user_text", "text": FIRST_QUESTION},
        {
            "type": "tool_call",
            "call_id": "mul-1",
            "name": "multiply",
            "args": {"a": 2, "b": 3},
        },
        {"type": "tool_result", "result": 6, "call_id": "mul-1"},
        {"type": "text", "text": "结果是 6"},
    ]
    print("35.1 通过：JSONL 保存了 Turn 1 和两对 Step 边界，模型历史包含调用和结果共 4 条消息")


async def verify_resume(directory, name, seed, expected_turn):
    async def model(messages):
        return {"type": "text", "text": "已续上"}

    path = directory / f"{name}.jsonl"
    path.write_text(encode_event(seed), encoding="utf-8")
    agent = Agent(model=model, session=load_session(path))
    await run_once(agent, FOLLOW_UP, directory)
    events = load_session(path).events
    assert events == agent.session.events and events[: len(seed)] == seed
    appended = events[len(seed) :]
    (turn_start,) = [event for event in appended if event["type"] == "turn/start"]
    assert turn_start["data"]["turn"] == expected_turn, (
        f"{name} 应续到 Turn {expected_turn}，实际是 {turn_start['data']['turn']}"
    )
    (step_start,) = [event for event in appended if event["type"] == "step/start"]
    assert step_start["data"] == {"turn": expected_turn, "step": 1}


async def main(directory):
    await verify_boundaries(directory)

    user_message = {
        "type": "user/message",
        "data": {"type": "user_text", "text": PREVIOUS_QUESTION},
    }
    assistant_message = {
        "type": "assistant/message",
        "data": {"type": "text", "text": PREVIOUS_REPLY},
    }
    numbered_history = [
        user_message,
        {
            "type": "turn/start",
            "data": {"turn": PERSISTED_TURN, "trigger": {"kind": "message"}},
        },
        {"type": "step/start", "data": {"turn": PERSISTED_TURN, "step": 1}},
        assistant_message,
        {"type": "step/end", "data": {"turn": PERSISTED_TURN, "step": 1}},
        {
            "type": "turn/end",
            "data": {"turn": PERSISTED_TURN, "reason": {"kind": "completed"}},
        },
    ]
    await verify_resume(directory, "numbered", numbered_history, PERSISTED_TURN + 1)
    print(
        f"35.2 通过：保存的 Turn {PERSISTED_TURN} 恢复后接 Turn {PERSISTED_TURN + 1}，Step 从 1 开始"
    )

    legacy_history = [
        user_message,
        {"type": "step/start", "data": {"step": 0}},
        assistant_message,
    ]
    await verify_resume(directory, "legacy", legacy_history, 2)
    print("旧版 JSONL 兼容通过：一条旧用户消息后接 Turn 2")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        asyncio.run(main(Path(directory)))
