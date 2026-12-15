events = [("说", "不加葱"), ("调用", "A"), ("结果", "A"), ("说", "就点这碗")]
LIMIT = 2

print("硬切后", events[LIMIT:])

# ---
def safe_cut(rows, limit):
    waiting = set()
    cut = 0
    for n, (kind, value) in enumerate(rows[:limit], 1):
        if kind == "调用":
            waiting.add(value)
        elif kind == "结果":
            waiting.remove(value)
        if not waiting:
            cut = n
        print(n, "还在等", sorted(waiting), "可压到", cut)
    return cut

# ---
cut = safe_cut(events, LIMIT)
saved = {"through": cut, "text": "不加葱"}
request = [("摘要", saved["text"])] + events[saved["through"]:]
print("重建请求", request)
assert ("调用", "A") in request and ("结果", "A") in request
