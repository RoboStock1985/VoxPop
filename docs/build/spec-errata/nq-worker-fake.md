# Spec errata: nq-worker-fake

Unit: the NQ worker on the fake ASR (`engine/voxpop_engine/nq_worker.py`,
`engine/tests/test_nq_worker_fake.py`). Decided by Claude while the owner was away ("make sensible
decisions without asking"); owner to review.

## 1. §16.1 vs §8.1/§8.2/§9.11: `--placement` or `--device`
- **Problem:** §16.1 starts the worker as `nq_worker --placement cpu_int8|gpu_fp16 [--fake]`.
  §8.1, §8.2 and §9.11 test 8 use `--home <app home> --device cpu|cuda [--fake] [--lease-fd <n>]
  [--oom-score-adj <n>] [--selfcheck]`.
- **Decision:** §8.2's command line. `--device cpu` is §16.4's `cpu_int8` and `--device cuda` is
  `gpu_fp16` (`nq_worker.PLACEMENTS`). The `nq_placement` setting keeps §16.4's values, and the
  engine translates them when it spawns the worker. §16.1 should say `--device`.

## 2. §8.2: when `--device cuda` without `--lease-fd` is refused
- **Problem:** §8.2 says `cuda` requires `--lease-fd`, but not whether that is a command-line
  error or a start-up step 6 check. §9.7.2 runs every self-check with no lease.
- **Decision:** it is a command-line error. It exits 1 with reason `bad_arguments` before
  start-up, except with `--selfcheck`. `--selfcheck` refuses `--lease-fd` and `--oom-score-adj`,
  as the TTS host does.
- **`--device cpu` with `--lease-fd`** is accepted by the parser and refused at §8.3 step 6 by
  `protocol.start_host`, with reason `cpu_lease_fd`. This check runs before the
  `CUDA_VISIBLE_DEVICES` check (reason `cuda_visible`).
- **"Exits 1 naming the problem"** (§9.11 test 8) means one fatal `internal` error before `ready`,
  with `details.reason` and a message that names `--lease-fd` or `CUDA_VISIBLE_DEVICES`.

## 3. §16.4: when `nice` 10 is applied
- **Problem:** §16.4 says the CPU placement runs at `nice` 10, but not when or how. §8.3 says a
  host does steps 1–9 "and nothing else" before `ready`.
- **Decision:** the renice runs between step 7 and step 8. `run_at_cpu_nice` raises every thread
  then in `/proc/self/task` to nice 10 and never lowers one.
  - Linux keeps niceness per thread, and new threads inherit it from the thread that creates
    them. So the stdin reader, the decoder's threads and CTranslate2's threads all run at 10;
    the test checks every thread.
  - A failure is logged, and the worker still serves.
  - The GPU placement and `--selfcheck` are never reniced.
  - The worker logs the result (`nice 10`) in its ready line.

## 4. §16.1: "reports the judge's defining fields at `ready`"
- **Problem:** §8.5's `ready` has no field for this.
- **Decision:** the NQ worker's `ready` gains `judges`: each model key mapped to the judge object
  every result for that model will carry (§8.9.2).
  - The client keeps unknown fields (§1.6), so `P.check_ready` accepts it.
  - The engine mints the judge id from it; workers mint no ids (§1.2.1).
  - The fake judge's object is `fake_asr.judge_dict` (runtime `fake-asr`, 40-zero revision), so a
    fake judge id never equals a real one (§9.4 step 7).

## 5. §8.7.5 and §8.9.2: the result file and the `done` summary
- **The file:** written by the host, not the adapter, after `ctx.gpu_done()`. It goes to
  `<out_json>.<8 hex>.part`, is fsynced, then renamed (`gpu_worker.publish_file`, as the WAV is).
  - The bytes are canonical JSON (§1.4.3) plus a newline, and `out_json_sha256` is their SHA-256.
  - A value JSON can't carry (NaN or infinity anywhere, segments included) is `bad_output`, and
    nothing is written.
- **The `done` summary:** §8.7.5's list, plus what the loop adds (`lease_wait_s`,
  `lease_hold_s`) and `vram_reserved_mb` and `notes` (protocol `DONE_FIELDS`). It also carries
  `model_key` and `model_rev`; the client keeps extra fields.
- **`device` and `precision`** in `done` are the adapter's, so the fake judge reports `fake`, as
  the fake TTS adapter does. `ready.device` is the placement (`cpu` or `cuda`).
- **`rtf`** is `transcribe_s / duration`, or null for zero-length audio.

## 6. §8.9.2: details of word validation
- **Dropped rows aren't validated.** A row whose `word` trims to nothing is dropped before its
  times are checked, since it is never written. A `word` that isn't a string is `bad_output`.
