# gpu-worker-host: SPEC errata and decisions

Unit: `engine/voxpop_engine/gpu_worker.py`, `engine/voxpop_engine/backends/__init__.py` and
`engine/tests/test_gpu_worker_fake.py` (2026-12-09). Each item gives the SPEC section, the problem,
and the decision I made and implemented. The owner was away and asked for sensible decisions.

## The backend for `--host` (§8.3 step 8, §8.15; the unit's "real backends imported only inside a leased `load`")
- **Problem.** The SPEC defines no interface between the TTS host and a real adapter. Two texts
  pull different ways: the unit text says real backends are imported only inside a leased `load`,
  while §8.3 step 8 lets a real backend import torch at start-up.
- **Decision:**
  - `backends/__init__.py` maps host keys to adapter modules: `ADAPTERS = {"chatterbox": "chatterbox"}`.
  - A real host imports `backends/<module>.py` at step 8 and calls its
    `create_adapter(host, *, app_home, models_root, log)`, which returns a `backends.TtsAdapter`.
  - The adapter module is a worker-side file, so it imports only the standard library, numpy and
    soundfile at module level.
  - `create_adapter` may import torch, with `PYTORCH_NVML_BASED_CUDA_CHECK=1` set (step 8).
  - A library that starts CUDA on import is imported only inside the adapter's first leased `load`.
  - `import voxpop_engine.gpu_worker` imports no adapter and no torch (tested). A `--fake` host
    never imports an adapter.
- **The contract.** `TtsAdapter` covers `ready_fields`, `installed`, `precision`, `model_rev`,
  `load → Loaded`, `unload(keys, req_id)`, `prepare → (conditioning, MiB)`, `forget_voice`,
  `generate(model, GenerateJob, ctx, faults) → Generated` (numpy samples), `reserved_mb`,
  `synchronize`, `has_cuda_context`, `free_memory` and `oom_markers`.
  - The host owns everything that is the same for every engine: the loaded set, `evict`, the
    per-model voice cache, `voice_unknown`, telemetry, and the WAV.
  - The adapter only drives its own library.
  - In real mode, `--selfcheck` calls the module-level `selfcheck(host)`.
  - The default `installed()` checks that `snapshot_dir()` exists:
    `<VOXPOP_MODELS>/hf/hub/models--<org>--<repo>/snapshots/<model_rev>/`, with the repo taken from
    `setup/models.lock.json`.
- **Missing adapter.** If no adapter module exists, start-up fails with exit 1 and
  `details.reason` `backend_missing`. If `create_adapter` raises, the reason is `backend`.

## Which commands take a lease section (§8.7's table)
- **Problem.** §8.7's table exempts only an already-loaded `load`, an `unload` with nothing loaded,
  and a voice cache hit, and says `tts.generate` is always leased.
- **Decision.** The host's `needs_lease` is false whenever the command does no GPU work. That
  covers the three cases above, plus:
  - `voice.prepare` or `tts.generate` on a model that isn't loaded (`not_loaded`);
  - a `tts.generate` naming a voice the cache doesn't hold (`voice_unknown`).

  These are answered at once with no `acquired` event. The engine still holds the lease for them,
  as it does for any leased command (§10.3.2).
- **An already-loaded model with `evict`.** The host takes a section only if something in `evict`
  is loaded. It unloads those models, answers `already_loaded: true` with them in `evicted`, and
  reports `load_s` 0.
- `voice.prepare` on a model that isn't loaded fails with `not_loaded`. The SPEC states this only
  for `tts.generate`.

## `models` events (§8.8 rule 5)
- **One event per change.**
  - A `load` with evictions sends `evict` (after unloading), then `load`.
  - `unload` sends `unload`.
  - A `load` cancelled after its call unloads the model again and sends `unload`.
- **A non-fatal failed `load`** always sends `models` before its error: reason `load_failed`, or
  `oom` for an out-of-memory failure. It is sent even when the set didn't change, so the engine
  gets the loaded set and `vram_reserved_mb` after every failure. The SPEC has these reasons but
  doesn't say when to use them.
- A fatal `cuda` error exits 2 at once, with no event.
- Changes to the voice cache send no `models` event. `voices_cached` shows in the next `models`
  event and in `ping`.

## Progress (§8.8 rule 2, §8.6 `progress`)
- **Problem.** `ModelInfo.progress` names calls (`synthesize`, `transcribe`), not commands; this
  was also noted in protocol-messages' errata. The protocol loop sends progress 0 and 1 for any
  command that asked for it and has a phase.
- **Decision.** The host's `TtsCommandParser` maps `synthesize` → `tts.generate` and
  `transcribe` → `asr.transcribe`; a command name maps to itself. It sets `progress` to false for
  any other command, so a Chatterbox `load` that asks for progress gets none (rule 2).

## Faults (§9.5.1-§9.5.3)
- **Problem.** The protocol parser checks only the shape of a fault. The fake compares `at`
  literally, so an unfilled `at` (for example `oom` with no stage) would never fire.
- **Decision.** The host's parser runs `faults.normalise_faults`, which checks catalogue names and
  stages and fills in defaults. A bad fault is refused with `bad_request`, `details.field` `fault`.
