import json
from collections.abc import Callable
from copy import deepcopy
from uuid import uuid4

from practice.event_names import (
    ASSISTANT_MESSAGE,
    CONTEXT_MESSAGE,
    STEERING_MESSAGE,
    TOOL_RESULT,
    USER_MESSAGE,
)

MESSAGE_EVENTS = {USER_MESSAGE, ASSISTANT_MESSAGE, TOOL_RESULT}


class Session:
    def __init__(self, *, session_id: str | None = None, seed: list[dict] | None = None):
        self.events = list(seed) if seed is not None else []
        self.on_event_recorded: Callable[[dict], None] | None = None
        self.id = session_id or uuid4().hex

    def record_event(self, event_type: str, data: dict):
        event = {"type": event_type, "data": data}
        self.events.append(event)
        if self.on_event_recorded is not None:
            self.on_event_recorded(event)

    def derive_message(self) -> list[dict]:
        messages = []
        for event in self.events:
            event_type = event["type"]
            data = event["data"]
            if event_type == CONTEXT_MESSAGE:
                text = data["text"]
                source = json.dumps(data["source"], ensure_ascii=False)
                messages.append(
                    {
                        "type": "user_text",
                        "text": f"<context source={source}>{text}</context>",
                    }
                )
            if event_type == STEERING_MESSAGE:
                text = data["text"]
                messages.append(
                    {
                        "type": "user_text",
                        "text": f'<steering source="user">{text}</steering>',
                    }
                )
            elif event_type in MESSAGE_EVENTS:
                messages.append(deepcopy(data))
        return messages
