"""ids.py: record ids, derived ids, instants, canonical JSON (SPEC §1.2.1, §1.3, §1.4.3)."""
from __future__ import annotations

import hashlib
import unicodedata
from datetime import datetime, timedelta, timezone

import pytest

from voxpop_engine import ids


def test_new_id_shape_and_uniqueness():
    a = ids.new_id("t")
    assert ids.ID_RE.fullmatch(a) and len(a) == 18 and a.startswith("t_")
    assert len({ids.new_id("t") for _ in range(200)}) == 200


@pytest.mark.parametrize("bad", ["", "T", "tt", "1", None, "t_"])
def test_new_id_bad_prefix(bad):
    with pytest.raises(ValueError):
        ids.new_id(bad)


def test_is_valid_id():
    good = "t_3f9a0c2b7d14e865"
    assert ids.is_valid_id(good) and ids.is_valid_id(good, "t") and not ids.is_valid_id(good, "q")
    for bad in ["t_3F9A0C2B7D14E865", "t_3f9a0c2b7d14e86", "t_3f9a0c2b7d14e8655", "t3f9a0c2b7d14e865",
                "tt_3f9a0c2b7d14e865", "t_3f9a0c2b7d14e86g", "t_3f9a0c2b7d14e865\n", 5, None]:
        assert not ids.is_valid_id(bad)
    with pytest.raises(ValueError):
        ids.check_id("nope")
    assert ids.short_id(good) == "3f9a0c"


def test_canonical_json_spec():
    obj = {"b": [1, 2.5, None, True], "a": {"z": 1, "y": "é"}}
    assert ids.canonical_json(obj) == '{"a":{"y":"é","z":1},"b":[1,2.5,null,true]}'
    assert ids.canonical_json("日本") == '"日本"'  # not ASCII-escaped
    assert ids.canonical_json(0.1) == "0.1" and ids.canonical_json(1e22) == "1e+22"


def test_canonical_json_nfc_keys_and_values():
    nfd = unicodedata.normalize("NFD", "é")
    assert nfd != "é"
    assert ids.canonical_json({nfd: nfd}) == ids.canonical_json({"é": "é"}) == '{"é":"é"}'
    assert ids.canonical_json([nfd]) == '["é"]'
    with pytest.raises(ValueError):
        ids.canonical_json({nfd: 1, "é": 2})


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), {"x": float("-inf")}])
def test_canonical_json_rejects_nan(bad):
    with pytest.raises(ValueError):
        ids.canonical_json(bad)


def test_derived_id():
    obj = {"engine": "x", "n": 1}
    want = "q_" + hashlib.sha256(b'{"engine":"x","n":1}').hexdigest()[:16]
    assert ids.derived_id("q", obj) == want
    assert ids.derived_id("q", {"n": 1, "engine": "x"}) == want
    assert ids.derived_id_from_json("q", ids.canonical_json(obj)) == want
    assert ids.is_valid_id(want, "q")
    assert ids.derived_id("j", obj) != want
    assert ids.IdCollisionError.code == "id_collision"


def test_instants():
    dt = datetime(2026, 12, 8, 18, 15, 0, 123999, tzinfo=timezone.utc)
    s = ids.iso_utc(dt)
    assert s == "2026-12-08T18:15:00.123Z" and len(s) == 24
    with pytest.raises(ValueError):
        ids.iso_utc(datetime(2026, 1, 1))
    off = datetime(2026, 12, 8, 20, 15, tzinfo=timezone(timedelta(hours=2)))
    assert ids.iso_utc(off) == "2026-12-08T18:15:00.000Z"
    assert ids.parse_iso("2026-12-08T20:15:00+02:00") == datetime(2026, 12, 8, 18, 15, tzinfo=timezone.utc)
    assert ids.parse_iso(s).microsecond == 123000
    with pytest.raises(ValueError):
        ids.parse_iso("2026-12-08T18:15:00")  # no zone
    with pytest.raises(ValueError):
        ids.parse_iso("garbage")
    assert len(ids.now_iso()) == 24


def test_check_instant_and_date():
    assert ids.check_instant("2026-12-08T18:15:00.000Z")
    for bad in ["2026-12-08T18:15:00Z", "2026-12-08T18:15:00.000+00:00", "2026-13-08T18:15:00.000Z",
                "2026-12-08 18:15:00.000Z", None, 5]:
        with pytest.raises(ValueError):
            ids.check_instant(bad)
    assert ids.check_date("2026-02-28")
    for bad in ["2026-02-30", "26-02-28", "2026-2-28", None]:
        with pytest.raises(ValueError):
            ids.check_date(bad)


def test_names():
    dt = datetime(2026, 12, 8, 18, 15, 0, tzinfo=timezone.utc)
    assert ids.day_name(dt) == "20261208" and ids.moment_name(dt) == "20261208-181500Z"
