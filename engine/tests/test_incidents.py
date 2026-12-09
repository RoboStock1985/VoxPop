"""Device incidents (SPEC §10.9.1-§10.9.4, §10.9.7): the records, the ordered procedure, the
quarantine at an item's second incident, the breakers B1-B3 and the canary.

The procedure runs on scripted ports: a lane that records ``begin_recovery``, ``end_recovery``,
``pause`` and ``wedge``; a lease that records ``take`` and ``release``; hosts that record each
stop and reap; a scripted settle; the in-memory work items; a canary port whose triggers the test
submits and whose audio it writes. Every port appends to one trace, so the steps' order is checked
across them. The incident notes are the real ``evidence.IncidentNotes`` in the test's temporary
root, with a manual clock. The last test runs the real ``GpuArbiter`` on stub hosts with the
procedure as its incident hook, a real lease client on the test's lease directory and
``ArbiterCanary``. Nothing here touches a GPU, the real lease directory, a model or a paid API.
"""
from __future__ import annotations

import asyncio
import json
import math
import os
from collections.abc import Awaitable, Callable, Iterator, Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile as sf

from voxpop_engine import arbiter as arb
from voxpop_engine import evidence as ev
from voxpop_engine import foreign_apps as fa
from voxpop_engine import guard as gd
from voxpop_engine import incidents as inc
from voxpop_engine import lease
from voxpop_engine.arbiter import GpuRequest, GpuResult, Outcome
from voxpop_engine.incidents import Detected, SettleResult

T0 = 1_796_774_400.0          # 2026-12-09T00:00:00Z
W1 = "w_0000000000000001"
W2 = "w_0000000000000002"
LONG_TEXT = ("It was a bright cold day in April, and the clocks were striking thirteen. "
             "Winston Smith, his chin nuzzled into his breast.")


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


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class ManualClock:
    def __init__(self, t: float = T0) -> None:
        self.t = t
        self.m = 5000.0

    def time(self) -> float:
        return self.t

    def monotonic(self) -> float:
        return self.m

    def sleep(self, seconds: float) -> None:
        self.advance(seconds)

    def advance(self, seconds: float) -> None:
        self.t += seconds
        self.m += seconds


def run(main: Callable[[], Awaitable[Any]], timeout: float = 30.0) -> Any:
    async def bounded() -> Any:
        return await asyncio.wait_for(main(), timeout)
    return asyncio.run(bounded())


async def until(cond: Callable[[], bool], timeout: float = 10.0) -> None:
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while not cond():
        if loop.time() > end:
            raise AssertionError("the condition was never reached")
        await asyncio.sleep(0.001)


def tone(seconds: float = 1.0, rms_dbfs: float = -20.0, rate: int = 24000) -> np.ndarray[Any, Any]:
    n = int(round(seconds * rate))
    amp = math.sqrt(2.0) * 10 ** (rms_dbfs / 20.0)
    return (amp * np.sin(2 * math.pi * 220.0 * np.arange(n) / rate)).astype(np.float32)


def write_wav(path: str | Path, data: np.ndarray[Any, Any], rate: int = 24000,
              subtype: str = "PCM_16") -> Path:
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(dest), data, rate, format="WAV", subtype=subtype)
    return dest


def cuda(host: str = "tts-a", *, item: str | None = W1, **kw: Any) -> Detected:
    fields: dict[str, Any] = {
        "kind": "cuda_error", "host": host, "in_section": True, "command": "tts.generate",
        "req_id": f"{item or 'w_00000000000000ff'}:1", "model_key": "chatterbox-en",
        "engine_key": "chatterbox",
        "error": {"code": "cuda", "message": "CUDA error: an illegal memory access"},
        "in_flight": (item,) if item else ()}
    fields.update(kw)
    return Detected(**fields)


def trigger(n: int = 1, *, cmd: str = "tts.generate", model: str = "chatterbox-en",
            voice: str = "v_reader") -> GpuRequest:
    command: dict[str, Any] = {"cmd": cmd, "model_key": model}
    if cmd == "tts.generate":
        command.update(voice_key=voice, text="Chapter one.", language="en", seed=7,
                       params={"exaggeration": 0.7})
    elif cmd == "asr.transcribe":
        command.update(audio="/tmp/take.flac", language="en", out_json="/tmp/take.json")
    return GpuRequest(id=f"w_{n:016d}:2", host="nq" if cmd == "asr.transcribe" else "tts-a",
                      command=command, priority="production")


# ---------------------------------------------------------------------------
# Scripted ports
# ---------------------------------------------------------------------------

Trace = list[tuple[Any, ...]]


class Lane:
    def __init__(self, trace: Trace) -> None:
        self.trace = trace
        self.recovering: str | None = None
        self.canary_pending = False
        self.paused: str | None = None
        self.wedged = False

    def begin_recovery(self, message: str = "Recovering from a GPU error", *,
                       canary_pending: bool = True) -> None:
        self.recovering, self.canary_pending = message, canary_pending
        self.trace.append(("lane", "recovering", message))

    def end_recovery(self) -> None:
        self.recovering, self.canary_pending = None, False
        self.trace.append(("lane", "end_recovery"))

    def pause(self, reason: str = "owner") -> None:
        self.paused = reason
        self.trace.append(("lane", "pause", reason))

    def resume(self) -> None:
        self.paused = None
        self.trace.append(("lane", "resume"))

    def wedge(self, message: str = arb.WEDGED_MESSAGE) -> None:
        self.wedged = True
        self.trace.append(("lane", "wedge"))


class Lease:
    def __init__(self, trace: Trace, *, gate: asyncio.Event | None = None) -> None:
        self.trace, self.gate, self._held = trace, gate, False

    def held(self) -> bool:
        return self._held

    async def take(self) -> None:
        self.trace.append(("lease", "waiting"))
        if self.gate is not None:
            await self.gate.wait()
        self._held = True
        self.trace.append(("lease", "taken"))

    def release(self) -> None:
        self._held = False
        self.trace.append(("lease", "released"))


class Hosts:
    def __init__(self, trace: Trace, *, alive: tuple[str, ...] = ("nq",),
                 dead: tuple[str, ...] = ("tts-a",), stuck: tuple[str, ...] = ()) -> None:
        self.trace = trace
        self.alive, self.dead, self.stuck = list(alive), list(dead), set(stuck)

    def gpu_hosts(self) -> list[str]:
        return [*self.dead, *self.alive]

    async def send_stop(self, host: str) -> bool:
        await asyncio.sleep(0)
        if host in self.alive:
            self.trace.append(("host", "stop", host))
            return True
        return False

    async def reap(self, host: str) -> inc.HostReaped:
        await asyncio.sleep(0)
        if host in self.stuck:
            self.trace.append(("host", "stuck", host))
            return inc.HostReaped(host, stuck=True, detail={"state": "D"})
        for group in (self.alive, self.dead):
            if host in group:
                group.remove(host)
        self.trace.append(("host", "reaped", host))
        return inc.HostReaped(host, detail={"exit_code": 2})


SETTLED = SettleResult("settled", before_mb=9200, after_mb=1400, released_mb=7800, host_mb=7600,
                       seconds=2.5)


class Settle:
    def __init__(self, trace: Trace, results: tuple[SettleResult, ...] = ()) -> None:
        self.trace, self.results = trace, list(results)

    async def __call__(self, incident: inc.Incident) -> SettleResult:
        await asyncio.sleep(0)
        self.trace.append(("settle", incident.id))
        return self.results.pop(0) if self.results else SETTLED


