from __future__ import annotations

from practice.context import Context
from practice.event_names import TOOLS_CHANGE, TOOLS_EXECUTE
from practice.tool_schema import validate_arguments


class UnknownToolError(KeyError):
    pass


class ToolExecutionError(Exception):
    pass


async def execute_tool(ctx: Context, execution: dict):
    async def fallback(data):
        name = data["name"]
        try:
            tool_func = ctx.tools.resolve(name)
        except KeyError as error:
            raise UnknownToolError(name) from error

        try:
            # 在真正调用 handler 前校验。同一份 schema 也用来声明工具。
            ctx.tools.validate(name, data["args"])
            print("实际执行工具：", data["name"])
            return tool_func(**data["args"])
        except Exception as error:
            raise ToolExecutionError(f"{name}: {error}") from error

    return await ctx.waterfall(TOOLS_EXECUTE, execution, fallback)


# 兼容仍使用旧拼写的独立练习。
exceute_tool = execute_tool


def multiply(a, b):
    return a * b


def add(a, b):
    return a + b


tools = {"multiply": multiply, "add": add}


class ToolRegistry:
    def __init__(self, ctx: Context):
        self.ctx = ctx
        self._tools: dict[str, dict] = {
            name: {"handler": handler, "schema": None} for name, handler in tools.items()
        }

    def resolve(self, name):
        return self._tools[name]["handler"]

    def validate(self, name, arguments):
        schema = self._tools[name]["schema"]
        if schema is not None and "parameters" in schema:
            validate_arguments(schema["parameters"], arguments)

    def schemas(self):
        return [
            entry["schema"] for entry in self._tools.values() if entry["schema"] is not None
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
