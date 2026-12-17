# 03 · 存档与重试

假设磁盘已经写完第一批事件，等待写入的协程却被取消了。[SessionWriter](../session_writer.py) 无法确认进度，仍保留原来的 offset 和 pending。下一次写入包含旧事件和新事件，[存储层](../session_store.py) 先对比重叠的部分，只追加后缀。

```pycon
>>> from tempfile import TemporaryDirectory
>>> from pathlib import Path
>>> from practice.session_store import JsonlStore
>>> with TemporaryDirectory() as folder:
...     store = JsonlStore(Path(folder))
...     store.append("A", 0, [{"id": 1}])
...     store.append("A", 0, [{"id": 1}, {"id": 2}])
...     print(store.read("A"))
[{'id': 1}, {'id': 2}]

```

offset 表示这批事件从历史的哪个下标开始。把第二次写入的第一项改成 99，重叠内容就会冲突，存储层会抛出 ValueError。遇到磁盘写入失败，调用方也应处理 wait_idle 或 close 抛出的异常。

**练习**　对照 [AgentHost](../agent_host.py) 的 resume 和 fork。前者沿用原 ID，后者复制已经提交的历史到新 ID。如果拿到内存里的最新消息就立即 fork，尚未 flush 的消息会缺失。运行 `python3 -m practice.course_capstone` 观察两个 ID 和两条分支。

[下一章 · 历史压缩](04-context.md)
