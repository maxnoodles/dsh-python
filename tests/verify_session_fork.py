import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from practice.agent import Agent
from practice.model import echo_reply
from practice.session_jsonl import fork_session, load_session
from practice.tests.verify_session_restore import run_once


FIRST_MESSAGE = "echo hello"
BRANCH_MESSAGE = "从分支继续"
ORIGINAL_MESSAGE = "从原会话继续"


async def main(output_dir):
    first_agent = Agent(model=echo_reply)
    await run_once(first_agent, FIRST_MESSAGE, output_dir)

    original_path = output_dir / f"{first_agent.session.id}.jsonl"
    original = load_session(original_path)
    branch = fork_session(original, output_dir)
    branch_path = output_dir / f"{branch.id}.jsonl"

    assert branch.id != original.id
    shared_history = list(original.events)
    assert load_session(branch_path).events == shared_history
    print(f"刚分支：两份文件各 {len(shared_history)} 行")

    branch_agent = Agent(model=echo_reply, session=branch)
    await run_once(branch_agent, BRANCH_MESSAGE, output_dir)
    assert original.events == load_session(original_path).events == shared_history
    branch_events = load_session(branch_path).events
    assert branch_events == branch.events
    print(f"分支续跑：原会话 {len(shared_history)} 行，分支 {len(branch_events)} 行")

    original_agent = Agent(model=echo_reply, session=original)
    await run_once(original_agent, ORIGINAL_MESSAGE, output_dir)
    original_events = load_session(original_path).events

    assert original_events == original.events
    assert load_session(branch_path).events == branch_events
    prefix_length = len(shared_history)
    assert original_events[:prefix_length] == branch_events[:prefix_length] == shared_history
    assert original_events[prefix_length]["data"]["text"] == ORIGINAL_MESSAGE
    assert branch_events[prefix_length]["data"]["text"] == BRANCH_MESSAGE
    print(f"原会话也续跑：第 {prefix_length + 1} 行是各自的新消息")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        asyncio.run(main(Path(directory)))
