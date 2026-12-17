"""在模型边界记录和回放，Agent、工具与 Session 仍照常运行。"""

import json
from copy import deepcopy


class Recorder:
    """保存模型交互的副本，后续请求里的修改不会改写录制。"""

    def __init__(self, model):
        self.model = model
        self.rows = []

    async def __call__(self, messages):
        request = deepcopy(messages)
        response = await self.model(deepcopy(request))
        self.rows.append({"request": request, "response": deepcopy(response)})
        return response

    def save(self, path):
        with path.open("x", encoding="utf-8") as file:
            json.dump(self.rows, file, ensure_ascii=False, indent=2)


class Replay:
    """每次请求消费一条旧答复，同时记录这次请求与原录制的差异。"""

    def __init__(self, path):
        self.rows = json.loads(path.read_text(encoding="utf-8"))
        self.position = 0
        self.differences = []

    async def __call__(self, messages):
        if self.position >= len(self.rows):
            self.differences.append(f"第 {self.position + 1} 次模型请求超出录制范围")
            raise ValueError(self.differences[-1])
        row = self.rows[self.position]
        self.position += 1
        if messages != row["request"]:
            self.differences.append(f"第 {self.position} 次模型请求与录制不同")
        return deepcopy(row["response"])

    def check_complete(self):
        if self.position != len(self.rows):
            raise ValueError("录制里还有未使用的模型回复")
        if self.differences:
            raise ValueError("；".join(self.differences))
