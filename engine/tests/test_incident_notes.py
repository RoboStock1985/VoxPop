"""Incident notes (SPEC §10.10.6) and notices and alerts (§10.10.7, §7.7), on fakes and stubs.

The acceptance test scripts a device incident on the fake device: kernel lines, the rolling record,
the lease log, Windows events and the host's stderr, with keys planted in them. Its note must have
every §10.10.6 field and file, no planted key anywhere, and exactly one alert.

An autouse guard records, and refuses, any opening of ``/dev/kmsg`` or the boot id and any process
start (``nvidia-smi``, ``nvidia-smi.exe``, PowerShell); every test must leave it empty.
"""
from __future__ import annotations

import builtins
import errno
import io
import json
import os
import subprocess
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import evidence as ev
from voxpop_engine import fake_device as fd
from voxpop_engine import gpu
from voxpop_engine.gpu import Unreadable
from voxpop_engine.ids import check_instant, is_valid_id

UTC = timezone.utc
T0 = datetime(2026, 12, 9, 10, 0, 0, tzinfo=UTC).timestamp()   # the incident's detection

# Keys planted in the evidence (§5.4.4's patterns): none may reach a note, a notice or an alert.
PLANTED = ("sk-ant-api03-" + "Qw7e" * 6, "hf_" + "Zx81" * 6, "sk-proj-" + "Lm4p" * 6)

KMSG = [   # the fake kernel log, in the order its lines appear
    "usb 1-1: new high-speed USB device number 2",                  # 2 h before; no keyword
    "NVRM: Xid (PCI:0000:01:00): 13, Graphics Exception",            # 2 h before; a keyword
    f"dxgkrnl: ioctl failed {PLANTED[1]}",                           # 2 h before; a keyword
    "EXT4-fs (sdc): mounted filesystem with ordered data mode",      # 30 minutes before
    "NVRM: Xid (PCI:0000:01:00): 79, GPU has fallen off the bus",    # at detection
    "dxgkrnl: the device was removed",                               # during the recovery
]
EVENTS = [
    {"at": "2026-12-09T09:59:58.000Z", "log": "System", "provider": "nvlddmkm", "id": 153,
     "level": 2, "message": f"The display driver stopped responding {PLANTED[0]}"},
    {"at": "2026-12-09T09:59:59.000Z", "log": "System", "provider": "Service Control Manager",
     "id": 7036, "level": 3, "message": "not about the GPU"},
]
STDERR = [f"line {i}" for i in range(700)] + [
    "Traceback (most recent call last):",
    '  File "host.py", line 88, in generate',
    f"RuntimeError: CUDA error: an illegal memory access was encountered {PLANTED[2]}",
    "Fatal Python error: Aborted",
    "",
    "Current thread 0x00007f3a2c1ff640 (most recent call first):",
    '  File "host.py", line 88 in generate',
]
FLAC = b"fLaC" + bytes(60)
EXCERPT = ("It was a bright cold day in April, and the clocks were striking thirteen. Winston "
           "Smith, his chin nuzzled into his breast")
NOTE_FILES = {"incident.json", "kernel.log", "gpu-record.jsonl", "lease.jsonl",
              "windows-events.json", "host-stderr.txt", "canary.flac"}
ALERT_VIEW = {"key", "level", "title", "text", "at", "ref"}   # §6.16's AlertView


class ManualClock:
    """Wall and monotonic time that move only when told to."""

    def __init__(self, wall: float = T0, mono: float = 1000.0) -> None:
        self.wall, self.mono = wall, mono

    def monotonic(self) -> float:
        return self.mono

    def time(self) -> float:
        return self.wall

    def sleep(self, seconds: float) -> None:
        self.mono += max(0.0, seconds)
        self.wall += max(0.0, seconds)

    def to(self, wall: float) -> None:
        self.sleep(wall - self.wall)


