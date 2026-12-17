import asyncio

TOOL_NAME = "multiply"
CHUNK_DELAY_SECONDS = 0.5
REPEAT_TOOL_CALL = False


async def fake_model_stream(msgs: list[dict]):
    await asyncio.sleep(0.1)
    last_msg = msgs[-1]

    call = {
        "type": "tool_call",
        "call_id": f"multiply-{len(msgs)}",
        "name": TOOL_NAME,
        "args": {"a": 2, "b": 3},
    }
    match last_msg["type"]:
        case "user_text":
            await asyncio.sleep(CHUNK_DELAY_SECONDS)
            yield call
        case "tool_result":
            if REPEAT_TOOL_CALL:
                yield call
                return
            parts = [
                "计算结果",
                "是",
                str(last_msg["result"]),
            ]
            for part in parts:
                await asyncio.sleep(CHUNK_DELAY_SECONDS)
                yield {"type": "text_delta", "text": part}
        case _:
            raise ValueError(f"Unknown last message type: {last_msg['type']}")


async def collect_model_reply(msgs: list[dict], *, stream_model=fake_model_stream):
    text = ""
    tool_call = None

    async for chunk in stream_model(msgs):
        match chunk["type"]:
            case "text_delta":
                text += chunk["text"]
            case "tool_call":
                tool_call = chunk
            case _:
                raise ValueError(f"Unknown chunk type: {chunk['type']}")
    if tool_call is not None:
        return tool_call

    print()

    return {"type": "text", "text": text}


async def explain_tool_failure(messages: list[dict]) -> dict:
    latest = messages[-1]
    if latest["type"] == "tool_result" and latest.get("is_error"):
        return {"type": "text", "text": f"工具失败，原因是 {latest['result']}"}
    return {
        "type": "tool_call",
        "name": "missing",
        "args": {},
        "call_id": "call_missing_1",
    }


async def call_model(request):
    print("调用模型：", request["model"])
    return {"type": "text", "text": "模拟回复"}


async def echo_reply(messages: list[dict]) -> dict:
    last = messages[-1]
    if last["type"] == "tool_result":
        return {"type": "text", "text": last["result"]}

    text = last["text"]
    if text.startswith("echo "):
        return {
            "type": "tool_call",
            "name": "echo",
            "call_id": f"echo-{len(messages)}",
            "args": {"text": text.removeprefix("echo ")},
        }
    return {"type": "text", "text": f"你说的是：{text}"}
