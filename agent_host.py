"""创建、恢复、分支与分派都在宿主统一装配。"""

import asyncio
from copy import deepcopy

from practice.agent import Agent
from practice.approval_state import recover_approvals
from practice.session import Session
from practice.session_writer import SessionWriter
from practice.batch import settle


class AgentHandle:
    """关闭顺序由 Handle 负责，多个调用者可以等待同一个关闭任务。"""

    def __init__(self, agent, writer) -> None:
        self.agent = agent
        self.writer = writer
        self.closing: asyncio.Task | None = None

    async def close(self):
        async def finish():
            try:
                await self.agent.close()
                await self.writer.flush()
            finally:
                # 存档依赖 Context 里的插件，等 Agent 和写入器收尾后再释放。
                self.agent.ctx.dispose()

        if self.closing is None:
            self.closing = asyncio.create_task(finish())
        await asyncio.shield(self.closing)


class AgentHost:
    """按会话 ID 装配和路由 Agent，统一创建、恢复、分支与关闭。"""

    def __init__(self, store, plugins=()):
        self.store = store
        self.plugins = tuple(plugins)
        self.handles = {}
        self.opening = set()

    def _build(self, session, model):
        agent = Agent(model=model, session=session)
        writer = SessionWriter(session, self.store)
        agent.ctx.plugin(writer.install)
        for plugin in self.plugins:
            agent.ctx.plugin(plugin)
        return AgentHandle(agent, writer)

    def _start(self, handle):
        handle.agent.start()
        self.handles[handle.agent.session.id] = handle
        return handle

    def _require_available(self, session_id):
        if session_id in self.handles or session_id in self.opening:
            raise ValueError(f"{session_id} 已经打开")

    def create(self, session_id, model):
        self._require_available(session_id)
        if self.store.read(session_id):
            raise ValueError(f"{session_id} 已有历史，请使用 resume")
        return self._start(self._build(Session(session_id=session_id), model))

    async def resume(self, session_id, model):
        # 恢复会话时，先完成批处理，再恢复审批。
        self._require_available(session_id)
        self.opening.add(session_id)
        try:
            events = self.store.read(session_id)
            if not events:
                raise KeyError(f"{session_id} 没有可恢复的事件")
            handle = self._build(Session(session_id=session_id, seed=events), model)
            try:
                # 先完成恢复与保存，再把 Agent 开放给 send()。
                settle(handle.agent.session)
                await recover_approvals(handle.agent.session, handle.writer.flush)
            except BaseException:
                handle.agent.ctx.dispose()
                raise
            return self._start(handle)
        finally:
            self.opening.remove(session_id)

    async def fork(self, parent_id, model):
        # 读的是已经提交的前缀，包含的审批仍属于原 Session。
        history = self.store.read(parent_id)
        if not history:
            raise KeyError(f"{parent_id} 没有可分支的事件")
        branch = Session(seed=deepcopy(history))
        self.store.append(branch.id, 0, branch.events)
        return self._start(self._build(branch, model))

    def send(self, session_id, text):
        handle = self.handles[session_id]
        if handle.closing is not None:
            raise RuntimeError(f"{session_id} 正在关闭，无法发送")
        handle.agent.send(text)

    def abort(self, session_id):
        self.handles[session_id].agent.abort()

    async def close(self, session_id):
        handle = self.handles[session_id]
        try:
            await handle.close()
        finally:
            if (
                handle.closing is not None
                and handle.closing.done()
                and self.handles.get(session_id) is handle
            ):
                self.handles.pop(session_id, None)
