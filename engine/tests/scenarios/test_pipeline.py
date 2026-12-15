"""One line through the whole flow, on fake hosts (SPEC §6.9, §16.1, §15.8-§15.9, §9.10 step 5-8).

``Flow.perform_line`` writes the line and its ``generate`` item; the scheduler sends the command
through the real arbiter to a real ``gpu_worker --fake`` Chatterbox host; the take writer stores the
take; the check item goes to the fake NQ worker (CPU by default, GPU with ``nq_placement`` ``gpu``)
and gate v0 gives the verdict. Nothing loads a model or touches the real lease.

- One line makes exactly one take, with the provenance it ran with, and one gate-v0 check; the line
  and its item are written together, and a refusal writes nothing.
- The ``take`` event comes before the ``done`` of the generate item, then the check item's events,
  then the second ``take`` event with the verdict.
- ``{{fault:garble}}`` is removed from the spoken text, kept in the typed text, and the check says
  ``listen`` with a ``mismatch``.
- The scheduled seed; ``<item>:<n>`` request ids; the 350-character limit and the Lab-only model.
- ``nq_placement`` ``gpu`` runs the check on the GPU lane through the arbiter.
"""
from __future__ import annotations

import json
from typing import Any

import pytest

from voxpop_engine import arbiter as arb
from voxpop_engine import records, registry, seeds
from voxpop_engine import scheduler as sch
from voxpop_engine.config import Paths

from test_arbiter_hosts import Rig, _clean_env, _no_leftover_hosts, lease  # noqa: F401
from test_gpu_worker_fake import _real_lease_guard  # noqa: F401  (autouse: the real lease is guarded)

TEXT = "You'll miss the last boat, said Ada."
GARBLE_TEXT = "The bell rang twice."     # no palindromes: a reversed word always changes


class Studio:
    """The Rig's GPU side plus the flow, the scheduler and an event log."""

    def __init__(self, rig: Rig, db: Any, library: Any, paths: Paths, *, placement: str = "cpu") -> None:
        self.rig, self.db = rig, db
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.flow = sch.Flow(db, library, paths, pool=rig.pool, fake=True, nq_placement=placement,
                             publish=lambda kind, payload: self.events.append((kind, payload)))
        self.scheduler = self.flow.build_scheduler(
            rig.arbiter, on_change=lambda item: self.events.append(
                ("work_item", {"id": item["id"], "kind": item["kind"], "status": item["status"]})))

    def start(self) -> None:
        self.scheduler.start()

    async def settle(self, timeout: float = 60.0) -> None:
        """Until no item is queued, waiting or running."""
        import asyncio
        end = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < end:
            left = self.db.read("SELECT COUNT(*) n FROM work_items WHERE status IN"
                                " ('queued','waiting','dispatched')")[0]["n"]
            if left == 0 and not self.scheduler.status()["in_flight"]:
                return
            await asyncio.sleep(0.05)
        raise AssertionError(f"work left: {self.scheduler.status()}")

    def rows(self, table: str, where: str = "1", args: tuple = ()) -> list[Any]:
        return self.db.read(f"SELECT * FROM {table} WHERE {where}", args)

    def index(self, kind: str, **match: Any) -> int:
        return next(i for i, (k, p) in enumerate(self.events)
                    if k == kind and all(p.get(f) == v for f, v in match.items()))


def run(rig: Rig, studio: Studio, main: Any) -> Any:
    async def go() -> Any:
        studio.start()
        try:
            return await main()
        finally:
            await studio.scheduler.close()
    return rig.run(go)


@pytest.fixture
def studio(paths: Paths, lease: Any, db: Any, library: Any,
           monkeypatch: pytest.MonkeyPatch) -> Studio:
    return Studio(Rig(paths, lease, monkeypatch), db, library, paths)


# ---------------------------------------------------------------------------
# One line, one take, one check
# ---------------------------------------------------------------------------