class Items(inc.MemoryWorkItems):
    def __init__(self, trace: Trace) -> None:
        super().__init__()
        self.trace = trace

    def requeue(self, work_item_id: str, incident_id: str) -> None:
        super().requeue(work_item_id, incident_id)
        self.trace.append(("item", "requeued", work_item_id))

    def quarantine(self, work_item_id: str, incident_id: str, why: inc.Quarantine) -> None:
        super().quarantine(work_item_id, incident_id, why)
        self.trace.append(("item", "quarantined", work_item_id))


class Canary:
    """``CanaryPort``: the test submits the triggers; ``run`` writes audio by ``mode`` and, as the
    arbiter does, reports the section to ``on_section`` before the result."""

    def __init__(self, trace: Trace) -> None:
        self.trace = trace
        self.triggers: list[GpuRequest] = []
        self.arrived = asyncio.Event()
        self.mode = "good"
        self.hook: Callable[[GpuRequest], Awaitable[GpuResult]] | None = None
        self.sent: list[GpuRequest] = []
        self.fresh: list[float] = []
        self.on_section: Callable[[Mapping[str, Any]], None] | None = None

    def submit(self, request: GpuRequest) -> None:
        self.triggers.append(request)
        self.arrived.set()

    async def next_request(self) -> GpuRequest:
        self.trace.append(("canary", "waiting"))
        while not self.triggers:
            self.arrived.clear()
            await self.arrived.wait()
        return self.triggers[0]

    async def run(self, request: GpuRequest, *, fresh_since: float) -> GpuResult:
        self.trace.append(("canary", "run", request.id))
        self.sent.append(request)
        self.fresh.append(fresh_since)
        if self.hook is not None:
            return await self.hook(request)
        out = str(request.command.get("out_wav"))
        if self.mode == "error":
            outcome = Outcome.from_event({"ev": "error", "req_id": request.id,
                                          "cmd": request.cmd, "code": "bad_output",
                                          "fatal": False, "message": "the model returned nothing"})
        elif self.mode == "cancelled":
            outcome = Outcome("cancelled", message="The engine is shutting down.")
        else:
            data = {"good": tone(), "silent": np.zeros(24000, np.float32),
                    "short": tone(0.3)}[self.mode]
            write_wav(out, data)
            outcome = Outcome("done", event={"ev": "done", "req_id": request.id,
                                             "cmd": request.cmd, "out_wav": out})
        if self.on_section is not None:
            self.on_section({"req_id": request.id, "outcome": outcome.kind})
        return GpuResult(request, outcome, request.cmd)


class World:
    """The procedure on scripted ports, with a manual clock and the real incident notes."""

    def __init__(self, root: Path, *, alive: tuple[str, ...] = ("nq",),
                 dead: tuple[str, ...] = ("tts-a",), stuck: tuple[str, ...] = (),
                 settle: tuple[SettleResult, ...] = (), gate: asyncio.Event | None = None,
                 rows: Any = None, attended: bool = True, **kw: Any) -> None:
        self.root = root
        self.trace: Trace = []
        self.clock = ManualClock()
        self.published: list[dict[str, Any]] = []
        self.board = ev.NoticeBoard(clock=self.clock,
                                    publish=lambda kind, data: self.published.append(data))
        self.notes = ev.IncidentNotes(root / "logs", clock=self.clock, notices=self.board)
        self.lane = Lane(self.trace)
        self.lease = Lease(self.trace, gate=gate)
        self.hosts = Hosts(self.trace, alive=alive, dead=dead, stuck=stuck)
        self.settle = Settle(self.trace, settle)
        self.items = Items(self.trace)
        self.canary = Canary(self.trace)
        self.rows = rows if rows is not None else inc.MemoryIncidentRows()
        self.last_action: float | None = self.clock.time() if attended else None
        self.sleeps: list[float] = []
        self.proc = inc.IncidentProcedure(
            lane=self.lane, lease=self.lease, hosts=self.hosts, settle=self.settle,
            items=self.items, notes=self.notes, canary=self.canary, rows=self.rows,
            clock=self.clock, sleep=self.sleep, last_user_action=lambda: self.last_action,
            lease_status=lambda: {"held": True, "ours": True, "holder": None},
            card=lambda: {"verdict": "clear", "apps": [], "foreign_mb": 0,
                          "proceed_while_loaded": {"comfyui": "2026-12-08T10:00:00.000Z"},
                          "used_unproven": []},
            device=lambda: {"used_mb": 9200, "total_mb": 32607, "memory_pressure": False},
            versions=lambda: {"driver": "fake-1.0"}, canary_dir=root / "canary", fake=True,
            **kw)
        self.canary.on_section = self.proc.on_section

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.trace.append(("sleep", seconds))
        self.clock.advance(seconds)
        await asyncio.sleep(0)

    def attend(self) -> None:
        self.last_action = self.clock.time()

    @staticmethod
    def note(incident: inc.Incident) -> dict[str, Any]:
        assert incident.note is not None
        return json.loads((incident.note.path / ev.INCIDENT_FILE).read_text(encoding="utf-8"))

    def steps(self, incident: inc.Incident) -> list[str]:
        return [s["step"] for s in self.note(incident)["steps"]]

    def notices(self, code: str) -> list[dict[str, Any]]:
        return [n for n in self.published if n["code"] == code]

    async def idle(self) -> None:
        await until(lambda: self.proc.phase == inc.PHASE_IDLE)


# ---------------------------------------------------------------------------
# Records (§10.9.1), back-off, quarantine, breakers and the canary as functions
# ---------------------------------------------------------------------------

def test_backoff_doubles_from_30_s_to_at_most_900_s() -> None:
    assert [inc.backoff_s(k) for k in range(1, 9)] == [30.0, 60.0, 120.0, 240.0, 480.0, 900.0,
                                                       900.0, 900.0]
    assert inc.backoff_s(500) == 900.0
    assert inc.backoff_s(2, scale=0.01) == pytest.approx(0.6)
    for bad in (0, -1, True, 1.5):
        with pytest.raises(ValueError):
            inc.backoff_s(bad)  # type: ignore[arg-type]


