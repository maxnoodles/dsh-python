import json

from practice.context import Context
from practice.event_names import (
    AGENT_REQUEST,
    AGENT_STEP_RESULT,
    AGENT_TURN_CONTINUATION,
    SESSION_EVENT,
    TEXT,
    TOOL_CALL,
    TOOL_RESULT,
    TOOLS_CHANGE,
    TOOLS_EXECUTE,
)

received_parts: list[str] = []


def show_part(part: str):
    print("打印部分回答:", part)


def save_part(part: str):
    print("保存部分回答:", part)
    received_parts.append(part)


def display_plugin(ctx: Context):
    ctx.on(TEXT, show_part)


def save_plugin(ctx: Context):
    ctx.on(TEXT, save_part)


def log_plugin(ctx: Context):
    async def log_execution(execution: dict, next_handler):
        print("准备执行", execution["name"])
        result = await next_handler()
        print("执行完成", execution["name"])
        return result

    ctx.on(TOOLS_EXECUTE, log_execution)


async def change_model(request, next_handler):
    request["model"] = "mock-b"
    return await next_handler()


async def log_request(request, next_handler):
    print("请求开始")
    result = await next_handler()
    print("请求结束")
    return result


def tool_cache_plugin(ctx):
    cache: dict = {}

    def reset_cache():
        nonlocal cache
        cache = {}

    async def use_cache(execution: dict, next_handler):
        # 工具表在 await 期间变化时，旧请求的结果只写回旧缓存。
        request_cache = cache
        key = (execution["name"], json.dumps(execution["args"], sort_keys=True))
        if key in request_cache:
            print("使用缓存", key)
            return request_cache[key]
        result = await next_handler()
        request_cache[key] = result
        return result

    ctx.on(TOOLS_CHANGE, reset_cache)
    ctx.on(TOOLS_EXECUTE, use_cache)


def stop_after_tool_plugin(ctx):
    async def stop_after_tool(execution: dict, next_handler):
        return False

    ctx.on(AGENT_TURN_CONTINUATION, stop_after_tool)


def echo(text: str):
    return f"ECHO: {text.upper()}"


def echo_tool_plugin(ctx: Context):
    ctx.tools.register(
        "echo",
        echo,
        schema={
            "description": "将给定的文本转为大写并回显。",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
        },
    )


def request_hint_plugin(ctx: Context):
    async def add_hint(request: dict, next_handler):
        hint = {"type": "user_text", "text": "请用一句话回答。"}
        request["messages"] = [hint, *request["messages"]]
        return await next_handler()

    ctx.on(AGENT_REQUEST, add_hint)


def normalize_multiply_args_plugin(ctx: Context):
    async def normalize(reply, next_handler):
        if reply["type"] == "tool_call" and reply["name"] == "multiply":
            args = reply["args"].copy()
            for name in ("a", "b"):
                if isinstance(args[name], str):
                    args[name] = int(args[name])
            reply["args"] = args

        return await next_handler()

    ctx.on(AGENT_STEP_RESULT, normalize)


def tool_display_plugin(ctx: Context, *, write=print):
    def show_tool_event(_session, event):
        data = event["data"]
        if event["type"] == TOOL_CALL:
            name = data["name"]
            args = json.dumps(data["args"], ensure_ascii=False)
            write(f"[tool call] {name}({args})")
        elif event["type"] == TOOL_RESULT:
            write(f"[tool result] {data['result']}")

    ctx.on(SESSION_EVENT, show_tool_event)
