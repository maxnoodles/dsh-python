# 01 · 一条消息与两次请求

输入 `echo hello` 时，谁把小写变成大写？把断点放在 [echo_reply](../model.py) 和 [echo](../plugins.py)。第一次进入模型时，工具还没执行。模型返回工具名和参数，[run_step](../turn.py) 才通过 [工具表](../tools.py) 找到函数。

在 practice 的上一级目录执行 `python3 -q`，逐行试下面的例子。后续章节也从一个新的解释器开始。

```pycon
>>> import asyncio
>>> from practice.context import Context
>>> from practice.model import echo_reply
>>> from practice.plugins import echo_tool_plugin
>>> from practice.session import Session
>>> from practice.turn import run_turn
>>> ctx, session = Context(), Session()
>>> plugin = ctx.plugin(echo_tool_plugin)
>>> answer = asyncio.run(run_turn(ctx, "echo hello", session, echo_reply))
实际执行工具： echo
>>> answer
'ECHO: HELLO'
>>> [m["type"] for m in session.derive_message()]
['user_text', 'tool_call', 'tool_result', 'text']

```

第二次调用模型前，模型能看到前三条消息。工具调用和工具结果通过同一个 `call_id` 配对。第四条消息是模型读到结果后给出的回答。

>>> messages = session.derive_message()
>>> messages[1]["call_id"] == messages[2]["call_id"]
True

**练习**　把输入换成 hello，再创建一个空 Session。预测工具执行次数和模型调用次数。然后在 run_turn 的 default_decision 一行检查 had_tool_calls。

[下一章 · 运行中追加和取消](02-control.md)
