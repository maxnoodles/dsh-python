import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from practice.agent import Agent
from practice.model import echo_reply
from practice.plugins import echo_tool_plugin
from practice.session_jsonl import session_jsonl_plugin


OUTPUT_NAME = "session.jsonl"
FIRST_MESSAGE = "echo hello"
SECOND_MESSAGE = "你好"
THIRD_MESSAGE = "echo again"


def read_events(path):
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
    ]


async def main(output_dir):
    agent = Agent(model=echo_reply)
    path = output_dir / f"{agent.session.id}.jsonl"
    agent.ctx.plugin(echo_tool_plugin)

    def setup_jsonl(ctx):
        session_jsonl_plugin(ctx, output_dir)

    scope = agent.ctx.plugin(setup_jsonl)
    agent.start()
    try:
        agent.send(FIRST_MESSAGE)
        await agent.wait_idle()
        first_events = read_events(path)
        assert first_events == agent.session.events
        assert agent.session.derive_message()[-1]["text"] == "ECHO: HELLO"
        print("第一轮后", len(first_events), "行")

        agent.send(SECOND_MESSAGE)
        await agent.wait_idle()
        saved = read_events(path)
        assert saved == agent.session.events
        assert saved[:len(first_events)] == first_events
        assert saved[len(first_events)] == {
            "type": "user/message", "data": {"type": "user_text", "text": SECOND_MESSAGE},
        }
        print("第二轮后", len(saved), "行")

        scope.dispose()
        agent.send(THIRD_MESSAGE)
        await agent.wait_idle()
        assert agent.session.events[:len(saved)] == saved
        assert agent.session.derive_message()[-1]["text"] == "ECHO: AGAIN"
        assert read_events(path) == saved
        print("卸载后", len(agent.session.events), "条内存事件，", len(saved), "行文件")
    finally:
        await agent.close()
        agent.ctx.dispose()


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        asyncio.run(main(Path(directory)))
