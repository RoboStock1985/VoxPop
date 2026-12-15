"""``tools/gpu_window.py`` ``machine-baseline``, ``kit-check`` and the fixed texts (SPEC §17.2,
§17.3).

``machine-baseline`` runs on a fixture shell: every §17.2 section renders, in the table's order,
with each command and its redacted raw output, or ``not_measurable`` with the reason. The real
shell's dispatch is checked with stand-ins for ``run_helper`` and ``run_powershell``, and every
probe is read-only (PowerShell ``Get-*`` cmdlets, known programs) with nothing that creates a
CUDA context. ``kit-check`` runs on kits written here: a good kit is accepted, confirmations carry
over while files are unchanged, and each defect of a bad kit is reported.

Nothing here reaches the real machine: an autouse guard records any call of PowerShell, of a
helper program, of the real card's readings or of the real machine, and fails the test; the real
lease directory is guarded too. Notes and kits are written under ``tmp_path`` only.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile as sf

from tests.helpers.tools import load_tool
from voxpop_engine import gpu, helpers, interop, lease, redact
from voxpop_engine.config import Paths

gw = load_tool("gpu_window")
REAL_SHELL = gw.real_shell   # saved before the autouse guard replaces it

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
AT = "2026-12-10T12:00:00.000Z"
KEYS = ["r01"] + [f"g{i:02d}" for i in range(1, 11)] + ["p01"]
TEXTS = gw.text_map(gw.load_texts())
RATE = 44100

SECTIONS = [
    ("windows", "Windows build, WSL version, `.wslconfig`"),
    ("gpu", "GPU and driver"),
    ("display_events", "Display-driver events"),
    ("live_kernel_reports", "Live kernel reports"),
    ("disk", "Disk"),
    ("ports", "Ports"),
    ("sysmem_fallback", "CUDA sysmem fallback policy"),
    ("wsl", "WSL"),
    ("gpu_wsl", "GPU from WSL"),
    ("toolkits", "Toolkits"),
    ("tools", "Tools"),
    ("kernel_log", "Kernel log"),
    ("model_cache", "Model cache"),
]

MANIFEST = json.dumps({
    "updated": "2026-12-08T13:42:59Z",
    "models": {
        "chatterbox": {"bytes": 10658154917, "files": 14, "repo": "ResembleAI/chatterbox",
                       "revision": "5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18",
                       "status": "verified", "verified": "2026-12-08T12:51:00Z"},
        "whisper-large-v3": {"bytes": 3087284237, "files": 6,
                             "repo": "Systran/faster-whisper-large-v3",
                             "revision": "edaa852ec7e145841d8ffdb056a99866b5f0a478",
                             "status": "verified", "verified": "2026-12-08T12:52:00Z"},
    },
    "files": {"a": {}, "b": {}, "c": {}},
})

# Each probe's raw output as the real machine might print it: a string (an exec probe exits 0), an
# error (the probe can't run: ``not_measurable``), or an output with its exit code.
OUT: dict[str, Any] = {
    "windows.os": "Caption                : Microsoft Windows 11 Home\n"
                  "Version                : 10.0.26200\n"
                  "BuildNumber            : 26200.7462\n"
                  "DisplayVersion         : 25H2\n"
                  "OSArchitecture         : 64-bit\n",
    "windows.wsl_version": "WSL version: 2.6.1.0\nKernel version: 6.6.87.2-1\n"
                           "Windows version: 10.0.26200.7462\n",
    "windows.wslconfig": "# C:\\Users\\owner\\.wslconfig\n[wsl2]\nmemory=96GB\nswap=16GB\n",
    "gpu.smi_q": "==============NVSMI LOG==============\n"
                 "Driver Version                            : 591.44\n"
                 "CUDA Version                              : 13.1\n"
                 "    Product Name                          : NVIDIA GeForce RTX 5090\n",
    "gpu.smi_query": "name, driver_version, memory.total [MiB], memory.used [MiB], "
                     "utilization.gpu [%], temperature.gpu, power.draw [W], clocks.current.sm "
                     "[MHz], clocks.current.memory [MHz]\n"
                     "NVIDIA GeForce RTX 5090, 591.44, 32607 MiB, 1650 MiB, 3 %, 41, 31.02 W, "
                     "532 MHz, 405 MHz\n",
    "events.display": "1 events from providers nvlddmkm and Display in the System log since "
                      "2026-06-13\n       1 x nvlddmkm, 4101\n"
                      "2026-11-02T21:14:03Z  nvlddmkm   4101  Warning     Display driver "
                      "nvlddmkm stopped responding and has successfully recovered.\n",
    "events.live_kernel": {"error": "powershell.exe failed (exit code 1): Attempted to perform "
                                    "an unauthorized operation."},
    "lkr.list": "1 files under C:\\Windows\\LiveKernelReports\n"
                "2026-11-02T21:14:05Z          1048576 bytes  WATCHDOG\\WATCHDOG-20261102.dmp\n",
    "disk.c": "C: free 812.4 GiB of 1,862.4 GiB (872308588544 of 1999738974208 bytes)\n",
    "disk.wsl": "DistributionName: Ubuntu (default) (this distro)\n"
                "  BasePath: C:\\Users\\owner\\AppData\\Local\\wsl\\{0a1b}\n"
                "  Version:  2\n  ext4.vhdx: 214748364800 bytes (200.0 GiB)\n",
    "ports.windows": "LocalAddress                               Port      PID  Process\n"
                     "127.0.0.1                                  8188     9200  python\n",
    "ports.wsl": "State  Recv-Q Send-Q Local Address:Port Peer Address:Port\n"
                 "LISTEN 0      4096       127.0.0.1:8765      0.0.0.0:*\n",
    "wsl.uname": "Linux host 6.6.87.2-microsoft-standard-WSL2 #1 SMP x86_64 GNU/Linux\n",
    "wsl.os_release": 'PRETTY_NAME="Ubuntu 24.04.3 LTS"\nNAME="Ubuntu"\nVERSION_ID="24.04"\n',
    "wsl.nproc": "32\n",
    "wsl.meminfo": "MemTotal:       98765432 kB\nMemFree:        12345678 kB\n"
                   "MemAvailable:   87654321 kB\nBuffers:          123456 kB\n"
                   "SwapTotal:      16777216 kB\nSwapFree:       16777216 kB\n",
    "wsl.cpu": "processor\t: 0\nvendor_id\t: AuthenticAMD\n"
               "model name\t: AMD Ryzen 9 9950X 16-Core Processor\nprocessor\t: 1\n"
               "model name\t: AMD Ryzen 9 9950X 16-Core Processor\n",
    "gpu_wsl.smi": "memory.total [MiB], memory.used [MiB]\n32607 MiB, 1650 MiB\n",
    "toolkits.ls": "bin\ncuda\ncuda-12.8\netc\ninclude\nlib",
    "toolkits.nvcc.cuda-12.8": "nvcc: NVIDIA (R) Cuda compiler driver\n"
                               "Cuda compilation tools, release 12.8, V12.8.93\n",
    "tools.ffmpeg": "ffmpeg version 6.1.1-3ubuntu5 Copyright (c) 2000-2023 the FFmpeg "
                    "developers\n",
    "tools.uv": {"error": "uv isn't installed here (not on PATH)"},
    "kernel.dmesg": {"output": "dmesg: read kernel buffer failed: Operation not permitted",
                     "exit_code": 1},
    "kernel.kmsg": "readable: /dev/kmsg opened read-only; one record read (88 bytes, not kept)",
    "kernel.dmesg_restrict": "1\n",
    "models.manifest": MANIFEST,
}


class FixtureShell:
    """Answers each probe from ``outputs`` (keyed by probe id); records the ids it ran and any
    probe it had no fixture for."""

    def __init__(self, outputs: dict[str, Any]) -> None:
        self.outputs = outputs
        self.ran: list[str] = []
        self.unknown: list[str] = []

    def run(self, probe: Any) -> Any:
        self.ran.append(probe.id)
        if probe.id not in self.outputs:
            self.unknown.append(probe.id)
            raise gw.ProbeError(f"no fixture for {probe.id}")
        value = self.outputs[probe.id]
        if isinstance(value, dict) and "error" in value:
            raise gw.ProbeError(value["error"])
        if isinstance(value, dict):
            return gw.ProbeOutput(value["output"], value["exit_code"])
        return gw.ProbeOutput(value, 0 if probe.kind == "exec" else None)


# ---------------------------------------------------------------------------
# Guards
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _real_lease_guard() -> Iterator[None]:
    real = lease.forbid_real_lease_dir()
    lease.clear_guard_hits()
    try:
        yield
    finally:
        hits = lease.guard_hits()
        lease.allow_paths(real)
        lease.clear_guard_hits()
    assert not hits, f"the real lease directory was touched: {hits}"


@pytest.fixture(autouse=True)
def _no_real_machine(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """PowerShell, helper programs, the real card and the real machine are out of reach (§9.7.1).
    A probe swallows its errors (it becomes ``not_measurable``), so every reach is recorded and
    fails the test at teardown."""
    reached: list[str] = []

    def refuse(name: str) -> Any:
        def stub(*args: Any, **kwargs: Any) -> Any:
            reached.append(name)
            raise AssertionError(f"a T0 test reached the real machine: {name}")
        return stub

    monkeypatch.setattr(interop, "run_powershell", refuse("interop.run_powershell"))
    monkeypatch.setattr(interop, "set_tool_env", lambda env: None)
    monkeypatch.setattr(helpers, "run_helper", refuse("helpers.run_helper"))
    monkeypatch.setattr(gpu, "real_readings", refuse("gpu.real_readings"))
    monkeypatch.setattr(gw, "real_machine", refuse("gpu_window.real_machine"))
    monkeypatch.setattr(gw, "spawn_keeper", refuse("gpu_window.spawn_keeper"))
    monkeypatch.setattr(gw, "real_shell", refuse("gpu_window.real_shell"))
    yield reached
    assert not reached, f"the real machine was reached: {reached}"


def _entry(doc: dict[str, Any], probe_id: str) -> dict[str, Any]:
    return next(e for s in doc["sections"] for e in s["entries"] if e["id"] == probe_id)


def _section(doc: dict[str, Any], key: str) -> dict[str, Any]:
    return next(s for s in doc["sections"] if s["key"] == key)


def _collect(outputs: dict[str, Any] | None = None, **kwargs: Any) -> tuple[dict[str, Any],
                                                                             FixtureShell]:
    shell = FixtureShell(OUT if outputs is None else outputs)
    kwargs.setdefault("sysmem_fallback", "Prefer No Sysmem Fallback; no program entries")
    doc = gw.collect_baseline(shell, models_dir=Path("/models"), now=NOW, distro="Ubuntu",
                              **kwargs)
    return doc, shell


# ---------------------------------------------------------------------------
# The fixed texts
# ---------------------------------------------------------------------------

def test_texts_v1_are_the_fixed_texts() -> None:
    doc = gw.load_texts()
    assert (doc["schema"], doc["version"], doc["language"]) == (1, "v1", "en-GB")
    assert gw.TEXTS_FILE.name == "texts-v1.json"
    assert list(TEXTS) == KEYS
    roles = {t["key"]: t["role"] for t in doc["texts"]}
    assert roles == {k: "reference" if k == "r01" else "passage" if k == "p01" else "golden"
                     for k in KEYS}
    for key, text in TEXTS.items():
        assert text and text == text.strip() and "  " not in text, key
        assert not any(ch.isdigit() for ch in text), f"{key}: spoken form has no digits"
        assert text[-1] in ".!?", key
    assert all(t["purpose"] for t in doc["texts"])
    assert 300 <= len(TEXTS["g05"]) <= 350          # near the 350-character limit
    assert 190 <= gw.count_words(TEXTS["p01"]) <= 210   # about 200 words
    prompt = doc["texts"][0]["prompt_text"]
    assert TEXTS["r01"].startswith(prompt) and prompt.count(". ") == 1 and prompt.endswith(".")
    assert "\u2014" in TEXTS["g09"] and ":" in TEXTS["g07"] and ";" in TEXTS["g07"]
    assert TEXTS["g02"].count('"') == 4 and TEXTS["g10"].count("?") == 1
    assert 450 <= sum(gw.count_words(t) for t in TEXTS.values()) <= 550


# ---------------------------------------------------------------------------
# machine-baseline
# ---------------------------------------------------------------------------

def test_baseline_renders_every_section_with_commands_and_raw_output() -> None:
    doc, shell = _collect()
    assert not shell.unknown
    assert (doc["schema"], doc["kind"], doc["date"], doc["measured_at"]) == (
        1, "machine-baseline", "2026-12-10", AT)
    assert [(s["key"], s["title"]) for s in doc["sections"]] == SECTIONS
    assert all(s["spec"] for s in doc["sections"])
    assert doc["counts"] == {"checks": 27, "measured": 25, "not_measurable": 2}

    note = gw.render_baseline(doc)
    assert note.startswith("# Machine baseline, 2026-12-10\n")
    heads = [note.index(f"\n## {i}. {title}\n") for i, (_, title) in enumerate(SECTIONS, 1)]
    assert heads == sorted(heads)
    summary = note[note.index("## Summary"):heads[0]]
    assert len(re.findall(r"^\| \d+ \|", summary, re.M)) == len(SECTIONS)
    for sec in doc["sections"]:
        assert sec["entries"], sec["key"]
        for e in sec["entries"]:
            assert f"### {e['title']}\n" in note
            assert e["command"].strip() in note
            if e["output"]:
                assert e["output"].strip() in note
            if e["state"] == gw.NOT_MEASURABLE:
                assert f"**not_measurable**: {e['reason']}" in note

    # Raw output kept, as printed.
    assert "NVIDIA GeForce RTX 5090, 591.44, 32607 MiB" in note
    assert "Display driver nvlddmkm stopped responding" in note
    assert "Cuda compilation tools, release 12.8, V12.8.93" in note
    assert _entry(doc, "windows.os")["lang"] == "powershell"
    assert "Get-CimInstance Win32_OperatingSystem" in _entry(doc, "windows.os")["command"]
    assert _entry(doc, "gpu.smi_query")["command"] == (
        "nvidia-smi.exe --query-gpu=name,driver_version,memory.total,memory.used,"
        "utilization.gpu,temperature.gpu,power.draw,clocks.sm,clocks.mem --format=csv")
    # Digests print what their shown command prints.
    assert _entry(doc, "wsl.meminfo")["output"].split() == [
        "MemTotal:", "98765432", "kB", "MemAvailable:", "87654321", "kB",
        "SwapTotal:", "16777216", "kB"]
    assert _entry(doc, "wsl.cpu")["output"] == "model name\t: AMD Ryzen 9 9950X 16-Core Processor"
    manifest = _entry(doc, "models.manifest")["output"].splitlines()
    assert manifest[0] == ("updated 2026-12-08T13:42:59Z: 2 models, 2 verified, 13.7 GB in all; "
                           "3 file records")
    assert "ResembleAI/chatterbox@5bb1f6ee  14 files  10.66 GB" in manifest[1]
    assert _entry(doc, "kernel.dmesg")["output"] == (
        "not readable: exit code 1: dmesg: read kernel buffer failed: Operation not permitted")
    assert _entry(doc, "kernel.dmesg")["state"] == gw.MEASURED
    # The toolkit listing drives nvcc, and records the pinned toolkit.
    toolkits = _section(doc, "toolkits")
    assert [e["id"] for e in toolkits["entries"]] == ["toolkits.ls", "toolkits.nvcc.cuda-12.8"]
    assert "`/usr/local/cuda-12.8`: present" in toolkits["facts"]
    assert "`/usr/local/cuda-12.8`: present" in note
    # not_measurable, with the reason, and the baseline went on.
    lke = _entry(doc, "events.live_kernel")
    assert lke["state"] == gw.NOT_MEASURABLE and "unauthorized operation" in lke["reason"]
    assert lke["output"] is None
    uv = _entry(doc, "tools.uv")
    assert uv["state"] == gw.NOT_MEASURABLE
    assert uv["reason"] == "uv isn't installed here (not on PATH)"
    assert "| 3 | Display-driver events | 1 of 2 measured; `not_measurable`: Get-WinEvent: " \
           "Application log, LiveKernelEvent |" in note
    # The sysmem fallback policy, as the owner reported it.
    sysmem = _entry(doc, "sysmem_fallback")
    assert sysmem["state"] == gw.MEASURED
    assert sysmem["output"].startswith("as reported by the owner: Prefer No Sysmem Fallback; no "
                                       "program entries")
    assert doc["sysmem_fallback"] == {"reported": "Prefer No Sysmem Fallback; no program entries",
                                      "value": "prefer_no_fallback"}
    assert json.loads(json.dumps(doc)) == doc


def test_baseline_redacts_commands_outputs_and_reasons() -> None:
    hf = "hf_" + "Q" * 24
    bearer = "Bearer " + "z" * 20
    live = "live-secret-" + "k" * 12
    redact.register_secret(live)
    try:
        outputs = dict(OUT)
        outputs["windows.wslconfig"] = f"[wsl2]\nmemory=96GB\n# HF_TOKEN={hf}\n"
        outputs["ports.wsl"] = f"Authorization: {bearer}\nLISTEN 0 4096 127.0.0.1:8765\n"
        outputs["wsl.os_release"] = f'NAME="Ubuntu"\nNOTE="{live}"\n'
        outputs["events.live_kernel"] = {"error": "failed: https://example.test/x?token=abc123def"}
        doc, _ = _collect(outputs, sysmem_fallback=f"Driver Default {live}")
        note = gw.render_baseline(doc)
        dumped = json.dumps(doc)
    finally:
        redact.unregister_secret(live)
    for secret in (hf, "z" * 20, live, "abc123def"):
        assert secret not in note and secret not in dumped, secret
    assert "# HF_TOKEN=[redacted]" in note
    assert "Authorization: [redacted]" in note
    assert 'NOTE="[redacted]"' in note
    assert _entry(doc, "events.live_kernel")["reason"] == (
        "failed: https://example.test/x?[redacted]")
    assert doc["sysmem_fallback"]["reported"] == "Driver Default [redacted]"


def test_baseline_without_the_owners_reading_or_toolkits() -> None:
    outputs = dict(OUT, **{"toolkits.ls": "bin\netc\nlib"})
    doc, _ = _collect(outputs, sysmem_fallback=None)
    sysmem = _entry(doc, "sysmem_fallback")
    assert sysmem["state"] == gw.NOT_MEASURABLE and sysmem["reason"] == gw.SYSMEM_UNREPORTED
    assert doc["sysmem_fallback"] == {"reported": None, "value": gw.NOT_MEASURABLE}
    note = gw.render_baseline(doc)
    assert f"| 7 | CUDA sysmem fallback policy | `not_measurable`: {gw.SYSMEM_UNREPORTED} |" in note
    toolkits = _section(doc, "toolkits")
    assert [e["id"] for e in toolkits["entries"]] == ["toolkits.ls"]
    assert toolkits["facts"] == ["`cuda-*` toolkits in /usr/local: none",
                                 "`/usr/local/cuda-12.8`: absent"]

    outputs["toolkits.ls"] = {"error": "cannot list /usr/local: Permission denied"}
    outputs["models.manifest"] = "{not json"
    doc, _ = _collect(outputs)
    assert _section(doc, "toolkits")["facts"] == [
        "`/usr/local/cuda-12.8`: not_measurable (the listing failed)"]
    manifest = _entry(doc, "models.manifest")
    assert manifest["state"] == gw.NOT_MEASURABLE
    assert manifest["reason"].startswith("MANIFEST.json isn't valid JSON")
    assert manifest["command"] == "read /models/MANIFEST.json (summary)"


@pytest.mark.parametrize(("reported", "value"), [
    ("Prefer No Sysmem Fallback", "prefer_no_fallback"),
    ("global: prefer no sysmem fallback; python.exe: Driver Default", "prefer_no_fallback"),
    ("Prefer Sysmem Fallback", "prefer_fallback"),
    ("Driver Default", "driver_default"),
    ("prefer_fallback", "prefer_fallback"),
    ("I couldn't find the setting", None),
    ("  ", None),
])
def test_sysmem_value(reported: str, value: str | None) -> None:
    assert gw.sysmem_value(reported) == value


def test_probes_are_read_only_and_never_create_a_cuda_context() -> None:
    programs = {"wsl.exe", "nvidia-smi.exe", gw.WSL_SMI, "ss", "uname", "nproc", "ffmpeg", "uv",
                "dmesg"}
    verbs = {"Get", "Test", "Join", "Sort", "Group", "ForEach", "Select", "Where"}
    sections = gw.baseline_sections(Path("/models"), distro="Ubuntu")
    assert [(s.key, s.title) for s in sections] == SECTIONS
    probes = [p for s in sections for p in s.probes]
    assert len({p.id for p in probes}) == len(probes)
    for p in probes:
        assert p.kind in {"powershell", "exec", "read", "list", "kmsg"}, p.id
        if p.kind == "exec":
            assert p.arg[0] in programs, p.id
        if p.kind == "powershell":
            used = set(re.findall(r"\b([A-Z][A-Za-z]+)-[A-Z][A-Za-z]+", p.arg))
            assert used <= verbs, (p.id, used - verbs)
            assert "__" not in p.arg, p.id   # every placeholder was filled
    assert gw.nvcc_probe("cuda-12.8").arg == ("/usr/local/cuda-12.8/bin/nvcc", "--version")
    disk = next(p for p in probes if p.id == "disk.wsl")
    assert "-eq 'Ubuntu'" in disk.arg
    odd = next(p for p in gw.baseline_sections(Path("/m"), distro="x'; Remove-Item C:\\")[4].probes
               if p.id == "disk.wsl")
    assert "-eq ''" in odd.arg and "Remove-Item" not in odd.arg


def test_real_shell_dispatch(tmp_path: Path) -> None:
    calls: list[Any] = []
    win = tmp_path / "tool.exe"
    lin = tmp_path / "tool"
    for p in (win, lin):
        p.write_text("")

    def run(argv: list[str], *, timeout: float, env: Any, cwd: Any, name: str) -> Any:
        calls.append({"argv": argv, "timeout": timeout, "env": env, "cwd": cwd, "name": name})
        if argv[0] == str(win):
            return helpers.HelperResult(tuple(argv), 0,
                                        "\ufeffWSL version: 2.6.1.0\r\n".encode("utf-16-le"), b"")
        return helpers.HelperResult(tuple(argv), 3, b"partial\n", b"boom: no device\n")

    def powershell(script: str, timeout: float) -> str:
        calls.append({"script": script, "timeout": timeout})
        if "fail" in script:
            raise interop.InteropError("powershell.exe failed (exit code 1): Access is denied")
        return "line one\r\nline two\r\n"

    shell = gw.RealShell({"PATH": "/usr/bin"}, run=run, powershell=powershell)
    out = shell.run(gw.Probe("w", "w", "exec", (str(win), "--version"), timeout_s=7.0))
    assert out == gw.ProbeOutput("WSL version: 2.6.1.0\n", 0)
    windows_cwd = "/mnt/c" if Path("/mnt/c").is_dir() else None
    assert calls[-1] == {"argv": [str(win), "--version"], "timeout": 7.0,
                         "env": {"PATH": "/usr/bin"}, "cwd": windows_cwd, "name": "tool.exe"}
    entry = gw.run_probe(shell, gw.Probe("l", "l", "exec", (str(lin), "-x")))
    assert calls[-1]["cwd"] is None
    assert entry["state"] == gw.NOT_MEASURABLE and entry["exit_code"] == 3
    assert entry["output"] == "partial\nboom: no device"
    assert entry["reason"] == "exit code 3: partial"

    out = shell.run(gw.Probe("p", "p", "powershell", "Get-Date", timeout_s=9.0))
    assert out == gw.ProbeOutput("line one\nline two\n")
    assert calls[-1]["script"].startswith("try { [Console]::OutputEncoding")
    assert calls[-1]["script"].endswith("\nGet-Date") and calls[-1]["timeout"] == 9.0
    with pytest.raises(gw.ProbeError, match="Access is denied"):
        shell.run(gw.Probe("p", "p", "powershell", "fail"))

    n = len(calls)
    with pytest.raises(gw.ProbeError, match="isn't installed here"):
        shell.run(gw.Probe("x", "x", "exec", ("no-such-program-for-voxpop", "--version")))
    with pytest.raises(gw.ProbeError, match="doesn't exist"):
        shell.run(gw.Probe("x", "x", "exec", (str(tmp_path / "missing"), "--version")))
    # A toolkit without nvcc: the absence is the answer, not a failure to measure.
    entry = gw.run_probe(shell, gw.nvcc_probe("cuda-voxpop-test-none"))
    assert entry["state"] == gw.MEASURED and entry["output"] == (
        "no compiler: /usr/local/cuda-voxpop-test-none/bin/nvcc doesn't exist (this toolkit has "
        "no nvcc)")
    assert len(calls) == n   # nothing ran

    (tmp_path / "f.txt").write_text("hello\n")
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "b").write_text("")
    (tmp_path / "d" / "a").write_text("")
    assert shell.run(gw.Probe("r", "r", "read", str(tmp_path / "f.txt"))).text == "hello\n"
    assert shell.run(gw.Probe("d", "d", "list", str(tmp_path / "d"))).text == "a\nb"
    with pytest.raises(gw.ProbeError, match="doesn't exist"):
        shell.run(gw.Probe("r", "r", "read", str(tmp_path / "nope")))
    kmsg = tmp_path / "kmsg"
    assert shell.run(gw.Probe("k", "k", "kmsg", str(kmsg))).text.startswith(
        f"not readable: cannot open {kmsg}")
    kmsg.write_text("6,1,2,-;a record\n")
    assert shell.run(gw.Probe("k", "k", "kmsg", str(kmsg))).text.startswith("readable: ")


def test_decode_output() -> None:
    assert gw.decode_output("\ufeffa\r\nb".encode("utf-16-le")) == "a\nb"
    assert gw.decode_output("WSL version: 2.6".encode("utf-16-le")) == "WSL version: 2.6"
    assert gw.decode_output("caf\u00e9\r\n".encode("utf-8")) == "caf\u00e9\n"
    assert gw.decode_output(b"") == ""


def test_real_shell_keeps_credentials_out_and_redacts_them(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tool_envs: list[Any] = []
    monkeypatch.setattr(interop, "set_tool_env", tool_envs.append)
    value = "elevenlabs-" + "z" * 20
    home = tmp_path / "home"
    paths = Paths(app_home=home, library_root=tmp_path / "lib")
    try:
        shell = REAL_SHELL({"PATH": "/usr/bin", "ELEVENLABS_API_KEY": value, "HOME": "/h"}, paths)
        assert "ELEVENLABS_API_KEY" not in shell.env
        assert value not in shell.env.values()
        assert (shell.env["PATH"], shell.env["HOME"]) == ("/usr/bin", "/h")
        # §3.4: the tool environment, as every VoxPop tool gets it.
        assert shell.env["VOXPOP_OWNER_HOME"] == str(home)
        assert shell.env["HF_HUB_CACHE"] == f"{home}/models/hf/hub"
        assert tool_envs == [shell.env]
        assert redact.redact_text(f"x {value} y") == "x [redacted] y"
    finally:
        redact.unregister_secret(value)


def test_machine_baseline_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[dict[str, str]] = []
    seen_paths: list[Paths] = []

    def factory(env: Any, paths: Paths) -> FixtureShell:
        seen.append(dict(env))
        seen_paths.append(paths)
        return FixtureShell(OUT)

    note = tmp_path / "research" / "note.md"
    js = tmp_path / "baseline.json"
    lines: list[str] = []
    argv = ["machine-baseline", "--out", str(note), "--json", str(js), "--models", "/models",
            "--sysmem-fallback", "Driver Default"]

    def main(args: list[str], env: dict[str, str] | None = None) -> int:
        return gw.main(args, env=env or {}, now=lambda: NOW, baseline_shell=factory,
                       out=lines.append)

    assert main(argv) == gw.EXIT_OK
    text = note.read_text(encoding="utf-8")
    assert text.startswith("# Machine baseline, 2026-12-10\n")
    assert all(f"## {i}. {title}" in text for i, (_, title) in enumerate(SECTIONS, 1))
    doc = json.loads(js.read_text(encoding="utf-8"))
    assert doc["schema"] == 1 and doc["models_dir"] == "/models"
    assert doc["sysmem_fallback"] == {"reported": "Driver Default", "value": "driver_default"}
    assert lines[-1] == (f"wrote {note}: 13 sections, 27 checks, 25 measured, 2 not_measurable")

    note.write_text("the owner's edits", encoding="utf-8")
    assert main(argv) == gw.EXIT_REFUSED                # an existing note is never overwritten
    assert note.read_text(encoding="utf-8") == "the owner's edits"
    assert main(argv + ["--force"]) == gw.EXIT_OK
    assert note.read_text(encoding="utf-8").startswith("# Machine baseline")

    # The default note path, and the model cache from the environment, then from the home.
    monkeypatch.setattr(gw, "RESEARCH_DIR", tmp_path / "rd")
    assert main(["machine-baseline", "--json", str(js)], {"VOXPOP_MODELS": "/mm"}) == gw.EXIT_OK
    assert (tmp_path / "rd" / "2026-12-10-machine-baseline.md").is_file()
    assert json.loads(js.read_text(encoding="utf-8"))["models_dir"] == "/mm"
    assert main(["machine-baseline", "--force", "--json", str(js), "--home", "/h"]) == gw.EXIT_OK
    assert json.loads(js.read_text(encoding="utf-8"))["models_dir"] == "/h/models"
    assert len(seen) == 4 and seen[2] == {"VOXPOP_MODELS": "/mm"}
    assert [str(p.models_dir) for p in seen_paths] == ["/models", "/models", "/mm", "/h/models"]
    assert seen_paths[3].app_home == Path("/h")


# ---------------------------------------------------------------------------
# kit-check
# ---------------------------------------------------------------------------

def _tone(seconds: float, *, rate: int, peak_db: float, channels: int,
          pad_s: float = 0.4) -> np.ndarray:
    t = np.arange(int(seconds * rate)) / rate
    body = np.sin(2 * np.pi * 220.0 * t) * 10 ** (peak_db / 20)
    pad = np.zeros(int(pad_s * rate))
    mono = np.concatenate([pad, body, pad])
    return np.repeat(mono[:, None], channels, axis=1) if channels > 1 else mono


def _take(folder: Path, key: str, ext: str = ".flac", *, subtype: str = "PCM_24",
          rate: int = RATE, peak_db: float = -6.0, channels: int = 1,
          data: np.ndarray | None = None) -> Path:
    """A take of ``key``: a tone at three words a second, with 0.4 s of silence at each end."""
    if data is None:
        data = _tone(gw.count_words(TEXTS[key]) / 3.0, rate=rate, peak_db=peak_db,
                     channels=channels)
    path = folder / f"{key}{ext}"
    sf.write(str(path), data, rate, subtype=subtype, format="WAV" if ext == ".wav" else "FLAC")
    return path


def _kit_folder(tmp_path: Path) -> tuple[Path, Path]:
    library = tmp_path / "lib"
    folder = gw.kit_dir(library)
    folder.mkdir(parents=True)
    return library, folder


def _kit(library: Path, *flags: str, lines: list[str] | None = None) -> tuple[int, dict[str, Any]]:
    code = gw.main(["kit-check", "--library", str(library), *flags], env={}, now=lambda: NOW,
                   out=(lines if lines is not None else []).append)
    doc = json.loads((gw.kit_dir(library) / gw.KIT_FILE).read_text(encoding="utf-8"))
    return code, doc


def test_kit_check_accepts_a_good_kit(tmp_path: Path) -> None:
    library, folder = _kit_folder(tmp_path)
    assert folder == library / "Lab" / "m0-owner-kit"
    _take(folder, "r01", subtype="PCM_24", rate=48000)
    for key in KEYS[1:6]:
        _take(folder, key, ".wav", subtype="PCM_16")
    for key in KEYS[6:11]:
        _take(folder, key, ".flac", subtype="PCM_16")
    _take(folder, "p01", ".wav", subtype="PCM_24")

    lines: list[str] = []
    code, doc = _kit(library, "--verbatim", "all", lines=lines)
    assert code == gw.EXIT_OK, lines
    assert (doc["schema"], doc["kind"], doc["checked_at"]) == (1, "m0-owner-kit", AT)
    assert doc["accepted"] is True and doc["defects"] == [] and doc["warnings"] == []
    assert doc["texts"] == {
        "file": "engine/tests/fixtures/golden/texts-v1.json", "version": "v1",
        "sha256": hashlib.sha256(gw.TEXTS_FILE.read_bytes()).hexdigest()}
    assert list(doc["files"]) == KEYS
    for key, rec in doc["files"].items():
        path = folder / rec["file"]
        assert rec["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest(), key
        assert rec["bytes"] == path.stat().st_size
        assert rec["script"] == TEXTS[key] and rec["transcript"] == TEXTS[key]
        assert (rec["verbatim"], rec["label"], rec["confirmed_at"]) == (True, None, AT)
        assert rec["rate_hz"] >= 44100 and rec["bit_depth"] in (16, 24)
        assert rec["channels"] == 1 and rec["mixed_down"] is False
        assert rec["peak_dbfs"] == pytest.approx(-6.0, abs=0.1)
        assert rec["lead_silence_s"] == pytest.approx(0.4, abs=0.01)
        assert rec["duration_s"] == pytest.approx(gw.count_words(TEXTS[key]) / 3.0 + 0.8,
                                                  abs=0.01)
        assert rec["words_per_s"] == pytest.approx(3.0, abs=0.05)
        assert rec["defects"] == []
    r01 = doc["files"]["r01"]
    assert (r01["container"], r01["subtype"], r01["bit_depth"], r01["rate_hz"]) == (
        "FLAC", "PCM_24", 24, 48000)
    assert doc["files"]["g01"]["container"] == "WAV" and doc["files"]["g01"]["bit_depth"] == 16
    assert r01["trim"]["start_s"] == pytest.approx(0.1, abs=0.01)
    assert r01["trim"]["end_s"] == pytest.approx(r01["duration_s"] - 0.1, abs=0.01)
    assert r01["trim"]["keep_silence_s"] == 0.3
    assert all("trim" not in rec for key, rec in doc["files"].items() if key != "r01")
    assert lines[-2] == "kit accepted: 12 files"
    assert lines[-1].startswith("wrote ") and lines[-1].endswith("kit.json")
    assert any(re.match(r"  r01  r01\.flac .* 48000 Hz .*24-bit .*verbatim +ok$", ln)
               for ln in lines), lines

    # The confirmations carry over while the files and scripts stay the same.
    code, again = _kit(library)
    assert code == gw.EXIT_OK and again["accepted"] is True
    assert again["files"]["g03"]["confirmed_at"] == AT and again["files"]["g03"]["verbatim"]

    # A re-recorded file has to be confirmed again...
    _take(folder, "g03", ".wav", subtype="PCM_16", peak_db=-7.0)
    code, redo = _kit(library)
    assert code == gw.EXIT_FAILED
    assert [(d["key"], d["code"]) for d in redo["defects"]] == [("g03", "unconfirmed")]
    assert redo["files"]["g03"]["transcript"] is None

    # ...for instance with the corrected label: what was actually read.
    label = "On the fourth of March, nineteen sixty-eight, the ferry left Dover."
    code, fixed = _kit(library, "--label", f"G03={label}")
    assert code == gw.EXIT_OK and fixed["accepted"] is True
    g03 = fixed["files"]["g03"]
    assert (g03["verbatim"], g03["label"], g03["transcript"], g03["script"]) == (
        False, label, label, TEXTS["g03"])


def test_kit_check_reports_each_defect_of_a_bad_kit(tmp_path: Path) -> None:
    library, folder = _kit_folder(tmp_path)
    _take(folder, "r01", channels=2)                              # stereo: a warning only
    # g01 is missing.
    _take(folder, "g02", ".wav", subtype="PCM_16")
    _take(folder, "g02", ".flac")                                 # two files for one key
    (folder / "g03.mp3").write_bytes(b"ID3\x04\x00 not lossless")  # not WAV or FLAC
    _take(folder, "g04", ".wav", subtype="PCM_16", rate=22050)    # under 44.1 kHz
    _take(folder, "g05", ".wav", subtype="FLOAT")                 # 32-bit float
    _take(folder, "g06", ".wav", subtype="PCM_16", channels=3)    # three channels
    _take(folder, "g07", ".flac", peak_db=-0.5)                   # peaks over -1 dBFS
    _take(folder, "g08", ".flac", data=np.zeros(RATE * 2))        # no sound
    (folder / "g09.wav").write_bytes(b"RIFF\x00\x00\x00\x00WAVEnot really")   # unreadable
    _take(folder, "g10", ".flac")                                 # never confirmed
    _take(folder, "p01", ".flac")                                 # confirmed with a label
    (folder / "notes.txt").write_text("mic notes", encoding="utf-8")
    label = TEXTS["p01"].rsplit(" She sat down", 1)[0]

    lines: list[str] = []
    code, doc = _kit(library, "--verbatim", "r01,g02,g03,g04,g05,g06,g07,g08,g09",
                     "--label", f"p01={label}", lines=lines)
    assert code == gw.EXIT_FAILED
    assert doc["accepted"] is False
    expected = {("g01", "missing"), ("g02", "ambiguous"), ("g03", "format"),
                ("g04", "sample_rate"), ("g05", "bit_depth"), ("g06", "channels"),
                ("g07", "peak"), ("g08", "silent"), ("g09", "unreadable"),
                ("g10", "unconfirmed")}
    assert {(d["key"], d["code"]) for d in doc["defects"]} == expected
    assert len(doc["defects"]) == len(expected)
    for key, defect in expected:
        assert doc["files"][key]["defects"] == [defect]
        assert any(ln.startswith(f"  defect {key} {defect}: ") for ln in lines), (key, lines)
    assert lines[-2] == "kit not accepted: 10 defects in 10 of 12 files"
    messages = {d["key"]: d["message"] for d in doc["defects"]}
    assert "22050 Hz" in messages["g04"] and "32 bit float" in messages["g05"].lower()
    assert "3 channels" in messages["g06"] and "-0.5" in messages["g07"]
    assert "--verbatim g10" in messages["g10"] and "g02.flac and g02.wav" in messages["g02"]

    r01, p01 = doc["files"]["r01"], doc["files"]["p01"]
    assert r01["defects"] == [] and r01["channels"] == 2 and r01["mixed_down"] is True
    assert "trim" in r01
    assert p01["defects"] == [] and p01["transcript"] == label and p01["verbatim"] is False
    assert {(w["key"], w["code"]) for w in doc["warnings"]} == {("r01", "stereo"),
                                                                 (None, "ignored_file")}
    assert doc["files"]["g07"]["peak_dbfs"] == pytest.approx(-0.5, abs=0.05)
    assert doc["files"]["g08"]["verbatim"] is True     # confirmed, but still silent
    assert doc["files"]["g09"]["file"] == "g09.wav" and "sha256" not in doc["files"]["g09"]
    assert doc["files"]["g01"]["file"] is None


def test_kit_check_pace_warning(tmp_path: Path) -> None:
    library, folder = _kit_folder(tmp_path)
    for key in KEYS:
        _take(folder, key, ".flac", subtype="PCM_16")
    _take(folder, "p01", ".flac", subtype="PCM_16",
          data=_tone(5.0, rate=RATE, peak_db=-6.0, channels=1))   # 201 words in 5 s
    code, doc = _kit(library, "--verbatim", "all")
    assert code == gw.EXIT_OK and doc["accepted"] is True       # a warning never blocks
    assert [(w["key"], w["code"]) for w in doc["warnings"]] == [("p01", "pace")]
    assert "is it the right text?" in doc["warnings"][0]["message"]


def test_kit_check_usage(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    library = tmp_path / "lib"
    folder = gw.kit_dir(library)

    def main(*flags: str) -> int:
        return gw.main(["kit-check", "--library", str(library), *flags], env={},
                       now=lambda: NOW, out=lambda line: None)

    assert main() == gw.EXIT_REFUSED
    assert "refused (no_kit)" in capsys.readouterr().err and not folder.exists()
    folder.mkdir(parents=True)
    assert main("--verbatim", "g11") == gw.EXIT_REFUSED
    assert main("--verbatim", "g03", "--label", "g03=Something else") == gw.EXIT_REFUSED
    assert main("--label", "g03") == gw.EXIT_REFUSED
    assert main("--label", "g99=Words") == gw.EXIT_REFUSED
    assert "refused (usage)" in capsys.readouterr().err
    assert not (folder / gw.KIT_FILE).exists()

    code, doc = _kit(library)                                  # an empty kit: all missing
    assert code == gw.EXIT_FAILED
    assert [(d["key"], d["code"]) for d in doc["defects"]] == [(k, "missing") for k in KEYS]