def test_one_line_yields_one_take_with_provenance_and_one_gate_v0_check(studio: Studio) -> None:
    out: dict[str, Any] = {}

    async def main() -> None:
        segment, item = studio.flow.perform_line(text=TEXT, voice={"preset": "default"})
        out.update(segment=segment, item=item)
        assert item["status"] == "queued" and item["lane"] == "gpu"
        assert item["priority_class"] == "interactive" and item["attempt"] == 1
        await studio.settle()

    run(studio.rig, studio, main)
    sid, item = out["segment"]["id"], out["item"]
    takes = studio.rows("takes")
    assert len(takes) == 1
    t = takes[0]
    assert (t["segment_id"], t["text_rev"], t["attempt"], t["source"]) == (sid, 1, 1, "render")
    assert t["work_item_id"] == item["id"] and t["req_id"] == f"{item['id']}:1"
    assert t["seed"] == item["seed"] and t["spoken_text"] == TEXT
    assert t["engine_text"] is None and t["paid"] == 0
    assert t["path"].endswith(".flac") and t["bit_depth"] == 24 and t["sample_rate"] == 24000

    recipe = json.loads(studio.rows("recipes", "id = ?", (t["recipe_id"],))[0]["recipe_json"])
    assert (recipe["engine_key"], recipe["model_key"], recipe["host_key"]) == \
        ("chatterbox", "chatterbox-en", "chatterbox")
    assert recipe["fake"] is True and recipe["model_rev"] == registry.FAKE_MODEL_REV
    assert recipe["device"] in ("cuda", "cpu") and recipe["precision"]
    assert recipe["voice_ref_sha256"] is None and recipe["sample_rate"] == 24000
    assert recipe["host_version"] and recipe["env_key"] and recipe["runtime"]["python"]

    checks = studio.rows("nq_checks")
    assert len(checks) == 1
    c = checks[0]
    assert c["take_id"] == t["id"] and c["state"] == "pass"
    judge = json.loads(studio.rows("judges", "id = ?", (c["judge_id"],))[0]["config_json"])
    assert judge["asr"] == "fake" and judge["device"] == "fake"
    assert t["nq_state"] == "pass" and t["nq_check_id"] == c["id"]

    work = {w["kind"]: w for w in studio.rows("work_items")}
    assert set(work) == {"generate", "check"} and all(w["status"] == "done" for w in work.values())
    assert work["check"]["lane"] == "cpu" and work["check"]["take_id"] == t["id"]
    assert work["check"]["parent_item_id"] == item["id"]
    seg = studio.rows("segments", "id = ?", (sid,))[0]
    assert seg["state"] == "pass" and seg["circled_take_id"] == t["id"] and seg["circled_by"] == "nq"
    assert studio.rows("file_intents") == []


def test_events_come_in_the_order_of_6_9(studio: Studio) -> None:
    out: dict[str, Any] = {}

    async def main() -> None:
        out["segment"], out["item"] = studio.flow.perform_line(text=TEXT, voice={"preset": "default"})
        await studio.settle()

    run(studio.rig, studio, main)
    gen = out["item"]["id"]
    check = studio.rows("work_items", "kind = 'check'")[0]["id"]
    first_take = studio.index("take")
    gen_done = studio.index("work_item", id=gen, status="done")
    check_first = studio.index("work_item", id=check)       # announced when the take brought it
    check_done = studio.index("work_item", id=check, status="done")
    takes = [i for i, (k, _) in enumerate(studio.events) if k == "take"]
    assert len(takes) == 2
    assert studio.index("work_item", id=gen, status="queued") < \
        studio.index("work_item", id=gen, status="dispatched") < first_take < gen_done
    assert first_take < check_first < check_done and gen_done < check_done
    assert takes[1] > studio.index("work_item", id=check, status="dispatched")
    first, second = studio.events[takes[0]][1], studio.events[takes[1]][1]
    assert first["nq_state"] == "not_run" and second["nq_state"] == "pass"
    assert second["nq_check_id"] is not None and second["circled"] is True


def test_request_ids_are_item_and_dispatch_number(studio: Studio) -> None:
    async def main() -> None:
        studio.flow.perform_line(text=TEXT, voice={"preset": "default"})
        await studio.settle()

    run(studio.rig, studio, main)
    gen = studio.rows("work_items", "kind = 'generate'")[0]
    assert gen["dispatch_n"] == 1
    sent = [rid for rid, _, _ in studio.rig.outcomes]
    assert f"{gen['id']}:1" in sent