- **`voice_unknown`: "once, as after a restart".** The first time a generation carries this fault
  for a given model and voice in this process, the host:
  - drops the voice from that model's cache, as a restart would;
  - answers `voice_unknown`.

  Later generations with the same fault succeed. These include the dispatcher's retry after its
  `voice.prepare`, which finds a cache miss and re-prepares. The fake's own check (fire only when
  the voice was never prepared) can't trigger through the host, because the host checks its cache
  first.

## The voice cache (§8.7.3)
- "Least recently used": both a cache hit in `voice.prepare` and a generation using the voice make
  it the most recent.
- `cache_mb` is the model's whole voice cache in MiB. The fake reports 0.
- `unload` drops the model's voices.
- A `voice.prepare` cancelled after its call drops the voice it added. Voices it evicted stay
  evicted; `voice_unknown` and the retry cover that case.
- The fake adapter keeps `FakeTts.voices` equal to the union of every model's cache.

## The WAV (§8.9.1)
- The host writes the WAV after `ctx.gpu_done()`, not the fake (`out_path=None`):
  - a hand-written 32-bit float WAV (format 3, with a fact chunk), so the same samples always give
    the same bytes; for mono it is byte-identical to `fake_tts.wav_bytes`;
  - written to `<out_wav>.<8 hex>.part`, fsynced, renamed, then the folder is fsynced.

  The fake's own path (`<out>.part`, written inside the section) is not used.
- Samples that aren't floating point are refused as `bad_output`. An int16 array would otherwise
  be written at the wrong scale. The rest of §8.9.1's refusals are as written: no frames, the
  wrong shape, NaN or infinite samples.

## `ready` and telemetry (§8.5, §8.7.1, §8.9.3)
- **`env` and `env_lock_sha256`** come from the stamp, `<sys.prefix>/voxpop-env.json` (`env`,
  `env_lock_sha256`). With no stamp:
  - fake mode reports `control` and null;
  - real mode reports `unstamped` and null, which the engine refuses with `env_mismatch`.
- **Before the first load,** `vram_reserved_mb` is null in `ping`, `models` and `unload`. Nothing
  reads device memory before then, so there is no CUDA before the first leased command (§8.3).
- **`rss_peak_mb`** is `VmHWM`, read after writing `5` to `/proc/self/clear_refs` at the start of
  `load` and `tts.generate`. An `already_loaded` answer has `rss_peak_mb` null and `load_s` 0.
- **Fake `warmup_s`** is 0.0: the fake makes no warm-up call.

## The command line and start-up (§8.2, §8.3, §9.2)
- **Parsing.** Arguments are parsed before `start_host`, which needs `--fake` and `--lease-fd`.
  A bad command line claims stdout, sends one fatal `internal` with `details.reason`
  `bad_arguments`, and exits 1.
- **`--host`** must be a `registry.HOSTS` key whose models are all `tts`. In M0 that is
  `chatterbox`; `nq` belongs to `nq_worker`.
- **`--home`** must be absolute and an existing folder.
- **`--selfcheck`** with `--lease-fd` or `--oom-score-adj` is refused: the self-check takes no
  lease (§9.7.2).
- **Step 8 failures** give these reasons:
  - `backend_missing`: no adapter module;
  - `backend`: the adapter raised;
  - `bad_environment`: an invalid `VOXPOP_FAKE_SEC_PER_SEC` or `VOXPOP_FAKE_TIME_SCALE`.
- **C10 comes first.** A fake process arms `lease.forbid_real_lease_dir()` before §8.3's step 1.
  C10 says every fake-mode process calls it first. §8.3 says "these steps in this order, and
  nothing else", but the guard is an audit hook that opens nothing.
- **Testing the real-lease refusal (§9.2).** A real subprocess is run with its own
  `lease.real_lease_dir` pointed at a stand-in folder inside the test root, so the real directory
  is never opened (C10).

## The section ledger (§9.6.4)
- A leased `unload` or `evict` is a ledger section under the command's `req_id`.
- The unloads in `shutdown` and the drain are sections named `teardown`, so a replay sees every
  time a fake host touched the "device".

## `--selfcheck` (§9.7.2)
- **Fake mode** runs these checks:
  - `python`: 3.12 or later;
  - `worker_modules`: every §8.15 file imports on this interpreter, and an AST scan finds only the
    standard library, numpy and soundfile at module level (function bodies and
    `if TYPE_CHECKING:` blocks are excluded);
  - `round_trip`: an in-process run through the real parser, loop and writer, with no lease.
    `ready` passes `check_ready`, then `load`, then `tts.generate` (the WAV is read back and then
    deleted), then `shutdown` with exit 0;
  - `torch_not_imported`;
  - `no_cuda_context`: `libcuda.so` is not mapped;
  - in `control` only, `no_torch`: `find_spec("torch")` is None. This doesn't import torch.
- **Real mode** runs `python`, `worker_modules`, the adapter's `selfcheck(host)` checks,
  `env_lock` (`envcheck.run(env, "standard", <the env's app home>)`) and `no_cuda_context`.
- Only `pass` counts as passed. The one report line goes to the claimed stdout, so the fake's
  stray prints land in stderr.

## The §9.7.1 split
This file covers host basics. The cancel, oom, cuda, crash, hang, lease-wait and drain cases of
row 2 belong to `test_gpu_worker_faults.py` (plan D9, unit gpu-worker-faults).
