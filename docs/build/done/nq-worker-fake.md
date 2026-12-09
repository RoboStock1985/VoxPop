# nq-worker-fake: done

## What it builds
**`engine/voxpop_engine/nq_worker.py`** is the NQ worker, host `nq`. It is a worker-side module
(§8.15): the standard library at module level, plus the other worker-side modules. It is run as

`python -m voxpop_engine.nq_worker --home <app home> --device cpu|cuda [--fake] [--lease-fd <n>] [--oom-score-adj <n>] [--selfcheck]`

**`main` runs §8.3 in order:**
1. In fake mode, the C10 guard is armed first.
2. The command line is parsed (§8.2). A bad line gives one fatal `internal` error with reason
   `bad_arguments`, then exit 1.
3. `protocol.start_host` runs steps 1–7. In the CPU placement, step 6 refuses a `--lease-fd`
   (`cpu_lease_fd`) and a `CUDA_VISIBLE_DEVICES` that isn't exactly empty (`cuda_visible`).
4. **CPU placement only:** every thread goes to `nice` 10 (§16.4).
5. Step 8, `build_host`: the fake judge with `--fake`, otherwise `create_adapter` from
   `backends/faster_whisper.py`.
6. `ready`, plus `judges` (§16.1).
7. `protocol.serve`.

**Placements:**
- `--device cpu` (`cpu_int8`) has no lease, no section and no fake VRAM.
- `--device cuda` (`gpu_fp16`) is a GPU process like a TTS host: lease sections only for GPU
  work, fake-VRAM reservations, ledger sections, and a drain under `LOCK_EX`.

**`NqHost`** serves several models at once:
- `load` with `evict`, and `unload`, with `models` events. A failed `load` sends `load_failed` or
  `oom`.
- `asr.transcribe` (§8.7.5): the adapter's raw word rows are trimmed, dropped and validated
  (`check_words`, §8.9.2), and the document is built (`result_document`).
- The document is written after `gpu_done` as canonical JSON with a newline, through
  `.<8 hex>.part`, fsync and rename. `done` summarises it with `out_json_sha256`.
- `discard` undoes a fresh `load` that was cancelled after the call.

**The adapter contract** for the real judge: `AsrAdapter`, `TranscribeJob` and `Transcript`.

**`FakeAsrAdapter`** puts `fake_asr.FakeAsr` behind that contract:
- progress at every 20 ms step, and `cancel` checked at every step;
- the `load` faults `load_fail`, `oom` and `cuda`, and the five `asr` faults through the fake;
- stray `print` and `os.write(1)` output while loading.

**`NqCommandParser`** applies the TTS parser's rules. The CPU placement also refuses a `cuda`
fault at `load`.

**`make_fake_take`** makes a fake take: a 24-bit FLAC with its sidecar.

**`--selfcheck` (§9.7.2):**
- Fake mode checks `python`, `worker_modules`, `cpu_placement` (CPU only), an in-process
  `round_trip` (ready, load, asr.transcribe of a fake take, shutdown), `torch_not_imported`,
  `no_cuda_context`, and `no_torch` in `control`.
- Real mode runs the adapter module's `selfcheck(host, *, device)`, then `env_lock` and
  `no_cuda_context`.

The module existed from the run that was cut off. This run checked it against its finished
dependencies, narrowed the CPU `cuda`-fault refusal to `at: load`, and wrote the tests.

## Files
- `engine/voxpop_engine/nq_worker.py`: the run cut off at 19:35 left it on disk, and this run
  finished it.
- `engine/tests/test_nq_worker_fake.py` (new): 69 tests. It reuses `Host` and the fixtures from
  `test_gpu_worker_fake.py`, and the lease helpers from `test_gpu_worker_faults.py`.
- `docs/build/spec-errata/nq-worker-fake.md`

