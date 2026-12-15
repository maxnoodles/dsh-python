import asyncio
import codecs
import re

from practice.deepseek_stream import translate_text


JSON_PAYLOAD = '{"choices":[{"delta":{"content":"你好"}}]}'
DONE = "[DONE]"
WIRE = f"data: {JSON_PAYLOAD}\n\ndata: {DONE}\n\n".encode("utf-8")
EVENT_END = re.compile(r"\r?\n\r?\n")


def event_data(block):
    values = []
    for line in block.split("\n"):
        line = line.removesuffix("\r")
        if line.startswith("data:"):
            values.append(line[5:].removeprefix(" "))
    return "\n".join(values) if values else None


async def parse_sse(reads):
    decoder = codecs.getincrementaldecoder("utf-8")()
    buffer = ""
    async for chunk in reads:
        buffer += decoder.decode(chunk)
        while match := EVENT_END.search(buffer):
            block = buffer[:match.start()]
            buffer = buffer[match.end():]
            data = event_data(block)
            if data is not None:
                yield data
                if data == DONE:
                    return

    # 对齐这版 DSH，兼容流末尾没有空行的最后一个事件。
    buffer += decoder.decode(b"", final=True)
    data = event_data(buffer)
    if data is not None:
        yield data
        if data == DONE:
            return
    raise ValueError("流提前结束，缺少 [DONE]")


async def network_reads(*chunks):
    for chunk in chunks:
        yield chunk


async def main():
    split_done = WIRE.index(b"[DO") + 3
    split_chinese = WIRE.index("你".encode("utf-8")) + 1
    for label, chunks in [
        ("整段一次读完", [WIRE]),
        ("切在 [DO 后面", [WIRE[:split_done], WIRE[split_done:]]),
        ("切在「你」的第一个字节后", [WIRE[:split_chinese], WIRE[split_chinese:]]),
    ]:
        events = [data async for data in parse_sse(network_reads(*chunks))]
        assert events == [JSON_PAYLOAD, DONE]
        print(label, "→", events)

    reads = network_reads(WIRE[:split_done], WIRE[split_done:])
    chunks = [chunk async for chunk in translate_text(parse_sse(reads))]
    assert chunks == [{"type": "text_delta", "text": "你好"}]
    print("交给 translate_text →", chunks)

    truncated = network_reads(WIRE[:split_done])
    try:
        async for _ in parse_sse(truncated):
            pass
    except ValueError as error:
        assert "缺少 [DONE]" in str(error)
        print("只有第一段就断线 →", error)
    else:
        raise AssertionError("截断的流应报错")


if __name__ == "__main__":
    asyncio.run(main())
