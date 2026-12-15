"""用项目的真实 Agent 演示工厂、关闭与会话分派。从项目根目录运行。"""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from practice.agent import Agent
from practice.approval_broker import ApprovalBroker
from practice.approval_policy import ToolAction
from practice.event_names import USER_MESSAGE
from practice.session import Session
from practice.session_jsonl import load_session, session_jsonl_plugin


TIMEOUT = 5


class AgentHandle:
    def __init__(self, agent):
        self.agent = agent
        self.closing = None

    async def close(self):
        async def finish():
            try:
                await self.agent.close()
            finally:
                self.agent.ctx.dispose()

        if self.closing is None:
            self.closing = asyncio.create_task(finish())
        await asyncio.shield(self.closing)


def build_agent(session, model, directory):
    agent = Agent(model=model, session=session)
    agent.ctx.plugin(lambda ctx: session_jsonl_plugin(ctx, directory))
    agent.start()
    return AgentHandle(agent)


def create_agent(session_id, model, directory):
    return build_agent(Session(session_id=session_id), model, directory)


def resume_agent(session_id, model, directory):
    return build_agent(load_session(directory / f"{session_id}.jsonl"), model, directory)


def user_texts(session):
    return [event["data"]["text"] for event in session.events if event["type"] == USER_MESSAGE]


async def explain_handles(directory):
    entered = asyncio.Event()
    release = asyncio.Event()

    async def gated_model(messages):
        entered.set()
        await release.wait()
        return {"type": "text", "text": "完成"}

    handle = create_agent("initial", gated_model, directory)
    handle.agent.send("保存第一次对话")
    await entered.wait()
    closing = asyncio.create_task(handle.close())
    await asyncio.sleep(0)
    print(f"模型还在运行，关闭已完成：{closing.done()}")
    assert not closing.done()
    release.set()
    await closing
    resumed = resume_agent("initial", gated_model, directory)
    try:
        print(f"恢复 {resumed.agent.session.id}：{user_texts(resumed.agent.session)}")
        assert user_texts(resumed.agent.session) == ["保存第一次对话"]
    finally:
        await resumed.close()


class Router:
    def __init__(self, handles):
        self.handles = handles

    def send(self, session_id, text):
        handle = self.handles[session_id]
        handle.agent.send(text)
        return handle.agent

    def abort(self, session_id):
        self.handles[session_id].agent.abort()


async def explain_routing(directory):
    broker = ApprovalBroker()
    waiting = asyncio.Event()

    async def approval_model(messages):
        waiting.set()
        approved = await broker.request(ToolAction("A", "call-1", "write", "notes.txt"))
        return {"type": "text", "text": "批准" if approved else "拒绝"}

    async def echo_model(messages):
        return {"type": "text", "text": messages[-1]["text"]}

    handles = {"A": create_agent("A", approval_model, directory),
               "B": create_agent("B", echo_model, directory)}
    router = Router(handles)
    try:
        a = router.send("A", "请求 A")
        await waiting.wait()
        b = router.send("B", "请求 B")
        await b.wait_idle()
        print(f"B 完成时 A 仍在等待：{('A', 'call-1') in broker.pending}")
        assert ("A", "call-1") in broker.pending
        router.abort("A")
        await a.wait_idle()
        print(f"A 输入：{user_texts(a.session)}；B 输入：{user_texts(b.session)}")
        print(f"取消后审批等待数：{len(broker.pending)}")
        assert user_texts(a.session) == ["请求 A"] and user_texts(b.session) == ["请求 B"]
        assert not broker.pending
    finally:
        await asyncio.gather(*(handle.close() for handle in handles.values()))


async def main(directory):
    print("51.1 新建、等待关闭、恢复")
    await explain_handles(directory)
    print("\n51.2 按会话分派与取消")
    await explain_routing(directory)


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        asyncio.run(asyncio.wait_for(main(Path(directory)), TIMEOUT))
