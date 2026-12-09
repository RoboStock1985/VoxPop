# Unit: registry (done)

Built `engine/voxpop_engine/registry.py` (stdlib only + ids.canonical_json) and `engine/tests/test_registry.py` (28 tests).
- ParamSpec v1 (float/int/bool/choice/text, role, unit), strict `validate_params` (unknown key, bool-as-number, NaN, range, NFC, null default on required param all refused with ParamError code bad_request; 0 is a value; params_resolved returned).
- ModelInfo for `chatterbox-en`, `chatterbox-mtl-v2` (lab_only, 23-language `language_id`), `faster-whisper-large-v3`, `-turbo`; §15.7 ParamSpecs; ENVIRONMENTS (§1.1.4), HOSTS.
- `registry_entries`, `registry_sha256`, `entries_sha256`, `capability_facts`, `load_capabilities`, `manifest` (capabilities/<engine>.json).

Tests (WSL, py.sh): `-m pytest -q tests/test_registry.py` -> 28 passed. Full suite: 746 passed with `--ignore=tests/test_auth.py`; plain `pytest -q` stops at collection because tests/test_auth.py imports `test_api`, which belongs to a later unit (not mine).
Decisions: docs/build/spec-errata/registry.md.
Follow-ups: the host adapters and engine must call `ModelInfo.validate_params`; create `capabilities/*.json` from the §17.7 probes; whether `installed` stays out of the hash should be confirmed in §8.2 implementation.
