import asyncio
from copy import deepcopy
from typing import Callable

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
    TOOL_CALL,
    TOOL_RESULT,
    TURN_END,
    TURN_START,
    USER_MESSAGE,
)
from practice.model import collect_model_reply
from practice.session import Session
from practice.tools import exceute_tool
from .tools import ToolExecutionError, UnknownToolError, exceute_tool


MAX_MODEL_STEPS = 3


class StepAborted(Exception):
    """当前 Step 收到 Agent.abort() 发出的取消请求。"""


async def default_agent_request(request: dict) -> dict:
    return request


async def default_step_result(reply: dict) -> dict:
    return reply


async def run_step(ctx: Context, session: Session, model):
    request = {"messages": session.derive_message()}
    request = await ctx.waterfall(AGENT_REQUEST, request, default_agent_request)
    reply = await model(request["messages"])
    if reply["type"] == "text" or (reply["type"] == "tool_call" and "call_id" in reply):
        session.record_event(ASSISTANT_MESSAGE, deepcopy(reply))

    reply = await ctx.waterfall(AGENT_STEP_RESULT, reply, default_step_result)
    match reply["type"]:
        case "text":
            return {"had_tool_calls": False, "value": reply["text"]}
        case "tool_call":
            session.record_event(
                TOOL_CALL,
                {
                    "name": reply["name"],
                    "args": deepcopy(reply["args"]),
                    "call_id": reply.get("call_id"),
                },
            )
            try:
                result = await exceute_tool(ctx, reply)
                message = {"type": "tool_result", "result": result}
            except UnknownToolError as error:
                result = f"Error: 未知工具 {error.args[0]}"
                message = {"type": "tool_result", "result": result, "is_error": True}
            except ToolExecutionError as error:
                result = f"Error: {error}"
                message = {"type": "tool_result", "result": result, "is_error": True}

            if "call_id" in reply:
                message["call_id"] = reply["call_id"]
            session.record_event(TOOL_RESULT, message)
            return {"had_tool_calls": True, "value": result}
        case _:
            raise ValueError(f"Unknown reply type: {reply['type']}")


def next_turn_number(session: Session) -> int:
    for event in reversed(session.events):
        if event["type"] == TURN_START:
            return event["data"]["turn"] + 1

    return 1 + sum(1 for event in session.events if event["type"] == USER_MESSAGE)


async def run_turn(
    ctx: Context,
    msg: dict,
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
    reason = {"kind": "completed"}

    try:
        for step in range(1, MAX_MODEL_STEPS + 1):
            ctx.emit(AGENT_STEP_START, turn, step)
            try:
                session.record_event(STEP_START, {"turn": turn, "step": step})
                print(f"模型调用次数 {step}")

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
            if not should_continue:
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
