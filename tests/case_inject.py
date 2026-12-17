import asyncio

from practice.agent import Agent
from practice.deepseek_serialize import serialize_request

MODEL_NAME = "mock-inject"
CONTEXT_TEXT = "文件已更新：notes.txt"
SOURCE = "plugin"
QUESTION = "刚才有什么变化？"
MODEL_REPLY = "收到。"
TIMEOUT = 2


async def main():
    requests = []

    async def model(messages):
        request = serialize_request(MODEL_NAME, messages)
        requests.append(request["messages"])
        return {"type": "text", "text": MODEL_REPLY}

    agent = Agent(model=model)
    assert callable(getattr(agent, "inject", None)), "请先完成 32.1 的 Agent.inject()"
    agent.start()
    try:
        agent.inject(CONTEXT_TEXT, source=SOURCE)
        assert agent.session.events == [
            {"type": "context/message", "data": {"text": CONTEXT_TEXT, "source": SOURCE}},
        ], "调用 inject() 后应立即记录一条 context/message"
        assert agent.inbox.empty(), "inject() 不应往普通队列投递任务"

        # 给刚启动的 Agent 后台任务一次运行机会。
        await asyncio.sleep(0)
        assert agent.status == "idle" and requests == [], "仅注入背景时应保持空闲"
        print("32.1 通过：Session 已有一条背景，模型请求数为 0")

        agent.send(QUESTION)
        await asyncio.wait_for(agent.wait_idle(), TIMEOUT)
        assert len(requests) == 1, f"发送问题后应有 1 次模型请求，实际有 {len(requests)} 次"
        assert requests[0] == [
            {
                "role": "user",
                "content": f'<context source="{SOURCE}">{CONTEXT_TEXT}</context>',
            },
            {"role": "user", "content": QUESTION},
        ], "请检查 derive_message() 对 context/message 的转换和消息顺序"
        print("32.2 通过：下一次请求先收到背景，再收到问题")
        for message in requests[0]:
            print(message["role"], message["content"])
    finally:
        await asyncio.wait_for(agent.close(), TIMEOUT)


if __name__ == "__main__":
    asyncio.run(main())
