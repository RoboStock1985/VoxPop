"""Split SPEC.md into one file per top-level section, or join such files back. Used by workflow 3 (SPEC v2).

    python docs/build/m1-planning/spec_parts.py split <spec.md> <dir>          # pre.md + 00.md, 01.md, ...
    python docs/build/m1-planning/spec_parts.py join <dir> <spec.md> [--check] # pre.md + every NN.md, in order

split refuses a directory that already holds NN.md files (pass --force to overwrite) and proves the split
re-joins byte for byte. join takes pre.md and every NN.md in numeric order, gives a part that lacks one a final
newline, and requires the top-level headings "## 0." to "## <last>." to run without a gap. --check writes nothing.
"""
import re
import sys
from pathlib import Path

HEAD = re.compile(r"^## (\d+)\. ", re.M)


def split(spec: Path, out: Path, force: bool) -> int:
    raw = spec.read_bytes()
    text = raw.decode("utf-8")
    out.mkdir(parents=True, exist_ok=True)
    if any(out.glob("[0-9][0-9].md")) and not force:
        print(f"FAIL: {out} already holds section files; pass --force to overwrite")
        return 1
    lines = text.splitlines(keepends=True)
    idx = [i for i, line in enumerate(lines) if HEAD.match(line)]
    nums = [int(HEAD.match(lines[i]).group(1)) for i in idx]
    if nums != list(range(len(nums))):
        print(f"FAIL: top-level headings are {nums}")
        return 1
    (out / "pre.md").write_bytes("".join(lines[: idx[0]]).encode("utf-8"))
    for k, (i, n) in enumerate(zip(idx, nums)):
        j = idx[k + 1] if k + 1 < len(idx) else len(lines)
        (out / f"{n:02d}.md").write_bytes("".join(lines[i:j]).encode("utf-8"))
    names = ["pre.md"] + [f"{n:02d}.md" for n in nums]
    if b"".join((out / n).read_bytes() for n in names) != raw:
        print("FAIL: the split does not re-join byte for byte")
        return 1
    print(f"split {spec} into {out}: pre.md and {len(nums)} sections (0..{nums[-1]})")
    return 0


def join(src: Path, spec: Path, check: bool) -> int:
    parts = sorted(src.glob("[0-9][0-9].md"), key=lambda p: int(p.stem))
    nums = [int(p.stem) for p in parts]
    if nums != list(range(len(nums))):
        print(f"FAIL: section files are {nums}; expected 0..{len(nums) - 1} with no gap")
        return 1
    chunks = []
    for p in [src / "pre.md"] + parts:
        t = p.read_bytes().decode("utf-8")
        chunks.append(t if t.endswith("\n") else t + "\n")
    text = "".join(chunks)
    heads = [int(m.group(1)) for m in HEAD.finditer(text)]
    if heads != nums:
        print(f"FAIL: headings in the joined text are {heads}; each NN.md must open with its one '## NN.' heading")
        return 1
    if check:
        same = spec.exists() and spec.read_bytes() == text.encode("utf-8")
        print(f"ok: {len(text.splitlines())} lines, sections 0..{nums[-1]}; {'identical to' if same else 'differs from'} {spec}")
        return 0
    spec.write_bytes(text.encode("utf-8"))
    print(f"wrote {spec}: {len(text.splitlines())} lines, sections 0..{nums[-1]}")
    return 0


def main(argv) -> int:
    if len(argv) >= 3 and argv[0] == "split":
        return split(Path(argv[1]), Path(argv[2]), "--force" in argv)
    if len(argv) >= 3 and argv[0] == "join":
        return join(Path(argv[1]), Path(argv[2]), "--check" in argv)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
