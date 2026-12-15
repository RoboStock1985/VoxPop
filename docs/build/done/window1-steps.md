# Done: window1-steps

Window 1's plan (SPEC §17.4, with §15.10, §16.7 and §17.7; M0-PLAN D11, D12 and D13) in
`tools/gpu_window.py`, run end to end on fake hosts. Nothing touched the GPU, the real lease, a
model or a paid API.

## What it does
- **The plans.** `PLANS` keeps the declared plans. `RUN_PLANS`, which `run` now uses by default,
  attaches window 1's ten step bodies and its canary with `build_plan()`. See errata 1.
  `window2-steps` should add w2's bodies to `RUN_PLANS` the same way.
- **The steps.** Each step keeps its detail in JSON files in its own folder. `measurements` hold
  only short figures, because `report` prints them. A step reads earlier steps' files from this
  window or the parts it continues, so `--only`, continuation windows and later-day CPU steps work.
  - **`preflight`** (the gate) runs every check, records it, then fails listing each failure:
    - the owner's confirmations: the go-ahead, and the reply quoted if there is one;
    - no VoxPop process running;
    - the lease free;
    - the kernel log readable;
    - the card idle (the guard, or D11 before any baseline);
    - `envcheck --mode full` for `chatterbox` and `nq` (the standard checks plus the weights);
    - kit-check (D13: an unaccepted or missing kit means the built-in conditionals);
    - §17.2 again, in `preflight/machine-baseline.json`. New `run --sysmem-fallback TEXT` carries
      the owner's reading into it.
  - **`idle_baseline`** holds the lease while it samples, and runs the guard and the process scan
    first.
    - It takes 120 samples: the `nvidia-smi.exe -lms` stream (falling back to one query a
      sample) plus WSL's memory.
    - It records the median, 95th percentile and maximum of each figure, and every sample in
      `samples.jsonl`.
    - The guard's value goes to window.json `idle_baseline` and, D12, to the `gpu.idle_baseline`
      row of the app home's database. `run` holds the engine lock, so no engine runs meanwhile.
  - **`parity_smoke`** (and **`v2_smoke`**, `chatterbox-mtl-v2` with `language_id` en): a fresh
    host, `ready` with no CUDA, load, r01 prepared (with a kit), then `g01` with the smoke seed.
    - It records the start, load, warm-up and generation times, the RTF, device memory (before
      CUDA, after the weights, the peak), `max_memory_reserved`, `VmHWM` after load and
      `VmRSS`/`VmHWM` after 60 s loaded and idle.
    - Without a kit it also renders `r01-builtin` and records it in `decisions.reference`.
  - **`golden_a`** runs host process 1:
    - run A's 30 cells (seeds from `golden_cells`);
    - the 6 in-process repeats of g05 and g08;
    - §17.7's 60 capability renders (exaggeration and cfg_weight at three levels);
    - the 18 safe-length renders (p01 from sentences 1 and 6, cut by `cut_piece`).
    Any render that fails is recorded under `missing` with its reason.
  - **`golden_b`** runs host process 2: run B, while the CPU judge (large-v3, cpu_int8)
    transcribes run A beside it. A transcription counts as under load only if it ended while run
    B was still generating. The result is `under-load.json`.
  - **`known_bad`**: the K set from run A's first-seed renders.
    - `plant_defect()` makes each of §17.4's four defects deterministically, with a snapped
      position (the quietest 20 ms frame within ±150 ms), a linear fade or crossfade, and every
      position recorded.
    - drop_span and repeat_span only for renders of 3 s or more; 24-bit FLAC. The result is
      `planted.json`.
  - **`nq_gpu`** and **`nq_cpu`**: large-v3, then turbo, on H, F and K, with 5 files twice.
    - They record the load, the RTF, VRAM measured alone (the device-wide delta), `VmHWM` and
      `VmRSS`.
    - On the CPU they also record the no-CUDA confirmation, from the host's `/proc` maps and fds.
    - `nq_cpu`'s large-v3 also transcribes every other golden render into `judge-m0.json`, so
      §15.10's metrics, the determinism pairs, capability and safe length can be computed after
      the window.
  - **`wrap_up`**:
    - checks that no VoxPop process is left, the lease is free, and Windows memory is within
      256 MiB of the idle baseline;
    - copies `nq-probe.json`'s placement into window.json once `decide` has run (D12), else
      `pending`;
    - records the owner's after-window tasks in `owner_time` (30 min in all);
    - closes window.json and drafts `note-draft.md`.
  - **The canary** (for `--continue-after-incident`): a fresh host and §10.9.7's TTS check.
