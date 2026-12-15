# backend-faster-whisper: done

The faster-whisper adapter, the NQ judge (SPEC §16.2, §16.3, §16.4, §14.9; §8.7.1, §8.7.5,
§8.9.2, §8.12.3, §9.7.2), built and tested against stub `faster_whisper` and `ctranslate2`
modules.

## What it builds
**`engine/voxpop_engine/backends/faster_whisper.py`** is the real judge that
`nq_worker --device cpu|cuda` builds at §8.3 step 8 without `--fake`. It is a worker-side
module: at module level it imports only the standard library, numpy and the other worker-side
modules.

**`create_adapter(host, *, app_home, models_root, device, log)`** returns a
`FasterWhisperAdapter`, an `nq_worker.AsrAdapter`, for `cpu` (`cpu_int8`) or `cuda`
(`gpu_fp16`). It imports neither library.

**`ready` (§16.3).** `judge(model)` gives the 15 defining fields:
- `asr: "faster-whisper"`, plus the library versions. They are read from the installed
  distributions' metadata, so nothing is imported: faster-whisper, ctranslate2, onnxruntime
  (or onnxruntime-gpu) and av, plus cuBLAS and cuDNN on CUDA only.
- `model_key` and `model_rev`, `device` (`cpu` or `cuda`) and `compute_type` (`int8` or
  `float16`).
- `cpu_threads`: 8 on CPU, null on CUDA.
- `gpu_name`: read once from WSL's `nvidia-smi` in the GPU placement; null on CPU.
- `settings`: every transcribe argument in JSON form, plus `random_seed: 0`.
- `input: "take_file"`.

Telemetry fields:
- `device`: `cpu` or `cuda:0`;
- `precision`: `int8` or `fp16`;
- `vram_method`: `none` or `device_delta`;
- `oom_markers`: CTranslate2's out-of-memory errors.

**`load` makes these calls:**
1. It checks §14.9's snapshot first: the pinned folder and its five files, stat'ed only. A
   missing one is a `load` error naming the file and "In WSL run: setup/download-models.sh
   --only <name>". This happens before anything is imported.
2. It imports `faster_whisper` and `ctranslate2`, and refuses (`load`) unless they are exactly
   1.2.1 and 4.9.2 and match what `ready` reported.
3. It builds §16.2's model:
   - `cpu_int8`: `WhisperModel(<dir>, device="cpu", compute_type="int8", cpu_threads=8,
     num_workers=1, local_files_only=True)`;
   - `gpu_fp16`: `WhisperModel(<dir>, device="cuda", device_index=0, compute_type="float16",
     num_workers=1, local_files_only=True)`.
4. It warms up (§8.7.1, `warmup: true`): `set_random_seed(0)`, then one transcription of 1 s of
   silence with the VAD off, consumed to the end.
5. On the GPU, `vram_model_mb` is the device-wide delta across the load.

A cancelled or failed load keeps no model, and nothing is retried elsewhere.

**`transcribe` makes these calls:**
1. `ctranslate2.set_random_seed(0)`, immediately before `transcribe`.
2. `transcribe(<take file>, **transcribe_kwargs())`, with all 34 arguments explicit.
3. The whole segment generator consumed. Between segments it checks for a cancel (a cancelled
   generator is closed) and reports progress.

It returns:
- the raw word rows, with the text as returned (leading space included) and the values
  untouched;
- the seven statistics for each segment;
- `info.duration`;
- `vad: {"speech_s": info.duration_after_vad, "intervals": null}`;
- the judge.

It refuses any language but `en`. A failure raises and is never an empty result. There is no
fallback.

