import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from practice.agent import Agent
from practice.model import echo_reply
from practice.plugins import echo_tool_plugin
from practice.session_jsonl import load_session, session_jsonl_plugin


FIRST_MESSAGE = "echo hello"
SECOND_MESSAGE = "你好"


async def run_once(agent, message, output_dir):
    def setup_jsonl(ctx):
        session_jsonl_plugin(ctx, output_dir)

    agent.ctx.plugin(setup_jsonl)
    agent.ctx.plugin(echo_tool_plugin)
    agent.start()
    try:
        agent.send(message)
        await agent.wait_idle()
    finally:
        await agent.close()
        agent.ctx.dispose()


async def main(output_dir):
    first_agent = Agent(model=echo_reply)
    await run_once(first_agent, FIRST_MESSAGE, output_dir)

    path = output_dir / f"{first_agent.session.id}.jsonl"
    before = first_agent.session.derive_message()
    restored = load_session(path)

    assert restored.id == first_agent.session.id
    original_events = first_agent.session.events
    assert restored.events == original_events
    assert restored.derive_message() == before
    print("恢复", len(restored.events), "条事件")
    print("恢复后的模型消息类型", [message["type"] for message in before])

    seen_messages = []

    async def inspect_model(messages):
        seen_messages.extend(messages)
        return await echo_reply(messages)

    second_agent = Agent(model=inspect_model, session=restored)
    await run_once(second_agent, SECOND_MESSAGE, output_dir)

    assert seen_messages == before + [
        {"type": "user_text", "text": SECOND_MESSAGE}
    ]

    saved_again = load_session(path)
    assert saved_again.events[:len(original_events)] == original_events
    assert saved_again.events[len(original_events)] == {
        "type": "user/message", "data": {"type": "user_text", "text": SECOND_MESSAGE},
    }
    assert saved_again.events == second_agent.session.events
    assert list(output_dir.glob("*.jsonl")) == [path]

    print("续跑时模型收到", len(seen_messages), "条消息")
    print("原文件现在有", len(saved_again.events), "行")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        asyncio.run(main(Path(directory)))