- **Numbers.** Times and probabilities must be finite real numbers. Booleans and strings are
  refused, and numpy scalars are converted to `float`.
- **The bound is inclusive.** It is `0 ≤ start_s ≤ end_s ≤ duration + 0.1`, where `duration` is
  the decoded audio's duration as the adapter reports it, rounded to 6 places. "Non-decreasing
  `start_s`" applies to the kept rows.
- **The result itself.** A transcript whose `duration` isn't a finite non-negative number, whose
  `segments` aren't a list of objects, whose `vad` is neither an object nor null, or whose
  `judge` isn't an object is `bad_output`. M0 may leave `vad` null.

## 7. §9.5.3 and §9.11 test 8: faults on the CPU placement
- **Problem:** a `cuda` fault on a worker with no CUDA device is meaningless. Acting on it would
  exit 2 and set off the engine's CUDA-incident handling for a CPU process.
- **Decision:**
  - The CPU placement refuses a `cuda` fault at `load`, the one stage where the fake judge acts
    on it: `bad_request` with `details.field` `fault`.
  - Faults for stages the worker never runs (`generate`, `prepare`) are ignored in both
    placements, as `fake_asr` ignores the fake TTS's faults.
  - `oom` and `load_fail` at `load`, and the five `asr` faults, apply in both placements.
  - This narrows the earlier partial code, which refused any `cuda` fault.

## 8. §8.11.4: the CPU worker's drain
- **Clarification, not a contradiction.** The CPU placement never creates a CUDA context, so a
  drain (stdin EOF, SIGTERM, PDEATHSIG) skips steps 3–5 and exits 4 at once. There is no
  teardown and no `models` event, and it never touches a lease; its models go with the process.
- **The GPU placement** counts its context as created when its first `load` begins, as the TTS
  host does. Its drain takes the lease and tears down in a `teardown` ledger section.

## 9. No lease section without GPU work (the NQ side of gpu-worker-host's decision)
- **No section for:** an `asr.transcribe` of a model that isn't loaded (`not_loaded`), audio
  that isn't a readable file (`bad_request`, field `audio`), an already-loaded `load` with
  nothing to evict, and an `unload` with nothing loaded.
- **Audio that exists but that the fake never made** (no sidecar) is refused by `fake_asr`
  inside the section, with `bad_request`.
- **The CPU placement has no lease at all.** It writes no fake-VRAM reservation and no
  section-ledger line, and every VRAM field is null with `vram_method` `none`.
- **The GPU placement** registers each loaded model's `vram_budget_mb` as fake VRAM (§9.6.2) and
  writes ledger sections for `load`, `unload` and `asr.transcribe` (§9.6.4). `vram_peak_mb` is
  the model's budget.

## 10. §9.7.2: the NQ self-check
- **Problem:** step 1 doesn't say which `--device` the fake self-check uses.
- **Decision:** both are accepted.
  - The checks are `python`, `worker_modules`, then `cpu_placement` (CPU only:
    `CUDA_VISIBLE_DEVICES` set and empty), then `round_trip`, `torch_not_imported`,
    `no_cuda_context`, and `no_torch` in `control`.
  - `round_trip` makes a fake take in `<home>/tmp`, runs `ready` → `load` → `asr.transcribe` →
    `shutdown` through the real parser, loop and writer with no lease, checks the result file
    and its hash, then removes the take, its sidecar and the result.
  - It checks `ready` as the engine would, so a CPU self-check with a visible device fails both
    `cpu_placement` and `round_trip`.
  - `selfcheck.sh` should use `--device cpu` with `CUDA_VISIBLE_DEVICES=""`, the provisional
    default placement.
- **Real mode** calls the adapter module's `selfcheck(host, *, device)`. This differs from the
  TTS module's `selfcheck(host)` by the `device` keyword, because the NQ checks depend on the
  placement. It then runs `env_lock` and `no_cuda_context`.

## 11. §8.3 step 8 and §19: the real NQ adapter contract
- **Problem:** SPEC names `backends/faster_whisper.py` but gives no contract for it.
- **Decision:**
  - The module provides `create_adapter(host, *, app_home, models_root, device, log)`, which
    returns an `nq_worker.AsrAdapter` (not a `backends.TtsAdapter`), plus `selfcheck(host, *,
    device)`.
  - The adapter returns a `Transcript` with the model's raw word rows. Leading spaces are fine,
    because the host trims, drops and validates the rows, builds the document and writes it.
  - A missing module, or a `create_adapter` that returns anything else, exits 1 with reason
    `backend_missing`.