## Acceptance: met
The `test_nq_worker_fake.py` inventory (§9.7.1: "the same for `asr.transcribe`; the result
document and word validation; the CPU placement refusals") passes against real worker
subprocesses.

**`ready` and priority:**
- `ready` field by field in both placements. CPU: `device` `cpu`, `cuda_visible_devices` `""`,
  `cuda_initialized` false and `lease` false, accepted with `cpu_nq=True`. GPU: `device` `cuda`
  and `lease` true. `judges` are reported.
- Every CPU thread runs at nice 10. GPU threads keep the parent's priority.
- `--oom-score-adj` is written.

**Models and transcription:**
- Every stdout line is JSON despite the fake's stray prints.
- `load`, `evict` and `unload` with their `models` events in both placements, with fake VRAM and
  ledger sections in the GPU one only. A failed `load` and `oom` are not fatal.
- The result document and its file: canonical bytes, the SHA-256, no `.part` left, the sidecar's
  words, segments, VAD and the judge, and repeats that match. `done`'s summary fields are
  checked.
- GPU sections: no section without GPU work. A held lease gives `waiting` with the holder,
  `lease_wait_s` gives `lease_timeout`, and then the lease is `acquired`.
- The ASR faults: `deaf` is a success with `word_count` 0; `mishear`; `asr_fail` is an error with
  no file; a deaf take through its sidecar; a fault for another stage is ignored.
- 13 refusals of `asr.transcribe`, including decoding options and expected text.

**Word validation:**
- Trimming, dropping empty rows, and the inclusive bounds.
- 14 bad rows, 9 malformed transcripts and a NaN in the JSON, each `bad_output`.
- A bad row from the adapter gives `bad_output` and writes no file.

**Progress, ping, cancel and drains:**
- Progress rules.
- `ping` answered in under 1 s during a 3 s transcription.
- Cancel works when queued, at a step and after the call, and leaves no output.
- stdin EOF: the CPU worker exits 4 at once with no lease; the GPU worker tears down under the
  lease and never unlocks.
- SIGTERM mid-transcription ends it as `cancelled`, then drains.
- A parent already gone gives exit 3.

**The CPU placement refusals (§9.11 test 8):**
- `CUDA_VISIBLE_DEVICES` unset, or set to `0`, and a `--lease-fd` each exit 1, naming the problem
  in `details.reason` and the message. The lease is untouched.
- A `cuda` fault at `load` is refused.
- During an `asr_slow` transcription, `/proc/<pid>/maps` maps no `libcuda` and `/proc/<pid>/fd`
  has nothing under `/dev/dxg` or `/dev/nvidia*`.

**The GPU placement:** `cuda` at `load` exits 2 with its section left open and the lease still
held, and a fake GPU worker refuses the real lease file (§9.2).

**Start-up and self-check:**
- Nine bad command lines each exit 1 with `bad_arguments`.
- `--selfcheck` passes in `control` in both placements (exit 0, one line, every check `pass`).
  It fails with exit 5 when a device is visible.
- Real self-check: a stubbed backend module both fails and passes.
- The real backend is built from its module (stubbed); a missing module, or a wrong return
  value, gives `backend_missing`.
- Importing the worker imports no model library and not the fake judge.

## Tests (2026-12-09)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_nq_worker_fake.py`:
  **69 passed** in 103.2 s, after the last edit.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`:
  **1802 passed, 1 failed** in 431.6 s.
  - All 69 of this unit's tests passed in that run. Only two lines changed afterwards: the nice
    check now allows a test process that is already niced, and it waits for the log line.
  - **The failure is in another unit's file:** `test_hygiene.py::test_no_sister_app_names_outside_docs`.
    It flags two comments naming the sister app:
    - `setup/make_icon.py:311` (owned by `icon-mark`);
    - `ui/src/kit/fields.tsx:130` (owned by `kit-buttons-fields`, which finished at 22:05 while
      this suite was running).
  - This unit's files pass the scan. It may not edit those two files.
  - *Decided by Claude, owner to review:* the unit is done, because its acceptance test passes
    and the one failure is outside its files. See Follow-ups.
- By hand: a CPU fake worker loaded, transcribed a fake take (13 words, result file written,
  `nice 10` in its ready line) and shut down with exit 0. No worker process was left running.
- Fakes only. No model, real lease, GPU or paid API was touched.

## Decisions
All are in `docs/build/spec-errata/nq-worker-fake.md`. The main ones:
- **`--device cpu|cuda` (§8.2)**, not §16.1's `--placement`. `cpu` is `cpu_int8` and `cuda` is
  `gpu_fp16`.
- **`--device cuda` without `--lease-fd`** is `bad_arguments` (except with `--selfcheck`).
  `--device cpu` with a lease fd or a visible device is refused at step 6.
- **`nice` 10** is applied between step 7 and step 8, to every thread, never lowered and only in
  the CPU placement.
- **`ready.judges`** carries each model's judge object, from which the engine mints judge ids.
- **The result file** is written by the host: canonical JSON with a newline, `.part`, fsync,
  rename, and the SHA-256 in `done`.
- **Word validation details:** dropped rows aren't validated; booleans are refused; numpy scalars
  become floats; the bound is inclusive.
- **Faults on the CPU worker:** it refuses a `cuda` fault at `load`. Faults for stages the worker
  never runs are ignored in both placements.
- **The CPU worker's drain** exits 4 at once (§8.11.4: no CUDA context ever), with no `models`
  event.
- **No lease section** without GPU work.
- **The real adapter contract:** `create_adapter(host, *, app_home, models_root, device, log)` →
  `AsrAdapter`, and `selfcheck(host, *, device)`.

## Follow-ups from dependencies
- **fake-asr:** "the nq_worker `--fake` dispatch should call `FakeAsr.transcribe`, passing `cancel`
  and `faults`." **Done:** `FakeAsrAdapter.transcribe` passes `cancel=ctx.step` and the command's
  `faults`, and reports each step as progress.
- **gpu-worker-host:** none was addressed to this unit. Its rules (no section without GPU work,
  `models` events, progress mapping, `teardown` sections) are followed here. Its other
  follow-ups stay with backend-chatterbox, gpu-worker-faults, worker-client, arbiter,
  dev-scripts, the registry owner and the owner.

## Follow-ups
- **icon-mark and kit-buttons-fields (or the owner):** reword the comments at
  `setup/make_icon.py:311` and `ui/src/kit/fields.tsx:130` so they no longer name the sister app
  (for example "the sister app's encoder"). Until then the full suite fails `test_hygiene`.
- **backend-faster-whisper (the real NQ adapter, §16.2):** provide
  `create_adapter(host, *, app_home, models_root, device, log)` returning an
  `nq_worker.AsrAdapter`. The adapter must:
  - set `device` (`cpu` or `cuda:0`), `vram_method` and `oom_markers`;
  - import faster-whisper and CTranslate2 only inside `load`; the CPU placement must never map
    `libcuda`;
  - return from `judge(model)` the §8.9.2 judge fields with §16's fixed settings;
  - return from `transcribe` a `Transcript`: the raw word rows (the host trims them), the decoded
    duration, segments with faster-whisper's statistics, and `vad` or None;
  - never fall back to another device, precision or model.

  The module must also provide `selfcheck(host, *, device)`, checking that CTranslate2 is exactly
  4.9.2 and that `libcuda` is unmapped in the CPU placement.
- **worker-client and the NQ dispatch (engine):**
  - Spawn `nq_placement` `cpu_int8` as `--device cpu` with `CUDA_VISIBLE_DEVICES=""`, no lease fd
    and `--oom-score-adj` (an expendable helper). Spawn `gpu_fp16` as `--device cuda --lease-fd`.
  - Check `ready` with `cpu_nq=True` for the CPU placement; `nq_worker.check_ready` does this.
  - Mint judge ids from `ready.judges`, and check that each result's `judge` matches.
  - Read `out_json`, verify `out_json_sha256`, then delete the file from `<home>/tmp`.
  - Expect no `models` event when the CPU worker drains.
  - Send ASR faults at `at: asr`.
- **dev-scripts (`selfcheck.sh`):**
  - Fake: `nq_worker --home <tmp> --device cpu --fake --selfcheck` with
    `CUDA_VISIBLE_DEVICES=""`.
  - Real: the same without `--fake`, in the `nq` environment.
- **scenarios (`test_fault_cpu_nq_no_cuda.py`, §9.11 test 8):** do this file's `/proc` maps and fd
  checks through the engine's spawn.
- **Owner and SPEC:**
  - §16.1: `--placement` should be `--device`.
  - §8.5: add `judges` for host `nq`.
  - §8.3: note the renice step.
  - §9.7.2: the NQ adapter's `selfcheck(host, *, device)`.
  - §8.7.5: the extra `model_key` and `model_rev` in `done`.
