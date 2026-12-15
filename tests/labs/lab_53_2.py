from pathlib import Path
from tempfile import TemporaryDirectory

DECISIONS = ["同意", "拒绝", "取消"]

# ---
def try_note(decision, path):
    calls = []
    def write():
        calls.append("写入")
        path.write_text("不加葱", encoding="utf-8")

    if decision == "同意":
        write()
    return decision, len(calls), path.exists()

# ---
for decision in DECISIONS:
    with TemporaryDirectory() as folder:
        path = Path(folder) / "note.txt"
        result = try_note(decision, path)
        print(result)
        expected = (1, True) if decision == "同意" else (0, False)
        assert result[1:] == expected