**`selfcheck(host, *, device)`** (§9.7.2, §14.7's `ctranslate2` row) imports both libraries and
runs these checks:
- `imports`: the versions;
- `faster_whisper`: exactly 1.2.1;
- `ctranslate2`: exactly 4.9.2, with `int8` among the CPU compute types;
- `gpu_libraries` (CUDA only): `nvidia-cublas-cu12` and `nvidia-cudnn-cu12` installed;
- `imports_no_cuda`: no `libcuda.so` mapped, and no `/dev/dxg` or `/dev/nvidia*` open after the
  imports.

It never calls `get_cuda_device_count`.

**It also fixes a bug in a dependency:** `python -m voxpop_engine.nq_worker` imports its own
module twice. Without the fix, the real worker refused every adapter (`backend_missing`). This
module registers the running `__main__` under its own name first. See errata 14 and the
follow-ups.

## Files
- `engine/voxpop_engine/backends/faster_whisper.py` (new)
- `engine/tests/test_backend_faster_whisper.py` (new): 49 tests
- `docs/build/spec-errata/backend-faster-whisper.md` (15 decisions)

## Acceptance: met
Against stub `faster_whisper` and `ctranslate2` modules, the adapter makes exactly §16.2's calls
in order, and imports neither library at module level.

**The calls, exactly and in order:**
- CPU and GPU, in process. A meta-path finder serves the stubs and records each import. The
  sequence is:
  1. the two imports, inside the first `load`;
  2. the placement's `WhisperModel(...)`, with exactly §16.2's keywords;
  3. the warm-up: seed, silence with the VAD off, consumed;
  4. for each take: `set_random_seed(0)`, then `transcribe(take, <every argument>)`, then every
     segment, then the generator exhausted.

  A second take repeats only the seed, the call and the consumption.
- The expected keywords are written out in the test from §16.2's table, row by row. A test checks
  that they are exactly faster-whisper 1.2.1's parameters (read from its real source). It also
  checks they differ from 1.2.1's defaults only in `language` and the four §16.2 sets in bold.
- **A real-mode CPU worker** (`nq_worker --device cpu`, no `--fake`) runs with stub packages on
  its `PYTHONPATH`, with dist-info and a stand-in snapshot. It builds this adapter, and its
  `ready.judges` has the full §16.3 record without importing either library. `load` and
  `asr.transcribe` write a result document that gate v0 passes. The stubs' call log is the exact
  sequence above, and `libcuda` is never mapped. It uses no model, lease or GPU.

**Imports:**
- An AST check finds only stdlib and allowed modules at module level.
- `worker_module_problems()` is clean for this file.
- In a fresh interpreter, building the adapter and calling `judge`, `installed`, `precision`
  and `ready_fields` imports no faster_whisper, ctranslate2, av, onnxruntime, tokenizers,
  huggingface_hub or torch.

**Also tested:**
- **The judge:**
  - the 15 fields in each placement, accepted by `nq.judge_record` and `nq.judge_from_report`;
  - four distinct judge ids (2 placements × 2 models), none equal to the fake judge's;
  - versions come from metadata, and the onnxruntime-gpu fallback works;
  - the GPU judge refuses to start without the GPU's name (also through `NQ.build_host`).
- **The result:**
  - the raw rows and statistics;
  - the host's `result_document` and `encode_result` accept them, and gate v0 gives `pass`;
  - a take with nothing heard is a success with no words.
- **§14.9:** no models root, a missing folder, and each of the five files missing, each failing
  with nothing imported; the turbo model's own hint; symlinked snapshot files, and a dangling
  link.
- **No fallback:**
  - a lazy cuBLAS failure in the warm-up, and a failed construction, are each tried once and
    leave no model;
  - a failed transcription is never retried, and no partial result is returned;
  - §8.12.3's classes for six CTranslate2 errors (`oom`, `cuda`, `load`).
- **Cancels:** between segments (the generator is closed) and before the call; a cancelled
  `load` at each point keeps no model.
- **Other refusals and options:** language `fr` is refused; a transcription before `load` is
  `not_loaded`; `warmup: false` skips the warm-up.
- **Version pins:** wrong pins, a version `ready` didn't report, and an import that fails.
- **Memory:** GPU per-load deltas and their sum; `unload`; a failed reading (null figure, with a
  warning); no `nvidia-smi` during a transcription; the CPU placement never runs `nvidia-smi`.
- **The self-check:** a pass in both placements; failure on each thing it checks;
  `not_measurable`; `/proc/self/fd` scanning; the worker's real-mode `run_selfcheck` running
  these checks in order.

## Tests (2026-12-09)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_backend_faster_whisper.py`:
  **49 passed** in 12.8 s, after the last edit.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`:
  **2002 passed, 1 failed** in 515.6 s (8:35).
  - The failure was there before this unit and is in other units' files.
    `test_hygiene.py::test_no_sister_app_names_outside_docs` flags two comments that name the
    sister app:
    - `setup/make_icon.py:311` (icon-mark);
    - `ui/src/kit/fields.tsx:130` (kit-buttons-fields).
  - nq-worker-fake reported the same two hits. This unit's files pass the scan.
  - Another session was running a full suite in WSL at the same time. No test was affected.
- **A restarted run:** a first full-suite run was restarted, because Claude had added a pytest
  flag. Its WSL process outlived the stopped Windows client. It was Claude's own process, so
  Claude stopped it with SIGINT, which lets pytest tear down. Nothing else was touched.
- Only stubs and fakes ran. No model was loaded; the real GPU, lease and `nvidia-smi`, and any
  paid API, were never touched. An autouse guard makes any real `nvidia-smi` call fail the test.

## Decisions
All 15 are in `docs/build/spec-errata/backend-faster-whisper.md`. The owner should review them.
The main ones:
1. **Four omitted arguments:** §16.2's table leaves out four of faster-whisper 1.2.1's
   `transcribe` arguments. They are passed explicitly at the library's defaults and recorded in
   the judge's settings.
2. **Warm-up:** §8.7.1's warm-up is part of `load`: the seed, then 1 s of silence with the VAD
   off. It is §16.2's only extra call.
3. **Versions:** the judge's versions come from installed metadata, so `ready` needs no import.
   `load` enforces the pins, and matches them against what `ready` reported.
4. **`gpu_name`:** read once at start from WSL's `nvidia-smi`. Without it, the GPU worker doesn't
   start.
5. **Telemetry:** `precision` is `int8`/`fp16`, and `vram_method` is `none`/`device_delta`.
   `vram_peak_mb` is null for transcriptions, so the probe's `transcribe_s` and RTF stay
   honest.
6. **`vad.intervals` is null:** faster-whisper doesn't return the VAD's intervals.
7. **The `-m` double import** of `nq_worker` is fixed here, inside this unit's files, until
   `nq_worker` fixes it itself.
8. **Unverified:** CTranslate2's random generator may be seeded once per thread. If so,
   re-seeding wouldn't repeat a fallback transcript. The probe should check.

## Follow-ups from dependencies
- **nq-worker-fake → backend-faster-whisper:** all done.
  - `create_adapter(host, *, app_home, models_root, device, log)` returns an `AsrAdapter`.
  - It sets `device` (`cpu` or `cuda:0`), `vram_method` and `oom_markers`.
  - Imports happen only inside `load`, and the CPU placement never maps `libcuda`.
  - `judge(model)` gives the fixed fields.
  - `transcribe` returns a `Transcript` with raw rows, the duration, segment statistics and
    `vad`.
  - It never falls back.
  - `selfcheck(host, *, device)` requires CTranslate2 4.9.2 exactly, and no `libcuda` (or GPU
    device file) after the imports.
- **nq-gate → backend-faster-whisper:** done. §16.3's 15 names are reported at `ready` and in
  each result's `judge`. GPU fields are null on CPU, and `cpu_threads` is null on CUDA. Tests
  validate them with `nq.judge_record` and `nq.judge_from_report`.
- The other follow-ups in those files are for other units.

## Follow-ups
- **Owner of `nq_worker.py` (nq-worker-fake):** the real worker could not start, because
  `-m voxpop_engine.nq_worker` runs that file as `__main__` and importing it by name makes a
  second copy (errata 14). Fix it there, then delete `_one_nq_worker_module()` and its call from
  `faster_whisper.py`. Either:
  - add `sys.modules.setdefault("voxpop_engine.nq_worker", sys.modules["__main__"])` before
    `main()` in `if __name__ == "__main__":`; or
  - move `AsrAdapter`, `TranscribeJob` and `Transcript` into `backends/__init__.py`, as
    `TtsAdapter` is.

  Also add a real-mode subprocess test there, like
  `test_a_real_cpu_worker_judges_a_take_through_this_adapter`.
- **worker-client and the NQ dispatch (engine):**
  - Mint judge ids from `ready.judges`, which `nq.judge_from_report` accepts, and check that each
    result's `judge` equals it.
  - Expect `vram_peak_mb` null from the NQ worker. For GPU peaks, read the engine's device
    sampler.
  - A GPU NQ worker that can't read the GPU's name exits at start with reason `backend`; treat
    that as `worker_unavailable`.
  - Spawn `gpu_fp16` with §14.8's `LD_LIBRARY_PATH`, and with `nvidia-smi` reachable (on `PATH`,
    or at `/usr/lib/wsl/lib/nvidia-smi`).
- **The probe (§16.7, T2, GPU window 1).** Check on the real libraries that:
  - importing them maps no `libcuda` on CPU;
  - the warm-up surfaces a missing cuBLAS or cuDNN in `load`;
  - CTranslate2's out-of-memory text matches `OOM_MARKERS`;
  - `vram_model_mb` is sensible.

  Also measure the warm-up's cost in each placement. And in one worker process, transcribe twice
  a take that triggers the temperature fallback, and compare the transcripts (errata 15).
- **The `nq` environment (setup):**
  - Install faster-whisper 1.2.1, ctranslate2 4.9.2, onnxruntime and av; for `gpu_fp16`, also
    `nvidia-cublas-cu12` and `nvidia-cudnn-cu12`.
  - The judge reports their dist-info versions, so the lock and the stamp must match them.
- **dev-scripts (`selfcheck.sh`):** the real `nq_worker --device cpu --selfcheck` now runs these
  checks: `imports`, `faster_whisper`, `ctranslate2`, `imports_no_cuda`, and `gpu_libraries` with
  `--device cuda`.
- **Owner and SPEC:**
  - §16.2: list the four omitted `transcribe` arguments, and add the warm-up call.
  - §16.3: versions come from installed metadata, not "the nq lock".
  - §8.9.2: `vad.intervals` is null for faster-whisper in M0.
  - §8.9.3: the NQ worker's `vram_peak_mb` is null.
- **icon-mark and kit-buttons-fields (or the owner):** the `test_hygiene` hits in
  `setup/make_icon.py:311` and `ui/src/kit/fields.tsx:130` are still open, as before.
