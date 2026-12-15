BUDGET = 18
history = ["我不吃葱", "先看看菜单，今天有很多种面", "那碗面怎么点？"]

def send(messages):
    size = sum(len(line) for line in messages)
    if size > BUDGET:
        print(size, "字，装不下")
        return
    print(size, "字，模型收到", messages)

# ---
send(history)
send(history[-1:])

# ---
def summarize(old):
    return "；".join(line for line in old if "不吃" in line)

summary = summarize(history[:-1])
request = [summary, history[-1]]
send(request)
print("原记录还有", len(history), "条")
assert history[0] in request and request[-1] == history[-1]
