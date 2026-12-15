"""用已保存的摘要和近期消息构造模型请求。"""

import json

from practice.context import Context
from practice.event_names import (
    AGENT_REQUEST,
    ASSISTANT_MESSAGE,
    CONTEXT_MESSAGE,
    STEERING_MESSAGE,
    TOOL_RESULT,
)
from practice.session import MESSAGE_EVENTS, Session


SUMMARY = "compaction/summary"
VISIBLE_EVENTS = MESSAGE_EVENTS | {CONTEXT_MESSAGE, STEERING_MESSAGE}


def safe_cuts(events):
    """返回可以整段替换的前缀长度。这里只扫描模型会读到的工具调用。"""
    waiting = set()
    cuts = [0]
    for index, event in enumerate(events, start=1):
        kind, data = event["type"], event["data"]
        call_id = data.get("call_id")
        if call_id and kind == ASSISTANT_MESSAGE and data["type"] == "tool_call":
            if call_id in waiting:
                raise ValueError(f"重复的未完成工具调用 {call_id}")
            waiting.add(call_id)

        elif call_id and kind == TOOL_RESULT:
            if call_id not in waiting:
                raise ValueError(f"未找到工具结果的调用 {call_id}")
            waiting.remove(call_id)

        if not waiting:
            cuts.append(index)
    return cuts


def latest_summary(events):
    return next(
        (event["data"] for event in reversed(events) if event["type"] == SUMMARY), None
    )


def summary_message(text):
    return {"type": "user_text", "text": "会话摘要：" + text}


def save_summary(session: Session, target: int, text: str) -> int:
    """调用者已确定摘要素材，target 是期望覆盖的原始事件数。"""
    if target < 0:
        raise ValueError("压缩范围不能为负")
    cut = max(index for index in safe_cuts(session.events) if index <= target)
    previous = latest_summary(session.events)
    through = previous["through"] if previous else 0
    if cut > through:
        session.record_event(SUMMARY, {"through": cut, "text": text})
        return cut
    return through


def model_view(session: Session):
    summary = latest_summary(session.events)
    if summary is None:
        return session.derive_message()

    through = summary["through"]
    if through <= 0 or through > len(session.events):
        raise ValueError("摘要覆盖范围无效")
    if safe_cuts(session.events[:through])[-1] != through:
        raise ValueError("摘要覆盖范围拆开了工具调用和结果")
    tail = Session(seed=session.events[through:]).derive_message()
    return [summary_message(summary["text"]), *tail]


def message_size(messages):
    """课堂用序列化字符数估算。真实 DSH 使用 token 计量。"""
    return len(json.dumps(messages, ensure_ascii=False))


def compact_if_needed(session: Session, input_budget: int, summarize, *, keep_recent=1):
    """一次压缩尝试。summarize 收到被选中的旧消息，返回一段短文本。"""
    if input_budget < 1 or keep_recent < 1:
        raise ValueError("输入预算和保留消息数必须大于零")

    current_size = message_size(model_view(session))
    if current_size <= input_budget:
        return False

    events = session.events
    recent_positions = [
        index for index, event in enumerate(events) if event["type"] in VISIBLE_EVENTS
    ]
    if len(recent_positions) <= keep_recent:
        return False
    limit = recent_positions[-keep_recent]
    cut = safe_cuts(events[:limit])[-1]

    previous = latest_summary(events)
    through = previous["through"] if previous else 0
    if cut <= through:
        return False

    old_messages = Session(seed=events[through:cut]).derive_message()
    if previous:
        old_messages.insert(0, summary_message(previous["text"]))
    if not old_messages:
        return False

    text = summarize(old_messages).strip()
    tail = Session(seed=events[cut:]).derive_message()
    if not text or message_size([summary_message(text), *tail]) > input_budget:
        return False
    session.record_event(SUMMARY, {"through": cut, "text": text})
    return True


def install_compaction(
    ctx: Context, session: Session, *, input_budget=None, summarize=None
):
    """先装本插件，再装需要编辑消息的 agent/request 插件。"""
    if (input_budget is None) != (summarize is None):
        raise ValueError("自动压缩需要同时提供预算和摘要函数")

    async def project_request(request, next_handler):
        if summarize is not None:
            compact_if_needed(session, input_budget, summarize)
        if latest_summary(session.events) is not None:
            request["messages"] = model_view(session)
        return await next_handler()

    ctx.on(AGENT_REQUEST, project_request)
