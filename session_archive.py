"""读取旧版会话归档，导出时另存为当前格式。"""

import json
from pathlib import Path

from practice.session import Session

CURRENT_VERSION = 2


def load_archive(path: Path) -> Session:
    archive = json.loads(path.read_text(encoding="utf-8"))
    version = archive["version"]
    if version == 1:
        events = [
            {"type": row["kind"], "data": row["payload"]}
            for row in archive["records"]
        ]
    elif version == CURRENT_VERSION:
        events = archive["events"]
    else:
        raise ValueError(f"不支持的归档版本 {version}")
    return Session(session_id=archive["session_id"], seed=events)


def write_archive(session: Session, path: Path) -> None:
    archive = {
        "version": CURRENT_VERSION,
        "session_id": session.id,
        "events": session.events,
    }
    with path.open("x", encoding="utf-8") as file:
        json.dump(archive, file, ensure_ascii=False, indent=2)
