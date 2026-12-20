"""Chat Completions 接口。只在读取响应流之前重试临时 HTTP 错误。"""

import asyncio
import json

import httpx

from practice.deepseek_serialize import serialize_request

RETRY_STATUS = {429, 502, 503, 504}
RETRY_DELAYS = (0.1, 0.2)


class Chat:
    def __init__(self, url, model, key="", on_text=None):
        self.url = httpx.URL(url)
        if not self.url.host or not (
            self.url.scheme == "https"
            or (self.url.scheme == "http" and self.url.host == "127.0.0.1")
        ):
            raise ValueError("只允许 HTTPS 或本机回环测试")
        self.model = model
        self.headers = {"Authorization": f"Bearer {key}"} if key else {}
        self.on_text = on_text

    async def respond(self, request):
        body = serialize_request(
            request.get("model", self.model),
            request["messages"],
            system=request.get("system"),
            tools=request.get("tools"),
        )
        async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
            for attempt in range(len(RETRY_DELAYS) + 1):
                async with client.stream(
                    "POST", self.url, json=body, headers=self.headers
                ) as response:
                    status = response.status_code
                    if status == 200:
                        return await self.read_stream(response)
                    if status not in RETRY_STATUS or attempt == len(RETRY_DELAYS):
                        raise RuntimeError(f"模型服务 HTTP {status}")
                # 先释放失败的响应，再等待下一次请求。
                await asyncio.sleep(RETRY_DELAYS[attempt])

    async def read_stream(self, response):
        text, calls = [], {}
        async for line in response.aiter_lines():
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                break
            for choice in json.loads(payload).get("choices", []):
                delta = choice.get("delta") or {}
                if part := delta.get("content"):
                    text.append(part)
                    if self.on_text:
                        self.on_text(part)
                for item in delta.get("tool_calls", []):
                    call = calls.setdefault(item["index"], {"args": ""})
                    function = item.get("function") or {}
                    if item.get("id"):
                        call["id"] = item["id"]
                    if function.get("name"):
                        call["name"] = function["name"]
                    call["args"] += function.get("arguments", "")
        else:
            raise EOFError("缺少 [DONE]，不可执行残缺调用")

        if not calls:
            return {"type": "text", "text": "".join(text)}
        batch = []
        for index in sorted(calls):
            call = calls[index]
            batch.append(
                dict(
                    type="tool_call",
                    call_id=call["id"],
                    name=call["name"],
                    args=json.loads(call["args"] or "{}"),
                )
            )
        return {"type": "batch", "calls": batch}
