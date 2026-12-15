"""一笔真实等待中的审批跨进程中断，从 JSONL 恢复。"""

import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


CALL_ID = "call-1"
EXIT_AFTER_REQUEST = 23
WORKER_FLAG = "DSH_APPROVAL_RECOVERY_WORKER"
LOG_NAME = "A.jsonl"
TARGET_NAME = "notes.txt"


def append(path, kind, data):
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps({"type": kind, "data": data}) + "\n")


def read_events(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def project(events):
    states = {}
    for event in events:
        kind, data = event["type"], event["data"]
        if kind == "approval/requested":
            states[data["call_id"]] = "pending"
        elif kind == "approval/resolved":
            states[data["call_id"]] = data["outcome"]
    return states


def recover(log):
    pending = [call_id for call_id, state in project(read_events(log)).items()
               if state == "pending"]
    for call_id in pending:
        append(log, "approval/resolved", {
            "session_id": "A", "call_id": call_id, "outcome": "cancelled",
            "reason": "interrupted",
        })
    return len(pending)


async def run_worker(directory):
    opened = asyncio.Event()
    reply = asyncio.get_running_loop().create_future()

    async def handle_write():
        append(directory / LOG_NAME, "approval/requested",
               {"session_id": "A", "call_id": CALL_ID})
        opened.set()
        if await reply:
            (directory / TARGET_NAME).write_text("approved\n", encoding="utf-8")

    waiting = asyncio.create_task(handle_write())
    await opened.wait()
    if waiting.done():
        await waiting
        raise RuntimeError("审批应仍在等待")
    os._exit(EXIT_AFTER_REQUEST)


def main():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        child = subprocess.run([sys.executable, str(Path(__file__).resolve())],
                               cwd=root, env={**os.environ, WORKER_FLAG: "1"},
                               timeout=5, check=False)
        if child.returncode != EXIT_AFTER_REQUEST:
            raise RuntimeError(f"工作进程异常退出：{child.returncode}")

        log = root / LOG_NAME
        print(f"工作进程中断：退出码 {child.returncode}")
        before = project(read_events(log))
        print(f"重启前读到：{before}")
        first = recover(log)
        print(f"第一次恢复：新增 {first} 条结论")
        second = recover(log)
        print(f"第二次恢复：新增 {second} 条结论")
        after = project(read_events(log))
        exists = (root / TARGET_NAME).exists()
        print(f"最后状态：{after}；文件存在：{exists}")
        assert before == {CALL_ID: "pending"}
        assert (first, second) == (1, 0)
        assert after == {CALL_ID: "cancelled"} and not exists


if __name__ == "__main__":
    if os.environ.get(WORKER_FLAG) == "1":
        asyncio.run(run_worker(Path.cwd()))
    else:
        main()
