# gpu-worker-host: done

## What it builds
- **The TTS host entry point, `engine/voxpop_engine/gpu_worker.py`.** It is a worker-side module:
  the standard library and numpy at module level, plus the other worker-side modules. It is run as

  `python -m voxpop_engine.gpu_worker --host <key> --home <app home> [--fake] [--lease-fd <n>] [--oom-score-adj <n>] [--selfcheck]`
- **`main` runs §8.3 in order:**
  1. In fake mode, the real-lease guard (C10) is armed first.
  2. The command line is parsed (§8.2). A bad line gives one fatal `internal` error with reason
     `bad_arguments`, then exit 1.
  3. `protocol.start_host` runs steps 1–7.
  4. Step 8, `build_host`: the fake backend with `--fake`, otherwise the real adapter from
     `backends/`.
  5. `ready` (§8.5): `env` and `env_lock_sha256` from the interpreter's stamp, `code_sha256`,
     `registry_sha256`, `limits` scaled by `VOXPOP_FAKE_TIME_SCALE`, `oom_score_adj` read back, and
     the `ModelInfo` list.
  6. `protocol.serve`.
- **`TtsHost`, a `HostBackend` over any adapter.** It handles:
  - several models at once; `load` with `evict`; `unload`;
  - `models` events on every change (`load`, `evict`, `unload`, `load_failed`, `oom`);
  - a per-model LRU voice cache of `voice.cache_max` entries, with hit, miss and eviction;
  - `voice_unknown`, plus the fake's `voice_unknown` fault, which forgets the voice once, as after
    a restart, so the dispatcher's one retry succeeds;
  - `not_loaded`;
  - §8.9.3 telemetry on `done`;
  - the WAV, checked (`bad_output`) and written after `ctx.gpu_done()` as
    `<out_wav>.<8 hex>.part`, fsynced, then renamed;
  - a `discard` for a cancel that comes after a call;
  - no lease section for commands that do no GPU work;
  - no read of device memory before the first `load`.
- **`TtsCommandParser`.** Fake faults are normalised against the §9.5.3 catalogue (a bad one is
  `bad_request`). Progress is sent only for the commands the model's `progress` lists (§8.8
  rule 2).
- **`FakeAdapter`** wraps `fake_tts.FakeTts`: the real keys, `device`, `precision` and `vram_method`
  are `fake`, revisions are 40 zeros, and it registers VRAM and writes ledger sections. Unloads
  are sections too, and shutdown and drain unloads are named `teardown`.
- **`--selfcheck` (§9.7.2).** It prints one report line on the claimed stdout and exits 0 or 5.
  - Fake mode checks `python`, `worker_modules` (every §8.15 file imports, and an AST scan finds
    only the standard library, numpy and soundfile at module level), and an in-process
    `round_trip` (ready, load, tts.generate, shutdown through the real parser, loop and writer).
    It also checks `torch_not_imported`, `no_cuda_context`, and, in `control`, `no_torch`.
  - Real mode checks the adapter's `selfcheck(host)`, `env_lock` through `envcheck`, and
    `no_cuda_context`.
- **`engine/voxpop_engine/backends/__init__.py`:**
  - `ADAPTERS` (`chatterbox` → `backends/chatterbox.py`, which a later unit builds);
  - `adapter_available`, `import_adapter` and `load_adapter`, which calls the module's
    `create_adapter(host, *, app_home, models_root, log)`;
  - `AdapterMissing`;
  - `weights_repo` and `snapshot_dir` (§1.8.5);
  - the adapter contract: `TtsAdapter`, `Loaded`, `GenerateJob`, `Generated`.

## Files
- `engine/voxpop_engine/gpu_worker.py` (new)
- `engine/voxpop_engine/backends/__init__.py` (new)
- `engine/tests/test_gpu_worker_fake.py` (new): 28 tests.
  - Real subprocess hosts run on a temporary lease directory. The test plays the engine, taking
    and releasing the lease through the open file description it shares with the host.
  - The C10 guard is armed for every test.
- `docs/build/spec-errata/gpu-worker-host.md`

## Acceptance: met
The host-basics part of §9.7.1's `test_gpu_worker_fake.py` inventory passes against real
subprocess hosts on a test lease. Covered:
- every stdout line is JSON despite the fake's `print` and `os.write(1)`;
- `ready`'s fields, field by field;
- `load`, `evict` and `unload`, with their `models` events, with several models at once;
- a failed `load` reporting the loaded set;
- the voice cache: hit, miss, LRU eviction (a generation counts as use), `voice_invalid`, and the
  cache being per model;
