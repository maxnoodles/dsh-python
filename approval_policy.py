from dataclasses import dataclass
from enum import StrEnum


class Decision(StrEnum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


@dataclass(frozen=True)
class ToolAction:
    session_id: str
    call_id: str
    operation: str
    path: str


def decide(action: ToolAction, *, writable: bool) -> Decision:
    if action.operation == "read":
        return Decision.ALLOW
    elif action.operation == "write" and writable:
        return Decision.ASK
    else:
        return Decision.DENY
