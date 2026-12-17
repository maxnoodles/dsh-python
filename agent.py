import asyncio
import traceback

from practice.context import Context
from practice.event_names import CONTEXT_MESSAGE, SESSION_EVENT, SESSION_FLUSH
from practice.model import collect_model_reply
from practice.session import Session
from practice.turn import StepAborted, run_step, run_turn


class Agent:
    def __init__(self, model=collect_model_reply, session: Session | None = None):
        self.ctx = Context()
        self.inbox: asyncio.Queue[str | None] = asyncio.Queue()
        self.steering_message: list[str] = []
        self.session = session or Session()
        self.session.on_event_recorded = self.notify_session_event
        self.task: asyncio.Task | None = None
        self.current_step: asyncio.Task | None = None
        self.step_abort_reason: str | None = None
        self.status = "idle"
        self.idle_event = asyncio.Event()
        self.idle_event.set()
        self.model = model
        self._closing = False

    def start(self):
        if self.task is not None:
            raise RuntimeError("Agent 已启动")
        self.task = asyncio.create_task(self.run())

    def notify_session_event(self, event: dict):
        self.ctx.emit(SESSION_EVENT, self.session, event)

    def send(self, msg: str):
        if self._closing or self.status == "failed":
            raise RuntimeError("Agent 已停止接收消息")
        self.idle_event.clear()
        self.inbox.put_nowait(msg)

    def steer(self, text: str) -> None:
        if self.status != "running":
            self.send(text)
            return
        self.steering_message.append(text)

    def drain_steering(self) -> list[str]:
        messages = self.steering_message
        self.steering_message = []
        return messages

    def inject(self, text: str, *, source: str = "user") -> None:
        self.session.record_event(
            CONTEXT_MESSAGE,
            {
                "text": text,
                "source": source,
            },
        )

    def abort(self, reason: str = "aborted") -> None:
        task = self.current_step
        if task is not None and not task.done() and self.step_abort_reason is None:
            self.step_abort_reason = reason
            task.cancel()

    async def run_cancellable_step(self, ctx: Context, session: Session, model):
        task = asyncio.create_task(run_step(ctx, session, model))
        self.current_step = task

        try:
            await asyncio.wait({task})
            if task.cancelled() and self.step_abort_reason is not None:
                raise StepAborted(self.step_abort_reason)
            return task.result()
        except asyncio.CancelledError:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            raise
        finally:
            self.current_step = None
            self.step_abort_reason = None

    async def wait_idle(self):
        await self.idle_event.wait()
        if self.status == "failed" and self.task is not None:
            await self.task

    async def run(self):
        while True:
            user_text = await self.inbox.get()
            if user_text is None:
                self.status = "closing"
                break

            print(f"Agent received message: {user_text}")
            self.status = "running"

            completed = False
            try:
                try:
                    answer = await run_turn(
                        self.ctx,
                        user_text,
                        self.session,
                        self.model,
                        drain_steering=self.drain_steering,
                        step_runner=self.run_cancellable_step,
                    )
                except Exception:
                    traceback.print_exc()
                else:
                    completed = True
                finally:
                    await self.ctx.parallel(SESSION_FLUSH, self.session)
            except Exception:
                self.status = "failed"
                self.idle_event.set()
                raise

            if completed:
                print(f"Agent finished: {answer}")

            if self.inbox.empty():
                self.status = "idle"
                self.idle_event.set()

    async def close(self):
        if self.task is None:
            return
        if not self._closing:
            self._closing = True
            self.inbox.put_nowait(None)
        await self.task
