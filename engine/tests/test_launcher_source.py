"""T0 source scan of launcher/VoxPop.cs (SPEC 3.3, 4.10): the quit chain has no kill path.

The launcher is C# and cannot run here, so these tests read its source. Comments are stripped first so
that prose may say "never kill"; string literals are kept, because a `kill` command hides in one.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "launcher" / "VoxPop.cs"


def _strip_comments(text: str) -> str:
    """Drops // and /* */ comments, keeping string and char literals (verbatim strings included)."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        two = text[i:i + 2]
        if two == "//":
            while i < n and text[i] != "\n":
                i += 1
        elif two == "/*":
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif two == '@"':
            j = i + 2
            while j < n:
                if text[j] == '"':
                    if text[j + 1:j + 2] == '"':
                        j += 2
                        continue
                    break
                j += 1
            out.append(text[i:j + 1])
            i = j + 1
        elif c in "\"'":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


@pytest.fixture(scope="module")
def raw() -> str:
    return SRC.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def code(raw: str) -> str:
    return _strip_comments(raw)


def test_strip_comments_keeps_strings():
    assert _strip_comments('a("// x"); // kill\nb();') == 'a("// x"); \nb();'
    assert "kill" in _strip_comments('run("pkill");')


FORBIDDEN = {
    "Process.Kill": r"\.Kill\s*\(",
    "a Kill helper": r"\bKill\w*\s*\(",
    "TerminateProcess": r"TerminateProcess",
    "taskkill": r"taskkill",
    "pkill or killall": r"\b(pkill|killall)\b",
    "kill command or signal": r"(?i)\"kill\"|\bkill\s+-|-KILL\b|SIGKILL|SIGTERM",
    "wsl terminate or shutdown": r"--terminate|\"-t\"|--shutdown",
    "taking a process tree down": r"EntireProcessTree",
}


@pytest.mark.parametrize("name", sorted(FORBIDDEN))
def test_no_kill_path(code: str, name: str):
    found = re.findall(FORBIDDEN[name], code)
    assert not found, f"{name} found in launcher/VoxPop.cs"


def test_only_the_job_flag_names_kill(code: str):
    words = re.findall(r"\w*(?i:kill)\w*", code)
    assert words and all(w.endswith("KILL_ON_JOB_CLOSE") for w in words), set(words)


def test_job_closed_only_in_the_chain_and_session_end(code: str):
    # SPEC 3.3: the Job Object is closed in the quit chain's last step, at session end, and on a failed spawn.
    assert code.count(".CloseJob(") == 2
    assert "bool leave = await AskAsync" in code
    assert "if (leave" in code
    assert "internal void StopNow()" in code


def test_old_escalation_is_gone(code: str):
    for name in ("ShutdownGrace", "StdinGrace", "JobKillGrace", "EndProcessAsync", "KillEngine",
                 "EngineCommandLinePattern"):
        assert name not in code


def test_quit_chain_steps(code: str):
    assert "--query-gpu=memory.used --format=csv,noheader,nounits" in code
    assert "WaitForExit(10000)" in code                        # step 1: 10 s, then abandoned
    assert '"/api/v1/admin/queue"' in code and '{ "action", "pause" }' in code   # step 2
    assert '"/api/v1/admin/shutdown"' in code and '{ "mode", reason == "session_ending"' in code  # step 3
    assert '"quit"' in code and '"restart"' in code
    assert "Timeouts.Request" in code and "TimeSpan.FromSeconds(5);" in code
    assert 'StartsWith("VP_STOPPING "' in code                  # step 4
    assert "BackstopAfterDeadline = TimeSpan.FromSeconds(30)" in code
    assert "BackstopNoLine = TimeSpan.FromSeconds(60)" in code
    assert "i < 6" in code and "Thread.Sleep(500)" in code and "best.Value - 16" in code   # step 6


def test_drain_texts(code: str):
    for text in ("Finishing the current line", "Unloading models\\u2026", "Closing\\u2026",
                 "Keep waiting", "Stop it (may need a WSL restart, which you run)",
                 "VoxPop never stops ", "a GPU process in the middle of a step, because that can wedge the card.",
                 "The engine isn't reporting progress.",
                 "Close VoxPop and let the engine finish in WSL",
                 "/decision", '"stop"'):
        assert text in code, text


def test_methods_and_receipt(code: str):
    for text in ('"graceful"', '"exited"', '"left_running"', "(nothing was loaded)",
                 "The engine is still finishing in WSL.", "The GPU needs a WSL restart, which you run.",
                 "released < 51"):
        assert text in code, text
    assert '"killed"' not in code and '"stdin EOF"' not in code


def test_fake_root_removed_by_pattern_after_graceful_end(code: str):
    assert r"^/tmp/vp-(launcher-fake|selftest)-[0-9a-f]{8}$" in code
    assert '"/bin/rm", "-rf", "--"' in code
    assert "report.Graceful" in code
    # step 7 before step 8: the mutex is released, then the balloon, then the root is removed
    order = [code.index(t) for t in ("instance.Release()", 'Notify("VoxPop closed"', "fakeRoot.Remove(paths)")]
    assert order == sorted(order)


def test_helpers_are_abandoned_not_killed(code: str):
    assert code.count("left to end") >= 2