def test_record_kinds_and_which_are_device_incidents() -> None:
    assert inc.KINDS == ("cuda_error", "host_died", "server_error", "stopped_by_owner", "hung",
                         "stuck_host", "settle_failed", "canary_failed")
    device = {k: inc.is_device_incident(k) for k in inc.KINDS}
    assert device == {"cuda_error": True, "host_died": False, "server_error": True,
                      "stopped_by_owner": True, "hung": False, "stuck_host": False,
                      "settle_failed": False, "canary_failed": False}
    assert inc.is_device_incident("host_died", cuda_initialized=True)
    assert inc.is_device_incident("host_died", cuda_initialized=False, in_section=True)
    assert not inc.is_device_incident("host_died", cuda_initialized=False, in_section=False)

    cuda_err = Outcome.from_event({"ev": "error", "code": "cuda", "fatal": True, "message": "x"})
    assert inc.classify(cuda_err) == "cuda_error"
    assert inc.classify(Outcome("exit")) == "host_died"
    assert inc.classify(Outcome.from_event({"ev": "error", "code": "lease_error",
                                            "fatal": True})) == "host_died"
    assert inc.classify(Outcome("exit"), stopped_by_owner=True) == "stopped_by_owner"
    with pytest.raises(ValueError):
        inc.classify(Outcome.from_event({"ev": "error", "code": "oom", "fatal": False}))

    request = GpuRequest(id="r1", host="tts-a", priority="production", work_item_id=W1,
                         command={"cmd": "tts.generate", "model_key": "chatterbox-en"})
    flight = arb.InFlight(host="tts-a", cmd="tts.generate", req_id="r1", request_id="r1",
                          since=T0, timeout_s=0.0, started=0.0)
    d = inc.detected_from(flight, cuda_err, request=request, pid=4321)
    assert (d.kind, d.host, d.in_section, d.in_flight, d.model_key, d.pid) == (
        "cuda_error", "tts-a", True, (W1,), "chatterbox-en", 4321)
    assert d.device_incident and d.error == {"code": "cuda", "message": "x"}
    load = arb.InFlight(host="tts-a", cmd="load", req_id=f"{arb.LIFECYCLE_PREFIX}load:1",
                        request_id="r1", since=T0, timeout_s=0.0, started=0.0)
    died = inc.detected_from(load, Outcome("exit"), request=request)
    assert died.kind == "host_died" and died.in_flight == () and died.device_incident
    assert died.error == {"code": "exited", "message": None}
    assert inc.summary("cuda_error", "tts-a") == "A CUDA error stopped the tts-a host"
    assert inc.summary("host_died", None) == "A GPU host exited unexpectedly"


def test_the_second_incident_quarantines_and_the_reason_names_both() -> None:
    assert inc.in_flight_action(1) == "requeued"
    assert inc.in_flight_action(2) == "quarantined"
    assert inc.in_flight_action(3) == "quarantined"     # a retried item: again at once
    with pytest.raises(ValueError):
        inc.in_flight_action(0)
    excerpt = inc.text_excerpt("  It was a bright\ncold day " + "x" * 200)
    assert excerpt is not None and len(excerpt) == 80
    assert excerpt.startswith("It was a bright cold day x")
    assert inc.text_excerpt("Café") == "Café"            # NFC
    why = inc.Quarantine(("i_00000000000000a1", "i_00000000000000a2"), "chatterbox",
                         "It was a bright cold day")
    assert why.reason == ("Suspected crash trigger: in flight at two GPU incidents "
                          "(i_00000000000000a1, i_00000000000000a2)")
    assert why.message == (why.reason + ". Engine: chatterbox. "
                           "Text: “It was a bright cold day”")
    assert why.code == "suspected_crash_trigger"


def test_b1_trips_at_the_third_device_incident_within_10_minutes() -> None:
    b = inc.Breakers()
    b.add(T0)
    b.add(T0 + 300)
    assert b.check(T0 + 300, unattended=False).tripped is None
    b.add(T0 + 600)                            # 10 minutes after the first: still within
    check = b.check(T0 + 600, unattended=False)
    assert (check.tripped, check.burst, check.k) == ("b1", 3, 3)

    spread = inc.Breakers([T0, T0 + 300])
    spread.add(T0 + 601)                       # the first has left the window
    check = spread.check(T0 + 601, unattended=False)
    assert (check.tripped, check.burst, check.k) == (None, 2, 3)


def test_b2_trips_at_the_second_within_an_hour_only_while_unattended() -> None:
    b = inc.Breakers()
    b.add(T0)
    assert b.check(T0, unattended=True).tripped is None          # one is not enough
    b.add(T0 + 3000)
    assert b.check(T0 + 3000, unattended=False).tripped is None  # attended
    assert b.check(T0 + 3000, unattended=True).tripped == "b2"
    late = inc.Breakers([T0])
    late.add(T0 + 3601)                                          # outside the hour
    assert late.check(T0 + 3601, unattended=True).tripped is None

    assert inc.is_unattended(T0, None)
    assert inc.is_unattended(T0, T0 - 900)
    assert not inc.is_unattended(T0, T0 - 899)
    assert not inc.is_unattended(T0, ev.instant(T0 - 60))         # an instant, as §6 keeps it
    assert inc.is_unattended(T0, T0 - 9.0, scale=0.01)


def test_b3_trips_within_the_first_5_commands_after_a_restart() -> None:
    b = inc.Breakers()
    b.add(T0)
    assert b.check(T0, unattended=False).tripped is None         # no restart watched
    b.restart()                                                  # the canary is command 1
    assert b.commands_since_restart == 0
    b.add(T0 + 3600)
    assert b.check(T0 + 3600, unattended=False).tripped == "b3"  # the canary itself failed
    b.restart()
    for _ in range(4):
        b.command_done()                                         # commands 1-4 ended
    b.add(T0 + 7200)
    check = b.check(T0 + 7200, unattended=False)
    assert (check.tripped, check.commands_since_restart) == ("b3", 4)   # the 5th failed
    b.restart()
    for _ in range(5):
        b.command_done()
    assert b.commands_since_restart is None                      # B3 stopped watching
    b.add(T0 + 10800)
    assert b.check(T0 + 10800, unattended=False).tripped is None  # the 6th failed
    b.restart()
    b.command_done()
    b.add(T0 + 14400)                          # the requeued item failed again, as command 2:
    check = b.check(T0 + 14400, unattended=False, item_quarantined=True)
    assert (check.tripped, check.item_quarantined) == (None, True)   # quarantined, carry on


def test_the_tts_canary_passes_only_decodable_long_enough_finite_and_loud_enough(
        tmp_path: Path) -> None:
    good, flac = inc.check_tts_canary(write_wav(tmp_path / "good.wav", tone(1.0, -20.0)))
    assert good.passed and good.reason is None
    assert good.duration_s == 1.0 and good.rms_dbfs == pytest.approx(-20.0, abs=0.05)
    assert flac is not None
    data, rate = sf.read(io_bytes(flac))
    assert rate == 24000 and len(data) == 24000                  # kept as FLAC

    exact = inc.check_tts_canary(write_wav(tmp_path / "half.wav", tone(0.5)))[0]
    assert exact.passed and exact.duration_s == 0.5
    short = inc.check_tts_canary(write_wav(tmp_path / "short.wav", tone(0.49)))[0]
    assert short.result == "fail" and "under 0.5 s" in (short.reason or "")
    loud = inc.check_tts_canary(write_wav(tmp_path / "l.wav", np.full(24000, 10 ** (-49.9 / 20),
                                                                     np.float32), subtype="FLOAT"))[0]
    assert loud.passed and loud.rms_dbfs == pytest.approx(-49.9, abs=0.01)
    quiet = inc.check_tts_canary(write_wav(tmp_path / "q.wav", np.full(24000, 10 ** (-50.1 / 20),
                                                                      np.float32), subtype="FLOAT"))[0]
    assert quiet.result == "fail" and "-50 dBFS" in (quiet.reason or "")
    silent, silent_flac = inc.check_tts_canary(write_wav(tmp_path / "s.wav",
                                                         np.zeros(24000, np.float32)))
    assert silent.result == "fail" and silent.rms_dbfs == -120.0 and silent_flac is not None
    bad = tone()
    bad[100] = np.nan
    nan, nan_flac = inc.check_tts_canary(write_wav(tmp_path / "nan.wav", bad, subtype="FLOAT"))
    assert nan.result == "fail" and "finite" in (nan.reason or "") and nan_flac is None
    junk, junk_flac = inc.check_tts_canary(b"not audio at all")
    assert junk.result == "fail" and "decode" in (junk.reason or "") and junk_flac is None
    missing = inc.check_tts_canary(tmp_path / "missing.wav")[0]
    assert missing.result == "fail"
    assert good.as_record() == {"result": "pass", "reason": None, "duration_s": 1.0,
                                "rms_dbfs": good.rms_dbfs}


