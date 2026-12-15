import asyncio
from pathlib import Path

from practice.agent import Agent
from practice.event_names import AGENT_TURN_END
from practice.model import echo_reply
from practice.plugins import echo_tool_plugin, tool_display_plugin
from practice.session_jsonl import load_session, session_jsonl_plugin

TIMEOUT = 2


async def observe_fanout(output_dir: Path, *, uninstall_display=False):
    agent = Agent(model=echo_reply)
    ctx = agent.ctx
    path = output_dir / f"{agent.session.id}.jsonl"
    displayed = []
    before_flush = []

    ctx.plugin(echo_tool_plugin)
    ctx.plugin(lambda ctx: session_jsonl_plugin(ctx, output_dir))
    display_scope = ctx.plugin(
        lambda ctx: tool_display_plugin(ctx, write=displayed.append)
    )

    def observe_turn_end(_turn, _reason):
        before_flush.append((len(displayed), path.exists()))

    ctx.on(AGENT_TURN_END, observe_turn_end)
    agent.start()
    try:
        agent.send("echo alpha")
        await asyncio.wait_for(agent.wait_idle(), TIMEOUT)
        if uninstall_display:
            display_scope.dispose()
            agent.send("echo beta")
            await asyncio.wait_for(agent.wait_idle(), TIMEOUT)
        saved = load_session(path)
        return before_flush[0], displayed, saved
    finally:
        await asyncio.wait_for(agent.close(), TIMEOUT)
        ctx.dispose()
