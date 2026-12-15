# engine-wiring: done

**Built** (SPEC §4.5 steps 13-14, §4.6, §6.9, §7.2-§7.3, §8.13, §10.3.3/§10.3.5, §10.6.1, §9.10 steps 1-2)

- **`wiring.build(...)`** runs at start-up step 13, outside the event loop, and starts nothing (no
  host, no CUDA context, no thread, no task):
  - the lease client and its checks 1-3 (a failure pauses the lane `lease_problem`), and whether
    the sister app shares the lock file;
  - the readings (fake under `--fake`), one `DeviceHistory` shared by admission, the settle, the
    guard and the evidence trail, plus the last good reading for the statuses;
  - the evidence trail (`evidence_for`: kernel log, rolling record, lease log, incident notes)
    with a `NoticeBoard` on the event bus; the version record, compared with a stored one;
  - the guard (`GuardPort`, see errata 6) with a fake card's idle baseline in fake mode, and
    admission (`RuleAdmission` with registry budgets, the pool's own VRAM and idle models);
  - `host_pool.wire_gpu` with every hook: lease, guard, admit, settle (`VramSettle`), items (the
    `WorkStore`), notes, rows, wedge marker, decisions, lane/lease/section/notice hooks, device,
    versions, apps, quarantined count, the sweep's finishing leftovers, idle unload;
  - the `Flow` over the pool and its scheduler (`build_scheduler` with the store, paused at start
    with the queue's reason, `resume_lane=procedure.resume`).
- **`GpuWiring.start()`** on the serving loop before `VP_READY`: the trail's threads (and the
  kernel log's check), `procedure.at_start(start_check(...), start_rows(...))` (§10.9.9; if it
  fails, the lane starts paused with the canary owed, and the engine still starts), the stack,
  the sweep's already-wedged leftovers, the scheduler, the 250 ms publisher and the leftovers'
  1 s poll. **`shutdown()`** (via `stop_services`) ends those tasks and the trail.
- **`engine.parts`**: `flow`, `scheduler`, `gpu_stack`, `gpu_status`, `unload_idle`, `arbiter`,
  `sleep_watch`, `windows_memory`, `guard`, `admin_gpu`, `admin_alerts`, `notice_board`,
  `gpu_device`, `kernel_log`, `gpu_wiring` (plus the existing ones). `shutdown_mode` is read by
  the drain.
- **Events** (errata 1-4): `work_item` (interactive items), `segments.delta` on `booth` (or the
  chapter's topic) for every item or take change of a line, `take` as `{"take": TakeView}`,
  `work_item.progress` for an interactive item's lease wait and **lease acquired**, `gpu` and
  `work.summary` coalesced (and `gpu` every 2 s while busy), notices and alerts through the board.
- **Shutdown** (§4.6): the drain now gives running work its bounded finish
  (`Scheduler.shutdown`, 10 s, 0 after stdin EOF or `session_ending`) before step 4 closes the
  stack; items never sent go back to `queued`; the drain's `pool.wedged()` bug is fixed.
- **Also**: `HostPool.unload_idle()` (§6's unload now), `Scheduler.pause_reason`, the owner's
  queue resume clears a `restart` lane pause, `idle_unload_s` changes reach the pool, `GET
  /api/v1/gpu` shows the device reading, the kernel log state and fake hosts.

**Files**
- `engine/voxpop_engine/wiring.py` (new), `engine/tests/test_wiring.py` (new, 19 tests: 18
  in-process, 1 live fake engine on 8693).
- `engine/voxpop_engine/__main__.py`: steps 13-14 build the wiring and pass its parts; `serve`
  starts it; `Drain.finish_work`, `session_ending`, the `wedged` property; docstring.
- `engine/voxpop_engine/scheduler.py`: `pause_reason`/`resume_lane`, `pause_reason` property,
  `resume` for `owner`/`restart`, `shutdown(timeout)`, `WorkStore.undispatch` at quit.
- `engine/voxpop_engine/host_pool.py`: `HostPool.unload_idle()`.
- `engine/voxpop_engine/routes/gpu.py`: `gpu_view` uses the `gpu_device` and `kernel_log` parts
  and marks hosts fake.
- `engine/voxpop_engine/routes/admin.py`: reads `Scheduler.pause_reason`.
- `engine/tests/test_shutdown.py`: `test_a_closed_stdout_does_not_stop_the_shutdown` spun forever
  on `readline()` at EOF when its engine ended before `VP_READY` (seen when another unit's engine
  held port 8691); it now fails with a message.
- `docs/build/spec-errata/engine-wiring.md`.

**Tests (2026-12-10)**
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  tests/test_wiring.py tests/test_startup.py tests/test_shutdown.py`: **60 passed** in 153 s, on the
  final code.
- Related suites (scheduler, routes gpu/admin/booth/state, main, events ×3, pipeline, host pool):
  211 passed.
- Full suite `... py.sh -m pytest -q` (24 min 39 s): **2762 passed, 4 failed**:
  - the two known failures, `test_hygiene::test_no_sister_app_names_outside_docs` and
    `test_launcher_source::test_quit_chain_steps` (another unit is fixing them);
  - `tests/scenarios/test_slice.py`, expected: see below;
  - `test_gpu_window_w1.py::test_the_run_plans_attach_every_w1_body_and_a_canary`, not this
    unit's: it asserts that window 2's run plan has no step bodies, while the `window2-steps` unit,
    running at the same time, is adding them (`tools/gpu_window.py` changed at 13:39 today).
  - The fake-device timing flake didn't occur.
  - The full suite ran before three small edits (the `at_start` fallback, an unused import, the
    `gpu_checks` placeholder wording) and the start test; the trio above ran after them.
- `tests/scenarios/test_slice.py`: past step 1 (the 202); it now fails in step 2 instead of
  XFAIL, because its body-less `POST /queue/resume` answers 400 and the queue stays paused. A
  patched copy (errata 17) passed all nine steps in 27 s. Finishing it is slice-t0's.

**Acceptance: met.** On a live fake engine `POST /api/v1/booth/segments` answers 202; the line
goes queue → arbiter (lease, guard, admission) → fake Chatterbox host (load, generate) → take →
CPU NQ check → verdict; `work_item`, `work_item.progress` (lease acquired), `take`,
`segments.delta` (booth and `segment:<id>`), `gpu` and `work.summary` reach SSE in §9.10's order;
SIGTERM drains, tears the host down under the lease, exits 0 with nothing left and the lease free.

**Decisions:** `docs/build/spec-errata/engine-wiring.md` (18 items).

## Follow-ups from dependencies
- **engine-startup → GPU-stack unit:** done: `wire_gpu`, `procedure.at_start`, kernel-log and
  version-record checks, the sweep's leftovers, the `gpu_status`/`unload_idle`/`windows_memory`/
  `sleep_watch` parts, a `Flow` over the pool. Partly: the version record is compared but not
  stored (settings owner, below).
- **engine-shutdown:** done: `gpu_stack` in parts, a live end-to-end quit with a host, the
  scheduler's 10 s finish. Left: `GpuStack.close(abandon_inflight=True)` to replace the drain's
  duplicate (engine-shutdown's suggestion; optional).
- **routes-booth / pipeline-flow / routes-events:** done: `flow` and `scheduler` in parts, the
  queue paused at start, `take`/`work_item` mapped to SSE, `segments.delta` for take and verdict
  changes.
- **events-stream:** done: `gpu` at least every 2 s while busy; delta and take shapes. Left: the
  UI's topic resend after `hello` (UI), the M1b `booth` check for chapter takes (M1b).
- **host-pool / arbiter-hosts:** done: every `wire_gpu` argument but two, the guard's `busy`,
  `at_start` before `start`, `stack.close()` at quit, `set_idle_unload_s` on settings changes,
  `cpu_nq()` for the CPU check, `RuleAdmission` with registry budgets. Left: `last_user_action`
  and `nq_audio` (below); the lifecycle load's LRU `evict` (arbiter owner);
  `residency_probe_passed` in the settings PATCH (routes-state owner).
- **routes-gpu:** done: `gpu_stack`, `guard`, `unload_idle` parts, `kernel_log`, the device,
  `gpu` events after changes. Left: `hosts_info`'s `env_key`/`bound_s` and the real `nq` host
  state (routes-gpu owner).
- **routes-admin:** done: `scheduler`, `arbiter`, `windows_memory`, `sleep_watch`, `gpu_status`,
  `unload_idle`, `admin_gpu`, `admin_alerts`, `shutdown_mode` (`session_ending` cuts the drain),
  a public pause reason. Left: `admin_eta`.
- **incidents-procedure / incident-notes / incidents-settle / evidence-trail:** done: the board on
  the bus with `ui_clients`, `evidence_for(..., notices=board)` started and stopped, admin alerts,
  `VramSettle` over the shared history with the guard, `DbWedgeMarker`, `DbIncidentRows`, the
  leftovers' wedge, `lease_log.section` per section (arbiter and pool records),
  `check_wait`/`end_wait` from the lease events. Left: storing `gpu.versions` (settings owner).
- **sweep:** done: leftovers to the GPU lane (Tier 1 slot via the pool), polled every second,
  a newly wedged one wedges the lane, `status_texts` through the pool's status.

## Follow-ups
- **slice-t0:** the test-side changes in errata 17 (resume body `{}`, `work_item.state`,
  `take.nq.verdict`, the seed from `work_items`, the FLAC's `work:` path, `nvidia0.lock`), and
  §9.10 step 3's device `fake` vs the take writer's `cuda` (with the take writer's owner).
- **The owner of `settings.py`:** register `gpu.versions`, `gpu.idle_baseline` and
  `gpu.wedged_at` as internal read-only keys; then store the version record at start
  (`wiring.VERSIONS_SETTING`) and mark the baseline stale on a driver change (§10.10.5).
- **app-core or the UI unit:** record `last_user_action` (§10.9.4) in the request middleware and
  pass it to `wire_gpu` (today None, read as unattended).
- **M1b:** an in-memory path for chapter renders' deltas and summaries (§7.4 "Volume"); the
  wiring already publishes `chapter:<id>` deltas from the database.
- **Perf-store unit (M1a/M4):** measured peaks and the manifest's weight bytes for admission.
- **routes-state owner:** `nq_placement` is read at start only; a change needs a restart (or a
  Flow rebuild).
- **window2-steps:** `test_gpu_window_w1.py::test_the_run_plans_attach_every_w1_body_and_a_canary`
  still asserts `RUN_PLANS["w2"] is PLANS["w2"]`, which window 2's step bodies now break.
- **Owner, in the first GPU window:** the real-mode path (real readings, the guard's scans, the
  `nvidia-smi.exe` record stream, step 13's version queries) is wired but never ran here; check
  it, and check step 13's `nvidia-smi` calls against the 5 s start budget.