def io_bytes(data: bytes) -> Any:
    import io
    return io.BytesIO(data)


def test_the_nq_canary_passes_on_a_transcript(tmp_path: Path) -> None:
    out = tmp_path / "t.json"
    out.write_text(json.dumps({"text": "This is a test.", "words": []}), encoding="utf-8")
    assert inc.transcript_of({"out_json": str(out)}, None) == "This is a test."
    assert inc.check_asr_canary("This is a test.").passed
    assert inc.check_asr_canary("  ").result == "fail"
    assert inc.check_asr_canary(None).result == "fail"
    out.write_text(json.dumps({"words": [{"word": "Hello"}, {"word": "there"}]}),
                   encoding="utf-8")
    assert inc.transcript_of(None, out) == "Hello there"
    assert inc.transcript_of(None, tmp_path / "none.json") is None
    assert inc.check_asr_canary("", probe=True).passed           # no take had passed NQ


def test_the_canary_request_uses_the_triggers_model_and_voice(tmp_path: Path) -> None:
    t = trigger()
    r = inc.canary_request(t, out_dir=tmp_path)
    arb.check_request(r)                                         # the arbiter accepts it
    assert (r.priority, r.host, r.work_item_id) == ("recovery", "tts-a", None)
    assert r.command == {"cmd": "tts.generate", "model_key": "chatterbox-en",
                         "text": inc.CANARY_TEXT, "seed": 1, "params": {},
                         "out_wav": str(tmp_path / "canary.wav"), "voice_key": "v_reader",
                         "language": "en"}
    assert inc.CANARY_TEXT == "This is a short check that the voice engine is working."
    asr = inc.canary_request(trigger(cmd="asr.transcribe", model="whisper-large-v3"),
                             out_dir=tmp_path, audio=tmp_path / "take.flac")
    arb.check_request(asr)
    assert asr.command == {"cmd": "asr.transcribe", "model_key": "whisper-large-v3",
                           "audio": str(tmp_path / "take.flac"),
                           "out_json": str(tmp_path / "canary.json"), "language": "en"}
    assert inc.canary_task(trigger(cmd="load", model="m")) == "tts"
    with pytest.raises(ValueError):
        inc.canary_request(trigger(cmd="asr.transcribe"), out_dir=tmp_path)   # no audio


# ---------------------------------------------------------------------------
# The procedure (§10.9.2): the acceptance scenarios
# ---------------------------------------------------------------------------

def test_a_cuda_error_walks_the_steps_in_order(vp_root: Path) -> None:
    w = World(vp_root)
    w.items.add(W1, text=LONG_TEXT, engine_key="chatterbox")
    seen: dict[str, Any] = {}

    async def main() -> inc.Incident:
        first = await w.proc.handle(cuda())
        seen["after hook"] = (w.proc.phase, list(w.trace), w.proc.status())
        w.canary.submit(trigger())
        await w.idle()
        await w.proc.close()
        return first

    first = run(main)
    canary = w.canary.sent[0]
    assert w.trace == [
        ("lane", "recovering", inc.RECOVERING_MESSAGE),        # 1. admission stopped
        ("host", "reaped", "tts-a"),                           # 3. the dead host reaped,
        ("host", "stop", "nq"), ("host", "reaped", "nq"),      #    the live one torn down
        ("settle", first.id),                                  # 4.
        ("item", "requeued", W1),                              # 5.
        ("lane", "recovering", inc.backoff_message(30.0)),     # 7. 30 s x 2^0
        ("sleep", 30.0),
        ("lane", "recovering", inc.CANARY_PENDING_MESSAGE),    # 8.
        ("canary", "waiting"),
        ("lane", "recovering", inc.CANARY_RUNNING_MESSAGE),
        ("canary", "run", canary.id),
        ("lane", "end_recovery")]                              # the canary passed
    # The hook returned after step 7 began: the arbiter's release of the section is the
    # back-off's; the procedure never touched the lease the failing section held (step 2).
    assert seen["after hook"][0] == inc.PHASE_BACKOFF
    assert seen["after hook"][1][-1] == ("lane", "recovering", inc.backoff_message(30.0))
    assert seen["after hook"][2] == {"open": [first.id], "last_24h": 1, "quarantined_items": 0}
    assert not any(t[0] == "lease" for t in w.trace)

    note = w.note(first)
    assert w.steps(first) == ["admission_stopped", "host_reaped", "host_stop_sent",
                              "host_reaped", "settle", "requeued", "breaker", "backoff",
                              "canary", "resumed"]
    assert note["kind"] == "cuda_error" and note["device_incident"] is True
    assert note["outcome"] == "recovered" and note["ended_at"] is not None
    assert note["in_flight"] == [{"work_item_id": W1, "infra_incidents": 1,
                                  "action": "requeued", "text_excerpt": LONG_TEXT[:80]}]
    assert note["settle"] == SETTLED.as_record()
    assert note["breaker"] == {"tripped": None, "backoff_s": 30.0}
    assert note["canary"]["result"] == "pass" and note["canary"]["duration_s"] == 1.0
    assert note["steps"][6]["detail"]["tripped"] is None and note["steps"][6]["detail"]["k"] == 1
    assert (first.note is not None and (first.note.path / ev.NOTE_CANARY_FILE).exists())
    assert not (vp_root / "canary" / inc.CANARY_WAV).exists()     # never kept as a take
    assert w.items.items[W1].status == "queued" and w.items.items[W1].infra_incidents == 1

    # The canary: the triggering request's model and voice, default settings and seed 1.
    assert canary.priority == "recovery" and canary.host == "tts-a"
    assert (canary.command["model_key"], canary.command["voice_key"], canary.command["seed"],
            canary.command["params"], canary.command["text"]) == (
        "chatterbox-en", "v_reader", 1, {}, inc.CANARY_TEXT)
    assert w.canary.fresh == [T0]                                 # a host started after it

    assert w.lane.recovering is None and w.proc.canary_owed is False
    assert w.proc.breakers.commands_since_restart == 1           # the canary was command 1
    assert [a["key"] for a in w.board.alerts()] == [f"incident:{first.id}"]
    row = w.rows.rows[first.id]
    assert (row["state"], row["kind"], row["canary_state"], row["breaker"]) == (
        "recovered", "cuda_error", "pass", None)
    assert json.loads(row["work_items_json"]) == [W1]
    assert json.loads(row["proceed_unproven_json"]) == ["comfyui"]
    assert (row["kernel_log"], row["fake"], row["host_key"], row["engine_key"]) == (
        "fake", 1, "tts-a", "chatterbox")
    assert w.proc.status() == {"open": [], "last_24h": 1, "quarantined_items": 0}


