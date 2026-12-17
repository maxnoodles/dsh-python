import pytest

from practice.compaction import (
    SUMMARY,
    compact_if_needed,
    install_compaction,
    model_view,
    safe_cuts,
    save_summary,
)
from practice.context import Context
from practice.event_names import ASSISTANT_MESSAGE, TOOL_RESULT, USER_MESSAGE
from practice.model import echo_reply
from practice.session import Session
from practice.turn import run_turn

CALL = {"type": ASSISTANT_MESSAGE, "data": {"type": "tool_call", "call_id": "x"}}
RESULT = {"type": TOOL_RESULT, "data": {"type": "tool_result", "call_id": "x"}}


def test_invalid_pairs():
    with pytest.raises(ValueError, match="重复"):
        safe_cuts([CALL, CALL])
    with pytest.raises(ValueError, match="未找到"):
        safe_cuts([RESULT])
    session = Session(seed=[CALL, RESULT])
    assert save_summary(session, 1, "early") == 0
    assert save_summary(session, 2, "done") == 2
    assert save_summary(session, 1, "obsolete") == 2
    with pytest.raises(ValueError, match="负"):
        save_summary(session, -1, "bad")
    for through in (0, 1, 100):
        session.record_event(SUMMARY, {"through": through, "text": "bad"})
        with pytest.raises(ValueError, match="摘要覆盖"):
            model_view(session)


async def test_unchanged_request():
    ctx = Context()
    session = Session()
    with pytest.raises(ValueError, match="同时"):
        install_compaction(ctx, session, input_budget=1)
    install_compaction(ctx, session)
    assert await run_turn(ctx, "hello", session, echo_reply) == "你说的是：hello"
    with pytest.raises(ValueError, match="大于零"):
        compact_if_needed(session, 0, str)
    assert not compact_if_needed(session, 500, str)
    assert not compact_if_needed(session, 1, str, keep_recent=2)


def test_multiple_summaries():
    session = Session()
    for text in ("a" * 500, "b" * 500):
        session.record_event(USER_MESSAGE, {"type": "user_text", "text": text})
    assert save_summary(session, 1, "first") == 1
    assert not compact_if_needed(session, 1, str)
    session.record_event(USER_MESSAGE, {"type": "user_text", "text": "recent"})

    def summarize(messages):
        assert [m["text"] for m in messages] == ["会话摘要：first", "b" * 500]
        return "second"

    assert compact_if_needed(session, 150, summarize)
    assert [m["text"] for m in model_view(session)] == ["会话摘要：second", "recent"]
    pending = Session(seed=[{"type": "internal", "data": {}}, CALL, RESULT])
    assert not compact_if_needed(pending, 1, str)