- **`nq-probe-data.json`** is written after `golden_b`, `known_bad`, `nq_gpu` and `nq_cpu`, in
  `probe_rules.nq_decision`'s documented shape. It holds:
  - the four judges, with their ids, states, repeats and no-CUDA (CPU), and the CPU large-v3's
    `under_load`;
  - the H, F and K items with word rows and `transcribe_s`;
  - `tts.rtf_a` and `rtf_b`.
  Without the kit, `nq_decision` gives R1: `cpu_int8`, provisional (D13).
- **New machine seams:** `shell` (§17.2), `env_check` (the real one is `run_envcheck`),
  `idle_interval_s`, `rest_s`, and `derived_audio`.
  - `derived_audio` is a hook told of each K file. The T0 machine writes the fake ASR's sidecar
    there; the real machine sets none.
  - `WindowRunner.kernel_status()` and `WindowRunner.options` are new too.

## Files
- `tools/gpu_window.py`: edited. New section "Window 1's steps", the `Machine` seams,
  `real_machine` wiring, `run --sysmem-fallback`, `RUN_PLANS`, and the docstring.
  `GuardedHost` now gives the settle the host's last reported reservation, keeping the peak
  as `vram_peak_mb` (errata 36).
- `engine/tests/test_gpu_window_w1.py`: new, 12 tests (9 functions; the K test runs once per
  kind).
- `docs/build/spec-errata/window1-steps.md`: 36 items.

## Tests (2026-12-10)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_gpu_window_w1.py`:
  **12 passed** (about 75 s; the whole plan end to end takes about 45 s of it).
