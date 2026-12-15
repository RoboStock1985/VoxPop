# Done: window-runner

Built the run framework of `tools/gpu_window.py`: SPEC §17.1, §9.7.3 and §17.8, with M0-PLAN D10,
D11 and G5. Everything was tested on fakes only. Nothing touched the GPU, the real lease, a model or
a paid API.

## What it does
- **The commands.**
  - `run --window <id>|last-w<n> [--plan w1|w2] [--from S | --only S] [--continue-after-incident]
    [--reply TEXT [--reply-at INSTANT]] [--library DIR] [--home DIR]`.
  - `report --window <id>|last-w<n> [--out FILE] [--force]`.
  - Stubs for `kit-check` and `machine-baseline`: they print "not built yet" and exit 2. Unit
    `window-baseline-kit` replaces them.
  - A hidden `_keep-lease` runs the wedge keeper.
- **Refusals before anything is built** (exit 2, nothing written, nothing touched):
  - fake mode (`--fake`, or any `VOXPOP_FAKE_*` variable);
  - a test lease directory (`VOXPOP_GPU_LEASE_DIR` set at all);
  - no flag, a flag that isn't a date, or a flag that isn't today's UTC date;
  - a flag that doesn't name the window (`wrong_window`: the window's date isn't the flag's);
  - a plan that doesn't match the window, and bad usage;
  - `window_stopped` and `no_canary` after a device incident;
  - `gate_not_passed`: a GPU step before the window's `preflight` has passed.
- **Start checks** (§9.7.3 items 2–4):
  - The app home's engine lock, held for the whole run.
  - For built GPU steps: the real lease within 60 s (purpose `gpu_window:<id>:start_check`),
    and the guard run while holding it. `clear` passes. With no usable baseline, D11's test
    applies: no foreign app, and Windows `memory.used` at most 4,096 MiB in each of 5 samples.
  - Refusals here: `engine_running`, `lease_problem`, `lease_busy`, `card_busy`.
- **Running.**
  - Steps run in plan order.
  - Each GPU step is one lease section, with purpose `gpu_window:<id>:<step>` cut to 40
    characters, on one open file description (OFD) that every host of the step shares.
  - `StepContext.host()` returns `WorkerClient`s (`GuardedHost`). The first GPU command of each
    host process runs the guard after `ready`, before the CUDA context.
  - At the end of a step its hosts are stopped gracefully, and VRAM settles
    (`incidents.VramSettle`) before the lease is released.
- **Stop rules.**
  - **A device incident** (a fatal CUDA error, or a host death in the section): an `i_<hex>`
    record, the step `fail`s, and later steps are `not_run` with the reason. The window stays
    stopped until `--continue-after-incident`, which runs the plan's canary first. A failed canary
    sets the incident to `paused_canary`; a passing one sets it to `recovered`.
  - **A wedge**: the step's OFD goes to a detached keeper that holds the lease for the owner's WSL
    restart. Exit 4.
  - **A hung host**: never killed. The lease is left held through the hung host's own reference.
    Exit 3.
  - **Other stops**: the guard finds the card not idle before a context, the lease stays busy for
    60 s at a step, a gate doesn't pass, or the run is interrupted.
- **The evidence tree** in `<library>/Lab/gpu-windows/<id>/`:
  - `window.json` (schema 1): the plan, the go-ahead with the owner's reply verbatim, machine
    facts, the idle baseline, step states, incidents, `stopped`, every run with its start checks,
    `continues`, `decisions` and `owner_time`.
  - `telemetry.jsonl`: Windows `nvidia-smi.exe` (from the `-lms` stream, with `age_s`), WSL
    memory, and the lease holder and waiters.
  - `kernel/`: the kernel log for the run.
  - Per step: `<step>/step.json` (schema 1: state, reason, times, lease wait, hold and kept,
    guard checks, measurements, outputs, errors, hosts, incident, settle), FLAC outputs, and
    `logs/hosts.log` and `logs/kernel.log`.
  - `StepContext.save_output` writes a 24-bit FLAC at the native rate and records any clipping.
