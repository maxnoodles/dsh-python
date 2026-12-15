import json
from pathlib import Path
from tempfile import TemporaryDirectory

ORDER = "两碗面"
pending = {}

def send(name, text):
    if text == "查价":
        return "每碗14元"
    pending[name] = text
    return "等确认"

# ---
def save(path, rows):
    path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def approve(name, path):
    save(path, [pending[name]])
    del pending[name]

# ---
with TemporaryDirectory() as folder:
    a = Path(folder) / "A.json"
    branch = Path(folder) / "C.json"
    print("A", send("A", ORDER))
    print("B", send("B", "查价"))
    assert pending == {"A": ORDER} and not a.exists()

    approve("A", a)
    original = load(a)
    print("重开 A", original)
    save(branch, original + ["加鸡蛋"])
    print("原单", load(a), "分支", load(branch))
    assert load(a) == [ORDER] and load(branch) == [ORDER, "加鸡蛋"]
