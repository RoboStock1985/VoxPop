"""Join docs/build/m1-planning/spec-work/{pre,00..20}.md back into docs/SPEC.md (the fold's assembly step).

    python docs/build/m1-planning/assemble_spec.py --check   # join in memory, check, write nothing
    python docs/build/m1-planning/assemble_spec.py           # join and write docs/SPEC.md

Each part keeps its bytes; a part that doesn't end with a newline gets one, so no heading can merge into the
line before it. The joined text must still have the top-level headings "## 0." to "## 20." in order.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / "spec-work"
OUT = HERE.parents[1] / "SPEC.md"
NAMES = ["pre.md"] + [f"{i:02d}.md" for i in range(21)]


def joined() -> str:
    parts = []
    for name in NAMES:
        text = (WORK / name).read_bytes().decode("utf-8")
        if not text.endswith("\n"):
            text += "\n"
        parts.append(text)
    return "".join(parts)


def main() -> int:
    text = joined()
    nums = [int(m.group(1)) for m in re.finditer(r"^## (\d+)\. ", text, re.M)]
    if nums != list(range(21)):
        print(f"FAIL: top-level headings are {nums}, expected 0..20 in order")
        return 1
    if "--check" in sys.argv:
        same = OUT.exists() and OUT.read_bytes() == text.encode("utf-8")
        print(f"ok: {len(text.splitlines())} lines; {'identical to' if same else 'differs from'} {OUT}")
        return 0
    OUT.write_bytes(text.encode("utf-8"))
    print(f"wrote {OUT}: {len(text.splitlines())} lines")
    return 0


if __name__ == "__main__":
    sys.exit(main())
