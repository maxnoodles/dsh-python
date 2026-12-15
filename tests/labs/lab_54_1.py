from pathlib import Path
from tempfile import TemporaryDirectory

CASES = [(False, "a.txt"), (True, "b.txt"), (True, "../c.txt")]

# ---
def write_note(root, target):
    print("工具启动", target.name)
    if not target.is_relative_to(root):
        return "超出范围"
    target.write_text("两碗面", encoding="utf-8")
    return "已写入"

# ---
with TemporaryDirectory() as folder:
    root = (Path(folder) / "work").resolve()
    root.mkdir()
    for approved, name in CASES:
        target = (root / name).resolve()
        status = "未批准"
        if approved:
            status = write_note(root, target)
        print(name, status, target.exists())
    assert [p.name for p in root.iterdir()] == ["b.txt"]
    assert not (root.parent / "c.txt").exists()
