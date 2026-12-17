"""56.1 计量实际存档读取、消息派生和分支耗时。"""

from statistics import median
from time import perf_counter

from practice.agent_host import AgentHost
from practice.event_names import USER_MESSAGE
from practice.model import echo_reply
from practice.session import Session
from practice.session_store import JsonlStore

BENCHMARK_SIZES = (300, 6000)
BENCHMARK_REPEATS = 5


def measured(job):
    elapsed = []
    for _ in range(BENCHMARK_REPEATS):
        start = perf_counter()
        result = job()
        elapsed.append((perf_counter() - start) * 1000)
    return median(elapsed), result


async def session_benchmark(root):
    store = JsonlStore(root)
    for count in BENCHMARK_SIZES:
        session_id = f"source-{count}"
        store.append(
            session_id,
            0,
            [
                {"type": USER_MESSAGE, "data": {"type": "user_text", "text": f"事件 {index}"}}
                for index in range(count)
            ],
        )
        read_ms, events = measured(lambda session_id=session_id: store.read(session_id))
        view_ms, _ = measured(lambda events=events: Session(seed=events).derive_message())

        def before(session_id=session_id):
            messages = Session(seed=store.read(session_id)).derive_message()
            return messages, store.read(session_id)

        def after(session_id=session_id):
            rows = store.read(session_id)
            return Session(seed=rows).derive_message(), rows

        before_ms, baseline = measured(before)
        after_ms, optimized = measured(after)
        host = AgentHost(store)
        fork_times = []
        for _ in range(BENCHMARK_REPEATS):
            start = perf_counter()
            branch = await host.fork(session_id, echo_reply)
            fork_times.append((perf_counter() - start) * 1000)
            branch_id = branch.agent.session.id
            await host.close(branch_id)
            assert store.read(branch_id) == optimized[1]
        assert baseline == optimized
        print(
            f"{count} 条：读取 {read_ms:.3f} ms，派生 {view_ms:.3f} ms，"
            f"分支 {median(fork_times):.3f} ms，重复读取 {before_ms:.3f} ms，"
            f"复用 {after_ms:.3f} ms，视图与归档一致"
        )
