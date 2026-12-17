# 02 · 运行中追加和取消

用户刚问完「解释 Session」，又补了一句「用记账本举例」。已经发送给模型的请求无法就地修改。[Agent.steer](../agent.py) 会先把补充放到列表里，等当前步骤结束，[run_turn](../turn.py) 才取走它并写入历史。即使第一次回复只有文字，这条补充也能触发下一步。

```pycon
>>> from practice.agent import Agent
>>> agent = Agent()
>>> agent.steer("解释 Session")
>>> agent.inbox.qsize(), agent.steering_message
(1, [])
>>> agent.inject("读者熟悉 Python", source="profile")
>>> agent.inbox.qsize(), agent.session.derive_message()
(1, [{'type': 'user_text', 'text': '<context source="profile">读者熟悉 Python</context>'}])

```

这里还没启动后台任务。空闲时 steer 会转交给 send，消息仍在队列。inject 直接记进 Session，所以先出现在模型视图中。

运行中调用 abort 时，Agent 取消 current_step。后台循环仍能取下一条排队消息。如果外层等待任务本身被取消，run_cancellable_step 会等待子任务清理完毕，再把取消异常传给上层。

**练习**　在[追加指令场景](../tests/case_steer_step.py)中，找到 finish_first_reply.set()。在它前后分别观察 requests。一旦把 steer 换成 send，就应看到两次 turn/start。运行原场景可用 `python3 -m practice.tests.case_steer_step`。

[下一章 · 存档与重试](03-storage.md)
