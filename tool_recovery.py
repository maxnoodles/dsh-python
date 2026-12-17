"""把执行意图、外部提交、会话回执分到三个明确的时间点。"""


async def record_intent(session, writer, operation_id, content):
    """先落盘意图，确保新进程知道应该去查询哪个外部操作。"""
    session.record_event("effect/intent", {"id": operation_id, "content": content})
    await writer.flush()


async def execute_effect(
    session, writer, provider, operation_id, content, *, after_commit=None
):
    await record_intent(session, writer, operation_id, content)
    result = provider.apply(operation_id, content)
    # 外部处理已完成，会话还没保存回执。测试在这里注入中断。
    if after_commit is not None:
        after_commit()
    session.record_event("effect/receipt", {"id": operation_id, "content": result})
    await writer.flush()
    return result


async def recover_effects(session, writer, provider):
    """先筛出缺回执的操作，再向服务查证。恢复操作只读外部服务。"""
    intents = {}
    for event in session.events:
        data = event["data"]
        if event["type"] == "effect/intent":
            intents[data["id"]] = data["content"]
        elif event["type"] in {"effect/receipt", "effect/recovered"}:
            intents.pop(data["id"], None)

    outcomes = {}
    for operation_id, expected in intents.items():
        saved = provider.proof(operation_id)
        # 缺少可靠证据时保留未知，让宿主决定是否需要进一步核对。
        outcome = "confirmed" if saved == expected else "unknown"
        session.record_event("effect/recovered", {"id": operation_id, "outcome": outcome})
        outcomes[operation_id] = outcome
    await writer.flush()
    return outcomes
