# dsh-python

用 Python 一步步实现 [DeepSeek Harness（DSH）](https://github.com/deepseek-ai/deepseek-harness) 的核心机制，学习一个 AI Agent 怎样接收消息、调用工具、保存会话，并决定下一步做什么。

这个项目适合熟悉 Python、刚开始接触大语言模型的读者。默认示例用几条确定的规则模拟模型，用真实的 Python 函数执行工具。这样每次运行都能看到相同的决策过程，也可以直接打断点看模型收到了哪些消息。

## 跑一次工具调用

以下命令用 Python 3.12 验证过。默认示例只用标准库，无需 API Key。源码使用 `practice.*` 导入，所以克隆时把目录命名为 `practice`，并在它的**上一级目录**运行命令。

```bash
git clone https://github.com/maxnoodles/dsh-python.git practice
python3 -m practice
```

入口会自动发送两条消息。第一条「第一个任务」只需要模型直接回答。第二条 `echo hello` 的关键输出如下，省略了状态和调试日志。

```text
Agent received message: echo hello
模型调用次数 1
[tool call] echo({"text": "hello"})
[tool result] ECHO: HELLO
模型调用次数 2
Agent finished: ECHO: HELLO
```

**为什么只发了一条消息，却调用了两次模型？**

1. [模型](model.py) 的 `echo_reply()` 看到 `echo ` 前缀，第一次只返回调用请求，指定工具名和参数。
2. [执行循环](turn.py) 根据请求查找工具。[插件](plugins.py) 注册的 `echo()` 执行 `text.upper()`，返回 `ECHO: HELLO`。循环把结果记进 [Session](session.py)。
3. 第二次调用前，`Session.derive_message()` 从事件记录中整理出消息。模型看到最后一条是工具结果，把它作为最终回答返回。

从收到用户消息到给出最终回答，算一轮 **Turn**。每次调用模型并处理它的返回值，算一步 **Step**。这个例子是一轮两步。当前每轮最多调用模型 3 次，避免模型反复要求执行工具。

## 学习思路

沿着 DSH 早期提交的开发顺序，先用 Python 跑通最小循环，再逐个加入真实使用中会遇到的问题。每次先猜运行结果，再看日志或断言，最后回到源码找出决定结果的那一行。

| 想弄清的问题 | 从哪里开始看 | 可以做的实验 |
| --- | --- | --- |
| 谁决定要不要调用工具？ | [入口](__main__.py) → [模型](model.py) → [执行循环](turn.py) | 把第二条消息从 `echo hello` 改为 `hello`，数一数模型调用次数。 |
| 运行中补一句话，会开启新一轮吗？ | [Agent](agent.py) → [追加指令测试](tests/verify_steer_step.py) | 对比 `send` 和运行中的 `steer`，检查第二次请求的最后一条消息。 |
| 为什么关掉存档后还能继续聊天？ | [Session](session.py) → [存档插件](session_jsonl.py) | 卸载插件后再发一条消息，对比内存事件数与文件行数。 |
| 历史太长时，模型还能看到什么？ | [上下文压缩](compaction.py) → [压缩实验](tests/labs/lab_52.py) | 对比原始事件和实际发给模型的消息，检查旧条件有没有丢失。 |

## 目前实现了什么

**默认示例使用的核心模块**

- [异步 Agent](agent.py) 用队列接收消息，按轮处理任务。调用方可以等待空闲，再关闭 Agent。
- [工具注册与调用](tools.py) 按名称查找 Python 函数。执行循环会把未知工具或执行异常转成错误消息，留给模型处理。
- [插件机制](context.py) 允许在请求、工具执行和回复处理时插入逻辑。默认入口安装了工具调用展示、结果缓存和 Echo 工具三个插件。

**可以单独运行或按需接入的模块**

- **运行控制**　`send` 排队开始新任务，`steer` 在运行中追加指令，`inject` 写入上下文但不主动启动新一轮，`abort` 取消当前步骤并保留后续排队任务。
- **会话与多任务**　[AgentHost](agent_host.py) 按会话 ID 路由消息，支持恢复旧会话和从已保存的历史创建分支。[存储层](session_store.py) 提供 JSONL 和 SQLite 两种实现。
- **上下文压缩**　[压缩插件](compaction.py) 用摘要和近期消息构造模型输入，保留原始事件。调用方提供摘要函数，预算按序列化后的字符数估算。
- **模型接口**　[请求转换](deepseek_serialize.py) 和[流式响应解析](deepseek_stream.py) 演示消息格式转换、文本增量和工具调用片段合并。默认入口使用本地模拟模型，没有连接在线服务。
- **权限与隔离实验**　[权限策略](approval_policy.py) 练习允许、询问和拒绝三种决策。[工作区路径检查](workspace.py) 和 [macOS 沙箱实验](sandbox_probe.py) 分别演示路径限制与进程写入限制。

> 项目仍在学习和实现中。默认入口没有为所有工具启用审批或沙箱，请勿用它执行不受信任的命令。

## 按问题运行验证

仍在 `practice` 的上一级目录运行。每个脚本都可以单独阅读和执行。

```bash
# 运行中追加要求，观察同一轮的第二次模型请求
python3 -m practice.tests.verify_steer_step

# 取消当前任务，观察下一条排队消息能否完成
python3 -m practice.tests.verify_abort

# 卸载存档插件，比较内存和文件中的历史
python3 -m practice.tests.verify_echo_roundtrip

# 查看模拟服务如何把流式工具调用交还给 Agent
python3 -m practice.tests.verify_stream_adapter
```

还可以按课程阶段运行验收。第 46.2 和 54.1 节会实际启动 `sandbox-exec`，需要支持它的 macOS 环境。

```bash
python3 -m practice.tests.verify_course all
for lesson in 45.1 45.2 46.1 46.2 47.1 47.2; do
    python3 -m practice.tests.verify_advanced "$lesson" || break
done
python3 -m practice.tests.verify_advanced_reference all
```

更多独立实验见 [tests/labs](tests/labs)。实验脚本可以先演示一种设计，主程序的接入进度以 [入口文件](__main__.py) 为准。
