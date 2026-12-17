"""Run each integration scenario with its own event loop or interpreter."""

import subprocess
import sys
from pathlib import Path

import pytest

from practice.tests import case_advanced, case_advanced_reference, case_course


@pytest.mark.parametrize("lesson", case_course.CHECKS)
def test_loop(lesson):
    case_course.main(lesson)


@pytest.mark.parametrize("check", case_advanced.CHECKS.values(), ids=case_advanced.CHECKS)
def test_policy(check):
    check()


@pytest.mark.parametrize("lesson", case_advanced_reference.LESSONS)
def test_persistence(lesson):
    case_advanced_reference.main(lesson)


@pytest.mark.parametrize(
    "module",
    [
        "47_2_project",
        "abort",
        "agent_request",
        "deepseek_request",
        "deepseek_stream",
        "echo_lifecycle",
        "echo_roundtrip",
        "inject",
        "lifecycle",
        "live_tools",
        "session_fork",
        "session_restore",
        "sse_bytes",
        "steer_step",
        "step_result",
        "stream_adapter",
        "tool_call_log",
        "tool_declarations",
        "tool_history",
        "tool_stream",
        "turn_history",
    ],
)
def test_script(module):
    subprocess.run(
        [sys.executable, "-m", f"practice.tests.case_{module}"],
        cwd=Path(__file__).resolve().parents[2],
        check=True,
        timeout=30,
    )


def test_capstone():
    output = case_course.run_module("practice.course_capstone")
    assert "恢复使用原 ID： True" in output and "分支使用新 ID： True" in output