- On the final code, with the related files,
  `pytest -q tests/test_gpu_window.py tests/test_gpu_window_baseline.py tests/test_probe_rules.py`:
  **196 passed**, and `pytest -q tests_gpu`: 3 passed, 2 `not_run` (no go-ahead).
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`:
  **2730 passed, 3 failed, 1 xfailed** in 24 min (run with `-p no:cacheprovider`). None of the
  failures is in this unit's files:
  - `test_hygiene::test_no_sister_app_names_outside_docs`: the known hits in other units' files
    (`setup/make_icon.py:311`, `ui/src/kit/fields.tsx:130`, `ui/src/state/booth.ts:6`,
    `ui/tests/chip.test.ts:27,58-60`). This unit's files are clean.
  - `test_launcher_source::test_quit_chain_steps`: stale since `launcher-selftest` (D19), as
    window-runner and window-baseline-kit recorded.
  - `test_arbiter::test_at_most_one_command_in_flight`: a timing flake. It counted 84 sends
    against 85 sections once. It passed alone 3 times out of 3, and its module passed 50 of 50.
    This unit doesn't touch the arbiter.
- The full run collected before this unit's last edits: the preflight's error handling, the
  missing-render record on a stop, the unload guard, the stream's first-line wait, and errata
  36's settle fix. On the final code:
  - `tests/test_gpu_window_w1.py` gave **12 passed** in 3 runs out of 3;
  - `tests/test_gpu_window.py` (window-runner's) gave **36 passed**;
  - the related files gave 196 passed (above).
- **A flake found and fixed.** Before errata 36, the end-to-end test failed twice in seven runs,
  both times the same way: `nq_gpu`'s settle reported `vram_not_returned` (a false wedge) after the step had unloaded
  its own models, depending on telemetry timing. The end-to-end test now checks the cause
  deterministically: the settle expects 0 MiB back, and the peak was at least 4,500 MiB.
- Also checked by hand: the four K files planted in two separate processes from one source have
  identical bytes.

How the tests stay safe:
- The real lease directory is guarded.
- `real_machine`, `spawn_keeper`, `real_shell`, `run_envcheck`, `gpu.real_readings` and
  `interop.run_powershell` raise in every test.
- The machine is the fake device, the scripted kernel log, a test lease directory, fake hosts
  (`VOXPOP_FAKE_SEC_PER_SEC=0.002`), a fixture shell and fake environment checks.
- No process the tests didn't start is touched.

**Acceptance: met.**
- **The w1 plan runs end to end on fake hosts.** All 10 steps `pass`, exit 0, and every step's
  record is checked: `step.json` (schema 1, state, times, lease and guard for the GPU steps, the
  settle) and its detail files. The full plan takes about 45 s.
- **The planted-defect generator gives the same bytes for the same input**, for each of the four
  kinds:
  - the same samples, bit for bit, from two calls;
  - the same FLAC bytes from an array and from a file, in two places.
  Each defect sits where §17.4 puts it. The end-to-end test re-plants every K item from its
  source and gets the same record.

## Decisions
See `docs/build/spec-errata/window1-steps.md`. The main ones:
- `PLANS` stays declared, and `RUN_PLANS` carries the bodies.
- Detail goes in per-step files, with short `measurements`.
- The preflight runs every check before it fails, and kit problems fall back to D13.
- `idle_baseline` holds the lease while it samples, with 120 samples and the stream falling back
  to queries.
- `gpu.idle_baseline` is written as its own settings row (D12).
- The capability seeds use key `capability/<item>`, and the safe-length seeds
  `safe_length/<item>`.
- The K generator's snapping, fades and crossfades are made exact.
- The fake judge's ids get the placement appended when they collide.
- The M0 judge pass is in `nq_cpu` (`judge-m0.json`).
- `cpu_threads` 16 is `not_run`.
- The note is drafted to `note-draft.md`.
- The settle's `host_mb` is the host's last reported reservation, so a step that unloads its
  own models isn't taken for a wedge (errata 36).

## Follow-ups from dependencies
- **window-runner** (for this unit):
  - each w1 step's body, and the plan's canary: **done**, through `RUN_PLANS` (errata 1);
  - `idle_baseline` into window.json plus D12's database write: **done**;
  - the preflight raising `StepFailed`: **done**;
  - `decisions` and `owner_time`: **done**;
  - capability and safe_length inside `golden_a`: **done**;
  - the guard's "store the baseline": **done** for the database row. The settings registry key
    is **left** for `db-settings` (below).
- **window-baseline-kit** (for this unit):
  - the §17.2 re-run in `preflight/machine-baseline.json`: **done**;
  - the kernel log check: **done**, from the run's kernel logger or the source itself rather
    than the baseline's `kernel.kmsg` entry;
  - `check_kit` with the confirmations carried over: **done**, with D13's fallback;
  - the idle baseline: **done**;
  - the §10.10.5 version record: **left** for its owner. The preflight's re-run now records the
    sysmem value when `run --sysmem-fallback` is given.
- **window-rules** (for this unit):
  - `nq-probe-data.json` with every listed field: **done**;
  - seeds through `golden_cells`, `smoke_seed` and `cut_piece`: **done**;
  - D12's copy of `nq-probe.json` into window.json: **done** in `wrap_up`;
  - `cell_metrics`, `golden_pairs` and `compare_renders`: **left for `w1-decide`**, since the
    metrics come after the window. Their inputs are in `judge-m0.json` and the FLACs.
- **tests-gpu**: the real-model `parity_smoke` as a window step: **done**.
- **pipeline-flow**: nothing for this unit.
- **Not this unit's:**
  - window-rules' items for `w1-decide`, `db-settings`, `skel-launcher`/`kit-buttons-fields` and
    `fake-device`;
  - window-runner's items for `window2-steps`, the launcher test and `fake-device`.

## Follow-ups
- **`db-settings`** (owner of `settings.py`): register `gpu.idle_baseline`. It should be
  read-only to the API, written only by the window tooling, and validated with
  `guard.parse_baseline`. Until then `get_settings` logs "unknown key" for the row this unit
  writes. Whoever wires the engine's `Guard` should give it a `baseline` callable that reads
  this row.
- **`gpu_worker` owner**:
  - pass the backend's `engine` telemetry block (`ChatterboxGenerated.engine`: `speech_tokens`,
    `hit_token_cap`, cfg applied, patch version) in `tts.generate`'s `done`. `render()` already
    records `engine`, `hit_token_cap` and `speech_tokens` from it; until then they are null.
  - Optionally, report the device memory after the CUDA context in `load`'s result, so
    `parity_smoke`'s "after the context" can be measured (null for now).
- **`w1-preflight-baseline`** (the first gpu unit):
  - run `--only preflight` with `--reply` (the standing permission) and `--sysmem-fallback` if
    known, then `--only idle_baseline`;
  - check `idle_baseline`'s `sources` (`stream` against `query`): this shows whether
    `nvidia-smi.exe -lms` flushes through interop;
  - note the real `envcheck --mode full` durations.
- **`w1-decide`**:
  - compute the golden metrics and tolerances from `judge-m0.json` (`cell_metrics`,
    `golden_tolerances`);
  - compute determinism from the FLACs (`A.<cell>`, `A_repeat.<cell>`, `B.<cell>`, via
    `golden_pairs` and `compare_renders`);
  - compute capability (articulation rate from the word rows; pitch and energy need librosa in
    `nq`) and safe length (`render_failures` on the safe renders);
  - then run `nq_probe.py decide --window last-w1`;
  - then run `gpu_window.py run --window last-w1 --only wrap_up` (later_ok), so D12's copy of the
    placement lands in window.json.
  - The H `label_checked` flag isn't in `kit.json` yet: record the owner's label check there, or
    pass labels through `nq-owner-labels.json`.
- **Arbiter owner**: `test_arbiter::test_at_most_one_command_in_flight` flaked once in the
  full run (84 sends against 85 sections). It passes alone; this looks like a race in the
  stub pool's counting.
- **`window2-steps`**: attach w2's bodies with `build_plan(PLANS["w2"], ...)` into `RUN_PLANS`.
  Leave `PLANS` declared: `test_gpu_window.py` checks the skeleton.
