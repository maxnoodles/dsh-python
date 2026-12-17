# 04 · 历史压缩

一开始用户说「纸桥不能用胶水」，随后讨论了几十轮装饰。现在他问「能用胶水吗？」直接删掉早期对话会丢失约束。[压缩插件](../compaction.py) 在 agent/request 阶段用摘要加近期消息替换模型输入。Session 仍保留原文。

```pycon
>>> from practice.session import Session
>>> from practice.event_names import USER_MESSAGE
>>> from practice.compaction import compact_if_needed, model_view
>>> session = Session()
>>> for text in ("纸桥不能用胶水。" + "聊装饰。" * 100, "能用胶水吗？"):
...     session.record_event(USER_MESSAGE, {"type": "user_text", "text": text})
>>> compact_if_needed(session, 150, lambda old: old[0]["text"][:8])
True
>>> [m["text"] for m in model_view(session)]
['会话摘要：纸桥不能用胶水。', '能用胶水吗？']
>>> len(session.events), len(session.derive_message()[0]["text"])
(3, 408)

```

第三条事件保存摘要和覆盖位置。这里为了看清数据流，只取前八个字符做摘要。预算按序列化字符数估算。真实模型还要按它自己的分词规则计量。

**练习**　新建会话，把预算降到 1。摘要加新问题也装不下时，函数返回 False，历史不会被修改。再读 safe_cuts，跟踪一条带 call_id 的调用。收到对应结果之前，切点不能落在两者之间，否则模型只会读到孤立的结果。

[下一章 · 审批、隔离与恢复](05-approval.md)
