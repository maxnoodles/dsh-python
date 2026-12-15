EVENT = "agent/request"
GUIDE = "agent/send"

def run_example(subscribed):
    seen = []
    listeners = {subscribed: seen.append}
    if EVENT in listeners:
        listeners[EVENT](EVENT)
    return seen

# ---
def check(name):
    seen = run_example(name)
    print("教程写", name, "实际收到", seen)
    if seen != [EVENT]:
        raise ValueError(f"程序发出的是 {EVENT}")

# ---
try:
    check(GUIDE)
except ValueError as error:
    print("发现不一致", error)

check("agent/request")
