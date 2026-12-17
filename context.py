import asyncio
import inspect
from collections.abc import Callable

from practice.event_bus import EventBus
from practice.scope import Scope


class Context:
    def __init__(self):
        from practice.tools import ToolRegistry

        self.root_scope = Scope()
        self.event = EventBus()
        self.current_scope = self.root_scope
        self.tools = ToolRegistry(self)

    def on(self, name: str, callback: Callable):
        unsubscribe = self.event.on(name, callback)
        self.current_scope.add(unsubscribe)
        return unsubscribe

    def emit(self, name: str, *args, **kwargs):
        self.event.emit(name, *args, **kwargs)

    def dispose(self):
        self.root_scope.dispose()

    def plugin(self, setup: Callable):
        plugin_scope = Scope()

        previous_scope = self.current_scope
        self.current_scope = plugin_scope

        try:
            setup(self)
        except Exception:
            plugin_scope.dispose()
            raise
        finally:
            self.current_scope = previous_scope

        self.root_scope.add(plugin_scope.dispose)
        return plugin_scope

    async def parallel(self, name: str, *args, **kwargs):
        callbacks = tuple(self.event.listeners.get(name, []))

        async def call(callback: Callable):
            ret = callback(*args, **kwargs)
            if inspect.isawaitable(ret):
                await ret

        pending = []
        for callback in callbacks:
            pending.append(call(callback))

        await asyncio.gather(*pending)

    async def waterfall(self, name: str, data, fallback):
        """拦截器"""
        callbacks = tuple(self.event.listeners.get(name, []))

        async def dispatch(index: int):
            if index == len(callbacks):
                return await fallback(data)

            callback = callbacks[index]

            # 当前拦截器调用它，就进入下一个拦截器
            async def next_handler():
                return await dispatch(index + 1)

            return await callback(data, next_handler)

        return await dispatch(0)

    def add_cleanup(self, cleanup: Callable):
        self.current_scope.add(cleanup)
