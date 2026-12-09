# Done: admission

Built `engine/voxpop_engine/admission.py`, which implements SPEC §10.7.1-§10.7.6:

- **Budgets** (§10.7.2, §10.7.4):
  - `host_vram_mb`: reserved + context, with 600 MiB until the context is measured.
  - `need_mb`: the registry guess or 1.10 × the measured peak, whichever is larger, rounded up in
    whole numbers. `with_margin` applies the 1.10.
  - `gen_increment_mb`: 1,024 MiB until learned. `generation_rise_mb` measures the rise.
  - `default_ram_peak_mb` and `ram_peak_mb`: 2 × the weights + 2,048 MiB, or the measured figure.
- **Readings:**
  - `SystemMemory`, with `ProcMemInfo` reading `MemAvailable` from `/proc/meminfo`.
  - `read_process_memory`: `VmHWM` and `VmRSS`.
  - `WindowsMemory`: the launcher's report. It is `not_measurable` when there is no report or the
    report is more than 30 s old.
- **Rules** (§10.7.3): `admit_load`, `admit_generate` and `admit_cpu_load` are pure functions.
  `Admission` runs them over live readings; it takes the fake device under `--fake` through
  `from_readings`, and each rule reads only what it needs. `rule_for(command, gpu=)` maps a command
  to its rule. `Headroom` can only be raised above 3,072 MiB of VRAM and 4,096 MiB of RAM.
- **`Decision`** carries:
  - `message`, `detail`, every `Shortfall` (VRAM first), and the readings it couldn't take;
  - `free_mb` and `need_mb`, plus the Windows check's state and reason;
  - `evict`: the least recently used idle models that cover the VRAM shortfall (`plan_eviction`);
  - `run_guard` and `guard_trigger` (`admission_shortfall`);
  - `lease_log()`: the §10.10.4 `admission` object.
- **`MemoryWait`:** the `waiting_memory` episode. It re-checks every 10 s, publishes one
  `memory_short` notice per episode, runs the guard at most once per episode, and provides
  `status()` for the GPU status.
- **§10.7.5:** `OomTracker` retries an item once, then fails it with the "Out of GPU memory: needs
  about x GB, y GB free" message (`oom_message`) and runs the guard (`second_oom`). Three items in
  a row pause the lane with reason `oom` and a `gpu_paused` notice. `oom_eviction` chooses which
  idle models to unload before the retry.
- **§10.7.6:** `possible_spill`; `SpillWatch`, which allows one notice per model per hour; and
  `memory_pressure`, which is true above 90%.
- **§10.7.4:** the OOM killer's order: `OOM_SCORE_ADJ`, `choom_argv` and `raise_oom_score_adj`
  (which only ever raises the value).

Files:
- `engine/voxpop_engine/admission.py`
- `engine/tests/test_admission.py` (48 tests)
- `docs/build/spec-errata/admission.md`

Tests (fakes only: scripted cards and RAM, `fake_device` over `device.json`; no GPU and no tools):
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_admission.py`: 48 passed.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`: 1345 passed.

Acceptance is met. The parametrised §10.7.3 tables cover each rule at the line and 1 MiB short:
- VRAM, with and without the load's own evictions;
- RAM and Windows;
- a missing or stale launcher report, which doesn't block;
- unreadable GPU and WSL readings.

Each case checks whether admission admits and the exact reason. A test over the fake device covers
admit, short and `smi_fail`.

Decisions: see `docs/build/spec-errata/admission.md`.

Follow-ups:
- **arbiter-core:**
  - Call admission after the lease and the guard.
  - On a refusal, release the lease, call `MemoryWait.refused`, unload `step.evict`, and run the
    guard when `step.run_guard`. Call `MemoryWait.end()` when admission passes or the owner
    cancels.
  - Pass `own_mb` (the sum of `host_vram_mb` over VoxPop's hosts) and `idle` (excluding the
    models the command uses or evicts).
  - On `oom`, use `OomTracker`. Call `on_outcome` for every other end of a work item and
    `on_resume` when the lane resumes.
  - Under `--fake`, pass `fake_device.scaled(RECHECK_S)` to `MemoryWait`.
- **routes-admin:** `POST /api/v1/admin/host` calls `WindowsMemory.report(win_free_ram_mb,
  win_total_ram_mb)`. A `ValueError` means 400.
- **Settings:** add `vram_headroom_mb` (default 3072, minimum 3072) and `ram_headroom_mb` (default
  4096, minimum 4096) to `settings.py`, then build `Headroom.from_settings(get_settings(db))`.
- **Perf store:**
  - Decide whether the RAM figures are kept per engine (§12.4) or per model (§10.7.4).
  - Feed `ram_peak_mb` from `VmHWM` after each load, and `VmRSS` 60 s later
    (`read_process_memory`).
  - Pass the `rtf` median and count, before adding the new figure, to `SpillWatch.check`.
- **fake-device:** an optional `mem_available_mb` in `device.json` would let the M0 fault tests
  script a RAM refusal end to end.
- **The nq worker:** call `raise_oom_score_adj(500)` at start-up. **ffmpeg wrappers:** use
  `choom_argv(argv, 700)`.
- **Incidents:** tag `memory_pressure` from the last device reading.
- **`gpu.vram_check`:** the sister app's check is superseded. Remove it once nothing imports it.
