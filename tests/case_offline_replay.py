"""53.1 录制和回放整个模型边界，工具仍按原入口执行。"""

from practice.agent_host import AgentHost
from practice.offline_replay import Recorder, Replay
from practice.session_store import JsonlStore
from practice.tests.reference_support import echo_with_id, run_message


async def replay_flow(root):
    async def perform(folder, model, transform):
        def install(ctx):
            def echo(text):
                return transform(text)

            ctx.tools.register("echo", echo)

        store = JsonlStore(folder)
        host = AgentHost(store, (install,))
        host.create("A", model)
        try:
            await run_message(host, "A", "echo hello")
        finally:
            await host.close("A")
        return store.read("A")

    recorder = Recorder(echo_with_id)
    original = await perform(root / "record", recorder, str.upper)
    tape = root / "model-recording.json"
    recorder.save(tape)

    replay = Replay(tape)
    repeated = await perform(root / "replay", replay, str.upper)
    replay.check_complete()
    assert repeated == original
    print("离线回放请求和实际 Session 轨迹一致")

    altered = Replay(tape)
    changed = await perform(root / "changed", altered, str.lower)
    assert altered.differences and changed != original
    print(altered.differences[0])
