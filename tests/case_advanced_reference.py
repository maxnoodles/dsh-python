"""按课程节号加载并运行验收场景。"""

import asyncio
import sys
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory

DEFAULT_LESSON = "47.2"
TIMEOUT = 40
LESSONS = {
    "47.2": ("case_approval_recovery", "approval_recovery"),
    "48.1": ("case_tool_contract", "tool_arguments"),
    "48.2": ("case_tool_contract", "request_isolation"),
    "49.1": ("case_session_stores", "jsonl_store"),
    "49.2": ("case_session_stores", "sqlite_store"),
    "50.1": ("case_flush_and_archive", "coordinated_flush"),
    "50.2": ("case_flush_and_archive", "archive_migration"),
    "51.1": ("case_agent_lifecycle", "agent_lifecycle"),
    "51.2": ("case_agent_lifecycle", "session_routing"),
    "52.1": ("case_compaction", "compact_request"),
    "52.2": ("case_compaction", "compaction_restore"),
    "53.1": ("case_offline_replay", "replay_flow"),
    "53.2": ("case_approval_effects", "approval_effects"),
    "54.1": ("case_sandbox_flow", "sandbox_flow"),
    "54.2": ("case_tool_recovery", "tool_outcome"),
    "55.1": ("case_project_gates", "docs_sync"),
    "55.2": ("case_project_gates", "aggregate_gates"),
    "56.1": ("case_session_benchmark", "session_benchmark"),
    "56.2": ("case_integrated_reference", "capstone"),
}


def main(lesson=DEFAULT_LESSON):
    if lesson != "all" and lesson not in LESSONS:
        raise SystemExit("可运行 47.2 到 56.2，或 all")
    ids = LESSONS if lesson == "all" else [lesson]
    for lesson_id in ids:
        print(f"\n[{lesson_id}] 课程验收", flush=True)
        module_name, function_name = LESSONS[lesson_id]
        module = import_module(f"practice.tests.{module_name}")
        verify = getattr(module, function_name)
        # 每次运行都用自己的存档目录，便于单独复跑并避免互相污染。
        with TemporaryDirectory() as directory:
            scenario = verify(Path(directory).resolve())
            asyncio.run(asyncio.wait_for(scenario, TIMEOUT))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_LESSON)
