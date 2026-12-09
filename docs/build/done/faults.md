# Unit: faults (done)
Built `engine/voxpop_engine/faults.py` and `engine/tests/test_faults.py` (53 tests).
- `strip_faults(text)` -> (clean text, faults) with catalogue defaults; refusals (unknown, malformed, duplicate, bad value/at) raise `FaultError` (code bad_request). `has_fault_token` for real-mode refusal.
- `normalise_faults` validates a directly-set `fault` field; `place_faults(faults, model_loaded=)` places by stage (load/prepare/generate).
- `CATALOGUE` of all 25 entries; `CrashPoints` (`VOXPOP_FAKE_CRASH_AT=<point>[#n]`, SIGKILL on n-th reach, injectable kill), `parse_crash_spec`, `register_crash_point`; unknown point raises FaultError.
Tests: `... py.sh -m pytest -q tests/test_faults.py` -> 53 passed; full `pytest -q` -> 908 passed.
Decisions: spec-errata/faults.md.
Follow-ups: main.py start-up must call `CrashPoints.from_env` and map FaultError to VP_ERROR startup; the API must map FaultError to bad_request; the dispatcher/take pipeline call strip_faults, place_faults and `reach`.
