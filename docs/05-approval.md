# 05 · 审批、隔离与恢复

A 正在等用户批准写文件，B 又发来一条消息。两个会话各有一个 Agent、队列和 Session。[AgentHost](../agent_host.py) 按 session_id 路由，A 等待的 Future 只挂起 A 的步骤。B 可以独立运行，哪怕两边模型都用了相同的调用编号。

```pycon
>>> from practice.approval_state import interrupted_approvals, project_approvals
>>> def request(sid):
...     return {"type": "approval/requested", "data": {"session_id": sid, "call_id": "1"}}
>>> events = [request("A"), request("B")]
>>> events.append(
...     {"type": "approval/resolved", "data": {**events[1]["data"], "outcome": "approved"}}
... )
>>> project_approvals(events)
{('A', '1'): 'pending', ('B', '1'): 'approved'}
>>> events.extend(interrupted_approvals(events))
>>> project_approvals(events)
{('A', '1'): 'cancelled', ('B', '1'): 'approved'}
>>> interrupted_approvals(events)
[]

```

重启后，旧 Future 已经消失。[恢复逻辑](../approval_state.py) 只为当前会话未完成的请求补写取消记录。[审批路由](../approval_broker.py) 找不到对应的等待者时，会拒绝迟到的答复。

批准写入后，[受控工具](../guarded_tools.py) 先保存审批结论，再启动受限进程。用户同意和操作系统允许写入是两个独立条件。默认 Echo 入口没有安装这个工具。

**练习**　如果写入已经发生，进程在保存回执前崩溃，再执行一次可能重复写入。阅读 [recover_effects](../tool_recovery.py)，找出它向外部服务查询的键，以及证据不足时的返回值。预期是 unknown，恢复阶段不会再次调用 apply。

[返回学习目录](../README.md)
