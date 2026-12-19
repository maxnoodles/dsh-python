"""给宿主开放一个装配时机。create / resume / fork 都复用 _build。"""
from practice.agent_host import AgentHost


class Host(AgentHost):
    def __init__(self, store, *installers):
        super().__init__(store)
        self.installers = installers

    def _build(self, session, model):
        handle = super()._build(session, model)
        ctx = handle.agent.ctx
        try:
            for setup in self.installers:
                ctx.plugin(lambda c: setup(c, handle))
        except Exception:
            ctx.dispose()
            raise
        return handle


def tool(ctx, name, handler, description, /, **fields):
    params = {"type": "object", "additionalProperties": False,
              "properties": {k: {"type": v} for k, v in fields.items()},
              "required": list(fields)}
    ctx.tools.register(name, handler, schema={"description": description, "parameters": params})
