"""seeds.py: the per-take seed schedule (SPEC §17.7, §15.5, §8).

The expected values were computed by hand outside Python, in Git Bash:
``printf '%s' '<base_seed>:<key>:<attempt>' | sha256sum``, the first 16 hex digits split into
32-bit halves, and ``lo + ((hi32 mod n) * (2**32 mod n) + lo32 mod n) mod n`` with n = hi - lo + 1.
For the full range (n = 2**32) the seed is simply the 4th..8th bytes: hex digits 9-16.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys

import pytest

from voxpop_engine import seeds

FULL = (0, 4_294_967_295)

# (base_seed, key, attempt, lo, hi, SHA-256 prefix (16 hex), seed)
VECTORS = [
    (0, "smoke", 1, *FULL, "a9f321be1fb4dba1", 531_946_401),
    (0, "golden/g05", 1, *FULL, "489120ecd2b19482", 3_534_853_250),
    (0, "golden/g05", 2, *FULL, "b13fce8f6dbfb935", 1_841_281_333),
    (0, "golden/g05", 3, *FULL, "f2229f5ea9f92107", 2_851_676_423),
    (4_294_967_295, "s_0123456789abcdef", 1, *FULL, "1716137177e28b21", 2_011_335_457),
    (42, "café/naïve", 1, *FULL, "eb4018139132f9ea", 2_436_037_098),  # UTF-8, not Latin-1
    (1_234_567, "golden/g01", 2, 1, 6, "bd6443fbfcf83df4", 3),
    (7, "p01", 4, 1000, 1999, "888ffef94b1b1246", 1262),
    (7, "p01", 4, 1000, 1000, "888ffef94b1b1246", 1000),
]


@pytest.mark.parametrize("base, key, attempt, lo, hi, prefix, seed", VECTORS)
def test_hand_computed_vectors(base, key, attempt, lo, hi, prefix, seed):
    assert seeds.schedule_message(base, key, attempt) == f"{base}:{key}:{attempt}".encode()
    assert seeds.schedule_u64(base, key, attempt) == int(prefix, 16)
    assert seeds.schedule_seed(base, key, attempt, lo, hi) == seed
    assert seeds.seed_for(base, key, attempt, {"min": lo, "max": hi}) == seed
    if (lo, hi) == FULL:
        assert seed == int(prefix[8:], 16)  # mod 2**32 keeps the low 32 bits
        assert seeds.seed_for(base, key, attempt, None) == seed  # no-seed engine: full range


def test_utf8_message_bytes():
    assert seeds.schedule_message(42, "café/naïve", 1) == b"42:caf\xc3\xa9/na\xc3\xafve:1"


def test_probe_and_smoke_use_base_seed_zero():
    assert seeds.PROBE_BASE_SEED == 0 and seeds.SMOKE_KEY == "smoke"
    assert seeds.probe_seed(seeds.SMOKE_KEY) == 531_946_401
    assert [seeds.probe_seed("golden/g05", a) for a in (1, 2, 3)] == [
        3_534_853_250, 1_841_281_333, 2_851_676_423]


def test_matches_formula_and_stays_in_range():
    for lo, hi in [FULL, (0, 0), (5, 5), (0, 1), (1, 6), (0, 2**31 - 1), (2**32 - 7, 2**32 - 1)]:
        for attempt in range(1, 40):
            s = seeds.schedule_seed(99, "s_00000000000000aa", attempt, lo, hi)
            digest = hashlib.sha256(f"99:s_00000000000000aa:{attempt}".encode()).digest()
            assert s == lo + int.from_bytes(digest[:8], "big") % (hi - lo + 1)
            assert lo <= s <= hi


def test_inputs_each_change_the_seed():
    base = seeds.schedule_seed(1, "s_00000000000000aa", 1)
    assert seeds.schedule_seed(2, "s_00000000000000aa", 1) != base
    assert seeds.schedule_seed(1, "s_00000000000000ab", 1) != base
    assert seeds.schedule_seed(1, "s_00000000000000aa", 2) != base
    # a re-dispatch of the same attempt reuses its seed (§10)
    assert seeds.schedule_seed(1, "s_00000000000000aa", 1) == base


def test_same_seed_in_a_fresh_process_with_another_hash_salt():
    code = ("from voxpop_engine import seeds; "
            "print(seeds.schedule_seed(0, 'golden/g05', 2), hash('golden/g05'))")
    outs = []
    for salt in ("1", "2"):
        env = {**os.environ, "PYTHONHASHSEED": salt}
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           timeout=60, env=env, check=True)
        outs.append(r.stdout.split())
    assert outs[0][0] == outs[1][0] == "1841281333"
    assert outs[0][1] != outs[1][1]  # hash() differs per process; the schedule does not


def test_seed_range_from_paramspec():
    assert seeds.seed_range(None) == FULL
    assert seeds.seed_range({"min": 1, "max": 6}) == (1, 6)
    for bad in [{"min": 6, "max": 1}, {"min": -1, "max": 5}, {"min": 0, "max": 2**32},
                {"min": 0}, {"min": 0, "max": 5, "step": 1}, [0, 5], "0-5"]:
        with pytest.raises((ValueError, TypeError)):
            seeds.seed_range(bad)
    with pytest.raises(TypeError):
        seeds.seed_range({"min": 0, "max": 5.0})


@pytest.mark.parametrize("args, exc", [
    ((-1, "k", 1), ValueError),
    ((2**32, "k", 1), ValueError),
    ((True, "k", 1), TypeError),
    ((1.0, "k", 1), TypeError),
    ((0, "", 1), ValueError),
    ((0, None, 1), TypeError),
    ((0, b"k", 1), TypeError),
    ((0, "k", 0), ValueError),
    ((0, "k", -3), ValueError),
    ((0, "k", True), TypeError),
    ((0, "k", "1"), TypeError),
])
def test_bad_inputs_are_refused_never_coerced(args, exc):
    with pytest.raises(exc):
        seeds.schedule_seed(*args)


@pytest.mark.parametrize("lo, hi", [(1, 0), (-1, 10), (0, 2**32), (False, 10), (0, 10.0)])
def test_bad_ranges_are_refused(lo, hi):
    with pytest.raises((ValueError, TypeError)):
        seeds.schedule_seed(0, "k", 1, lo, hi)


def test_key_may_contain_a_colon():
    # base_seed and attempt are digits, so the message still parses one way only.
    assert seeds.schedule_message(3, "lab:run/x", 2) == b"3:lab:run/x:2"
    assert seeds.schedule_seed(3, "lab:run/x", 2) != seeds.schedule_seed(3, "lab", 2)


def test_new_base_seed_is_in_range_and_varies():
    minted = {seeds.new_base_seed() for _ in range(64)}
    assert all(isinstance(s, int) and 0 <= s <= seeds.SEED_MAX for s in minted)
    assert len(minted) > 1