def test_the_line_and_its_item_are_written_together_or_not_at_all(studio: Studio) -> None:
    def boom(**fields: Any) -> dict[str, Any]:
        raise RuntimeError("no item")

    studio.scheduler.store.enqueue = boom           # type: ignore[method-assign]
    with pytest.raises(RuntimeError):
        studio.flow.perform_line(text=TEXT, voice={"preset": "default"})
    assert studio.rows("segments") == [] and studio.rows("segment_texts") == []
    assert studio.rows("work_items") == []
    assert studio.scheduler.store._held is None


def test_the_scheduled_seed_and_an_explicit_one(studio: Studio) -> None:
    a_seg, a = studio.flow.perform_line(text="One.", voice={"preset": "default"})
    b_seg, b = studio.flow.perform_line(text="Two.", voice={"preset": "default"}, seed=424242)
    pid = a["project_id"]
    model = registry.get_model("chatterbox-en")
    assert a["seed"] == seeds.seed_for(records.project_base_seed(studio.db, pid), a_seg["id"], 1,
                                       model.seed)
    assert b["seed"] == 424242
    assert [a["status"], b["status"]] == ["queued", "queued"]


# ---------------------------------------------------------------------------
# Faults: tokens removed and placed by stage
# ---------------------------------------------------------------------------

def test_garble_yields_listen_with_a_mismatch(studio: Studio) -> None:
    out: dict[str, Any] = {}

    async def main() -> None:
        out["segment"], out["item"] = studio.flow.perform_line(
            text=GARBLE_TEXT + "{{fault:garble}}", voice={"preset": "default"}, seed=1234567)
        await studio.settle()

    run(studio.rig, studio, main)
    sid = out["segment"]["id"]
    text = studio.rows("segment_texts", "segment_id = ?", (sid,))[0]
    assert text["manuscript_text"] == GARBLE_TEXT + "{{fault:garble}}" and text["spoken_text"] == GARBLE_TEXT
    t = studio.rows("takes")[0]
    assert "{{" not in t["spoken_text"] and t["engine_text"] is None
    qc = json.loads(t["qc_json"])
    assert [f["name"] for f in qc["fault"]] == ["garble"]
    assert t["nq_state"] == "listen"
    check = studio.rows("nq_checks")[0]
    assert check["state"] == "listen"
    reasons = json.loads(check["reasons_json"])
    assert "mismatch" in [r["code"] for r in reasons]
    assert studio.rows("segments", "id = ?", (sid,))[0]["state"] == "listen"
    assert len(studio.rows("takes")) == 1 and len(studio.rows("nq_checks")) == 1


def test_the_command_carries_the_faults_and_clean_text(studio: Studio) -> None:
    _, item = studio.flow.perform_line(text="{{fault:garble=2}}Hello there.",
                                       voice={"preset": "default"})
    req = studio.flow.build_request(item)
    assert req.command["text"] == "Hello there." and "{{" not in json.dumps(req.command)
    assert req.command["fault"] == [{"name": "garble", "at": "generate", "value": 2}]
    assert req.id == f"{item['id']}:{item['dispatch_n']}"
    assert (req.host, req.priority) == ("chatterbox", arb.INTERACTIVE)
    assert req.command["out_wav"].startswith(str(studio.flow.paths.tmp_dir))
    _, plain = studio.flow.perform_line(text="Hello again.", voice={"preset": "default"})
    assert "fault" not in studio.flow.build_request(plain).command


# ---------------------------------------------------------------------------
# What the API refuses (§6.9, §15.8, §15.9)
# ---------------------------------------------------------------------------

def refused(studio: Studio, **kw: Any) -> sch.LineError:
    kw.setdefault("voice", {"preset": "default"})
    with pytest.raises(sch.LineError) as info:
        studio.flow.perform_line(**kw)
    assert studio.rows("segments") == [] and studio.rows("work_items") == []
    return info.value


def test_350_characters_are_allowed_and_351_refused(studio: Studio) -> None:
    err = refused(studio, text="a" * 351)
    assert (err.code, err.details) == ("text_too_long", {"field": "text", "limit_chars": 350})
    _, item = studio.flow.perform_line(text="b" * 350, voice={"preset": "default"})
    assert item["status"] == "queued"