@pytest.fixture(autouse=True)
def real_sources(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    hits: list[str] = []
    guarded = {ev.KMSG_PATH, ev.BOOT_ID_PATH}
    real_os_open, real_open = os.open, builtins.open

    def refuse(what: str, path: object) -> None:
        hits.append(f"{what} {path}")
        raise PermissionError(errno.EACCES, "refused by the test guard", str(path))

    def os_open(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        if str(path) in guarded:
            refuse("os.open", path)
        return real_os_open(path, flags, *args, **kwargs)

    def open_(file: Any, *args: Any, **kwargs: Any) -> Any:
        if isinstance(file, (str, Path)) and str(file) in guarded:
            refuse("open", file)
        return real_open(file, *args, **kwargs)

    class NoPopen:
        def __init__(self, args: Any, *a: Any, **k: Any) -> None:
            hits.append(f"Popen {args!r}")
            raise OSError("process starts are refused by the test guard")

    monkeypatch.setattr(os, "open", os_open)
    monkeypatch.setattr(builtins, "open", open_)
    monkeypatch.setattr(io, "open", open_)
    monkeypatch.setattr(subprocess, "Popen", NoPopen)
    yield hits
    assert not hits, f"a real evidence source was opened: {hits}"


class Scene:
    """The fake trail on a manual clock, wired to a notice board that records what it publishes."""

    def __init__(self, home: Path, *, windows: int = 1) -> None:
        self.home = home
        self.logs = home / "logs"
        self.clock = ManualClock(T0 - 7200)
        self.windows = windows
        self.published: list[tuple[str, dict[str, Any]]] = []
        self.board = ev.NoticeBoard(publish=lambda e, d: self.published.append((e, d)),
                                    ui_clients=lambda: self.windows, clock=self.clock)
        device = fd.FakeDeviceMemory(home, clock=self.clock)
        readings = gpu.GpuReadings(device=device, windows=fd.FakeWindowsGpu(home, device),
                                   clock=self.clock)
        self.holder = {"app": "voxpop", "pid": 4242, "host": "chatterbox",
                       "purpose": f"tts.generate {PLANTED[0]}", "since": ev.instant(T0 - 5)}
        self.trail = ev.evidence_for(
            home, fake=True, readings=readings, env={fd.ENV_TIME_SCALE: "1"}, notices=self.board,
            lease_status=lambda: {"held": True, "holder": self.holder, "waiters": []})
        assert self.trail.notes is not None
        self.notes: ev.IncidentNotes = self.trail.notes

    def script(self, lines: int, **fields: Any) -> None:
        fd.write_device(self.home, kmsg=KMSG[:lines], windows_events=EVENTS, **fields)

    def section(self, at: float, purpose: str, outcome: str = "released") -> None:
        self.clock.to(at)
        self.trail.lease_log.section(host="chatterbox", purpose=purpose, req_id="w_1:1",
                                     wait_s=0.2, hold_s=4.0, guard="clear", outcome=outcome)

    def notices(self) -> list[dict[str, Any]]:
        return [d for e, d in self.published if e == "notice"]

    def history(self) -> None:
        """Two hours of scripted evidence, up to the moment of detection (T0)."""
        self.script(3)
        assert self.trail.kernel.open() == "available"
        self.trail.kernel.pump()            # lines 0-2, read 2 h before detection
        self.trail.record.record_now()      # before the 60-minute window
        self.section(T0 - 4000, "tts.generate")                    # before the window
        self.clock.to(T0 - 1800)
        self.script(4)
        self.trail.kernel.pump()            # line 3
        self.trail.record.record_now()
        self.section(T0 - 600, f"tts.generate {PLANTED[2]}")
        self.clock.to(T0 - 3)
        self.trail.record.record_now()
        self.clock.to(T0)
        self.script(5)                      # line 4, the incident's own: opening the note reads it

    def open_cuda_incident(self, **extra: Any) -> ev.IncidentNote:
        return self.notes.open(
            "cuda_error", host="chatterbox", pid=4242, pid_start_ticks=987654,
            env_lock_sha256="ab" * 32, command="tts.generate", req_id="w_1:2",
            model_key="chatterbox-tts", voice_id="v_0123456789abcdef",
            error={"code": "cuda",
                   "message": f"CUDA error: unspecified launch failure {PLANTED[0]}"},
            device={"used_mb": 14540, "total_mb": 32607, "memory_pressure": False},
            lease={"held": True, "holder": self.holder, "waiters": []},
            card={"verdict": "clear", "apps": [], "foreign_mb": 0, "proceed_while_loaded": {},
                  "used_unproven": []},
            versions=self.trail.versions(), **extra)


@pytest.fixture
def scene(tmp_path: Path) -> Scene:
    return Scene(tmp_path / "home")


def _doc(note: ev.IncidentNote) -> dict[str, Any]:
    return json.loads((note.path / ev.INCIDENT_FILE).read_text(encoding="utf-8"))


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _messages(lines: list[str]) -> list[str]:
    return [line.split(" ", 4)[4] for line in lines]


def _no_planted(blob: str | bytes, where: str) -> None:
    data = blob.encode() if isinstance(blob, str) else blob
    for key in PLANTED:
        for part in (key, key[:12], key[-12:]):
            assert part.encode() not in data, f"{part!r} is in {where}"


# --- the acceptance test ------------------------------------------------------------------------

def test_a_note_from_scripted_evidence_has_every_field_no_planted_key_and_one_alert(
        scene: Scene) -> None:
    s = scene
    s.history()
    note = s.open_cuda_incident(host_stderr=STDERR)
    assert note.path == s.logs / "incidents" / note.id and is_valid_id(note.id, "i")

    # written at detection (§10.9.2 step 1), with the evidence before it
    opened = _doc(note)
    assert (opened["outcome"], opened["ended_at"], opened["windows_events"]) == (
        "open", None, "not_run")
    assert not (note.path / ev.WINDOWS_EVENTS_FILE).exists()
    assert [r["at"] for r in _jsonl(note.path / ev.NOTE_RECORD_FILE)] == [
        ev.instant(T0 - 1800), ev.instant(T0 - 3)]
    assert _messages((note.path / ev.NOTE_KERNEL_FILE).read_text().splitlines())[-1] == KMSG[4]

    # the procedure's steps (§10.9.2)
    note.step("admission_stopped")
    note.step("host_stop_sent", "SIGTERM to pid 4242")
    note.step("host_reaped", {"exit_code": -6})
    note.update(settle={"result": "settled", "before_mb": 14540, "after_mb": 9940,
                        "released_mb": 4600, "host_mb": 4600, "seconds": 2.5})
    note.step("settle", "settled in 2.5 s")
    note.add_in_flight("w_0123456789abcdef", infra_incidents=1, action="requeued",
                       text_excerpt=EXCERPT)
    note.step("requeued", "w_0123456789abcdef")
    note.update(breaker={"tripped": None, "backoff_s": 30.0})
    note.step("backoff", "30 s")
    s.script(6)
    s.clock.to(T0 + 30)
    s.trail.record.record_now()
    s.section(T0 + 30, "tts.generate", outcome="incident")
    note.update(canary={"result": "pass", "reason": None, "duration_s": 3.1, "rms_dbfs": -21.4})
    note.step("canary", "pass")
    note.step("resumed")
    s.clock.to(T0 + 95)
    final = note.finalise("recovered", canary_audio=FLAC)

    # every file and every field of §10.10.6
    assert {p.name for p in note.path.iterdir()} == NOTE_FILES
    doc = _doc(note)
    assert doc == final == note.record
    assert list(doc) == list(ev.INCIDENT_FIELDS)
    assert (doc["schema"], doc["id"], doc["kind"], doc["device_incident"]) == (
        1, note.id, "cuda_error", True)
    assert check_instant(doc["detected_at"]) == ev.instant(T0)
    assert check_instant(doc["ended_at"]) == ev.instant(T0 + 95)
    assert doc["outcome"] == "recovered"
    assert (doc["host"], doc["pid"], doc["pid_start_ticks"], doc["env_lock_sha256"]) == (
        "chatterbox", 4242, 987654, "ab" * 32)
    assert (doc["command"], doc["req_id"], doc["model_key"], doc["voice_id"]) == (
        "tts.generate", "w_1:2", "chatterbox-tts", "v_0123456789abcdef")
    assert doc["error"] == {"code": "cuda",
                            "message": "CUDA error: unspecified launch failure [redacted]"}
    assert doc["in_flight"] == [{"work_item_id": "w_0123456789abcdef", "infra_incidents": 1,
                                 "action": "requeued", "text_excerpt": EXCERPT[:80]}]
    assert doc["device"] == {"used_mb": 14540, "total_mb": 32607, "memory_pressure": False}
    assert doc["lease"]["held"] is True and doc["lease"]["holder"]["pid"] == 4242
    assert set(doc["card"]) == {"verdict", "apps", "foreign_mb", "proceed_while_loaded",
                                "used_unproven"}
    assert [st["step"] for st in doc["steps"]] == [
        "admission_stopped", "host_stop_sent", "host_reaped", "settle", "requeued", "backoff",
        "canary", "resumed"]
    assert all(set(st) == {"at", "step", "detail"} and check_instant(st["at"])
               for st in doc["steps"])
    assert set(doc["settle"]) == {"result", "before_mb", "after_mb", "released_mb", "host_mb",
                                  "seconds"} and doc["settle"]["result"] == "settled"
    assert doc["canary"] == {"result": "pass", "reason": None, "duration_s": 3.1,
                             "rms_dbfs": -21.4}
    assert doc["breaker"] == {"tripped": None, "backoff_s": 30.0}
    assert doc["stacks_dumped"] is True
    assert (doc["kernel_log"], doc["windows_events"]) == ("available", "collected")
    assert set(doc["versions"]) == {"recorded_at", "windows", "wsl", "envs", "sysmem_fallback"}

    # the evidence: 60 minutes before detection to finalisation, plus the boot's keyword lines
    kernel = (note.path / ev.NOTE_KERNEL_FILE).read_text(encoding="utf-8").splitlines()
    assert _messages(kernel) == [KMSG[1], "dxgkrnl: ioctl failed [redacted]", KMSG[3], KMSG[4],
                                 KMSG[5]]
    record = _jsonl(note.path / ev.NOTE_RECORD_FILE)
    assert [r["at"] for r in record] == [ev.instant(t) for t in (T0 - 1800, T0 - 3, T0 + 30)]
    assert {r["lease"]["holder"]["purpose"] for r in record} == {"tts.generate [redacted]"}
    lease_lines = _jsonl(note.path / ev.NOTE_LEASE_FILE)
    assert [(x["at"], x["purpose"], x["outcome"]) for x in lease_lines] == [
        (ev.instant(T0 - 600), "tts.generate [redacted]", "released"),
        (ev.instant(T0 + 30), "tts.generate", "incident")]
    events = json.loads((note.path / ev.WINDOWS_EVENTS_FILE).read_text(encoding="utf-8"))
    assert [(e["provider"], e["message"]) for e in events["events"]] == [
        ("nvlddmkm", "The display driver stopped responding [redacted]")]
    stderr = (note.path / ev.NOTE_STDERR_FILE).read_text(encoding="utf-8").splitlines()
    assert len(stderr) == ev.HOST_STDERR_LINES and stderr[0] == "line 207"
    assert "Fatal Python error: Aborted" in stderr and stderr[-1] == STDERR[-1]
    assert (note.path / ev.NOTE_CANARY_FILE).read_bytes() == FLAC

    # no planted key anywhere in the note, the notices or the alerts
    for path in note.path.iterdir():
        _no_planted(path.read_bytes(), path.name)
    _no_planted(json.dumps(s.published), "the published notices")
    _no_planted(json.dumps(s.board.alerts()), "the alerts")

    # its alert, emitted once (§7.7): kept for the admin status and published as one notice
    alerts = s.board.alerts()
    assert [a["key"] for a in alerts] == [f"incident:{note.id}"] == [note.alert_key]
    alert = alerts[0]
    assert ALERT_VIEW <= set(alert)
    assert (alert["level"], alert["ref"], alert["kind"]) == (
        "error", {"type": "incident", "id": note.id}, "incident")
    assert alert["text"] == ("A CUDA error stopped the chatterbox host. VoxPop has stopped GPU "
                             "work and is recovering.")
    assert len(alert["title"]) <= ev.ALERT_TITLE_MAX and len(alert["text"]) <= ev.ALERT_TEXT_MAX
    assert alert["tray"] is False   # a window was open: the UI shows it, the tray doesn't
    incident_notices = [n for n in s.notices() if n["alert_key"] == note.alert_key]
    assert len(incident_notices) == 1
    assert (incident_notices[0]["code"], incident_notices[0]["level"],
            incident_notices[0]["count"]) == ("incident", "error", 1)
    assert incident_notices[0]["message"].endswith("The error: CUDA error: unspecified launch "
                                                   "failure [redacted]")
    assert s.board.alert(note.alert_key, "raised again") is None
    note.finalise("recovered")   # finalising again raises nothing either
    assert len([n for n in s.notices() if n["alert_key"]]) == 1
    assert len(s.board.alerts()) == 1


# --- incident notes ---------------------------------------------------------------------------

def test_note_kernel_lines_keep_the_window_and_the_current_boots_keyword_lines(
        tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    logs.mkdir()

    def line(ts: float, seq: int, message: str) -> str:
        return f"{ev.instant(ts)} 12.000000 {seq} 6 {message}"

    before = T0 - 86400
    (logs / f"kernel-{ev._day(before)}.log").write_text("\n".join([
        line(before, 900, "NVRM: Xid 31 from the boot before"),        # the previous boot
        line(before + 10, 901, "nvidia-uvm: the boot before"),          # the previous boot
        line(before + 20, 0, "Linux version 6.6.87.2-microsoft-standard-WSL2"),
        line(before + 30, 1, "dxgkrnl: loaded"),
    ]) + "\n")
    (logs / f"kernel-{ev._day(T0)}.log").write_text("\n".join([
        line(T0 - 7200, 2, "segfault at 0 ip 00007f sp 00007f error 4"),
        line(T0 - 7100, 3, "systemd-journald: started"),
        line(T0 - 6500, 4, "NVIDIA UVM: loaded"),                       # any case
        ev.suppressed_line(ev.instant(T0 - 6000), 3).rstrip("\n"),
        line(T0 - 3000, 7, "systemd-logind: a line in the window"),
        line(T0 + 10, 8, "Out of memory: Killed process 123 (python)"),
        line(T0 + 500, 9, "NVRM: after the note's end"),
    ]) + "\n")
    got = ev.note_kernel_lines(logs, T0 - 3600, T0 + 100)
    assert _messages(got) == ["dxgkrnl: loaded", "segfault at 0 ip 00007f sp 00007f error 4",
                              "NVIDIA UVM: loaded", "systemd-logind: a line in the window",
                              "Out of memory: Killed process 123 (python)"]
    assert ev.kernel_keyword_line(line(T0, 1, "INFO: task python:12 blocked; hung_task panic"))
    assert not ev.kernel_keyword_line(line(T0, 1, "usb 1-1: new device"))


def test_the_note_keeps_the_record_from_before_detection_that_memory_dropped(
        scene: Scene) -> None:
    s = scene
    s.history()
    note = s.open_cuda_incident()
    s.clock.to(T0 + 3000)                # 50 minutes later: memory keeps only the last 60
    s.trail.record.record_now()
    assert ev.instant(T0 - 1800) not in [r["at"] for r in s.trail.record.recent()]
    note.finalise("paused_breaker", collect_events=False)
    assert [r["at"] for r in _jsonl(note.path / ev.NOTE_RECORD_FILE)] == [
        ev.instant(t) for t in (T0 - 1800, T0 - 3, T0 + 3000)]
    doc = _doc(note)
    assert (doc["outcome"], doc["windows_events"]) == ("paused_breaker", "not_run")
    assert not (note.path / ev.WINDOWS_EVENTS_FILE).exists()


def test_an_unavailable_kernel_log_is_named_in_the_note(scene: Scene) -> None:
    s = scene
    s.script(5, kernel_log_readable=False)
    status = s.trail.kernel.open()
    assert status.startswith("unavailable: ")
    note = s.notes.open("hung", host="chatterbox", detected_at=T0 - 7200)
    assert _doc(note)["kernel_log"] == status
    assert (note.path / ev.NOTE_KERNEL_FILE).read_text().splitlines() == [status]
    # the kernel log's notice is a plain one; a hung host isn't a device incident: no alert
    assert [(n["code"], n["alert_key"]) for n in s.notices()] == [("kernel_log_unavailable", None)]
    assert s.board.alerts() == []
    assert ev.IncidentNotes(s.logs).kernel_status().startswith("unavailable: ")


def test_kinds_device_incidents_and_values_follow_the_spec(scene: Scene) -> None:
    s = scene
    notes = s.notes
    with pytest.raises(ValueError):
        notes.open("gpu_on_fire")
    with pytest.raises(ValueError):
        notes.open("host_died")                       # did CUDA initialise?
    with pytest.raises(ValueError):
        notes.open("cuda_error", device_incident=False)
    with pytest.raises(ValueError):
        notes.open("cuda_error", incident_id="x_1")
    for kind in ("hung", "stuck_host", "settle_failed", "canary_failed"):
        assert notes.open(kind).record["device_incident"] is False
    assert notes.open("host_died", device_incident=False).record["device_incident"] is False
    assert s.board.alerts() == []
    died = notes.open("host_died", device_incident=True, incident_id="i_00000000000000aa")
    assert died.id == "i_00000000000000aa" and died.record["device_incident"] is True
    assert [a["key"] for a in s.board.alerts()] == ["incident:i_00000000000000aa"]
    assert s.board.alerts()[0]["text"].startswith("A GPU host exited unexpectedly.")
    with pytest.raises(FileExistsError):
        notes.open("cuda_error", incident_id="i_00000000000000aa")

    record = died.record
    assert record["canary"] == {"result": "not_run", "reason": None, "duration_s": None,
                                "rms_dbfs": None}
    assert record["breaker"] == {"tripped": None, "backoff_s": None}
    assert (record["settle"], record["error"], record["in_flight"], record["steps"]) == (
        None, None, [], [])
    for bad in (lambda: died.step("rebooted"), lambda: died.finalise("open"),
                lambda: died.add_in_flight("w_1", infra_incidents=1, action="dropped",
                                           text_excerpt=None),
                lambda: died.update(settle={"result": "fine"}),
                lambda: died.update(breaker={"tripped": "b9"}),
                lambda: died.update(outcome="recovered")):
        with pytest.raises(ValueError):
            bad()
    died.update(breaker={"tripped": "b1", "backoff_s": None})
    died.step("breaker", "B1: 3 device incidents within 10 minutes")
    assert _doc(died)["breaker"]["tripped"] == "b1"


def test_host_stderr_reaches_back_to_a_faulthandler_dump(scene: Scene) -> None:
    s = scene
    dump = ["Fatal Python error: Segmentation fault", "",
            "Thread 0x00007f00aa (most recent call first):", '  File "a.py", line 1 in f', ""]
    lines = [f"early {i}" for i in range(300)] + dump + [f"after {i}" for i in range(600)]
    note = s.notes.open("hung", host_stderr="\n".join(lines))
    kept = (note.path / ev.NOTE_STDERR_FILE).read_text().splitlines()
    assert kept[0] == dump[0] and kept[-1] == "after 599" and len(kept) == 605
    assert note.record["stacks_dumped"] is True
    plain = s.notes.open("hung", host_stderr=[f"plain {i}" for i in range(2000)])
    kept = (plain.path / ev.NOTE_STDERR_FILE).read_text().splitlines()
    assert kept == [f"plain {i}" for i in range(1500, 2000)]
    assert plain.record["stacks_dumped"] is False
    given = s.notes.open("hung", host_stderr=dump, stacks_dumped=False)
    assert given.record["stacks_dumped"] is False   # the caller's word stands


def test_a_windows_events_failure_is_recorded_redacted(tmp_path: Path) -> None:
    class Failing:
        def query(self, start: datetime, end: datetime) -> Unreadable:
            return Unreadable(f"Get-WinEvent failed: Authorization: Bearer {PLANTED[0]}")

    clock = ManualClock(T0)
    notes = ev.IncidentNotes(tmp_path / "logs", windows_events=Failing(), clock=clock)
    note = notes.open("canary_failed")
    clock.to(T0 + 20)
    status = note.finalise("paused_canary")["windows_events"]
    assert status.startswith("failed: Get-WinEvent failed") and "[redacted]" in status
    for path in note.path.iterdir():
        _no_planted(path.read_bytes(), path.name)
    assert {p.name for p in note.path.iterdir()} == NOTE_FILES - {"host-stderr.txt",
                                                                  "canary.flac"}


# --- notices and alerts -----------------------------------------------------------------------

def test_alert_keys_are_stable() -> None:
    at = datetime(2026, 12, 9, 10, 0, 5, tzinfo=UTC)
    assert ev.alert_key("incident", subject="i_0123456789abcdef") == "incident:i_0123456789abcdef"
    assert ev.alert_key("gpu_paused", at=at) == "gpu_paused:20261209-100005Z"
    assert ev.alert_key("gpu_wedged", at=at.timestamp()) == "gpu_wedged:20261209-100005Z"
    assert (ev.alert_key("host_hung", at=ev.instant(at.timestamp()), subject="chatterbox")
            == "host_hung:chatterbox:20261209-100005Z")
    assert (ev.alert_key("run_finished", at=at, subject="c_0123456789abcdef")
            == "run_finished:c_0123456789abcdef:20261209-100005Z")
    assert ev.alert_key("overnight", at=at) == "overnight:20261209"
    assert ev.alert_key("lease_wait_long", subject="w_1:1") == "lease_wait_long:w_1:1"
    for bad in (lambda: ev.alert_key("incident", subject="w_0123456789abcdef"),
                lambda: ev.alert_key("gpu_paused"), lambda: ev.alert_key("host_hung", at=at),
                lambda: ev.alert_key("memory_short", at=at)):
        with pytest.raises(ValueError):
            bad()
    # every §10.10.7 kind that reaches the tray is an alert kind, at the same level
    for kind, (level, tray) in ev.NOTICE_KINDS.items():
        assert (ev.ALERT_KINDS[kind][0] == level) if tray else kind not in ev.ALERT_KINDS


def test_one_surface_each_and_gpu_wedged_always_shows() -> None:
    clock = ManualClock(T0)
    windows = [1]
    published: list[tuple[str, dict[str, Any]]] = []
    board = ev.NoticeBoard(publish=lambda e, d: published.append((e, d)),
                           ui_clients=lambda: windows[0], clock=clock)
    hung = board.alert(ev.alert_key("host_hung", at=T0, subject="chatterbox"),
                       "The chatterbox host isn't responding.")
    assert hung is not None and hung["tray"] is False           # the open window shows it
    board.notify("gpu_wedged", "error", "The GPU needs a WSL restart.")
    windows[0] = 0
    clock.sleep(1)
    board.notify("gpu_paused", "warn", "GPU work paused after 3 device incidents.")
    board.notify("memory_short", "info", "WSL is short of memory.")   # a plain notice
    views = board.alerts()
    assert [(v["key"], v["level"], v["tray"]) for v in views] == [
        ("gpu_paused:20261209-100001Z", "warn", True),             # no window: the tray
        ("gpu_wedged:20261209-100000Z", "error", True),            # always shows
        ("host_hung:chatterbox:20261209-100000Z", "error", False)]
    assert all(set(v) == ALERT_VIEW | {"kind", "tray"} for v in views)
    notices = [d for e, d in published if e == "notice"]
    assert [(n["code"], n["alert_key"]) for n in notices] == [
        ("host_hung", views[2]["key"]), ("gpu_wedged", views[1]["key"]),
        ("gpu_paused", views[0]["key"]), ("memory_short", None)]
    assert all(set(n) == {"level", "code", "message", "ref", "alert_key", "count", "at"}
               for n in notices)

    def broken() -> int:
        raise RuntimeError("the event bus is gone")

    unsure = ev.NoticeBoard(ui_clients=broken, clock=clock)
    view = unsure.alert(ev.alert_key("gpu_paused", at=T0), "paused")
    assert view is not None and view["tray"] is True   # unsure: the tray, so it isn't lost
    assert board.notify("memory_short", "error", "WSL is short of memory.")["level"] == "info"


def test_an_alert_is_emitted_once_per_key_within_24_h() -> None:
    clock = ManualClock(T0)
    published: list[tuple[str, dict[str, Any]]] = []
    board = ev.NoticeBoard(publish=lambda e, d: published.append((e, d)), clock=clock)
    key = ev.alert_key("gpu_wedged", at=T0)
    assert board.alert(key, "The GPU needs a WSL restart.") is not None
    clock.sleep(3600)
    assert board.alert(key, "The GPU needs a WSL restart.") is None
    assert [d["alert_key"] for _, d in published] == [key]
    assert [a["key"] for a in board.alerts()] == [key]
    clock.sleep(86400)
    assert board.alerts() == []


def test_alerts_keep_the_newest_20_of_the_last_24_h() -> None:
    clock = ManualClock(T0)
    board = ev.NoticeBoard(clock=clock)
    for i in range(25):
        clock.sleep(60)
        board.alert(ev.alert_key("gpu_paused", at=clock.time()), f"pause {i}")
    assert [a["text"] for a in board.alerts()] == [f"pause {i}" for i in range(24, 4, -1)]
    clock.to(T0 + 15 * 60 + 86400)   # pauses 0-13 are now older than 24 h
    assert [a["text"] for a in board.alerts()] == [f"pause {i}" for i in range(24, 13, -1)]


def test_alert_titles_and_texts_fit_the_tray_and_are_redacted() -> None:
    clock = ManualClock(T0)
    published: list[tuple[str, dict[str, Any]]] = []
    board = ev.NoticeBoard(publish=lambda e, d: published.append((e, d)), clock=clock)
    text = "a" * 245 + " " + PLANTED[0]            # the key straddles the 255-character cut
    view = board.alert(ev.alert_key("gpu_wedged", at=T0), text,
                       title="The GPU\nneeds " + "T" * 80 + " " + PLANTED[2],
                       message="x" * 1500 + " " + PLANTED[1])
    assert view is not None
    assert len(view["title"]) <= ev.ALERT_TITLE_MAX and "\n" not in view["title"]
    assert len(view["text"]) <= ev.ALERT_TEXT_MAX and view["text"].endswith("…")
    notice = published[0][1]
    assert len(notice["message"]) <= ev.NOTICE_MESSAGE_MAX
    _no_planted(json.dumps(view), "the alert")
    _no_planted(json.dumps(published), "the notice")
    plain = board.notice("kernel_log_unavailable", "info", f"token={PLANTED[1]}")
    assert plain["message"] == "token=[redacted]" and plain["alert_key"] is None
    with pytest.raises(ValueError):
        board.notice("memory_short", "loud", "no such level")
    with pytest.raises(ValueError):
        board.alert("memory_short:1", "not an alert kind")


def test_a_long_lease_wait_reaches_the_tray_once_after_15_minutes(tmp_path: Path) -> None:
    clock = ManualClock(T0)
    published: list[tuple[str, dict[str, Any]]] = []
    board = ev.NoticeBoard(publish=lambda e, d: published.append((e, d)),
                           ui_clients=lambda: 0, clock=clock)
    lease_log = ev.LeaseLog(tmp_path / "logs", clock=clock, notify=board.notify, alerts=board)
    assert lease_log.check_wait("w_1:1", interactive=True, waited_s=61)
    assert lease_log.check_wait("w_2:1", interactive=False, waited_s=901)
    assert lease_log.check_wait("w_2:1", interactive=False, waited_s=1801)
    assert [(d["code"], d["alert_key"]) for _, d in published] == [
        ("lease_wait_long", None), ("lease_wait_long", "lease_wait_long:w_2:1"),
        ("lease_wait_long", None)]
    assert [(a["key"], a["level"], a["tray"]) for a in board.alerts()] == [
        ("lease_wait_long:w_2:1", "info", True)]


def test_the_fake_trail_wires_notes_and_notices(tmp_path: Path) -> None:
    home = tmp_path / "home"
    board = ev.NoticeBoard()
    trail = ev.evidence_for(home, fake=True, env={fd.ENV_TIME_SCALE: "0.01"}, notices=board)
    assert trail.notices is board and trail.lease_log.alerts is board
    assert trail.notes is not None and trail.notes.notices is board
    assert (trail.notes.kernel, trail.notes.record, trail.notes.lease_log) == (
        trail.kernel, trail.record, trail.lease_log)
    assert trail.notes.windows_events is trail.windows_events
    assert trail.notes.before_s == pytest.approx(36.0)
    assert trail.lease_log.tray_after_s == pytest.approx(9.0)
    assert trail.lease_log.notify == board.notify and trail.kernel.notify == board.notify
    plain = ev.evidence_for(home, fake=False)
    assert plain.lease_log.alerts is None and isinstance(plain.notices, ev.NoticeBoard)
    assert plain.notes is not None and plain.notes.before_s == ev.NOTE_BEFORE_S
    assert not (home / "logs").exists()   # building opens and creates nothing
