"""Print only the named sections of docs/SPEC.md, so a build unit never reads the whole spec.

Usage: python docs/build/spec_excerpt.py 1.2 6 12.3 [--list]
  A section number like "6" prints all of "## 6." ; "6.3" prints "### 6.3" and its sub-sections;
  "§6.3", "SPEC §6.3" and "6.3 Title" are accepted too. --list prints the heading outline only.
"""
import re
import sys
from pathlib import Path

SPEC = Path(__file__).resolve().parents[1] / "SPEC.md"


def headings(lines):
    out = []
    for i, line in enumerate(lines):
        m = re.match(r"^(#{2,4}) (?:§)?(\d+(?:\.\d+)*)[.\s]", line)
        if m:
            out.append((i, len(m.group(1)), m.group(2)))
    return out


def section(lines, heads, number):
    for k, (start, level, num) in enumerate(heads):
        if num == number:
            end = len(lines)
            for start2, level2, _ in heads[k + 1:]:
                if level2 <= level:
                    end = start2
                    break
            return "".join(lines[start:end])
    return f"[section {number} not found in SPEC.md]\n"


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    lines = SPEC.read_text(encoding="utf-8").splitlines(keepends=True)
    heads = headings(lines)
    if "--list" in argv:
        for i, level, num in heads:
            print("  " * (level - 2) + lines[i].strip()[:110])
        return 0
    wanted = []
    for a in argv:
        m = re.search(r"(\d+(?:\.\d+)*)", a)
        if m and m.group(1) not in wanted:
            wanted.append(m.group(1))
    if not wanted:
        print(__doc__)
        return 2
    for num in wanted:
        sys.stdout.write(section(lines, heads, num).rstrip() + "\n\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
