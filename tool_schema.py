def validate_arguments(schema: dict, value, path: str = "参数") -> None:
    expected = schema.get("type")
    matches = {
        "object": isinstance(value, dict),
        "array": isinstance(value, list),
        "string": isinstance(value, str),
        "integer": type(value) is int,
        "number": type(value) in (int, float),
        "boolean": type(value) is bool,
        "null": value is None,
    }
    if expected is not None and not matches.get(expected, False):
        raise ValueError(f"{path} 必须是 {expected}")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{path} 不在声明的取值范围内")

    if isinstance(value, dict):
        for name in schema.get("required", ()):
            if name not in value:
                raise ValueError(f"{path} 缺少 {name}")
        properties = schema.get("properties", {})
        for name, item in value.items():
            if name in properties:
                validate_arguments(properties[name], item, f"{path}.{name}")
            elif schema.get("additionalProperties") is False:
                raise ValueError(f"{path} 未声明 {name}")
    elif isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            validate_arguments(schema["items"], item, f"{path}[{index}]")
