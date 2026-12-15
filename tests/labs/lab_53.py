TAPE = [
    ("两碗多少钱", ("计算", 14, 2)),
    ("工具返回28", "共28元"),
]

def replay(step, request):
    expected, reply = TAPE[step]
    print("第", step + 1, "次", request, "符合录制", request == expected)
    return reply

# ---
def order(tool):
    action, price, count = replay(0, "两碗多少钱")
    assert action == "计算"
    total = tool(price, count)
    answer = replay(1, f"工具返回{total}")
    print("最终回答", answer)
    return total

# ---
def correct(price, count):
    return price * count

def broken(price, count):
    return price + count

assert order(correct) == 28
assert order(broken) == 16
