TERMINAL = {"approved", "denied", "cancelled"}


def project_approvals(events: list[dict]) -> dict[tuple[str, str], str]:
    states = {}
    for event in events:
        kind = event["type"]
        if kind not in {"approval/requested", "approval/resolved"}:
            continue
        data = event["data"]
        key = (data["session_id"], data["call_id"])
        if kind == "approval/requested":
            if key in states:
                raise ValueError("审批请求重复")
            states[key] = "pending"
        else:
            outcome = data["outcome"]
            if states.get(key) != "pending" or outcome not in TERMINAL:
                raise ValueError("审批只能从 pending 进入合法的终态")
            states[key] = outcome
    return states


def interrupted_approvals(events: list[dict]) -> list[dict]:
    return [
        {
            "type": "approval/resolved",
            "data": {
                "session_id": session_id,
                "call_id": call_id,
                "outcome": "cancelled",
                "reason": "interrupted",
            },
        }
        for (session_id, call_id), state in project_approvals(events).items()
        if state == "pending"
    ]


async def recover_approvals(session, checkpoint) -> int:
    """由宿主在恢复已关闭的旧会话后调用。"""
    closing_events = [
        event
        for event in interrupted_approvals(session.events)
        if event["data"]["session_id"] == session.id
    ]
    for event in closing_events:
        session.record_event(event["type"], event["data"])
    await checkpoint()
    return len(closing_events)