- **Re-runs.**
  - Re-running a step moves its old folder to `<step>.aside-<k>`, which `window.json` records.
  - With neither `--from` nor `--only`, `run` resumes every step that hasn't ended.
  - A continuation window (`<date>-w<n>b`) records `continues`, runs its own gate again, and
    runs whatever the earlier parts didn't end.
  - D10: a CPU-only `later_ok` step (`known_bad`, `nq_cpu`, `judge`, `wrap_up`) runs on a later day
    under the go-ahead the window recorded.
  - `last-w<n>` names the newest window of plan `w<n>`.
- **`report`** drafts `docs/research/<YYYY-MM-DD>-gpu-window-<n>.md` for the window and the parts
  it continues. Its sections: summary, steps table, measurements, decisions (including
  `nq-probe.json` and `spikes/*.json` verdicts), incidents, owner time and evidence. It never
  overwrites a note: when one exists, the draft goes to `<window>/note-draft.md`, unless `--force`
  is given.
- **The plans.** `PLANS` holds w1 (§17.4, 10 steps) and w2 (§17.5, 8 steps): names, order, the GPU
  and `later_ok` flags, the gate, and estimates. The bodies are unbuilt: an unbuilt step ends
  `not_run` and touches nothing.
- **The API for the step units.**
  - `Step(body=...)`, which may be sync or async, and `Plan(canary=Step(...))`.
  - `StepContext`: `host()`, `measure()`, `save_output()`, `error()`, `guard_before_context()`,
    `note_device()`, `lease_fd`, `scratch`, `window` (a `WindowRecord`), `machine` and `runner`.
  - Outcomes: `StepFailed`, `StepNotMeasurable`, `StepNotRun`, `DeviceIncident`, `HostHung` and
    `WindowStop`. A normal return is `pass`.

## Files
- `tools/gpu_window.py` (new)
- `engine/tests/test_gpu_window.py` (new, 36 tests)
- `docs/build/spec-errata/window-runner.md` (17 items)