- `voice_unknown` and the one prepare-and-retry, including the fault;
- generation telemetry: every §8.9.3 field, the float WAV on the 2⁻¹² grid with its sidecar,
  byte-identical repeats, the lease `acquired` event with `max_hold_s`, no `.part` left behind,
  and a clean ledger replay;
- `ping` answered within 1 s, five times, during a generation of about 4.5 s;
- the progress rules;
- §9.2: a fake host refuses the real lease file (exit 1, `lease_fd_invalid`, no `ready`);
- seven bad command lines, each exiting 1.

`--selfcheck` passes in `control`. Run in a subprocess, it exits 0 with one report line, and every
check passes, `no_torch` included. A failing self-check exits 5.

Also tested:
- a real host builds its adapter from `backends/`, and `backend_missing` when there is none;
- nothing reads device memory before the first `load`;
- a real parser refuses `fault`;
- importing `gpu_worker` imports no adapter and no torch;
- the module-level import scan;
- the `bad_output` refusals;
- the WAV writer;
- `snapshot_dir` and `installed`.

## Tests (2026-12-09, about 19:20)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_gpu_worker_fake.py`:
  **28 passed** in 58.3 s.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`:
  **1695 passed** in 216.4 s, exit 0.
- By hand:
  - `gpu_worker --host chatterbox --home <tmp> --fake --selfcheck` in `control` gives result
    `pass`, exit 0.
  - A fake host whose stdin closes drains: exit 4, a `models` `shutdown` event, and the lease
    still held through the shared open file description, so no `LOCK_UN`.
  - No host process was left running.
- Fakes only. No model, real lease, GPU or paid API was touched.

## Decisions
All are in `docs/build/spec-errata/gpu-worker-host.md`. The main ones:
- **The adapter contract.** A real adapter module is imported at step 8. It may import torch
  there; a library that starts CUDA loads inside the first leased `load`. The host owns the
  loaded set, the voice cache, telemetry and the WAV.
- **No lease section without GPU work:** an already-loaded `load`, a cache hit, nothing to unload,
  `not_loaded`, and `voice_unknown`.
- **`models` events.** A `load` with evictions sends `evict`, then `load`. A failed `load` always
  sends `load_failed` or `oom`.
- **Progress** is sent only for the commands the model's `progress` lists. `synthesize` maps to
  `tts.generate`.
- **The `voice_unknown` fault** forgets the voice once per model and voice in a process.
- **The host writes the WAV,** by hand, byte-stable. Non-float samples are `bad_output`.
- **With no environment stamp:** fake mode reports `control`; real mode reports `unstamped`, which
  the engine refuses.
- **`--selfcheck`** refuses `--lease-fd` and `--oom-score-adj`.

## Follow-ups
- **backend-chatterbox.** Implement `create_adapter(...)` returning a `backends.TtsAdapter`:
  - set `models_root`;
  - `reserved_mb` must never initialise CUDA;
  - set `oom_markers`;
  - return numpy float samples;
  - give `unload` the signature `unload(keys, req_id=None)`.

  Also add a module-level `selfcheck(host)` that returns §1.5.4 checks. The T1
  `--selftest` stays separate.
- **gpu-worker-faults.** Reuse this file's `Host` helper. The test plays the engine on the shared
  open file description, and stderr is drained in a thread, because hosts log a lot. Other units
  run the full suite at the same time, so timing checks need slack.
- **worker-client and arbiter.**
  - Commands with no GPU work send no `acquired`.
  - `models` events carry the whole loaded list.
  - A failed `load` sends `load_failed` or `oom` before its error.
  - On `voice_unknown`, send `voice.prepare` and retry once; a second `voice_unknown` is
    `internal` (§8.7.3).
- **dev-scripts.** `selfcheck.sh` runs `gpu_worker --host chatterbox --home <tmp> --fake --selfcheck`
  without `--lease-fd`. Real mode runs `envcheck` for the environment named by its stamp.
- **registry owner (still open from protocol-messages).** `ModelInfo.progress` names calls; the
  host maps them. Either keep the mapping or rename the entries to command names.
- **Owner and SPEC.** Fold the lease-section, `models`-event, progress and `voice_unknown`
  decisions into §8.7 and §8.8, and the adapter contract into §8.15 or §19.
