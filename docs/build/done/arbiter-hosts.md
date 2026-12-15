# arbiter-hosts: done

## What it builds
**The GPU side wired together** (SPEC §10.5.4, §10.9.2, §10.9.8, §10.4.2), tested end to end on
real `gpu_worker --fake` / GPU `nq` fake hosts with a temporary lease directory.

- **`host_pool.wire_gpu(paths, lease=, guard=, admit=, settle=, items=, notes=, fake=, ...)`**
  returns a **`GpuStack`**: `pool`, `arbiter`, `procedure`, `canary`, `sleep`, `lease` (the
  engine's own OFD, `incidents.EngineLease`) and `hung` (the open `hung` records).
  - `stack.start()`: the dispatch loop and the sleep backstop. `stack.close()`: sleep watch,
    procedure task, arbiter, pool (quit teardowns), engine OFD; returns `VP_EXIT`'s
    `left_running`. `stack.gpu_status()`: the arbiter's status with the pool's `hosts`/`tier`
    and the procedure's `incidents`.
  - **Arbiter → pool:** `hosts=pool`, `on_hung=pool.mark_hung`. The incident hook runs
    `procedure.handle(detected_from(...))` with the failing section's lease still held, the
    request found by id (`arbiter.request()`), and the pool's pid, start ticks,
    `cuda_initialized`, engine key and last 500 stderr lines. Each section record goes to
    `procedure.on_section` (B3), then `pool.close_released_fds()`, then `on_section`.
  - **Pool → arbiter/procedure:** `wanted` = the arbiter's queue; `on_change` = `arbiter.poke`;
    an idle host's death or the owner's Stop it → `procedure.handle` (`in_section=False`, no
    duplicate of the arbiter's own hook); a planned stop that won't settle or a stuck host →
    `procedure.wedge`; teardown sections → `on_section`, and the arbiter adopts the lease
    directory's mtime after them (§10.8.1's handover test).
  - **Hung episodes (§10.4.2):** the pool's `on_hung` events set the lane `hung`
    (`arbiter.set_host_hung`): nothing is dispatched to any host until the episode ends. Each
    episode is a `hung` record; Keep waiting adds an `owner_action` step; the end finishes it
    (`recovered_by_itself`, `released_by_owner` or `wedged`) with the stacks in its stderr.
  - **Procedure:** stops and reaps through the pool (never taking the lease under the incident's
    hold), settles through the same `settle` port as the pool's planned stops, takes the lease
    through `EngineLease` when no section holds it, runs the canary as a `recovery` request in a
    fresh host (`ArbiterCanary(fresh=pool.ensure_fresh)`), and wedges the pool with the lane
    (`on_wedge=pool.set_wedged`).
  - **Sleep (§10.9.8):** `SleepWatch` pauses the lane on suspend; on resume it waits for the
    command in flight, tears the hosts down under the engine's own lease, settles, and runs the
    canary first.
- **`arbiter.py`:** `request(id)`, `own_lease_write()`, `set_host_hung()`/`hosts_hung`; an
  `ensure_ready` failure while the lane has stopped keeps the request's place; the canary's own
  command is a `canary` section; **§8.7.3's `voice_unknown` policy**: `GpuRequest.prepare`
  (validated by `check_request`), the `voice.prepare` as a lifecycle step, the generation sent
  once more as `<id>.r2` (a host refuses a req_id it has seen), a second `voice_unknown` →
  `internal`.
- **`host_pool.py`:** the 500-line stderr buffer per host process (`STDERR_KEEP`), Stop it's hold
  kept until the procedure's hook has returned, `HUNG_OUTCOMES`, `wire_gpu`, `GpuStack`, and the
  canary's working folder `<app home>/tmp/canary/`.
- **`incidents.py`:** `EngineLease` (the `LeasePort`), `IncidentProcedure(on_wedge=)`, and
  `canary_request` carrying the voice's `prepare` (`_canary_prepare`).

**Bugs found on real fake hosts and fixed:**
- Every canary failed: it wrote `canary.wav` under `<logs>/canary/`, and a host refuses an
  `out_wav` outside `<app home>/tmp/` (§8.7.4). The lane ended paused after every incident and
  every resume from sleep.
- A retried generation reused its `req_id`, which the host refuses (§1.2.3).

## Files
- `engine/tests/scenarios/test_arbiter_hosts.py` (owned): 7 tests.
- `engine/voxpop_engine/host_pool.py`, `engine/voxpop_engine/arbiter.py`,
  `engine/voxpop_engine/incidents.py` (edited, as allowed).
- `docs/build/spec-errata/arbiter-hosts.md`.

## Acceptance: met
- **The ledger never shows two processes in a section**
  (`test_the_ledger_never_shows_two_processes_in_a_section`): Chatterbox → `nq` load and a slowed
  transcription → a burst of four requests in every class queued behind it (back to Chatterbox).
  A /proc sampler never saw more than one host; the ledger replays clean, and every section of
  every process lies inside a lease section the engine held. Order: interactive, production by
  age, background. Two `switch` teardowns and the `quit` one settled; the only guard runs were the
  three `context` checks of fresh hosts (no false handovers).
- **A `cuda` fault walks the incident procedure**
  (`test_a_cuda_fault_walks_the_incident_procedure_through_the_pool`): steps
  `admission_stopped`, `host_reaped`, `settle`, `requeued`, `breaker`, `backoff`, `canary`,
  `resumed`, in order. The reap and the settle ran under the failing `tts.generate` section's
  lease; the back-off had no section held, no live host and the lane `recovering` with
  `canary_pending`; work submitted then waited. The canary ran first in its own `canary` section
  in a fresh host, then the interactive request, then the requeued item; the work item was
  requeued with `infra_incidents = 1`; the note was finalised `recovered` with `canary.flac`.
- **§10.11.2 test 13**
  (`test_13_suspend_stops_dispatch_and_resume_tears_down_then_runs_the_canary_first`): suspend
  paused the lane (`suspend`) while the command in flight finished; nothing else was dispatched.
  Resume tore the host down under the engine's own OFD (purpose `teardown`), settled
  (`stop.sleep`), and ran the canary in a fresh host before the queued command.
- **§10.11.2 test 14**
  (`test_14_cancel_ends_a_lease_wait_within_1_1_s_and_a_section_only_after_cancelled`): with
  another app holding the lease, a cancel ended the wait within 1.1 s and the waiter note was
  deleted; a cancel inside a section kept the lease held until the host's `cancelled`, then
  released it.
- Also: a hung command (a 5 s `hang` past the 3 s timeout) made the lane `hung` with nothing
  dispatched, the host got only SIGUSR1, and its late answer ended the `hung` record
  `recovered_by_itself`. And `voice_unknown` → prepare → retry (`v1`, `v1.r2`), a second
  `voice_unknown` → `internal`, no `prepare` → the error stands, and the canary in a fresh host
  prepared the trigger's voice the same way.

## Tests (2026-12-10)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/scenarios/test_arbiter_hosts.py`:
  **7 passed** in 55 s.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`:
  **2263 passed, 1 failed** in 891 s.
  - **The one failure is in other units' files**, as earlier units reported:
    `test_hygiene.py::test_no_sister_app_names_outside_docs` flags `setup/make_icon.py:311` and
    `ui/src/kit/fields.tsx:130`. This unit's files pass the scan.
  - Two small edits came after that run: the handover mtime is also adopted after an idle unload's
    withdrawn wait, and a docstring. The affected files were run again on the final code
    (the scenario file, `test_host_pool`, `test_arbiter`, `test_arbiter_lane`, `test_incidents`,
    `test_incidents_settle`, `test_hygiene`): **178 passed**, plus the same hygiene failure.
- pyflakes: clean, apart from the `_real_lease_guard` import (an autouse fixture). mypy
  (`--platform linux --check-untyped-defs`): no errors in the three modules or the test file.
- Fakes only: no model, real lease, GPU or paid API was touched. No host process was left
  running (an autouse /proc check enforces it).

## Decisions
All are in `docs/build/spec-errata/arbiter-hosts.md`. The main ones:
- The wiring lives in `host_pool.wire_gpu`/`GpuStack`.
- The failing section's lease covers §10.9.2 steps 1-6; the engine's own OFD (`EngineLease`) is
  used when no section holds it (an idle host's death, the sleep resume).
- A hung host the pool sees stops all GPU dispatch and shows `hung` (§10.4.2 step 1).
- The `hung` record's outcomes; Stop it's hold lasts until the procedure's hook returns.
- §8.7.3's voice policy in the arbiter, with `GpuRequest.prepare` and the `<id>.r2` retry id.
- A lifecycle `load` that hits `oom` isn't retried.
- The canary's working folder is `<app home>/tmp/canary/`.

## Follow-ups from dependencies
- **host-pool → arbiter-hosts.**
  - **Done:** the pool's construction and every hook; the arbiter with `on_hung=pool.mark_hung`
    and the incident detail; `close_released_fds()` after each section; the procedure with
    `hosts=pool` and `host_vram`; `set_wedged` on every wedge; `ArbiterCanary(fresh=
    pool.ensure_fresh)`; the handover mtime after pool sections; `hung` on the lane during a hung
    teardown; `voice_unknown`'s prepare-and-retry; the 500 stderr lines.
  - **Partly:** a `PoolError` from `ensure_ready` keeps the request queued only when the lane has
    stopped (wedged, hung, paused, closing); other failures still end it `host_unavailable`.
  - **Left:** the lifecycle `load`'s LRU `evict`, for engine-startup's admission work (below).
- **incidents-procedure → arbiter-hosts.**
  - **Done:** the hook with `detected_from`; `on_section` chained; `lease=EngineLease`;
    `hosts=pool`; the canary port; `card=arbiter.card_record`; `lease_status`; fake `scale` and
    `fake`; the idle-death route without duplicates; the canary's voice prepared in a fresh host;
    the `canary` section.
  - **Passed through for engine-startup:** `rows=DbIncidentRows(db)`, `device`, `versions`,
    `last_user_action`, `nq_audio`, `wsl_apps`, `quarantined_items` (all `wire_gpu` arguments).
- **incidents-settle → arbiter-hosts.**
  - **Done:** `host_vram`; planned stops through the same port (the pool's); the sleep watch
    built, started and closed with the stack; test 13 end to end.
  - **Left for engine-startup:** building `VramSettle` (with `DeviceHistory` and the guard) and
    `DbWedgeMarker(db)`; the sweep's newly wedged leftovers →
    `stack.procedure.wedge(inc.STUCK_HOST, pid=..., detail=...)`; `proc.at_start(...)` before
    `stack.start()`.
- **arbiter-core → arbiter-hosts.**
  - **Done:** the real pool; `on_incident` → §10.9.2 with the canary as `recovery`; `on_hung` →
    SIGUSR1, evidence and the notice (Stop it ends the send `exit`); `poke()` on host changes;
    `Timers.scaled(time_scale)` under fake.
  - **Decided:** a `load` that hits `oom` isn't retried.
  - **Left for engine-startup:** `RuleAdmission` with real budgets (registry guess and perf
    store, `own_mb`, `idle` without the command's model); the LRU `evict`; the guard built with
    `busy=lambda: stack.arbiter.busy()`.
- **arbiter-lane → arbiter-hosts:** the note's `card` is `arbiter.card_record`: done.
- **worker-client → the dispatcher:** `voice_unknown`'s prepare-and-retry: done.

## Follow-ups
- **engine-startup:**
  - `stack = wire_gpu(paths, lease=, guard=, admit=RuleAdmission(...), settle=VramSettle(...),
    items=<the database's WorkItems>, notes=IncidentNotes(...), fake=, rows=DbIncidentRows(db),
    wedged_at=DbWedgeMarker(db), leftovers=<the sweep's finishing pids>, decisions=, costs=,
    last_user_action=, device=, versions=, nq_audio=, wsl_apps=, quarantined_items=,
    on_lane/on_lease_event/on_section/on_notice=<the event stream and lease log>)`.
  - Build the guard with `busy=lambda: stack.arbiter.busy()`; it is passed in before the stack
    exists.
  - Run `stack.procedure.at_start(start_check(...), start_rows(db, now))` before `stack.start()`.
  - At quit: `left = await stack.close()` gives `VP_EXIT`'s `left_running`.
- **scheduler-items:**
  - Give every voiced `tts.generate` its `prepare` (`voice.prepare` with the voice's derived
    reference). Without it, the first generation in each fresh host fails `voice_unknown`, and so
    does the canary.
  - A result whose `outcome.incident` is true is the procedure's: don't fail the item.
  - A retried generation's events carry `req_id` `<id>.r2`.
- **routes-gpu:**
  - `GET /api/v1/gpu` → `stack.gpu_status(lease_state=..., device=...)`.
  - Host decisions → `stack.pool.keep_waiting(host)` / `await stack.pool.stop_hung(host)`.
  - `lane/resume` → `stack.procedure.resume()`.
- **routes-admin:** power events → `stack.sleep.suspend()` / `stack.sleep.resume("launcher")`.
- **The next unit that may edit `tests/test_arbiter.py` (or the owner):** the §10.7.5 `oom`
  retry re-sends the same `req_id`, which real hosts refuse. Move it to `_retry_id` and update
  `test_oom_is_retried_once_then_fails_and_three_in_a_row_pause` (errata).
- **icon-mark and kit-buttons-fields, or the owner:** reword `setup/make_icon.py:311` and
  `ui/src/kit/fields.tsx:130`. Until then `test_hygiene` fails.
- **Owner, to confirm:**
  - A hung host stops all GPU dispatch, as §10.4.2 step 1 reads.
  - The `hung` record ends `recovered_by_itself` when the host exits by itself, and
    `released_by_owner` after Stop it.
  - The voice retry's `<id>.r2` req_id.
  - A `load` that hits `oom` isn't retried.
  - The canary works in `<app home>/tmp/canary/`.
