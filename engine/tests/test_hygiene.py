"""Copy hygiene (SPEC 1.1.1): no file git would track outside docs/ names the sister app.

Scans every file `git ls-files --cached --others --exclude-standard` lists (so untracked files
that are not ignored count, D7), skipping docs/. Patterns are built from fragments so this file
passes its own scan.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

_A = "lyre" + "bird"
_B = "music" + "prompter"
_CS = "Chapter" + "Stream"
PATTERNS = [
    re.compile(_A, re.I),
    re.compile(_B, re.I),
    re.compile(r"\bLB_"),
    re.compile(r"repos[\\/]" + _CS),
]

# path (repo-relative, forward slashes) -> reason. Only files the SPEC lets name the sister app.
EXCEPTIONS: dict[str, str] = {
    "engine/voxpop_engine/envcheck.py":
        "FORBIDDEN_PATHS: the environment check proves no env path points into another app",
    "setup/envs/control/requirements.in":
        "header comment records which pins were taken from the sister app's lock (env-control "
        "unit; reword it and drop this exception)",
    "engine/tests/fixtures/proc/other_apps.json":
        "SPEC 4.4: /proc fixtures of the sister app and other servers, which never match",
    "engine/voxpop_engine/lease.py":
        "SPEC 10.2, 10.3.8, 11: the GPU lease is shared with the sister app; its app id and "
        "engine module identify it as a holder, and the replaced-lease notice names it",
    "engine/tests/fixtures/lease/sister_holder.json":
        "SPEC 11.3 C2: a holder note as the sister app writes it, which VoxPop must read",
    "engine/tests/fixtures/lease/sister_waiter.json":
        "SPEC 11.3 C2: a waiter note as the sister app writes it, which VoxPop must read",
    "ui/tests/storage.test.ts":
        "SPEC 1.1.1: storage keys are voxpop.* with no legacy migration; the test proves the "
        "sister app's old keys are never adopted, so it must name them",
    "ui/src/lib/storage.ts":
        "header comment states the no-migration rule by naming the sister app (skel-ui-lib "
        "unit; reword it and drop this exception)",
    "engine/voxpop_engine/foreign_apps.py":
        "SPEC 10.8.5: the foreign-GPU guard's table of other apps is the one module that names "
        "the sister app (its GPU worker, its lease-sharing field and its notices)",
    "engine/tests/fixtures/guard/tables.json":
        "SPEC 10.11.1: the guard's fixture process tables include the sister app's processes",
    "engine/tests/fixtures/guard/scenarios.json":
        "SPEC 10.8.4, 10.8.7: scripted guard runs expect the sister app's key and sharing state",
    f"tools/{_A}_patch.sh":
        "SPEC 11.4: the dev-only tool that builds and tests the sister app's lease patch in a "
        "throwaway clone, so it names that app's repository, package and variables",
    "tools/lease_conformance.py":
        "SPEC 11.3: the dev-only conformance script runs C3, C5 and C7 against the sister app's "
        "patched lease module in the throwaway clone, so it names that app, its app id and its "
        "package path",
    f"patches/{_A}-gpu-lease-v1.diff":
        "SPEC 11.4: the owner's diff for the sister app's repository; it is that app's code",
    # Added by the units that need them, e.g. the sweep fixtures (SPEC 9).
}


def _files() -> list[str]:
    try:
        out = subprocess.run(
            ["git", "-C", str(REPO), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            capture_output=True, check=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        pytest.skip(f"git is not usable here: {exc}")
    names = [n for n in out.decode("utf-8", "surrogateescape").split("\0") if n]
    return sorted(n for n in set(names) if not n.startswith("docs/") and (REPO / n).is_file())


def test_no_sister_app_names_outside_docs() -> None:
    hits: list[str] = []
    for name in _files():
        if name in EXCEPTIONS:
            continue
        data = (REPO / name).read_bytes()
        if b"\0" in data:
            continue  # binary
        text = data.decode("utf-8", "replace")
        for lineno, line in enumerate(text.splitlines(), 1):
            if any(p.search(line) for p in PATTERNS):
                hits.append(f"{name}:{lineno}: {line.strip()[:100]}")
    assert not hits, "copy hygiene violations:\n" + "\n".join(hits)


def test_exceptions_exist_and_have_reasons() -> None:
    for name, reason in EXCEPTIONS.items():
        assert reason.strip(), name
        assert (REPO / name).is_file(), f"stale exception: {name}"


def test_gitignore_keeps_fixture_dbs() -> None:
    probe = "engine/tests/fixtures/db/x.db"
    r = subprocess.run(["git", "-C", str(REPO), "check-ignore", "-q", probe])
    assert r.returncode == 1, "fixture databases must not be ignored"
    r = subprocess.run(["git", "-C", str(REPO), "check-ignore", "-q", "engine/other.db"])
    assert r.returncode == 0
