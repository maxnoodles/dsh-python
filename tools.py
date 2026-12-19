from __future__ import annotations

import inspect
from typing import TYPE_CHECKING

from practice.event_names import TOOLS_CHANGE, TOOLS_EXECUTE
from practice.tool_schema import validate_arguments

if TYPE_CHECKING:
    from practice.context import Context


class UnknownToolError(KeyError):
    pass


class ToolExecutionError(Exception):
    pass


async def exceute_tool(ctx: Context, execution: dict):
    async def fallback(data):
        name = data["name"]
        try:
            tool_func = ctx.tools.resolve(name)
        except KeyError as error:
            raise UnknownToolError(name) from error

        try:
            # 在真正调用 handler 前校验。同一份 schema 也用来声明工具。
            ctx.tools.validate(name, data["args"])
            value = tool_func(**data["args"])
            return await value if inspect.isawaitable(value) else value
        except Exception as error:
            raise ToolExecutionError(f"{name}: {error}") from error

    return await ctx.waterfall(TOOLS_EXECUTE, execution, fallback)


tools = {
    "multiply": lambda a, b: a * b,
    "add": lambda a, b: a + b,
}


class ToolRegistry:
    def __init__(self, ctx: Context):
        self.ctx = ctx
        self._tools = {
            name: {"handler": handler, "schema": None}
            for name, handler in tools.items()
        }

    def resolve(self, name):
        return self._tools[name]["handler"]

    def validate(self, name, arguments):
        schema = self._tools[name]["schema"]
        if schema is not None and "parameters" in schema:
            validate_arguments(schema["parameters"], arguments)

    def schemas(self):
        return [
            entry["schema"]
            for entry in self._tools.values()
            if entry["schema"] is not None
        ]

    def register(self, name, handler, *, schema: dict | None = None):
        if name in self._tools:
            raise ValueError(f"Tool {name} already registered")
        self._tools[name] = {
            "handler": handler,
            "schema": {**schema, "name": name} if schema is not None else None,
        }

        def unregister():
            del self._tools[name]
            self.ctx.emit(TOOLS_CHANGE)

        self.ctx.add_cleanup(unregister)
        self.ctx.emit(TOOLS_CHANGE)
