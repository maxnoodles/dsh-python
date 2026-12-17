"""在现有 tools/execute 链上调度。保留原始模型顺序。"""

import asyncio
from copy import deepcopy
from itertools import groupby

from practice.event_names import ASSISTANT_MESSAGE, TOOL_CALL, TOOL_RESULT
from practice.tools import exceute_tool


def settle(session, start=0):
    """
    检查并补全没有执行结果的工具调用，保证会话历史的完整性。

    当 Agent 被取消、程序异常退出或工具执行被中断时，
    可能已经记录了 tool_call，却没有对应的 tool_result。

    遍历指定范围内的历史事件，找出这些未完成的工具调用，
    为它们补充一条错误结果，避免后续请求模型时消息不完整。
    """
    pending: dict[str, None] = {}
    for event in session.events[start:]:
        kind, data = event["type"], event["data"]
        if kind == ASSISTANT_MESSAGE and data["type"] == "tool_call":
            pending[data["call_id"]] = None
        if kind == TOOL_RESULT:
            pending.pop(data.get("call_id"), None)
    for key in pending:
        session.record_event(
            TOOL_RESULT,
            dict(
                type="tool_result",
                call_id=key,
                is_error=True,
                result="中断，执行结果未知，重试前先核对",
            ),
        )


async def execute_batch(ctx, session, calls):
    ids = [c.get("call_id") for c in calls]
    if (
        not ids
        or any(not isinstance(k, str) or not k.strip() for k in ids)
        or len(set(ids)) != len(ids)
    ):
        raise ValueError("整批调用需要非空且唯一的 call_id")
    start = len(session.events)
    limit = getattr(ctx, "limit", 3)
    if limit < 1:
        raise ValueError("并发上限必须大于零")
    slots = asyncio.Semaphore(limit)

    async def one(call):
        result = dict(type="tool_result", call_id=call["call_id"])
        async with slots:
            try:
                async with asyncio.timeout(getattr(ctx, "deadline", 30)):
                    result["result"] = await exceute_tool(ctx, call)
            except Exception as error:
                result.update(is_error=True, result=f"{type(error).__name__}: {error}")
        return result

    try:
        for c in calls:
            session.record_event(ASSISTANT_MESSAGE, deepcopy(c))
            session.record_event(TOOL_CALL, deepcopy(c))
        shared: set[str] = getattr(ctx, "parallel_reads", set())
        for parallel, group in groupby(calls, lambda c: c["name"] in shared):
            if parallel:
                tasks = [asyncio.create_task(one(c)) for c in group]
                try:
                    await asyncio.gather(*tasks)
                finally:
                    for task in tasks:
                        if task.done() and not task.cancelled() and task.exception() is None:
                            last = task.result()
                            session.record_event(TOOL_RESULT, last)
            else:
                for c in group:
                    last = await one(c)
                    session.record_event(TOOL_RESULT, last)
        return last["result"]
    finally:
        settle(session, start)
