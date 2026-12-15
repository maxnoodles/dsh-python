"""运行工具调用的参数校验，再观察请求与历史的对象边界。"""

from copy import deepcopy


ECHO_SCHEMA = {
    "type": "object", "properties": {"text": {"type": "string"}},
    "required": ["text"], "additionalProperties": False,
}
MODEL_CALLS = [("c1", {}), ("c2", {"text": "hello"})]


def validate(schema, arguments):
    if not isinstance(arguments, dict):
        raise ValueError("参数必须是对象")
    for name in schema.get("required", []):
        if name not in arguments:
            raise ValueError(f"缺少 {name}")
    properties = schema["properties"]
    for name, value in arguments.items():
        if name not in properties and not schema.get("additionalProperties", True):
            raise ValueError(f"未声明 {name}")
        if properties.get(name, {}).get("type") == "string" and not isinstance(value, str):
            raise ValueError(f"{name} 必须是字符串")


def invoke(handler, schema, call_id, arguments):
    try:
        validate(schema, arguments)
    except ValueError as error:
        return {"call_id": call_id, "is_error": True, "result": str(error)}
    return {"call_id": call_id, "is_error": False, "result": handler(**arguments)}


def explain_validation():
    print("48.1 参数从模型进入工具")
    calls = []

    def echo(text):
        calls.append(text)
        return text.upper()

    declaration = {"name": "echo", "parameters": ECHO_SCHEMA}
    results = []
    for call_id, arguments in MODEL_CALLS:
        result = invoke(echo, declaration["parameters"], call_id, arguments)
        results.append(result)
        print(f"{result['call_id']}：{result['result']}；处理器累计执行 {len(calls)} 次")
    assert [result["is_error"] for result in results] == [True, False]
    assert [result["call_id"] for result in results] == [call_id for call_id, _ in MODEL_CALLS]
    assert calls == ["hello"] and results[-1]["result"] == "HELLO"


def explain_request_copy():
    print("\n48.2 请求拦截器编辑嵌套字典")
    source = {"type": "tool_call", "args": {"text": "hello"}}
    for label, copy_message, expected in (("浅拷贝", dict, "HELLO"), ("深拷贝", deepcopy, "hello")):
        logged = deepcopy(source)
        request = {"messages": [copy_message(logged)]}
        request_args = request["messages"][0]["args"]
        request_args["text"] = "HELLO"
        print(f"{label}：模型收到 {request_args['text']}，历史留下 {logged['args']['text']}")
        assert logged["args"]["text"] == expected


if __name__ == "__main__":
    explain_validation()
    explain_request_copy()
