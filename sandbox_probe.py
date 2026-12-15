import json
from pathlib import Path
import subprocess


def sandboxed_touch(root: Path, target: Path) -> subprocess.CompletedProcess[str]:
    allowed = json.dumps(str(root.resolve(strict=True)), ensure_ascii=False)
    profile = "\n".join(
        (
            "(version 1)",
            "(allow default)",
            "(deny network*)",
            "(deny file-write*)",
            f"(allow file-write* (subpath {allowed}))",
        )
    )
    return subprocess.run(
        ["/usr/bin/sandbox-exec", "-p", profile, "/usr/bin/touch", str(target)],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