def test_an_item_is_quarantined_at_its_second_incident_and_the_queue_carries_on(
        vp_root: Path) -> None:
    w = World(vp_root, alive=(), dead=())
    w.items.add(W1, text=LONG_TEXT, engine_key="chatterbox")
    w.canary.submit(trigger())

    async def main() -> list[inc.Incident]:
        a = await w.proc.handle(cuda())
        await w.idle()
        w.clock.advance(300)
        w.attend()
        b = await w.proc.handle(cuda())                          # the same item again
        await w.idle()
        retried = w.items.retry(W1)                               # the owner retries it
        w.clock.advance(1200)
        w.attend()
        c = await w.proc.handle(cuda(item=retried.id))
        await w.idle()
        await w.proc.close()
        return [a, b, c]

    a, b, c = run(main)
    assert w.sleeps == [30.0, 60.0, 120.0]                       # k = 1, 2, 3 in the hour
    item = w.items.items[W1]
    assert (item.status, item.infra_incidents, item.incident_ids) == (
        "quarantined", 2, [a.id, b.id])
    assert item.error_code == "suspected_crash_trigger"
    assert item.error_message == (
        f"Suspected crash trigger: in flight at two GPU incidents ({a.id}, {b.id}). "
        f"Engine: chatterbox. Text: “{LONG_TEXT[:80]}”")
    note_b = w.note(b)
    assert note_b["in_flight"] == [{"work_item_id": W1, "infra_incidents": 2,
                                    "action": "quarantined", "text_excerpt": LONG_TEXT[:80]}]
    assert "quarantined" in w.steps(b) and "requeued" not in w.steps(b)
    breaker = next(s["detail"] for s in note_b["steps"] if s["step"] == "breaker")
    # Its second run came right after the canary (command 2), inside B3's watch; quarantining
    # it explains the crash, so B3 doesn't trip and the queue carries on (§10.9.3).
    assert (breaker["tripped"], breaker["commands_since_restart"], breaker["item_quarantined"])         == (None, 1, True)
    detail = next(s["detail"] for s in note_b["steps"] if s["step"] == "quarantined")
    assert detail["incident_ids"] == [a.id, b.id] and detail["engine_key"] == "chatterbox"
    # The queue carries on: the procedure recovered and the lane runs work again.
    assert note_b["outcome"] == "recovered" and w.lane.recovering is None
    assert json.loads(w.rows.rows[b.id]["quarantined_json"]) == [W1]

    retried = w.items.items[c.work_items[0]]                     # one more: again at once
    assert retried.status == "quarantined" and retried.infra_incidents == 3
    assert retried.error_message is not None and retried.error_message.startswith(
        f"Suspected crash trigger: in flight at three GPU incidents ({a.id}, {b.id}, {c.id})")
    assert w.proc.status()["quarantined_items"] == 2


def test_three_device_incidents_within_10_minutes_trip_b1(vp_root: Path) -> None:
    w = World(vp_root)
    seen: dict[str, Any] = {}

    async def main() -> list[inc.Incident]:
        a = await w.proc.handle(cuda(item=None, detected_at=T0))
        await until(lambda: w.proc.phase == inc.PHASE_CANARY_PENDING)
        assert w.proc.resume() is False      # a recovery is running: no second canary flow
        w.proc.require_canary()              # nor from a resume from sleep: one canary owed
        assert w.proc.phase == inc.PHASE_CANARY_PENDING and w.proc.canary_owed
        b = await w.proc.handle(cuda(item=None, detected_at=T0 + 120))
        await until(lambda: w.proc.phase == inc.PHASE_CANARY_PENDING)
        c = await w.proc.handle(cuda(item=None, detected_at=T0 + 240))
        seen["paused"] = (w.proc.phase, w.lane.paused, w.lane.recovering, list(w.sleeps),
                          [x.outcome for x in (a, b, c)], w.proc.canary_owed)
        assert w.proc.resume() is True                           # the owner resumes
        w.canary.submit(trigger())
        await w.idle()
        await w.proc.close()
        return [a, b, c]

    a, b, c = run(main)
    assert seen["paused"] == (inc.PHASE_PAUSED, "breaker", None, [30.0, 60.0],
                              ["paused_breaker"] * 3, True)
    assert c.tripped == "b1" and w.note(c)["breaker"] == {"tripped": "b1", "backoff_s": None}
    assert w.steps(a)[:4] == ["admission_stopped", "host_reaped", "host_stop_sent",
                              "host_reaped"]
    # The hosts were already down; c's procedure ended at step 6, with no back-off.
    assert w.steps(c) == ["admission_stopped", "settle", "breaker", "owner_action", "canary",
                          "resumed"]
    # Trip: end_recovery, then the pause, then the notice (tray and Chrome).
    trip = w.trace.index(("lane", "pause", "breaker"))
    assert w.trace[trip - 1] == ("lane", "end_recovery")
    paused = w.notices("gpu_paused")
    assert len(paused) == 1 and "B1: 3 GPU errors within 10 minutes" in paused[0]["message"]
    assert paused[0]["alert_key"] is not None
    # The owner resumed: the canary ran first, and the notes say so.
    assert w.trace[trip + 1:trip + 3] == [("lane", "recovering", inc.CANARY_PENDING_MESSAGE),
                                          ("lane", "resume")]
    assert w.trace[-1] == ("lane", "end_recovery") and len(w.canary.sent) == 1
    for x in (a, b, c):
        assert w.note(x)["outcome"] == "paused_breaker"
        assert w.steps(x)[-3:] == ["owner_action", "canary", "resumed"]
    assert w.proc.canary_owed is False and w.proc.phase == inc.PHASE_IDLE


def test_two_incidents_within_an_hour_while_unattended_trip_b2(vp_root: Path) -> None:
    w = World(vp_root, alive=(), dead=(), attended=False)
    attended = World(vp_root / "attended", alive=(), dead=())
    w.canary.submit(trigger())
    attended.canary.submit(trigger())

    async def main() -> tuple[inc.Incident, inc.Incident]:
        await w.proc.handle(cuda(item=None, detected_at=T0))
        await w.idle()
        b = await w.proc.handle(cuda(item=None, detected_at=T0 + 1800))
        await attended.proc.handle(cuda(item=None, detected_at=T0))
        await attended.idle()
        for n in range(4):                    # the work after the canary: B3's watch ends
            attended.proc.on_section({"req_id": f"w_000000000000001{n}:1", "outcome": "done"})
        attended.last_action = T0 + 1700                         # a UI action 100 s before
        d = await attended.proc.handle(cuda(item=None, detected_at=T0 + 1800))
        await attended.idle()
        await w.proc.close()
        await attended.proc.close()
        return b, d

    b, d = run(main)
    assert b.tripped == "b2" and w.lane.paused == "breaker" and w.sleeps == [30.0]
    assert "B2" in w.notices("gpu_paused")[0]["message"]
    assert d.tripped is None and attended.sleeps == [30.0, 60.0]   # attended: back-off only
    assert attended.lane.paused is None


def test_a_gpu_error_during_the_canary_trips_b3(vp_root: Path) -> None:
    w = World(vp_root)
    second: list[inc.Incident] = []

    async def crash(request: GpuRequest) -> GpuResult:
        # The arbiter runs its incident hook inside the canary's section, before the result.
        w.last_action = T0 + 3600                                # attended: B2 doesn't apply
        second.append(await w.proc.handle(cuda(item=None, req_id=request.id,
                                               detected_at=T0 + 3600)))
        return GpuResult(request, Outcome.from_event({
            "ev": "error", "req_id": request.id, "cmd": request.cmd, "code": "cuda",
            "fatal": True, "message": "CUDA error: unspecified launch failure"}), request.cmd)

    w.canary.hook = crash
    w.canary.submit(trigger())

    async def main() -> inc.Incident:
        first = await w.proc.handle(cuda(item=None, detected_at=T0))
        await until(lambda: w.proc.phase == inc.PHASE_PAUSED)
        await asyncio.sleep(0.01)
        await w.proc.close()
        return first

    first = run(main)
    b = second[0]
    assert b.tripped == "b3" and w.lane.paused == "breaker"
    assert b.breaker is not None and b.breaker.commands_since_restart == 0   # the canary: 1st
    canary = w.note(first)["canary"]
    assert canary["result"] == "fail" and b.id in canary["reason"]
    assert w.note(first)["outcome"] == "paused_breaker" and w.note(b)["outcome"] == "paused_breaker"
    assert [r.kind for r in w.proc.records] == ["cuda_error", "cuda_error"]   # no canary_failed
    assert w.proc.canary_owed is True and w.proc.phase == inc.PHASE_PAUSED
    assert "B3" in w.notices("gpu_paused")[0]["message"]


