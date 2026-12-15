from practice import deepseek_serialize


MODEL_NAME = "lesson-model"
MESSAGES = [{"type": "user_text", "text": "echo hello"}]
ECHO_TOOL = {
    "name": "echo",
    "description": "将给定的文本转为大写并回显。",
    "parameters": {
        "type": "object",
        "properties": {"text": {"type": "string"}},
        "required": ["text"],
    },
}


def main():
    declaration = deepseek_serialize.serialize_tool(ECHO_TOOL)
    assert declaration == {"type": "function", "function": ECHO_TOOL}
    print("25.1 通过，echo 要求的参数为", declaration["function"]["parameters"]["required"])

    for strict in (False, True):
        tool = {**ECHO_TOOL, "strict": strict}
        assert deepseek_serialize.serialize_tool(tool)["function"]["strict"] is strict

    request = deepseek_serialize.serialize_request(MODEL_NAME, MESSAGES, tools=[ECHO_TOOL])
    assert request["tools"] == [declaration]
    assert request["messages"] == [{"role": "user", "content": "echo hello"}]
    plain = deepseek_serialize.serialize_request(MODEL_NAME, MESSAGES)
    assert "tools" not in plain
    assert deepseek_serialize.serialize_request(MODEL_NAME, MESSAGES, tools=[]) == plain
    print("25.2 通过，首次请求声明了", request["tools"][0]["function"]["name"])


if __name__ == "__main__":
    main()
