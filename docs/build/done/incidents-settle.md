# Done: incidents-settle

**Built.** SPEC §10.9.5 (settle), §10.9.6 (the wedged GPU), §10.9.8 (sleep and resume) and §10.9.9 (incidents at engine start), in `engine/voxpop_engine/incidents.py` next to the incident procedure. Everything reaches the engine through ports, as the procedure does, so `arbiter-hosts` wires the real pool, arbiter and database.

## What was added
- **Settle (§10.9.5).**
  - **`VramSettle`** is the procedure's settle port, `async (subject) -> SettleResult`. The subject is an `Incident` or a `PlannedStop`.
    - It reads device memory every 0.5 s after the reap.
    - Flat means the last 4 readings lie within 16 MiB, at least 2 s after the reap. Once flat, `settled` needs half of `host_mb` back, or `host_mb` under 256.
    - Flat but not back runs the guard once. `shared` settles with `vram_unexplained`. Otherwise it keeps reading until 120 s, then gives `vram_not_returned` if flat or `vram_not_flat` if not.
    - Three failed readings in a row hold to 120 s, then `not_measurable`.
    - `on_result` gets every result, for the lease log. `scale` is the fake time scale.
  - **`DeviceHistory`** keeps the engine's device readings. `watch(device)` wraps the shared `DeviceMemory`. `before(at)` is the highest of the last 3 readings at or before `at`, which gives `before_mb`.
  - Also `is_flat`, `returned_enough` and the §10.12 constants.
  - The procedure's step 3 now records `Incident.host_mb` (the stopped hosts' VRAM, from a new `host_vram` provider) and `Incident.stopped`. `SettleResult.guard` holds the guard's verdict.
- **The wedged GPU (§10.9.6).**
  - **`WedgeMarker`** is the setting `gpu.wedged_at`, with `DbWedgeMarker` (the `settings` row) and `MemoryWedgeMarker`.
    - Every wedge sets it. A passing canary clears it. The procedure takes it as `wedged_at=`.
  - **`IncidentProcedure.wedge(kind, host=, pid=, detail=, settle=)`** wedges from outside an incident: a leftover in state `D` (§10.4.8) or a planned stop. It takes or releases no lease, and makes one notice.
- **Sleep and resume (§10.9.8).**
  - **`SleepWatch`**:
    - `suspend()` pauses the lane (`suspend`).
    - `resume(source)` runs the resume in a task (`vp-sleep-resume`). It comes from the launcher's event, or from the backstop: `check()` every 5 s via `start()`, which sees a jump of more than 30 s in wall clock minus monotonic.
    - The resume waits for the command in flight, bounded by its timeout. It then runs `proc.tear_down_hosts("sleep")`, then `require_canary("Checking the GPU after sleep")` and unpauses the lane.
  - **`IncidentProcedure.tear_down_hosts(reason)`**:
    - takes the lease unless held;
    - stops and reaps each host;
    - settles (`PlannedStop`);
    - releases the lease, or wedges with the lease kept.
  - **`owe_canary()`** owes the canary without starting it. `require_canary` now only owes it while the procedure is paused (a breaker or a failed canary).
  - A pause reason that was in force before the sleep, or set during it, survives the sleep.
- **At engine start (§10.9.9).**
  - **`start_check(now=, queued_work=, wedged_at=, versions_changed=, lease_problem=, rows=, notes_dir=)`** returns a `StartCheck`:
    - the pause reason, the first of `wedged_previous_run`, `lease_problem`, `versions_changed`, `restart`;
    - `canary_why`: `open_incident`, `wedged`, `versions_changed`;
    - the open incident ids;
    - the last hour's device-incident times. `host_died` counts per its note (`device_incident_of`).
  - **`start_rows(db, now)`** reads the rows it needs.
  - **`IncidentProcedure.at_start(check, rows)`**:
    - seeds the breakers;
    - adopts the open incidents, with notes reloaded, or else the row kept (`Incident.base_row`), so this run's canary ends them;
    - pauses the lane;
    - owes the canary. With no pause reason, the canary is pending for the next GPU work.