def test_b3_watches_the_first_5_gpu_commands_after_a_resume_from_sleep(vp_root: Path) -> None:
    def scenario(root: Path, commands: int) -> tuple[World, inc.Incident]:
        w = World(root, alive=(), dead=())
        w.canary.submit(trigger())

        async def main() -> inc.Incident:
            w.proc.require_canary("Checking the GPU after sleep")
            await w.idle()                                       # the canary: command 1
            for _ in range(commands):
                w.proc.on_section({"req_id": "w_0000000000000009:1", "outcome": "done"})
            w.proc.on_section({"req_id": f"{arb.LIFECYCLE_PREFIX}load:3", "outcome": "done"})
            w.proc.on_section({"req_id": "w_0000000000000009:2", "outcome": "waiting_card"})
            w.clock.advance(60)
            w.attend()
            hit = await w.proc.handle(cuda(item=None))
            await asyncio.sleep(0.01)
            await w.proc.close()
            return hit

        return w, run(main)

    w, hit = scenario(vp_root / "a", 3)                          # commands 2-4: the 5th fails
    assert w.trace[0] == ("lane", "recovering", "Checking the GPU after sleep")
    assert hit.tripped == "b3" and w.lane.paused == "breaker"
    w, hit = scenario(vp_root / "b", 4)                          # commands 2-5: the 6th fails
    assert hit.tripped is None and w.sleeps == [30.0]


def test_an_idle_host_that_dies_takes_the_lease_before_anything_else(vp_root: Path) -> None:
    gate = asyncio.Event()
    w = World(vp_root, gate=gate)
    seen: dict[str, Any] = {}

    async def main() -> inc.Incident:
        task = asyncio.ensure_future(w.proc.handle(Detected(
            kind="host_died", host="tts-a", in_section=False, cuda_initialized=True,
            error={"code": "exited", "message": "signal 11"})))
        await until(lambda: ("lease", "waiting") in w.trace)
        await asyncio.sleep(0.02)
        seen["while a foreign app holds it"] = list(w.trace)
        gate.set()
        first = await task
        w.canary.submit(trigger())
        await w.idle()
        await w.proc.close()
        return first

    first = run(main)
    assert seen["while a foreign app holds it"] == [
        ("lane", "recovering", inc.RECOVERING_MESSAGE), ("lease", "waiting")]
    assert w.trace[:9] == [
        ("lane", "recovering", inc.RECOVERING_MESSAGE),
        ("lease", "waiting"), ("lease", "taken"),
        ("host", "reaped", "tts-a"), ("host", "stop", "nq"), ("host", "reaped", "nq"),
        ("settle", first.id),
        ("lane", "recovering", inc.backoff_message(30.0)),
        ("lease", "released")]                                   # released for the back-off
    assert w.trace[9] == ("sleep", 30.0)
    note = w.note(first)
    assert note["kind"] == "host_died" and note["device_incident"] is True
    assert note["steps"][0]["detail"] == {"lease": "taking", "in_section": False}
    assert note["lease"] == {"held": True, "ours": True, "holder": None}
    assert note["outcome"] == "recovered"


def test_a_settle_that_fails_wedges_the_gpu_and_keeps_the_lease(vp_root: Path) -> None:
    not_flat = SettleResult("vram_not_flat", before_mb=9200, after_mb=8800, host_mb=7600,
                            seconds=120.0)
    # The WSL apps' labels as the guard's table has them (the sister app's included).
    labels = [fa.BY_KEY[lease.SISTER_APP].label, fa.BY_KEY["chapterstream-chatterbox"].label]
    w = World(vp_root, settle=(not_flat,), wsl_apps=lambda: labels)
    w.items.add(W1, text="Hello.", engine_key="chatterbox")

    async def main() -> inc.Incident:
        first = await w.proc.handle(Detected(
            kind="host_died", host="tts-a", in_section=False, cuda_initialized=True,
            in_flight=(W1,)))
        await asyncio.sleep(0.01)
        assert w.proc.resume() is False                          # nothing resumes a wedge
        await w.proc.close()
        return first

    first = run(main)
    assert w.lane.wedged and w.proc.phase == inc.PHASE_WEDGED
    assert ("lease", "released") not in w.trace and w.lease.held()   # VoxPop keeps holding it
    assert w.sleeps == [] and w.canary.sent == []
    assert w.items.items[W1].status == "dispatched"              # left for the next start
    kinds = [(r.kind, r.device_incident, r.outcome) for r in w.proc.records]
    assert kinds == [("host_died", True, "wedged"), ("settle_failed", False, "wedged")]
    failed = w.proc.records[1]
    assert w.note(failed)["settle"]["result"] == "vram_not_flat"
    assert w.steps(first) == ["admission_stopped", "host_reaped", "host_stop_sent",
                              "host_reaped", "settle", "wedged"]
    assert w.note(first)["outcome"] == "wedged"
    wedged = w.notices("gpu_wedged")
    assert len(wedged) == 1
    assert wedged[0]["message"] == (
        "The GPU needs a WSL restart. VoxPop has stopped GPU work. Restarting WSL also stops "
        f"{labels[0]}, ChapterStream's Chatterbox and every other WSL program. When you're "
        "ready, run `wsl --shutdown` in PowerShell, then start VoxPop again.")
    assert next(a for a in w.board.alerts() if a["kind"] == "gpu_wedged")["tray"] is True


def test_a_host_that_cannot_be_reaped_wedges_the_gpu(vp_root: Path) -> None:
    w = World(vp_root, stuck=("nq",))

    async def main() -> inc.Incident:
        first = await w.proc.handle(cuda(item=None))
        await w.proc.close()
        return first

    first = run(main)
    assert w.lane.wedged and ("settle", first.id) not in w.trace
    assert [r.kind for r in w.proc.records] == ["cuda_error", "stuck_host"]
    stuck = w.proc.records[1]
    assert (stuck.host, w.note(stuck)["host"], w.note(stuck)["outcome"]) == ("nq", "nq", "wedged")
    assert w.steps(first) == ["admission_stopped", "host_reaped", "host_stop_sent", "wedged"]
    assert w.note(first)["steps"][-1]["detail"] == {"host": "nq", "state": "D",
                                                    "record": stuck.id}
    assert len(w.notices("gpu_wedged")) == 1 and w.sleeps == []


