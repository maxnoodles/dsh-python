import asyncio
from collections.abc import Callable
from copy import deepcopy

from practice.batch import execute_batch
from practice.context import Context
from practice.event_names import (
    AGENT_REQUEST,
    AGENT_STEP_END,
    AGENT_STEP_RESULT,
    AGENT_STEP_START,
    AGENT_TURN_CONTINUATION,
    AGENT_TURN_END,
    AGENT_TURN_START,
    ASSISTANT_MESSAGE,
    STEERING_MESSAGE,
    STEP_END,
    STEP_START,
    TURN_END,
    TURN_START,
    USER_MESSAGE,
)
from practice.session import Session

MAX_MODEL_STEPS = 12


class StepAborted(Exception):
    """当前 Step 收到 Agent.abort() 发出的取消请求。"""


async def default_agent_request(request: dict) -> dict:
    return request


async def default_step_result(reply: dict) -> dict:
    return reply


async def run_step(ctx: Context, session: Session, model):
    request = {"messages": session.derive_message()}
    request = await ctx.waterfall(AGENT_REQUEST, request, default_agent_request)
    if hasattr(model, "respond"):
        reply = await model.respond(request)
    else:
        reply = await model(request["messages"])

    reply = await ctx.waterfall(AGENT_STEP_RESULT, reply, default_step_result)
    if reply["type"] == "text":
        session.record_event(ASSISTANT_MESSAGE, deepcopy(reply))
        return {"had_tool_calls": False, "value": reply["text"]}
    if reply["type"] == "tool_call":
        calls = [reply]
    elif reply["type"] == "batch":
        calls = reply["calls"]
    else:
        raise ValueError(f"Unknown reply type: {reply['type']}")
    value = await execute_batch(ctx, session, calls)
    return {"had_tool_calls": True, "value": value}


def next_turn_number(session: Session) -> int:
    for event in reversed(session.events):
        if event["type"] == TURN_START:
            return event["data"]["turn"] + 1

    return 1 + sum(1 for event in session.events if event["type"] == USER_MESSAGE)


async def run_turn(
    ctx: Context,
    msg: str,
    session: Session,
    model,
    *,
    drain_steering: Callable[[], list[str]] | None = None,
    step_runner=run_step,
) -> str:
    turn = next_turn_number(session)
    session.record_event(USER_MESSAGE, {"type": "user_text", "text": msg})
    session.record_event(
        TURN_START,
        {
            "turn": turn,
            "trigger": {"kind": "message", "source": {"kind": "user"}},
        },
    )
    ctx.emit(AGENT_TURN_START, turn)
    reason: dict = {"kind": "completed"}

    try:
        for step in range(1, MAX_MODEL_STEPS + 1):
            ctx.emit(AGENT_STEP_START, turn, step)
            try:
                session.record_event(STEP_START, {"turn": turn, "step": step})

                try:
                    outcome = await step_runner(ctx, session, model)
                except StepAborted as error:
                    outcome = error

                steered = drain_steering() if drain_steering is not None else []
                for text in steered:
                    session.record_event(STEERING_MESSAGE, {"text": text})
            finally:
                session.record_event(STEP_END, {"turn": turn, "step": step})
                ctx.emit(AGENT_STEP_END, turn, step)

            if isinstance(outcome, StepAborted):
                reason = {"kind": "aborted", "reason": str(outcome)}
                return "已取消"

            default_decision = outcome["had_tool_calls"] or bool(steered)

            should_continue = await ctx.waterfall(
                AGENT_TURN_CONTINUATION,
                default_decision,
                default_turn_continuation,
            )
            # 等待停止回调时，新的 steer 仍可能到达。
            late = drain_steering() if drain_steering else []
            for text in late:
                session.record_event(STEERING_MESSAGE, {"text": text})
            if not (should_continue or late or steered):
                return outcome["value"]
        reason = {"kind": "step_limit", "limit": MAX_MODEL_STEPS}
    except asyncio.CancelledError:
        reason = {"kind": "aborted"}
        raise
    except Exception as error:
        reason = {"kind": "error", "message": str(error)}
        raise
    finally:
        session.record_event(TURN_END, {"turn": turn, "reason": reason})
        ctx.emit(AGENT_TURN_END, turn, reason)

    return f"已达到 {MAX_MODEL_STEPS} 次模型调用上限，未生成最终回答"


async def default_turn_continuation(decision: bool) -> bool:
    return decision
