# Registry: SPEC errata and decisions

- §8.6 / §15.7 `seed`: §15.7 lists `seed` as a param, §8.6 as a separate `seed` range. Decided: both. ModelInfo.seed = {0, 2^32-1}; `seed` is also an optional int ParamSpec (default null = "from the schedule"), role `other` (the retry policy reseeds through the schedule, not through the `sampling` role).
- §8.6 `text` "in NFC": refuse a non-NFC string with bad_request; never normalise silently.
- §8.6 `float`: JSON integers are accepted for a float param and returned as float; a bool is refused everywhere a number is wanted; `int` refuses 1.0.
- §8.2 `registry_sha256`: `installed` is live state, so it is excluded from the hash (otherwise engine and host disagree when a snapshot appears). Entries are sorted by model_key. `fake=True` entries report model_rev 40 zeros, so fake and real hashes differ.
- §1.1.4: `control` and `tools` are environments but not model hosts; `HOSTS` holds only the M0 hosts (`chatterbox`, `nq`).
- D6 not found in SPEC/PLAN text: `capabilities/<engine>.json` is read from `<repo>/capabilities/` (overridable); format chosen: `{"models": {key: {"capabilities": {...}, "probes": {param: {"effect": bool}}}}}`. A missing file means "probes not run". A param is offered (`offered_params`) only when its probe says effect true; `seed` always (§15.7).
- Unspecified ModelInfo values chosen: chatterbox voice cache_max 4, vram_budget_mb 6000 (whisper 4500 / turbo 3500), progress ["synthesize"] / ["transcribe"], whisper sample_rate 16000 and max_chars 0 (no text limit), cancel `step` everywhere.
- Revisions are constants in registry.py, with a test that they equal setup/models.lock.json.
