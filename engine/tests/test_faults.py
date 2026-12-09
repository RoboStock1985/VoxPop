"""Fault tokens, the fault field and crash points (SPEC §9.5, §9.6.6)."""
import os
import signal
import subprocess
import sys

import pytest

from voxpop_engine import faults as F


@pytest.mark.parametrize("name", sorted(F.CATALOGUE))
def test_every_catalogue_entry_parses_with_defaults(name):
    spec = F.CATALOGUE[name]
    text, fl = F.strip_faults(f"a{{{{fault:{name}}}}}b")
    assert text == "ab"
    assert fl[0]["name"] == name and fl[0]["at"] == spec.default_at
    if spec.default is None:
        assert "value" not in fl[0]
    else:
        assert fl[0]["value"] == spec.default


def test_catalogue_size_and_examples():
    assert len(F.CATALOGUE) == 25
    t, f = F.strip_faults("The bell rang twice.{{fault:garble=2}}")
    assert t == "The bell rang twice." and f == [{"name": "garble", "at": "generate", "value": 2}]
    t, f = F.strip_faults("{{fault:cuda@load}}Hello.")
    assert t == "Hello." and f == [{"name": "cuda", "at": "load", "value": 0.25}]


def test_multiple_and_float_values():
    t, f = F.strip_faults("x {{fault:gap=1.5}}y{{fault:silent}} z")
    assert t == "x y z" and [x["name"] for x in f] == ["gap", "silent"] and f[0]["value"] == 1.5


@pytest.mark.parametrize("text", [
    "{{fault:bogus}}", "{{fault:garble}}{{fault:garble=2}}", "{{fault:Garble}}", "{{fault:garble",
    "{{fault:garble=}}", "{{fault:garble=-1}}", "{{fault:}}", "{{fault:cuda@Load}}",
    "{{fault:garble@load}}", "{{fault:silent=2}}", "{{fault:garble=1.5}}", "{{fault:garble=0}}",
    "{{fault:truncate=1.5}}", "{{fault:hot=0.5}}", "{{fault:gap=0}}",
    "{{fault:oom@prepare}}", "{{fault:mishear@generate}}",
])
def test_refusals(text):
    with pytest.raises(F.FaultError) as e:
        F.strip_faults(text)
    assert e.value.code == "bad_request"


def test_no_token_unchanged_and_marker():
    assert F.strip_faults("plain {braces}") == ("plain {braces}", [])
    assert F.has_fault_token("a{{fault:x") and not F.has_fault_token("plain")


def test_normalise_field():
    out = F.normalise_faults([{"name": "cuda"}, {"name": "hang", "at": "generate", "value": 3}])
    assert out == [{"name": "cuda", "at": "generate", "value": 0.25},
                   {"name": "hang", "at": "generate", "value": 3}]
    for bad in ([{"at": "load"}], [{"name": "nope"}], [{"name": "slow", "value": True}],
                [{"name": "slow", "x": 1}], ["cuda"]):
        with pytest.raises(F.FaultError):
            F.normalise_faults(bad)
    assert F.normalise_faults(None) == []


def _names(p):
    return {k: [f["name"] for f in v] for k, v in p.items()}


def test_placement_by_stage():
    fs = F.normalise_faults([{"name": "load_fail"}, {"name": "voice_invalid"}, {"name": "garble"},
                             {"name": "deaf"}, {"name": "cuda", "at": "prepare"}])
    assert _names(F.place_faults(fs, model_loaded=False)) == {
        "load": ["load_fail"], "prepare": ["voice_invalid", "cuda"], "generate": ["garble", "deaf"]}
    # already loaded: load faults move to tts.generate
    assert _names(F.place_faults(fs, model_loaded=True))["generate"] == ["load_fail", "garble", "deaf"]
    assert _names(F.place_faults(fs, model_loaded=True))["load"] == []


def test_crash_spec_parse():
    assert F.parse_crash_spec("take.committed") == ("take.committed", 1)
    assert F.parse_crash_spec("take.part_written#3") == ("take.part_written", 3)
    for bad in ("nope", "take.committed#0", "take.committed#x", "take.committed#", "take.committed#-1"):
        with pytest.raises(F.FaultError):
            F.parse_crash_spec(bad)


def test_crash_fires_on_nth_reach():
    hits = []
    cp = F.CrashPoints("take.file_placed#3", kill=lambda: hits.append(cp.count))
    cp.reach("take.file_placed"); cp.reach("take.committed"); cp.reach("take.file_placed")
    assert hits == []
    cp.reach("take.file_placed")
    assert hits == [3]


def test_crash_default_n_and_inactive():
    hits = []
    cp = F.CrashPoints("take.committed", kill=lambda: hits.append(1))
    cp.reach("take.committed")
    assert hits == [1]
    idle = F.CrashPoints(None, kill=lambda: hits.append(2))
    idle.reach("take.committed")
    assert hits == [1]
    with pytest.raises(F.FaultError):
        idle.reach("unknown.point")


def test_from_env_and_unknown_stops_startup():
    assert F.CrashPoints.from_env({}).point is None
    assert F.CrashPoints.from_env({F.CRASH_ENV: "take.committed#2"}).n == 2
    with pytest.raises(F.FaultError):
        F.CrashPoints.from_env({F.CRASH_ENV: "bogus#1"})


def test_register_point():
    F.register_crash_point("section.thing")
    try:
        assert F.parse_crash_spec("section.thing#2") == ("section.thing", 2)
    finally:
        F.CRASH_POINTS.discard("section.thing")
    with pytest.raises(ValueError):
        F.register_crash_point("Bad Name")


def test_real_sigkill():
    code = ("from voxpop_engine.faults import CrashPoints\n"
            "cp = CrashPoints('take.committed#2')\n"
            "cp.reach('take.committed'); print('alive', flush=True); cp.reach('take.committed'); print('no')\n")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                       cwd=os.path.dirname(os.path.dirname(__file__)))
    assert r.returncode == -signal.SIGKILL and r.stdout.strip() == "alive"
