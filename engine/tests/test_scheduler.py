"""Work items, lanes, pause, cancel and quarantine (SPEC §12.6.2, §10.5.2, §6.9, §10.9.3).

The GPU lane runs against a stub arbiter (no host, no lease, no GPU); the CPU lane against a
runner coroutine.
"""
from __future__ import annotations

import asyncio
import functools

import pytest

from voxpop_engine import arbiter as arb
from voxpop_engine import incidents as inc
from voxpop_engine import scheduler as sch
from voxpop_engine.db import Database

from test_states import Env


def arun(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        async def bounded():
            return await asyncio.wait_for(fn(*a, **kw), 30)
        return asyncio.run(bounded())
    return wrapper


@pytest.fixture()
def env(tmp_path):
    with Database(tmp_path / "t.db") as d:
        yield Env(d)


def store(env, **kw):
    return sch.WorkStore(env.db, **kw)


def gen(env, st, text="Hello there.", priority="production", **kw):
    sid = env.segment(text)
    with env.db.write() as cx:
        rev = cx.execute("SELECT text_rev FROM segments WHERE id=?", (sid,)).fetchone()[0]
    item = st.enqueue(kind="generate", lane="gpu", origin="booth", reason="booth", segment_id=sid,
                      text_rev=rev, attempt=1, engine_key="fake", seed=7, priority=priority,
                      project_id=env.pid, chapter_id=env.cid, **kw)
    return sid, item


# -- §12.6.2 transitions ---------------------------------------------------------------------

def test_every_pair_outside_the_table_is_refused(env):
    st = store(env)
    sid = env.segment()
    items = {}
    for status in ("queued", "waiting", "dispatched", "done", "failed", "cancelled", "quarantined"):
        items[status] = env.item(sid, attempt=len(items) + 1, status=status)
    for a, wid in items.items():
        for b in ("queued", "waiting", "dispatched", "done", "failed", "cancelled", "quarantined",
                  "check_before_resend"):
            if (a, b) not in sch.TRANSITIONS:
                with pytest.raises(sch.TransitionError):
                    st._move(wid, b)
                assert st.get(wid)["status"] == a


def test_lifecycle_and_seq_and_req_id(env):
    st = store(env)
    seen = []
    st2 = store(env, on_change=lambda i: seen.append(i["status"]))
    sid, a = gen(env, st2)
    _, b = gen(env, st2)
    assert b["seq"] == a["seq"] + 1 and a["status"] == "queued"
    assert env.state(sid) == "queued"
    w = st2.wait(a["id"], "host_switch")
    assert (w["status"], w["wait_reason"]) == ("waiting", "host_switch")
    q = st2.unwait(a["id"])
    assert q["status"] == "queued" and q["wait_reason"] is None
    d = st2.dispatch(a["id"])
    assert d["dispatch_n"] == 1 and d["req_id"] == f"{a['id']}:1" and d["started_at"]
    assert env.state(sid) == "rendering"
    done = st2.finish(a["id"], {"ok": 1})
    assert done["status"] == "done" and done["finished_at"]
    with pytest.raises(sch.TransitionError):
        st2.dispatch(a["id"])
    assert seen[:5] == ["queued", "queued", "waiting", "queued", "dispatched"]
    # seq counter restarts at MAX(seq)
    assert store(env).enqueue(kind="canary", lane="gpu", origin="system", reason="canary")["seq"] == b["seq"] + 1


def test_dispatch_cas_and_requeue_keeps_place_and_second_dispatch_numbers(env):
    st = store(env)
    _, a = gen(env, st)
    _, b = gen(env, st)
    d = st.dispatch(a["id"])
    st.requeue(a["id"], "i_one")
    again = st.get(a["id"])
    assert again["status"] == "queued" and again["seq"] == d["seq"] < b["seq"]
    assert again["attempt"] == 1 and again["seed"] == 7 and again["infra_attempts"] == 1
    assert [x["id"] for x in st.runnable("gpu", 5)] == [a["id"], b["id"]]
    assert st.dispatch(a["id"])["dispatch_n"] == 2
    with pytest.raises(sch.TransitionError):          # a stale result for dispatch 1
        st.finish(a["id"], None, dispatch_n=1)
    st.finish(a["id"], None, dispatch_n=2)


def test_failed_needs_a_code_and_is_final(env):
    st = store(env)
    sid, a = gen(env, st)
    st.dispatch(a["id"])
    f = st.fail(a["id"], "bad_audio", "silent")
    assert f["status"] == "failed" and f["error_code"] == "bad_audio" and f["finished_at"]
    assert env.state(sid) == "failed"
    with pytest.raises(sch.TransitionError):
        st.mark_cancelled(a["id"])


def test_check_before_resend(env):
    st = store(env)
    _, a = gen(env, st, paid=1)
    st.dispatch(a["id"])
    assert st.check_before_resend(a["id"])["status"] == "check_before_resend"
    assert st.resolve_check(a["id"], "queued")["status"] == "queued"
    st.dispatch(a["id"])
    st.check_before_resend(a["id"])
    assert st.request_cancel(a["id"])["status"] == "cancelled"
    with pytest.raises(sch.TransitionError):
        st.resolve_check(a["id"], "done")


def test_unknown_fields_and_priority_refused(env):
    st = store(env)
    with pytest.raises(sch.SchedulerError):
        st.enqueue(kind="canary", lane="gpu", origin="system", reason="x", bogus=1)
    with pytest.raises(sch.SchedulerError):
        st.enqueue(kind="canary", lane="gpu", origin="system", reason="x", priority="urgent")
    with pytest.raises(sch.SchedulerError):
        st.enqueue(kind="canary", lane="nope", origin="system", reason="x")


# -- priorities (§10.5.2) --------------------------------------------------------------------

def test_priority_classes_order_the_queue(env):
    st = store(env)
    ids = {}
    for cls in ("background", "production", "interactive", "recovery"):
        ids[cls] = st.enqueue(kind="canary", lane="gpu", origin="system", reason="x", priority=cls)["id"]
    later = st.enqueue(kind="canary", lane="gpu", origin="system", reason="x", priority="interactive")["id"]
    order = [x["id"] for x in st.runnable("gpu", 10)]
    assert order == [ids["recovery"], ids["interactive"], later, ids["production"], ids["background"]]
    assert st.get(later)["priority_class"] == "interactive"


# -- cancel (§6.9) ---------------------------------------------------------------------------

def test_cancel_queued_waiting_dispatched_and_final(env):
    st = store(env)
    sid, a = gen(env, st)
    assert st.request_cancel(a["id"])["status"] == "cancelled"
    assert env.state(sid) == "pending"
    _, b = gen(env, st)
    st.wait(b["id"], "lease")
    assert st.request_cancel(b["id"])["status"] == "cancelled"
    _, c = gen(env, st)
    st.dispatch(c["id"])
    r = st.request_cancel(c["id"])
    assert r["status"] == "dispatched" and r["cancel_requested_at"]    # only requests it
    st.finish(c["id"])                                                  # the take is kept
    with pytest.raises(sch.TransitionError) as e:
        st.request_cancel(c["id"])
    assert e.value.code == "conflict"
    with pytest.raises(sch.NotFound):
        st.request_cancel("w_nonexistent00000")


# -- quarantine (§10.9.3) --------------------------------------------------------------------

def test_two_incidents_quarantine_and_the_queue_carries_on(env):
    st = store(env)
    sid, a = gen(env, st, text="A very particular sentence.")
    _, other = gen(env, st)
    st.dispatch(a["id"])
    assert st.infra_failure(a["id"], "i_aaaaaaaaaaaaaaaa") == "queued"
    assert st.runnable("gpu", 1)[0]["id"] == a["id"]
    st.dispatch(a["id"])
    assert st.infra_failure(a["id"], "i_bbbbbbbbbbbbbbbb") == "quarantined"
    q = st.get(a["id"])
    assert q["status"] == "quarantined" and q["infra_attempts"] == 2 and q["finished_at"]
    assert q["incident_ids"] == ["i_aaaaaaaaaaaaaaaa", "i_bbbbbbbbbbbbbbbb"]
    assert q["error_code"] == inc.QUARANTINE_CODE
    assert "Suspected crash trigger" in q["error_message"] and "fake" in q["error_message"]
    assert "A very particular sentence." in q["error_message"]
    assert env.state(sid) == "failed"
    assert [x["id"] for x in st.runnable("gpu", 5)] == [other["id"]]     # never dispatched again
    assert env.mismatches() == []


def test_owner_retry_is_a_new_item_and_one_more_incident_quarantines_at_once(env):
    st = store(env)
    sid, a = gen(env, st)
    for n in ("i_aaaaaaaaaaaaaaaa", "i_bbbbbbbbbbbbbbbb"):
        st.dispatch(a["id"])
        st.infra_failure(a["id"], n)
    new = st.retry_quarantined(a["id"])
    assert new["id"] != a["id"] and new["parent_item_id"] == a["id"]
    assert new["status"] == "queued" and new["attempt"] == 2 and new["seed"] == 7
    assert new["infra_attempts"] == 2
    st.dispatch(new["id"])
    assert st.infra_failure(new["id"], "i_cccccccccccccccc") == "quarantined"
    with pytest.raises(sch.TransitionError):          # only a quarantined item can be retried
        st.retry_quarantined(st.enqueue(kind="canary", lane="gpu", origin="system", reason="x")["id"])


def test_store_matches_the_incident_procedure_interface(env):
    st = store(env)
    _, a = gen(env, st)
    st.dispatch(a["id"])
    info = st.item(a["id"])
    assert isinstance(info, inc.ItemInfo) and info.engine_key == "fake" and info.text == "Hello there."
    assert info.infra_incidents == 0 and st.item("w_nothing") is None
    st.quarantine(a["id"], "i_aaaaaaaaaaaaaaaa", inc.Quarantine(("i_aaaaaaaaaaaaaaaa",), "fake", "x"))
    assert st.get(a["id"])["status"] == "quarantined"
    with pytest.raises(sch.TransitionError):          # only an in-flight item can be quarantined
        st.requeue(a["id"], "i_bbbbbbbbbbbbbbbb")


# -- pause and resume (§6.9, §4.6) ------------------------------------------------------------

class StubArbiter:
    """Just enough of the GPU arbiter: runs requests on demand."""

    def __init__(self, outcomes=None):
        self.outcomes = outcomes or {}
        self.requests: list[arb.GpuRequest] = []
        self.release: dict[str, asyncio.Event] = {}
        self.paused = None
        self.cancelled: list[str] = []
        self.gate = False

    def pause(self, reason="owner"):
        self.paused = reason

    def resume(self):
        self.paused = None

    def waiting(self):
        return [r for r in self.requests if r.id in self.release and not self.release[r.id].is_set()
                and r.id not in self.running]

    running: set = set()

    def cancel(self, rid):
        self.cancelled.append(rid)
        if rid in self.release:
            self.release[rid].set()
        return True

    async def run(self, request):
        self.requests.append(request)
        if self.gate:
            self.release[request.id] = asyncio.Event()
            await self.release[request.id].wait()
            if request.id in self.cancelled:
                return arb.GpuResult(request, arb.Outcome("cancelled"), request.cmd)
        out = self.outcomes.get(request.work_item_id) or arb.Outcome(
            "done", event={"ev": "done", "take": "x"})
        return arb.GpuResult(request, out, request.cmd)


def request_for(item):
    return arb.GpuRequest(id=item["req_id"], host="chatterbox",
                          command={"cmd": "tts.generate", "model_key": "m", "text": "hi"},
                          priority="interactive", work_item_id=item["id"])


def make(env, arbiter=None, **kw):
    return sch.Scheduler(env.db, arbiter=arbiter or StubArbiter(), build_request=request_for, **kw)


@arun
async def test_restart_queue_comes_back_paused(env):
    st = store(env)
    _, a = gen(env, st)                                   # queued when the engine "restarts"
    s = make(env)
    assert s.paused and st.get(a["id"])["status"] == "waiting"
    assert st.get(a["id"])["wait_reason"] == "lane_paused"
    assert s.tick() == []
    s.resume()
    assert st.get(a["id"])["status"] == "queued"
    assert [i["id"] for i in s.tick()] == [a["id"]]
    await s.idle()
    assert st.get(a["id"])["status"] == "done"
    await s.close()


@arun
async def test_pause_lets_running_items_finish_and_holds_the_rest(env):
    gate = StubArbiter()
    gate.gate = True
    s = make(env, gate, start_paused=False, gpu_depth=1)
    _, a = gen(env, s.store)
    _, b = gen(env, s.store)
    assert [i["id"] for i in s.tick()] == [a["id"]]       # depth 1
    await asyncio.sleep(0)
    s.pause()
    assert gate.paused == "owner" and s.paused
    assert s.store.get(b["id"])["status"] == "waiting"
    gate.release[f"{a['id']}:1"].set()
    await s.idle()
    assert s.store.get(a["id"])["status"] == "done"       # the running one finished
    assert s.tick() == [] and s.store.get(b["id"])["status"] == "waiting"
    c = s.enqueue(kind="generate", lane="gpu", origin="booth", reason="booth",
                  segment_id=env.segment(), text_rev=1, attempt=1, engine_key="fake")
    assert c["status"] == "waiting"                       # new work while paused waits
    s.resume()
    assert gate.paused is None
    assert {i["id"] for i in s.tick()} == {b["id"]}
    await asyncio.sleep(0)
    gate.release[f"{b['id']}:1"].set()
    await s.idle()
    await s.close()


@arun
async def test_resume_leaves_a_procedure_pause_alone(env):
    a = StubArbiter()
    a.paused = "breaker"
    s = make(env, a)
    s.resume()
    assert a.paused == "breaker"
    await s.close()


# -- lanes -----------------------------------------------------------------------------------

@arun
async def test_cpu_lane_runs_beside_the_gpu_lane_and_failures_are_final(env):
    gate = StubArbiter()
    gate.gate = True
    ran = []

    async def cpu(item):
        ran.append(item["id"])
        if item["reason"] == "boom":
            raise sch.WorkError("bad_audio", "silent take")
        if item["reason"] == "crash":
            raise RuntimeError("oops")
        return {"verdict": "pass"}

    s = make(env, gate, start_paused=False, runners={"cpu": cpu})
    _, g = gen(env, s.store)
    ok = s.store.enqueue(kind="score", lane="cpu", origin="system", reason="nq")
    bad = s.store.enqueue(kind="score", lane="cpu", origin="system", reason="boom")
    crash = s.store.enqueue(kind="score", lane="cpu", origin="system", reason="crash")
    s.tick()
    await asyncio.sleep(0.01)
    assert s.store.get(g["id"])["status"] == "dispatched"          # the GPU is busy ...
    assert s.store.get(ok["id"])["status"] == "done"               # ... the CPU lane isn't
    assert s.store.get(ok["id"])["result_json"] == '{"verdict":"pass"}'
    s.tick()
    await asyncio.sleep(0.01)
    s.tick()
    await asyncio.sleep(0.01)
    assert s.store.get(bad["id"])["error_code"] == "bad_audio"
    assert s.store.get(crash["id"])["error_code"] == "internal_error"
    gate.release[f"{g['id']}:1"].set()
    await s.idle()
    await s.close()


@arun
async def test_gpu_outcomes(env):
    sid, inc_item = gen(env, store(env))
    s = make(env, StubArbiter(), start_paused=False)
    _, err = gen(env, s.store)
    _, fatal = gen(env, s.store)
    s.arbiter.outcomes = {
        err["id"]: arb.Outcome("error", event={"ev": "error"}, code="oom", message="out of memory"),
        fatal["id"]: arb.Outcome("exit"),
        inc_item["id"]: arb.Outcome("error", code="bad_audio", message="silent"),
    }
    for _ in range(3):
        s.tick()
        await s.idle()
    assert s.store.get(inc_item["id"])["error_code"] == "bad_audio"
    assert s.store.get(err["id"])["status"] == "failed"
    # an incident is the procedure's: the item stays dispatched until it requeues or quarantines it
    assert s.store.get(fatal["id"])["status"] == "dispatched"
    s.store.infra_failure(fatal["id"], "i_aaaaaaaaaaaaaaaa")
    assert [i["id"] for i in s.tick()] == [fatal["id"]]
    assert s.store.get(fatal["id"])["dispatch_n"] == 2
    await s.idle()
    await s.close()


@arun
async def test_crash_twice_is_quarantined_end_to_end(env):
    s = make(env, StubArbiter(), start_paused=False)
    sid, a = gen(env, s.store)
    s.arbiter.outcomes = {a["id"]: arb.Outcome("exit")}
    for n in ("i_aaaaaaaaaaaaaaaa", "i_bbbbbbbbbbbbbbbb"):
        assert [i["id"] for i in s.tick()] == [a["id"]]
        await s.idle()
        s.store.infra_failure(a["id"], n)
    assert s.store.get(a["id"])["status"] == "quarantined"
    assert s.tick() == []
    await s.close()


@arun
async def test_cancel_running_waits_for_the_boundary_and_keeps_the_take(env):
    gate = StubArbiter()
    gate.gate = True
    s = make(env, gate, start_paused=False)
    _, a = gen(env, s.store)
    s.tick()
    await asyncio.sleep(0)
    gate.running = {f"{a['id']}:1"}                       # in flight at the host
    r = s.cancel(a["id"])
    assert r["status"] == "dispatched" and r["cancel_requested_at"]
    assert gate.cancelled == []                           # no host is signalled
    gate.release[f"{a['id']}:1"].set()
    await s.idle()
    assert s.store.get(a["id"])["status"] == "done"       # finished at the boundary; take kept
    gate.running = set()
    await s.close()


@arun
async def test_cancel_mid_call_through_the_step_hook_and_still_queued_in_the_arbiter(env):
    gate = StubArbiter()
    gate.gate = True
    s = make(env, gate, start_paused=False, mid_call_cancel_kinds=frozenset({"generate"}))
    _, a = gen(env, s.store)
    s.tick()
    await asyncio.sleep(0)
    s.cancel(a["id"])
    await s.idle()
    assert gate.cancelled == [f"{a['id']}:1"]
    assert s.store.get(a["id"])["status"] == "cancelled"
    # without the hook an item that is merely queued in the arbiter is withdrawn
    gate2 = StubArbiter()
    gate2.gate = True
    s2 = make(env, gate2, start_paused=False)
    _, b = gen(env, s2.store)
    s2.tick()
    await asyncio.sleep(0)
    s2.cancel(b["id"])
    await s2.idle()
    assert s2.store.get(b["id"])["status"] == "cancelled"
    await s.close()
    await s2.close()


@arun
async def test_backoff_waits_until_due(env):
    s = make(env, start_paused=False)
    item = s.store.enqueue(kind="canary", lane="gpu", origin="system", reason="x",
                           not_before_at="2999-01-01T00:00:00.000Z")
    assert s.tick() == []
    assert s.store.get(item["id"])["wait_reason"] == "backoff"
    s.store.release_backoff("3000-01-01T00:00:00.000Z")
    assert s.store.get(item["id"])["status"] == "queued"
    await s.close()


@arun
async def test_close_pauses_and_never_cancels_running_work(env):
    gate = StubArbiter()
    gate.gate = True
    s = make(env, gate, start_paused=False)
    _, a = gen(env, s.store)
    s.tick()
    await asyncio.sleep(0)
    closing = asyncio.ensure_future(s.close())
    await asyncio.sleep(0.01)
    assert not closing.done() and gate.paused == "quit"
    gate.release[f"{a['id']}:1"].set()
    await closing
    assert s.store.get(a["id"])["status"] == "done"