def test_a_failed_canary_pauses_the_lane_and_runs_again_when_the_owner_resumes(
        vp_root: Path) -> None:
    w = World(vp_root)
    w.canary.mode = "silent"
    w.canary.submit(trigger())
    seen: dict[str, Any] = {}

    async def main() -> inc.Incident:
        first = await w.proc.handle(cuda(item=None))
        await until(lambda: w.proc.phase == inc.PHASE_PAUSED)
        seen["paused"] = (w.lane.paused, w.lane.recovering, w.proc.canary_owed)
        w.canary.mode = "good"
        w.clock.advance(600)
        assert w.proc.resume() is True
        await w.idle()
        await w.proc.close()
        return first

    first = run(main)
    assert seen["paused"] == ("canary_failed", None, True)
    assert [r.kind for r in w.proc.records] == ["cuda_error", "canary_failed"]
    failed = w.proc.records[1]
    note = w.note(first)
    assert note["outcome"] == "paused_canary" and note["canary"]["result"] == "fail"
    assert "RMS level" in note["canary"]["reason"]
    assert w.note(failed)["outcome"] == "paused_canary"
    assert w.note(failed)["error"]["code"] == "canary_failed"
    assert failed.note is not None and (failed.note.path / ev.NOTE_CANARY_FILE).exists()
    assert "the test line after a GPU error failed" in w.notices("gpu_paused")[0]["message"]
    # No automatic retry: one canary until the owner resumed, then one more, in a fresh host.
    assert len(w.canary.sent) == 2 and w.canary.fresh[1] == T0 + 30.0 + 600.0
    assert w.steps(failed)[-3:] == ["owner_action", "canary", "resumed"]
    assert w.note(failed)["canary"]["result"] == "fail"           # its evidence is kept
    assert w.lane.recovering is None and w.proc.canary_owed is False


def test_a_canary_that_errors_fails_and_a_host_died_without_cuda_is_only_recorded(
        vp_root: Path) -> None:
    w = World(vp_root)
    w.canary.mode = "error"
    w.canary.submit(trigger())

    async def main() -> inc.Incident:
        await w.proc.handle(cuda(item=None))
        await until(lambda: w.proc.phase == inc.PHASE_PAUSED)
        quiet = await w.proc.handle(Detected(kind="host_died", host="nq", in_section=False,
                                             cuda_initialized=False))
        await w.proc.close()
        return quiet

    quiet = run(main)
    assert w.note(w.proc.records[0])["canary"] == {
        "result": "fail", "reason": "The test line ended error: the model returned nothing",
        "duration_s": None, "rms_dbfs": None}
    assert [r.kind for r in w.proc.records[:2]] == ["cuda_error", "canary_failed"]
    assert (quiet.device_incident, quiet.outcome) == (False, "recovered_by_itself")
    assert w.note(quiet)["device_incident"] is False
    assert len(w.proc.breakers.times) == 1                       # it fed no breaker
    assert f"incident:{quiet.id}" not in [a["key"] for a in w.board.alerts()]


def test_a_cancelled_canary_stays_owed_and_runs_when_the_owner_resumes(vp_root: Path) -> None:
    w = World(vp_root, alive=(), dead=())
    w.canary.mode = "cancelled"
    w.canary.submit(trigger())
    seen: dict[str, Any] = {}

    async def main() -> inc.Incident:
        first = await w.proc.handle(cuda(item=None))
        await until(lambda: len(w.canary.sent) == 1 and w.proc.canary_req is None)
        await asyncio.sleep(0.01)
        seen["cancelled"] = (w.proc.phase, w.lane.recovering, w.proc.canary_owed,
                             first.outcome)
        w.canary.mode = "good"
        assert w.proc.resume() is True
        await w.idle()
        await w.proc.close()
        return first

    first = run(main)
    # Neither a pass nor a fail: nothing ran, the lane stayed recovering, the note stayed open.
    assert seen["cancelled"] == (inc.PHASE_CANARY_PENDING, inc.CANARY_RUNNING_MESSAGE, True,
                                 "open")
    assert len(w.canary.sent) == 2 and w.note(first)["outcome"] == "recovered"
    assert [r.kind for r in w.proc.records] == ["cuda_error"]


def test_other_records_and_the_gpu_status(vp_root: Path) -> None:
    w = World(vp_root)
    hung = w.proc.record("hung", host="tts-a", command="tts.generate", req_id="w_01:1")
    assert w.note(hung)["kind"] == "hung" and w.note(hung)["device_incident"] is False
    assert w.proc.status() == {"open": [hung.id], "last_24h": 1, "quarantined_items": 0}
    w.proc.finish(hung, "recovered_by_itself")
    assert w.note(hung)["outcome"] == "recovered_by_itself"
    w.clock.advance(86401)
    assert w.proc.status() == {"open": [], "last_24h": 0, "quarantined_items": 0}
    with pytest.raises(ValueError):
        run(lambda: w.proc.handle(Detected(kind="hung", host="tts-a")))


def test_rows_are_written_to_the_incidents_table(vp_root: Path, db: Any) -> None:
    w = World(vp_root, rows=inc.DbIncidentRows(db))
    w.items.add(W1, text=LONG_TEXT, engine_key="chatterbox")
    w.canary.submit(trigger())

    async def main() -> inc.Incident:
        first = await w.proc.handle(cuda())
        await w.idle()
        await w.proc.close()
        return first

    first = run(main)
    rows = db.read("SELECT * FROM incidents")
    assert len(rows) == 1
    row = dict(rows[0])
    assert row["id"] == first.id and row["kind"] == "cuda_error" and row["state"] == "recovered"
    assert row["summary"] == "A CUDA error stopped the tts-a host"
    assert row["opened_at"] == ev.instant(T0) and row["closed_at"] is not None
    assert (row["host_key"], row["engine_key"], row["model_key"]) == (
        "tts-a", "chatterbox", "chatterbox-en")
    assert json.loads(row["work_items_json"]) == [W1] and json.loads(row["quarantined_json"]) == []
    assert json.loads(row["lease_json"]) == {"held": True, "ours": True, "holder": None}
    assert (row["memory_pressure"], row["vram_used_mb"], row["vram_total_mb"]) == (0, 9200, 32607)
    assert (row["canary_state"], row["breaker"], row["kernel_log"], row["fake"]) == (
        "pass", None, "fake", 1)
    assert json.loads(row["versions_json"]) == {"driver": "fake-1.0"} and row["notes"] == ""


# ---------------------------------------------------------------------------
# With the real arbiter: the hook holds the lease, the canary goes first
# ---------------------------------------------------------------------------

class StubClient:
    def __init__(self, pool: StubPool, host: str, fd: int) -> None:
        self.pool, self.host, self.fd = pool, host, fd

    async def send(self, req_id: str, command: Mapping[str, Any]) -> Outcome:
        return await self.pool.run(self, req_id, dict(command))

    def cancel(self, req_id: str) -> None:
        pass


