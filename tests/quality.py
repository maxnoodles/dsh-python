"""Run from any directory with the development environment's Python."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "coverage.json"
ENV = {
    **os.environ,
    "COVERAGE_RCFILE": str(ROOT / "pyproject.toml"),
    "COVERAGE_FILE": str(ROOT / ".coverage"),
}


def run(*args, cwd=ROOT):
    print("+", *args, flush=True)
    subprocess.run([sys.executable, "-m", *args], cwd=cwd, env=ENV, check=True, timeout=180)


def check_repository():
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT, text=True).split(
        "\0"
    )
    ignored = subprocess.check_output(
        ["git", "ls-files", "-ci", "--exclude-standard"], cwd=ROOT, text=True
    )
    if ignored:
        raise SystemExit(f"存在已被忽略但仍在跟踪的文件 {ignored}")
    private = re.compile(
        rb"/(?:Users|home)/[^/\s]+/|-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----|(?:ghp_|sk-)[A-Za-z0-9_-]{24,}"
    )
    for name in filter(None, tracked):
        path = ROOT / name
        if path.is_symlink() or private.search(path.read_bytes()):
            raise SystemExit(f"请检查符号链接、个人路径或凭据 {name}")
    print("仓库文件检查通过", flush=True)


def check_coverage():
    files = json.loads(REPORT.read_text())["files"]
    expected = {str(p.relative_to(ROOT.parent)) for p in ROOT.glob("*.py")}
    if missing := expected - files.keys():
        raise SystemExit(f"未计入覆盖率的源码文件 {sorted(missing)}")
    functions = 0
    for path, report in files.items():
        if report["missing_lines"] or report["missing_branches"]:
            raise SystemExit(f"{path} 存在未覆盖的行或分支")
        for name, region in report["functions"].items():
            if name and region["summary"]["num_statements"]:
                functions += 1
                if not region["executed_lines"]:
                    raise SystemExit(f"{path} 未调用 {name}")
    print(f"{len(files)} 个源码文件，{functions} 个有可执行语句的函数，逐文件覆盖率 100%")


if __name__ == "__main__":
    if ROOT.name != "practice":
        raise SystemExit("请把仓库目录命名为 practice")
    check_repository()
    run("pip", "check")
    run("ruff", "check", ".")
    run("ruff", "format", "--check", ".")
    run("mypy", ".")
    run("coverage", "erase")
    run("coverage", "run", "-m", "pytest", "practice/tests", "-q", cwd=ROOT.parent)
    run("coverage", "report", cwd=ROOT.parent)
    run("coverage", "json", "-o", str(REPORT), cwd=ROOT.parent)
    check_coverage()
