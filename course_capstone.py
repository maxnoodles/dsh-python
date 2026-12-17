import asyncio
from pathlib import Path

from practice.agent import Agent
from practice.model import echo_reply
from practice.plugins import echo_tool_plugin, tool_display_plugin
from practice.session import Session
from practice.session_jsonl import fork_session, load_session, session_jsonl_plugin

TIMEOUT = 2


async def run_round(session: Session, question: str, output_dir: Path, write):
    agent = Agent(model=echo_reply, session=session)
    ctx = agent.ctx
    ctx.plugin(echo_tool_plugin)
    ctx.plugin(lambda ctx: tool_display_plugin(ctx, write=write))
    ctx.plugin(lambda ctx: session_jsonl_plugin(ctx, output_dir))
    agent.start()
    try:
        agent.send(question)
        await asyncio.wait_for(agent.wait_idle(), TIMEOUT)
    finally:
        await asyncio.wait_for(agent.close(), TIMEOUT)
        ctx.dispose()


async def run_capstone(output_dir: Path):
    displayed: list[str] = []
    original = Session()
    original_path = output_dir / f"{original.id}.jsonl"
    await run_round(original, "echo alpha", output_dir, displayed.append)
    original_prefix = load_session(original_path)

    resumed = load_session(original_path)
    await run_round(resumed, "echo beta", output_dir, displayed.append)

    branch = fork_session(original_prefix, output_dir)
    await run_round(branch, "echo gamma", output_dir, displayed.append)
    branch_path = output_dir / f"{branch.id}.jsonl"

    return (
        original_prefix,
        load_session(original_path),
        load_session(branch_path),
        displayed,
    )


if __name__ == "__main__":
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as directory:
        prefix, original, branch, displayed = asyncio.run(run_capstone(Path(directory)))
        print(*displayed, sep="\n")
        print("恢复使用原 ID：", original.id == prefix.id)
        print("分支使用新 ID：", branch.id != prefix.id)
