"""把 Session 的事件订阅接到一个可串行 flush 的写入器。"""

import asyncio
from copy import deepcopy

from practice.context import Context
from practice.event_names import SESSION_EVENT, SESSION_FLUSH
from practice.session import Session
from practice.session_store import SessionStore


class SessionWriter:
    """每个打开的 Session 持有自己的缓冲、已确认位置和 flush 锁。"""

    def __init__(self, session: Session, store: SessionStore):
        self.session = session
        self.store = store
        # 恢复时 session.events 已含旧档案，下一批从它的末尾续写。
        self.offset = len(session.events)
        self.pending = []
        self.lock = asyncio.Lock()

    def record(self, event):
        self.pending.append(deepcopy(event))

    def install(self, ctx: Context):
        def collect(session, event):
            if session is self.session:
                self.record(event)

        async def flush(session):
            if session is self.session:
                await self.flush()

        ctx.on(SESSION_EVENT, collect)
        ctx.on(SESSION_FLUSH, flush)

    async def flush(self):
        async with self.lock:
            batch = self.pending[:]
            if not batch:
                return

            # 调用被取消时，先等正在写的线程 settle。未确认的批次留作重试。
            commit = asyncio.create_task(
                asyncio.to_thread(
                    self.store.append, self.session.id, self.offset, batch
                )
            )
            try:
                await asyncio.shield(commit)
            except asyncio.CancelledError:
                await asyncio.gather(commit, return_exceptions=True)
                raise
            self.offset += len(batch)
            del self.pending[: len(batch)]