## Tests (2026-12-10)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_gpu_window.py`: **36 passed** (about 60 s).
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`: **2694 passed, 3 failed, 1 xfailed** in 21 min (run with `-p no:cacheprovider`, while another
  unit's full suite ran at the same time). None of the failures is in this unit's files:
  - `test_hygiene::test_no_sister_app_names_outside_docs`: the known hits, all in other units'
    files (`setup/make_icon.py:311`, `ui/src/kit/fields.tsx:130`, `ui/src/state/booth.ts:6`,
    `ui/tests/chip.test.ts:27,58-60`). This unit's files are clean.
  - `test_launcher_source::test_quit_chain_steps`: stale since `launcher-selftest` (09:52) switched
    the launcher's shutdown body to `mode` (D19). The test still expects `{ "reason", reason }`.
    It fails on its own too.
  - `test_fake_device::test_concurrent_processes_append_whole_lines`: the known timing flake
    (already recorded by 5 units). It failed again alone under load, then **passed on a rerun**.
  - The full run collected `test_gpu_window.py` before this unit's last edits. On the final code,
    `pytest -q tests/test_gpu_window.py tests/test_hygiene.py` gave 38 passed, and 1 failed: the
    known hygiene failure.

How the tests stay safe:
- The real lease directory is guarded (an audit hook; any touch fails the test).
- `real_machine`, `spawn_keeper`, `gpu.real_readings` and `interop.run_powershell` raise in every
  test.
- The fake machine uses the fake device, `FakeProcessScan`, `ScriptedKernelLog`, a test lease
  directory and fake `gpu_worker` hosts.
- The only process the tests kill is the fake host they left hung on purpose.
- Building the real machine was also checked once by hand, outside the tests. It opens nothing.

**Acceptance: met.**
- On fakes, `run` refuses each forbidden case. That covers the flag (missing, stale, not a date,
  another window's), fake mode (flag and variable), a test lease directory, a shared card (a fake
  guard with a baseline, and D11's two failures), a running engine and a busy lease.
- A fake plan on fake hosts writes the evidence tree: `window.json`, `telemetry.jsonl`,
  `kernel/`, and per step `step.json`, the FLAC and `logs/`. After the injected `cuda` fault,
  `after_gpu` and `after_cpu` are `not_run`, with "not reached: device incident i_… (cuda_error)
  …; the owner decides whether to continue after a canary".

## Decisions
See `docs/build/spec-errata/window-runner.md`. The main ones:
- The flag holds the date (E11).
- `nq_cpu` and `wrap_up` are also allowed on a later day.
- The purpose is cut to 40 characters.
- There is one section and one OFD per GPU step.
- Start checks plus a gate step.
- D11's test also applies when the baseline is stale.
- The baseline comes from `window.json`.
- The wedge keeper.
- A hung host's lease is left held through the host's own reference.
- Exit codes 0, 1, 2, 3, 4 and 130.
- `report` never overwrites a note.

## Follow-ups from dependencies
- **guard, "settings or window-runner: store the baseline": not done here.** `settings.py`
  isn't this unit's file. The window keeps the baseline in `window.json` (`idle_baseline`), and the
  guard reads it: this window's first, then the newest earlier window's. `Machine.baseline` is the
  hook for a database setting. Left for `window1-steps` (D12 writes the database) and a settings
  follow-up unit.
- **guard, the GPU-window items: left** for `window-baseline-kit` and the first gpu units. They
  are: record a real PowerShell scan as a fixture; see what `--query-compute-apps` lists; confirm
  the ComfyUI match; run the scan in parallel with the samples.
- **evidence-trail, "confirm that `nvidia-smi.exe -lms` flushes each line through interop": left**
  for the first gpu unit. The telemetry reads that stream. A stream that doesn't flush shows as a
  growing `age_s`, then `win: null` with `win_error`.
- **engine-shutdown and dev-scripts**: nothing for this unit.

## Follow-ups
- **window-baseline-kit**: replace the `kit-check` and `machine-baseline` stubs in `main()`.
- **window1-steps**:
  - Give each w1 step its `body` (`dataclasses.replace` on `PLANS["w1"]`), and add the plan's
    `canary` step.
  - `idle_baseline` writes `ctx.window.data["idle_baseline"] = guard.compute_baseline(...)` and
    saves it, plus D12's database write.
  - The preflight raises `StepFailed` when a check fails.
  - Decisions go into `window.json` `decisions`, and owner time into `owner_time`, for `report`.
  - `capability` and `safe_length` run inside `golden_a`.
- **window2-steps**:
  - For a GPU process not started through `ctx.host()` (spike scripts, or servers through the
    shim): call `ctx.guard_before_context(name)` first, and pass `ctx.lease_fd` (`pass_fds`,
    `VOXPOP_LEASE_FD`).
  - Raise `DeviceIncident("server_error", ...)` for a server that fails mid-request, and `HostHung`
    for one that won't exit.
  - Write `spikes/<engine>.json` with `verdict`; `report` reads it.
- **tests-gpu**: T2's flag rule is the same as `check_environment` here; it may import it.
- **Launcher test owner**: update `engine/tests/test_launcher_source.py::test_quit_chain_steps` to
  the `mode` shutdown body that `launcher-selftest` put in `launcher/VoxPop.cs` (D19).
- **fake-device owner**: make `test_concurrent_processes_append_whole_lines` deterministic (as
  `chatterbox-patches` already asked).
- **Not exercised by T0**: the wedge keeper's spawn. T0 refuses the real lease, so only its
  in-process `hold_lease` is tested.