def test_the_limit_counts_the_text_without_its_fault_tokens(studio: Studio) -> None:
    _, item = studio.flow.perform_line(text="c" * 350 + "{{fault:garble}}", voice={"preset": "default"})
    assert item["id"]


def test_a_lab_only_model_is_refused(studio: Studio) -> None:
    err = refused(studio, text=TEXT, model_key="chatterbox-mtl-v2")
    assert (err.code, err.details["field"]) == ("bad_request", "model_key")


@pytest.mark.parametrize("kw, field", [
    ({"text": "   "}, "text"),
    ({"text": "{{fault:nonsense}}Hi."}, "text"),
    ({"text": "{{fault:garble}}{{fault:garble}}Hi."}, "text"),
    ({"text": TEXT, "model_key": "faster-whisper-large-v3"}, "model_key"),
    ({"text": TEXT, "model_key": "no-such-model"}, "model_key"),
    ({"text": TEXT, "voice": {"preset": "default", "voice_id": "v_1"}}, "voice"),
    ({"text": TEXT, "voice": {"voice_id": "v_0123456789abcdef"}}, "voice"),
    ({"text": TEXT, "seed": 2 ** 32}, "seed"),
    ({"text": TEXT, "seed": True}, "seed"),
    ({"text": TEXT, "params": {"nonsense": 1}}, "params"),
    ({"text": TEXT, "params": {"seed": 3}}, "params"),
    ({"text": TEXT, "params": {"temperature": 99}}, "params"),
])
def test_bad_lines_are_refused_and_nothing_is_written(studio: Studio, kw: dict[str, Any],
                                                      field: str) -> None:
    err = refused(studio, **kw)
    assert err.code in ("bad_request", "param_not_supported") and err.details["field"] == field


def test_an_unknown_param_is_param_not_supported(studio: Studio) -> None:
    assert refused(studio, text=TEXT, params={"nonsense": 1}).code == "param_not_supported"


def test_real_mode_refuses_fault_tokens(paths: Paths, lease: Any, db: Any, library: Any,
                                        monkeypatch: pytest.MonkeyPatch) -> None:
    studio = Studio(Rig(paths, lease, monkeypatch), db, library, paths)
    studio.flow.fake = False
    err = refused(studio, text="Hi.{{fault:garble}}")
    assert err.code == "bad_request" and "fake" in str(err)


# ---------------------------------------------------------------------------
# The check item by nq_placement (§16.1)
# ---------------------------------------------------------------------------

def test_a_gpu_placement_runs_the_check_on_the_gpu_lane(paths: Paths, lease: Any, db: Any,
                                                        library: Any,
                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    studio = Studio(Rig(paths, lease, monkeypatch), db, library, paths, placement="gpu")

    async def main() -> None:
        studio.flow.perform_line(text=GARBLE_TEXT + "{{fault:garble}}", voice={"preset": "default"},
                                 seed=1234567)
        await studio.settle(120)

    run(studio.rig, studio, main)
    check = studio.rows("work_items", "kind = 'check'")[0]
    assert (check["lane"], check["status"]) == ("gpu", "done")
    sent = [rid for rid, _, _ in studio.rig.outcomes]
    assert f"{check['id']}:1" in sent
    assert studio.rows("takes")[0]["nq_state"] == "listen"
    assert studio.rows("nq_checks")[0]["state"] == "listen"
    judge = json.loads(studio.rows("judges")[0]["config_json"])
    assert judge["asr"] == "fake"
    studio.rig.check_ledger()


def test_an_asr_failure_is_a_not_run_check_and_the_item_still_finishes(studio: Studio) -> None:
    async def main() -> None:
        studio.flow.perform_line(text="The bell rang twice.{{fault:asr_fail}}",
                                 voice={"preset": "default"}, seed=1234567)
        await studio.settle()

    run(studio.rig, studio, main)
    t = studio.rows("takes")[0]
    check = studio.rows("nq_checks")[0]
    assert (t["nq_state"], check["state"]) == ("not_run", "not_run")
    assert {w["kind"]: w["status"] for w in studio.rows("work_items")} == \
        {"generate": "done", "check": "done"}
    seg = studio.rows("segments")[0]
    assert seg["circled_take_id"] == t["id"] and seg["state"] == "listen"