## Files
- `engine/voxpop_engine/incidents.py` (edited: the parts above; the procedure's existing behaviour is unchanged and its 24 tests pass)
- `engine/tests/test_incidents_settle.py` (new, 28 tests)
- `docs/build/spec-errata/incidents-settle.md`

## Acceptance: met
"A settle that never comes marks the GPU wedged with the lease kept, and resume runs the canary before any work."
- `test_a_settle_that_never_comes_wedges_the_gpu_and_the_next_start_runs_the_canary_first`:
  - The fake device of §9.6.2 is scripted with `settle: false`, a dead host's 7,600 MiB and the real `VramSettle`.
  - An idle CUDA host dies. The procedure takes the lease and reaps both hosts. The settle reaches `vram_not_returned` at 120 s (before 9,200, after 9,200, guard `clear`).
  - The lane is `wedged`. The lease is held and never released. A `settle_failed` record is made, and the `gpu_wedged` notice names the WSL apps. `gpu.wedged_at` is in the real `settings` table.
  - The next start: `start_check` says `wedged_previous_run` (with `restart`) and owes the canary (`wedged`). The lane is paused, and queued work waits.
  - The owner resumes. Trace: recovering, resume, canary waiting, canary run, `end_recovery`, then the queued work. The canary's host is fresh, and `gpu.wedged_at` is cleared.
- `test_suspend_stops_dispatch_and_resume_tears_down_then_runs_the_canary_first` (§10.11.2 test 13 on scripted ports):
  - Suspend pauses the lane, and work queued during the sleep waits.
  - The resume waits for the command in flight. Then it takes the lease, stops and reaps the host, settles and releases the lease.
  - Then come "Checking the GPU after sleep", the lane resume, the canary, `end_recovery`, then the work. B3 counts from the canary.
- **Also covered:**
  - the settle's flat window, the 2 s minimum and the half-back rule;
  - hosts under 256 MiB, and an unknown `before_mb`;
  - the guard's `shared` result (`vram_unexplained`);
  - late memory that still settles;
  - `vram_not_flat`;
  - three failed readings giving `not_measurable` at 120 s;
  - the fake device settling after its delay;
  - the marker in `settings`;
  - a leftover in state `D` wedging;
  - a planned teardown that doesn't settle, or whose host is stuck, keeping the lease;
  - the backstop's 30 s threshold, both as `check()` and as the 5 s task, plus lost and duplicate events;
  - an owner pause, and a breaker pause before or during the sleep, both surviving it;
  - a hung command left to the hang procedure;
  - an incident from the command in flight (one canary for both);
  - sleeping again mid-resume;
  - `start_check`'s order and window;
  - the last run's incidents tripping B1;
  - open incidents adopted and ended by this run's canary, with or without their note.

## Tests (2026-12-09)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_incidents_settle.py`: **28 passed** (about 6 s). With `tests/test_incidents.py`: 52 passed.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`: **2003 passed, 1 failed** (8 min 35 s, with other units' suites running at the same time).
  - The failure is `tests/test_hygiene.py`, which flags two untracked files from other units: `setup/make_icon.py:311` (icon-mark) and `ui/src/kit/fields.tsx:130` (kit-buttons-fields). `incidents-procedure` reported the same failure. My files pass it.
- pyflakes is clean on both files. mypy (`--platform linux --check-untyped-defs --follow-imports=silent`) is clean on both. Without `follow-imports=silent`, mypy reports errors in other units' modules only.
- Nothing touched the GPU, the real lease directory (the guard fixture checks), a model or a paid API.

## Decisions
They are all in `docs/build/spec-errata/incidents-settle.md`. The main ones:
- **Flat but not back, no other app:** the settle keeps reading to 120 s instead of failing at once. A slow driver no longer forces a WSL restart, and a true failure takes the full 120 s.
- **`host_mb` in an incident** is the sum over every host step 3 stops. When `before_mb` or `host_mb` is unknown, a flat card settles, and the canary and admission still check it.
- **`gpu.wedged_at`** is a raw `settings` row: the registry is another unit's file. It is cleared only by a passing canary, not by the next start reading it.
- **The sleep resume's teardown** runs under the lease and settles. A hung command at resume is left to the hang procedure, and the lane stays paused with the canary owed. A pause reason other than the sleep's survives the sleep. A suspend during a resume doesn't cancel it, so no lease leaks.
- **Start pause order:** `wedged_previous_run`, `lease_problem`, `versions_changed`, `restart`. An owed canary with no pause is pending for the next GPU work. The last run's open incidents are adopted and closed by this run's canary.

## Follow-ups
**From `incidents-procedure` (for this unit): all done**
- The settle port, with "before" readings from before detection: `VramSettle` and `DeviceHistory`.
- `_wedge` setting `gpu.wedged_at`, and the next start's `wedged_previous_run`: `WedgeMarker` and `start_check`.
- §10.9.8: tear down the hosts, then `require_canary("Checking the GPU after sleep")` (also `arbiter-lane`'s follow-up): `SleepWatch` and `tear_down_hosts`.
- §10.9.9: the canary owed at start, and the breakers seeded from the last hour's device-incident rows, with `host_died` read from `incident.json`: `start_check` and `at_start`.

**For `arbiter-hosts`**
- **The settle port:**
  - `history = DeviceHistory(clock=readings.clock)`, and one `history.watch(readings.device)` shared by admission and the settle.
  - `settle=VramSettle(<that device>, history=history, guard=lambda: guard.run(gd.TRIGGER_SETTLE, voxpop_mb=0), clock=readings.clock, scale=fake_device.time_scale(env), on_result=…)`.
  - `on_result` writes `result.as_record()` as the lease log's `settle` for the teardown section (§10.9.5).
- **The procedure's new arguments:** `host_vram=<the pool's reserved_mb + context_mb, §10.7.2>` and `wedged_at=DbWedgeMarker(db)`.
- **Planned stops** (a Tier 1 switch, an idle unload) settle through the same `VramSettle` with `PlannedStop(id, detected_at=<stop sent>, host_mb, hosts)`. A failure calls `proc.wedge("settle_failed", host=…, settle=result)`, and a host that won't die calls `proc.wedge("stuck_host", host=…)`.
- **The sweep's newly wedged leftovers** (`leftovers.poll()`): `proc.wedge("stuck_host", pid=…, detail={"state": "D", …})`.
- **Sleep:**
  - `SleepWatch(lane=arbiter, procedure=proc, in_flight=lambda: arbiter.in_flight, scale=…)`, with `start()` after the arbiter starts and `close()` at shutdown.
  - §10.11.2 test 13 end to end with fake hosts is yours.
- **At start, before `arbiter.start()`:**
  - `rows = start_rows(db, now)`;
  - `proc.at_start(start_check(now=now, queued_work=…, wedged_at=marker.get(), versions_changed=bool(ev.version_changes(prev, cur)), lease_problem=…, rows=rows, notes_dir=notes.dir), rows)`.

**For other units**
- **`routes-admin`:** `POST /api/v1/admin/power` calls `watch.suspend()` for `{"event": "suspend"}` and `watch.resume("launcher")` for `resume`, then answers 202.
- **`routes-gpu`:**
  - `lane/resume` stays `proc.resume()`, which runs the owed canary first, also after `wedged_previous_run`.
  - "Release the GPU lease anyway" (§6, outcome `released_by_owner`) isn't built here.
- **The owner of `settings.py`:** register `gpu.wedged_at` (like `gpu.versions` and `gpu.idle_baseline`) as an internal, read-only key, so `get_settings` stops logging "unknown key" while a wedge is recorded.

**Owner, to confirm**
- The settle keeps reading to 120 s after a flat-but-not-back reading that the guard doesn't explain.
- `gpu.wedged_at` is cleared only by a passing canary.
- The order of the start pause reasons.
- GPU window 1 should record real settle curves after a crash and after a sleep. They may move the 2 s minimum or the 50% share (§17).