class StubPool:
    """Tier 1 stub hosts for the real arbiter (one alive at a time); every send must be inside
    its own lease section. It is also the procedure's ``HostsPort``."""

    def __init__(self, client: lease.LeaseClient) -> None:
        self.lease = client
        self.alive: str | None = None
        self.loaded: dict[str, set[str]] = {}
        self.context: set[str] = set()
        self.fds: dict[str, int] = {}
        self.sent: list[tuple[str, str]] = []
        self.script: dict[str, Outcome] = {}
        self.violations: list[str] = []
        self.reaped_under_lease: list[bool] = []

    def current(self) -> str | None:
        return self.alive

    def models(self, host: str) -> frozenset[str] | None:
        return frozenset(self.loaded.get(host, ())) if host == self.alive else None

    def last_load_at(self, host: str) -> float | None:
        return None

    def has_context(self, host: str) -> bool:
        return host == self.alive and host in self.context

    def vram_mb(self) -> int:
        return 0

    def idle_models(self, host: str, exclude: Any = ()) -> list[Any]:
        return []

    def warm(self, host: str, *models: str) -> None:
        self.alive = host
        self.loaded[host] = set(models)
        self.context.add(host)

    async def ensure_ready(self, host: str) -> StubClient:
        if self.alive != host:
            self.alive = host
            self.loaded[host] = set()
            self.context.discard(host)
        if host not in self.fds:
            self.fds[host] = self.lease.open_ofd()
        return StubClient(self, host, self.fds[host])

    async def run(self, client: StubClient, req_id: str, command: dict[str, Any]) -> Outcome:
        cmd = command["cmd"]
        self.sent.append((req_id, cmd))
        section = self.lease.section
        if section is None or section.fd != client.fd:
            self.violations.append(req_id)
        await asyncio.sleep(0.002)
        if req_id in self.script:
            return self.script[req_id]
        if cmd == "load":
            self.loaded[client.host].add(command["model_key"])
            self.context.add(client.host)
        event: dict[str, Any] = {"ev": "done", "req_id": req_id, "cmd": cmd}
        if cmd == "tts.generate" and req_id.startswith("canary."):
            event["out_wav"] = str(write_wav(command["out_wav"], tone()))
        return Outcome("done", event=event)

    # HostsPort: a host that hit a CUDA error has exited; reaping clears it.
    def gpu_hosts(self) -> list[str]:
        return [self.alive] if self.alive is not None else []

    async def send_stop(self, host: str) -> bool:
        return False

    async def reap(self, host: str) -> inc.HostReaped:
        self.reaped_under_lease.append(self.lease.section is not None)
        self.alive = None
        self.loaded.pop(host, None)
        self.context.discard(host)
        return inc.HostReaped(host)

    def close(self) -> None:
        for fd in self.fds.values():
            os.close(fd)
        self.fds.clear()


class ClearGuard:
    def run(self, trigger: str = gd.TRIGGER_CONTEXT, *, previous_holder: str | None = None,
            voxpop_mb: int = 0) -> gd.GuardResult:
        return gd.GuardResult(
            verdict=gd.CLEAR, checked_at=lease.instant(), trigger=trigger, foreign_mb=0,
            activity=False, baseline_at="2026-12-08T10:02:11.000Z", apps=(), reason=None,
            reasons=(), sharing="not_running", voxpop_mb=0, mean_used_mb=None,
            mean_util_pct=None, samples=(), compute_apps=(), unmatched_compute=(),
            wsl_used_mb=None, wsl_matches=frozenset())


class SectionLease:
    """The procedure's ``LeasePort`` for the arbiter path: the failing section holds the lease,
    so the procedure never takes or releases it."""

    def __init__(self, client: lease.LeaseClient) -> None:
        self.client = client

    def held(self) -> bool:
        return self.client.section is not None

    async def take(self) -> None:
        raise AssertionError("the failing section holds the lease")

    def release(self) -> None:
        raise AssertionError("the arbiter releases its section's lease")


def test_with_the_real_arbiter_the_hook_keeps_the_lease_and_the_canary_goes_first(
        vp_root: Path) -> None:
    client = lease.LeaseClient(vp_root / "lease", fake=True)
    client.run_checks()
    pool = StubPool(client)
    pool.script["boom"] = Outcome.from_event({
        "ev": "error", "req_id": "boom", "cmd": "tts.generate", "code": "cuda", "fatal": True,
        "message": "CUDA error: an illegal memory access"})
    items = inc.MemoryWorkItems()
    items.add(W1, text="Chapter one.", engine_key="chatterbox")
    requests: dict[str, GpuRequest] = {}
    held: list[bool] = []
    sleeps: list[float] = []
    seen: dict[str, Any] = {}
    gate = asyncio.Event()
    box: dict[str, inc.IncidentProcedure] = {}

    async def hook(flight: arb.InFlight, outcome: Outcome) -> None:
        held.append(client.section is not None)
        await box["proc"].handle(inc.detected_from(
            flight, outcome, request=requests.get(flight.request_id), cuda_initialized=True,
            engine_key="chatterbox"))

    async def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        await gate.wait()

    async def settle(incident: inc.Incident) -> SettleResult:
        return SETTLED

    arbiter = arb.GpuArbiter(
        lease=client, hosts=pool, guard=ClearGuard(), admit=lambda step: None,
        timers=arb.Timers(card_recheck_s=0.2, memory_recheck_s=0.2, scale=0.01),
        on_incident=hook, on_section=lambda record: box["proc"].on_section(record))
    notes = ev.IncidentNotes(vp_root / "logs")
    proc = inc.IncidentProcedure(
        lane=arbiter, lease=SectionLease(client), hosts=pool, settle=settle, items=items,
        notes=notes, canary=inc.ArbiterCanary(arbiter, poll_s=0.005), sleep=sleep,
        canary_dir=vp_root / "canary", fake=True)
    box["proc"] = proc

    def submit(request: GpuRequest) -> asyncio.Future[GpuResult]:
        requests[request.id] = request
        return arbiter.submit(request)

    def tts(rid: str, **kw: Any) -> GpuRequest:
        return GpuRequest(id=rid, host="tts", priority="production",
                          command={"cmd": "tts.generate", "model_key": "m", "voice_key": "v1",
                                   "text": "Hello there."}, **kw)

    async def main() -> None:
        pool.warm("tts", "m")
        arbiter.start()
        assert (await submit(tts("warm"))).ok
        boom = await submit(tts("boom", work_item_id=W1))
        seen["boom"] = boom
        await until(lambda: bool(sleeps))
        seen["backoff"] = (client.section, arbiter.lane.state, arbiter.lane.canary_pending)
        later = submit(tts("later"))
        await asyncio.sleep(0.05)
        seen["held back"] = (later.done(), [r for r, _ in pool.sent])
        gate.set()
        seen["later"] = await later
        await until(lambda: proc.phase == inc.PHASE_IDLE)
        seen["end"] = arbiter.lane.as_status()
        await proc.close()
        await arbiter.close()

    try:
        run(main)
    finally:
        pool.close()

    assert held == [True] and pool.reaped_under_lease == [True]  # steps 1-6 under the hold
    assert seen["boom"].outcome.incident
    assert seen["backoff"] == (None, arb.RECOVERING, True)       # released for the back-off
    assert sleeps == [30.0]
    assert seen["held back"] == (False, ["warm", "boom"])         # nothing ran before it
    own = [r for r, _ in pool.sent if not r.startswith(arb.LIFECYCLE_PREFIX)]
    assert own[:2] == ["warm", "boom"] and own[3] == "later" and own[2].startswith("canary.")
    assert [c for r, c in pool.sent if r.startswith(arb.LIFECYCLE_PREFIX)] == ["load"]
    assert pool.violations == [] and seen["later"].ok
    assert seen["end"]["state"] != arb.RECOVERING and seen["end"]["canary_pending"] is False
    assert items.items[W1].status == "queued" and items.items[W1].infra_incidents == 1
    record = proc.records[0]
    assert [s for s in record.steps] == ["admission_stopped", "host_reaped", "settle",
                                         "requeued", "breaker", "backoff", "canary", "resumed"]
    assert record.outcome == "recovered" and record.canary is not None and record.canary.passed
    assert proc.breakers.commands_since_restart == 2             # the canary, then "later"
