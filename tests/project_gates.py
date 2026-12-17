"""让文档里的事件名和实际项目检查可独立运行。"""

import re
import subprocess
import sys
from pathlib import Path

from practice.event_names import AGENT_REQUEST

GUIDE = Path(__file__).parent / "fixtures" / "advanced_events.md"
TIMEOUT = 20
PROJECT = Path(__file__).resolve().parents[2]

GATES = (
    ("普通 Echo", ("-m", "practice.tests.case_echo_roundtrip")),
    ("审批取消", ("-m", "practice.tests.case_advanced", "45.2")),
    ("旧会话恢复", ("-m", "practice.tests.case_session_restore")),
    ("离线回放", ("-m", "practice.tests.case_advanced_reference", "53.1")),
)


def check_event_docs(path=GUIDE):
    text = path.read_text(encoding="utf-8")
    mentioned = re.findall(r"<!-- course-event:`([^`]+)` -->", text)
    if mentioned != [AGENT_REQUEST]:
        raise ValueError(f"文档为 {mentioned}，项目事件为 {AGENT_REQUEST}")


def run_gates(entries=GATES):
    statuses = {}
    for label, command in entries:
        try:
            result = subprocess.run(
                [sys.executable, "-B", *command],
                cwd=PROJECT,
                capture_output=True,
                text=True,
                timeout=TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            print(f"{label}：{TIMEOUT} 秒内未完成")
            statuses[label] = 1
            continue
        statuses[label] = result.returncode
        print(f"{label}：退出码 {result.returncode}")
        if result.returncode:
            lines = (result.stderr or result.stdout).strip().splitlines()
            if lines:
                print(lines[-1])
    return statuses


def exit_code(statuses):
    return int(any(statuses.values()))
