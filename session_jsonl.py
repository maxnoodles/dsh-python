import json
from collections import defaultdict
from pathlib import Path

from practice.context import Context
from practice.event_names import SESSION_EVENT, SESSION_FLUSH
from practice.session import Session


def session_jsonl_plugin(ctx: Context, output_dir: Path):
    buffers = defaultdict(list)

    def collect(session, event: dict):
        buffers[session].append(event)

    def flush(session):
        pending = buffers.get(session)
        if not pending:
            return

        lines = encode_event(pending)
        path = output_dir / f"{session.id}.jsonl"
        with path.open("a", encoding="utf-8") as file:
            file.write(lines)
        pending.clear()

    ctx.on(SESSION_EVENT, collect)
    ctx.on(SESSION_FLUSH, flush)


def load_session(path: Path) -> Session:
    with path.open("r", encoding="utf-8") as file:
        events = [json.loads(line) for line in file]
    return Session(session_id=path.stem, seed=events)


def encode_event(events: list[dict]) -> str:
    return "".join(
        json.dumps(event, ensure_ascii=False) + "\n"
        for event in events
    )


def fork_session(source: Session, output_dir: Path) -> Session:
    branch = Session(seed=source.events)
    path = output_dir / f"{branch.id}.jsonl"
    lines = encode_event(branch.events)
    with path.open("x", encoding="utf-8") as file:
        file.write(lines)    
    return branch
