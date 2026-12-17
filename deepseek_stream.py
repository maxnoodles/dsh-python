import json
from collections.abc import AsyncIterable, AsyncIterator


def merge_fragment(calls, fragment):
    index = fragment["index"]
    if index not in calls:
        calls[index] = {"arguments": ""}
    call = calls[index]
    function = fragment.get("function") or {}

    if "id" in fragment:
        call["call_id"] = fragment["id"]
    if "name" in function:
        call["name"] = function["name"]

    call["arguments"] += function.get("arguments") or ""


async def translate_text(payloads: AsyncIterable[str]) -> AsyncIterator[dict]:
    calls: dict[int, dict] = {}
    async for payload in payloads:
        if payload == "[DONE]":
            if len(calls) > 1:
                raise ValueError("当前 run_step 每步只支持一次工具调用")

            for call in calls.values():
                yield {
                    "type": "tool_call",
                    "call_id": call["call_id"],
                    "name": call["name"],
                    "args": json.loads(call["arguments"] or "{}"),
                }
            return

        chunk = json.loads(payload)
        for choice in chunk.get("choices", []):
            delta = choice["delta"] or {}

            for fragment in delta.get("tool_calls") or []:
                merge_fragment(calls, fragment)

            content = delta.get("content")
            if isinstance(content, str) and content:
                yield {"type": "text_delta", "text": content}

    raise ValueError("流提前结束，缺少 [DONE] 标记")
