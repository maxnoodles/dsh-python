"""48.1–48.2 验证工具失败与历史快照的真实调用路径。"""

from practice.event_names import TOOL_RESULT

ECHO_PARAMETERS = {
    "type": "object",
    "properties": {"text": {"type": "string"}},
    "required": ["text"],
}


async def tool_arguments(_root):
    from practice.context import Context
    from practice.session import Session
    from practice.turn import run_turn

    executions = []

    # 允许 Python 接收空参数，这样漏掉 schema 校验时验收一定会发现。
    def echo(text=""):
        executions.append(text)
        return text.upper()

    async def model(messages):
        last = messages[-1]
        if last["type"] != "tool_result":
            args, call_id = {}, "c1"
        elif last["call_id"] == "c1":
            args, call_id = {"text": "hello"}, "c2"
        else:
            return {"type": "text", "text": last["result"]}
        return {"type": "tool_call", "name": "echo", "args": args, "call_id": call_id}

    ctx = Context()
    session = Session()
    try:
        ctx.tools.register("echo", echo, schema={"parameters": ECHO_PARAMETERS})
        answer = await run_turn(ctx, "echo hello", session, model)
    finally:
        ctx.dispose()

    results = [event["data"] for event in session.events if event["type"] == TOOL_RESULT]
    assert len(results) == 2, results
    first, second = results
    assert first["call_id"] == "c1" and first.get("is_error"), (
        f"c1 应返回校验错误，实际为 {first}"
    )
    assert "text" in first["result"], f"c1 的错误应指出缺少 text，实际为 {first}"
    assert second["call_id"] == "c2" and not second.get("is_error"), second
    assert second["result"] == answer == "HELLO", (second, answer)
    assert executions == ["hello"], f"处理器应只收到一次 hello，实际为 {executions}"
    print("c1 缺少参数，返回错误；c2 返回 HELLO；处理器执行一次")


async def request_isolation(root):
    from practice.agent_host import AgentHost
    from practice.event_names import AGENT_REQUEST
    from practice.plugins import echo_tool_plugin
    from practice.session_store import JsonlStore
    from practice.tests.reference_support import echo_with_id, run_message

    store = JsonlStore(root)
    host = AgentHost(store, (echo_tool_plugin,))
    host.create("A", echo_with_id)
    await run_message(host, "A", "echo hello")
    await host.close("A")
    before = store.read("A")
    observed = []

    async def inspect(messages):
        last_call = next(message for message in messages if message["type"] == "tool_call")
        observed.append(last_call["args"]["text"])
        return {"type": "text", "text": "收到"}

    handle = await host.resume("A", inspect)

    async def edit_request(request, next_handler):
        last_call = next(
            message for message in request["messages"] if message["type"] == "tool_call"
        )
        last_call["args"]["text"] = "HELLO"
        return await next_handler()

    handle.agent.ctx.on(AGENT_REQUEST, edit_request)
    try:
        await run_message(host, "A", "下一步")
    finally:
        await host.close("A")
    assert observed == ["HELLO"]
    assert store.read("A")[: len(before)] == before
    print("模型收到 HELLO，历史仍为 hello")
