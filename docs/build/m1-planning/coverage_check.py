"""Check that SPEC v2's authors account for every M1 requirement exactly once. Used by workflow 3's reviewers.

    python docs/build/m1-planning/coverage_check.py        # prints a summary, writes spec-v2/coverage-report.md

Reads inputs/req-m1a.json, req-m1b.json, req-m1c.json and req-cross.json (the requirement ids) and every
spec-v2/coverage/<author>.json, shaped {"author": "A1", "met": [{"id": "A-001", "where": "§23.2"}],
"deferred": [{"id": "A-010", "why": "..."}]} (a bare id string is accepted in "met"). Reports requirements nobody
claims, requirements claimed more than once, unknown ids, and every deferral with its reason. Exit code 1 if any
requirement is unclaimed or claimed twice.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REQ_FILES = ["req-m1a", "req-m1b", "req-m1c", "req-cross"]


def main() -> int:
    reqs = {}
    for name in REQ_FILES:
        data = json.loads((HERE / "inputs" / f"{name}.json").read_text(encoding="utf-8"))
        for r in data["requirements"]:
            reqs[r["id"]] = r
    claims = defaultdict(list)
    bad_files = []
    cov_dir = HERE / "spec-v2" / "coverage"
    for f in sorted(cov_dir.glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:  # a half-written file from a cut-off run
            bad_files.append(f"{f.name}: {e}")
            continue
        who = data.get("author", f.stem)
        for x in data.get("met", []):
            rid = x if isinstance(x, str) else x.get("id")
            claims[rid].append((who, "met", "" if isinstance(x, str) else x.get("where", "")))
        for x in data.get("deferred", []):
            claims[x.get("id")].append((who, "deferred", x.get("why", "")))
    unclaimed = [i for i in reqs if i not in claims]
    double = {i: v for i, v in claims.items() if i in reqs and len(v) > 1}
    unknown = sorted(i for i in claims if i not in reqs)
    deferred = [(i, w, why) for i, v in claims.items() for (w, kind, why) in v if kind == "deferred"]
    met = sum(1 for i, v in claims.items() if i in reqs and any(k == "met" for _, k, _ in v))

    lines = [
        "# SPEC v2 requirement coverage",
        "",
        f"Requirements: {len(reqs)}. Met: {met}. Deferred with a reason: {len(deferred)}. "
        f"Unclaimed: {len(unclaimed)}. Claimed more than once: {len(double)}. Unknown ids: {len(unknown)}.",
        "",
    ]
    if bad_files:
        lines += ["## Coverage files that don't parse", ""] + [f"- {b}" for b in bad_files] + [""]
    lines += ["## Unclaimed", ""] + [f"- {i}: {reqs[i]['text'][:160]}" for i in unclaimed] + [""]
    lines += ["## Claimed more than once", ""] + [f"- {i}: {v}" for i, v in double.items()] + [""]
    lines += ["## Unknown ids", ""] + [f"- {i}" for i in unknown] + [""]
    lines += ["## Deferred", "", "| Requirement | Author | Why |", "|---|---|---|"]
    lines += [f"| {i} | {w} | {why.replace('|', '/')[:300]} |" for i, w, why in sorted(deferred)]
    out = HERE / "spec-v2" / "coverage-report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(lines[2])
    if bad_files:
        print("unparseable:", "; ".join(bad_files))
    print(f"report: {out}")
    return 1 if unclaimed or double else 0


if __name__ == "__main__":
    sys.exit(main())
