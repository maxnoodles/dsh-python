import subprocess
import sys

CHECKS = [("回放", 0), ("文档", 7), ("存档", 0)]

# ---
def run_checks(checks):
    results = {}
    for name, code in checks:
        command = [sys.executable, "-c", f"raise SystemExit({code})"]
        process = subprocess.run(command, check=False)
        results[name] = process.returncode
        print(name, process.returncode)
    return results

# ---
def report(results):
    failed = [name for name, code in results.items() if code != 0]
    print("失败项", failed)
    return 1 if failed else 0

status = report(run_checks(CHECKS))
print("汇总", status)
