import json


def serialize_messages(messages: list[dict]) -> list[dict]:
    wire = []

    for message in messages:
        match message["type"]:
            case "user_text":
                wire.append({"role": "user", "content": message["text"]})

            case "tool_call":
                call = {
                    "id": message["call_id"],
                    "type": "function",
                    "function": {
                        "name": message["name"],
                        "arguments": json.dumps(message["args"], ensure_ascii=False),
                    },
                }
                if wire and "tool_calls" in wire[-1]:
                    wire[-1]["tool_calls"].append(call)
                    continue
                wire.append(
                    {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [call],
                    }
                )

            case "tool_result":
                wire.append(
                    {
                        "role": "tool",
                        "tool_call_id": message["call_id"],
                        "content": str(message["result"]),
                    }
                )

            case "text":
                wire.append({"role": "assistant", "content": message["text"]})

            case _:
                raise ValueError(f"Unknown message type: {message['type']}")

    return wire


def serialize_request(
    model: str,
    messages: list[dict],
    *,
    system: str | None = None,
    tools: list[dict] | None = None,
) -> dict:
    wire = serialize_messages(messages)
    if system is not None:
        wire.insert(0, {"role": "system", "content": system})
    body = {
        "model": model,
        "messages": wire,
        "stream": True,
        "stream_options": {
            "include_usage": True,
        },
    }
    if tools:
        body["tools"] = [serialize_tool(tool) for tool in tools]
    return body


def serialize_tool(tool: dict) -> dict:
    function = {
        "name": tool["name"],
        "description": tool["description"],
        "parameters": tool["parameters"],
    }
    if "strict" in tool:
        function["strict"] = tool["strict"]
    return {"type": "function", "function": function}
