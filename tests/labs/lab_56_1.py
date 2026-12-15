import json
from statistics import median
from time import perf_counter

COUNT = 3000
REPEATS = 5
lines = [json.dumps({"text": str(i)}) for i in range(COUNT)]

def read():
    return [json.loads(line) for line in lines]

# ---
def twice():
    messages = [row["text"] for row in read()]
    return messages, read()

def once():
    rows = read()
    messages = [row["text"] for row in rows]
    return messages, rows

# ---
def measure(job):
    times = []
    for _ in range(REPEATS):
        start = perf_counter()
        result = job()
        times.append((perf_counter() - start) * 1000)
    return median(times), result

old_ms, old = measure(twice)
new_ms, new = measure(once)
assert old == new
print("两份结果一致，条数", len(new[0]))
print("解析两遍 / 一遍，毫秒", round(old_ms, 3), round(new_ms, 3))
