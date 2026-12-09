# Done: guard

Built the foreign-GPU guard (SPEC §10.8.1–§10.8.5, §10.8.7) and the other-apps table, on the §10.11.1 seams. Everything reads only; nothing signals a process or connects to a port.

- **`engine/voxpop_engine/foreign_apps.py`:** §10.8.5's 8 rows, in order, with first-match-wins.
  - Each row has its side, residency (`process` or `memory`), hint, corroborating ports and matcher.
  - Also: the `unknown` row, the sister-app helpers (`is_sister_process`, `is_sister_worker`), `SHARING_FIELD` and the two notice texts.
  - `match_windows` lets a venv's interpreter child inherit its launcher's app.
  - This is the one module that names the sister app; it has a hygiene exception.
- **`engine/voxpop_engine/guard.py`:**
  - **`ProcessScan` (a Protocol), real version `ProcScan`.** It reads `/proc/*/cmdline`, `/proc/net/tcp` and `tcp6`, and `/proc/<pid>/fd` through `os.stat` for the lease identity. Windows processes and listeners come from one `interop.run_powershell` call.
  - **`FakeProcessScan`:** serves fixture tables, or the fake device's `foreign_procs` through `scan_for(..., fake=True)`, and never runs PowerShell.
  - **The baseline:** `parse_baseline` checks validity and staleness (`stale` flag or a driver change); `compute_baseline` gives the median and the nearest-rank p95 from at least 60 samples.
  - **The verdict:** `find_apps` gives the evidence (`process`, `listener`, `compute_app`), and `judge` is §10.8.4's verdict as a pure function: 1,536 MiB, more than 10 points, and `unknown`.
  - **`sister_sharing`:** gives the five §10.8.7 states.
  - **`Guard.run(trigger, previous_holder=, voxpop_mb=)`:**
    - Takes 5 samples 1 s apart on the injected `Clock`, plus the compute apps and the scans.
    - Any failure, or no valid baseline, gives `not_measurable` with `unknown` and the reason.
    - After a handover from the lease-sharing sister app, it reuses the last verdict for 60 s, if WSL memory stays within 512 MiB and the WSL matches haven't changed.
  - **`Guard.check_sharing()`** is for engine start. The notices go through `on_notice`.
  - **`GuardResult`:** `as_status()` gives §10.5.6's `guard` object (plus `reason`) and `to_record()` the record for logs and incidents.
  - **`handover_is_foreign`** and **`lease_dir_mtime_ns`** cover §10.8.1's foreign-handover rule.

**Files**
- `engine/voxpop_engine/guard.py` and `engine/voxpop_engine/foreign_apps.py`.
- `engine/tests/test_guard.py`: 123 tests. An autouse guard refuses any real PowerShell or nvidia-smi start; the only real `/proc` reads are of the test process itself.
- `engine/tests/fixtures/guard/`:
  - `tables.json`: process tables, the sister app and ChapterStream included.
  - `scenarios.json`: 40 scripted runs with the expected verdicts.
  - `powershell.json`, `proc_net_tcp.txt` and `proc_net_tcp6.txt`.
- `engine/tests/test_hygiene.py`: reasoned exceptions for `foreign_apps.py`, `tables.json` and `scenarios.json`.

**Tests (2026-12-09)**
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_guard.py tests/test_hygiene.py`: 126 passed.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`: 1297 passed, twice (the second run on the final code).

**Acceptance: met.** The fixture tables and scripted samples give:
- `clear`, including at exactly 1,536 MiB and at exactly +10 points;
- `shared` naming each of the 8 apps, `unknown` for unexplained memory or activity, and several apps in table order;
- `not_measurable` for: no baseline, a stale or malformed baseline, a failed sample, compute-apps query or versions query, a failed WSL or Windows scan, and samples that were all VoxPop's own.

**Decisions:** see `docs/build/spec-errata/guard.md`. The main ones:
- **ComfyUI:** the SPEC's pattern misses the owner's launch (`venv\Scripts\python.exe main.py` inside `C:\repos\ComfyUI`). The row now also matches `main.py` run from a `ComfyUI` folder, and a venv child inherits its launcher's app. The PowerShell query adds `ParentProcessId` and `ExecutablePath`.
- **Reuse:** extended to a `shared` verdict that names only the lease-sharing sister app. Otherwise §10.8.1's reuse could never apply.
- **The verdict:** activity with no app found also lists `unknown`. `foreign_mb` is rounded before it is compared. A listener alone never names an app.
- **Compute apps:** a compute-app listing is evidence only; one that matches no app is recorded but doesn't change the verdict.
- **The baseline:** read through an injected callable on every run, because `settings.py` has no `gpu.idle_baseline` key.
- **A sister engine** with neither a worker nor a lease fd counts as `not_running`.

**Follow-ups**
- **settings or window-runner:** store the baseline. Add an engine-written key (for example `gpu_idle_baseline`, which PATCH can't change) holding `guard.compute_baseline(...)`. The version record (§10.10.5) sets `"stale": true` on a driver change.
- **arbiter-core and arbiter-lane:**
  - Build `Guard(readings, guard.scan_for(app_home, fake=..., lease_identity=...), baseline=..., lease_identity=..., busy=..., on_notice=...)`.
  - Run it in a thread while holding the lease (`guard_check`), and pass `previous_holder` and `voxpop_mb`.
  - Use `handover_is_foreign` with the lease directory's mtime taken after VoxPop's own writes.
  - Apply §10.8.6's actions, with `guard.RECHECK_S`.
  - Put `lease_status_fields()` in the lease status, pause the lane on `mismatch`, and call `check_sharing()` at start.
- **views and routes-gpu:** the guard status object gains `reason`. Pass `settings["gpu_guard_decisions"]` to `as_status(remembered=...)`.
- **Engine start-up:** call `interop.set_tool_env(...)`, so the PowerShell scan carries the identity marks.
- **fake-device (optional):** add a `device.json` field to script scan failures. Note that the guard recognises apps by command line, so `foreign_procs` need realistic command lines.
- **GPU window or machine baseline:**
  - Record a real PowerShell scan as a fixture, and confirm PS 5.1's JSON shapes, the UTF-8 output and the timing.
  - Check what `nvidia-smi.exe --query-compute-apps` lists for WSL and for ComfyUI's venv child.
  - Confirm the ComfyUI match against the real running app.
  - Consider running the PowerShell scan in parallel with the samples: a run now takes about 5–8 s.
