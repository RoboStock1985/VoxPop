# engine-wiring: spec errata and decisions

All decided by Claude while the owner was away (owner to review).

1. **§9.10 step 2 vs §7.3: no "lease acquired" event.** T0 wants a work item's events in the order
   queued, lease acquired, take created, NQ checked, but §7.3's catalogue has no lease event.
   Decision: no new event type. An `interactive` item's own GPU section publishes
   `work_item.progress` (§7.3's payload, unchanged): while it waits for the lease,
   `{"state": "dispatched", "progress": null, "wait": {"reason": "waiting_lease", "holder":
   <GpuStatus lease holder>, "since", "eta_s": null}}`; when the lease is acquired, `wait: null`
   and `progress: 0.0`. That is T0's "lease acquired". The arbiter's lifecycle steps (a model's
   `load`, `voice.prepare`, `unload`) and the pool's teardowns have no per-item events; every lease
   change also marks the `gpu` snapshot changed (its `lease` object). M0 publishes no other
   `work_item.progress`, and any later one also means the item is inside its section.
2. **§7.3 `take` payload.** `Flow` published an internal `{"take_id", "nq_state", ...}`. The wiring
   publishes §7.3's `{"take": TakeView}` (with `take.segment_id`, which the bus routes on) and the
   line's `segments.delta`. `work_item` is `{"work_item": WorkItemView}` (its key is `state`, not
   `status`), only for `interactive` items (§7.4 "Volume").
3. **§7.4 "No publisher reads the database to build an event."** The views (WorkItemView,
   TakeView, SegmentDelta, WorkSummary, GpuStatus) are read from the database per change. M0 has
   only Booth lines (interactive, low volume), and `gpu`/`work.summary` are coalesced to one build
   per 250 ms tick. Follow-up for M1b: an in-memory path before chapter renders publish deltas.
4. **§7.3 `gpu` cadence.** A 250 ms publisher task sends `gpu` when the lane, the lease, a section,
   a notice or the hosts changed, and at least every 2 s while a host is alive, a command is in
   flight, the lane is busy or an earlier run's host is finishing (the stream's own 10 s tick
   covers idle). `work.summary` is sent when an item or the lane changed.
5. **§10.8.3 in fake mode.** A fake engine has no measured idle baseline, so the guard would say
   `not_measurable` and every first load would wait for the owner's one-off proceed: T0 couldn't
   run. Decision: a fake engine without a stored `gpu.idle_baseline` uses the fake card's own
   (`used_mb` 0, `util_p95_pct` 0, driver `fake`), so scripted `foreign_used_mb` or
   `windows_util_pct` still reads as another app. A real engine is unchanged (`not_measurable`
   until a GPU window measures it). The guard's sample interval is scaled by the fake time scale.
6. **The guard's lock and the event loop.** `arbiter.lease_status()` reads the guard's
   `lease_status_fields()`, which waits on the guard's lock, held for the ~4 s of a guard run in
   its worker thread. Building the GPU status (routes, `hello`, the `gpu` event) on the loop would
   freeze the loop for up to 4 s. Decision: the arbiter gets `wiring.GuardPort`, whose sharing
   field is the last known one (refreshed after each run and the start-up check).
7. **§10.10.5 the version record, §10.8.3 the baseline: `gpu.*` aren't settings keys.**
   `settings.get_settings` warns on every read for a stored key it doesn't list. Decision: the
   version record is computed at step 13 and compared with a stored `gpu.versions` when one exists
   (read raw), but not stored; `gpu.idle_baseline` is read raw on every guard run. Follow-up for
   the owner of `settings.py`: register `gpu.versions`, `gpu.idle_baseline` and `gpu.wedged_at` as
   internal read-only keys; then the wiring stores the record (`stored_setting` /
   `VERSIONS_SETTING`).
8. **§4.6 step 1 vs the arbiter's close.** At quit, `GpuArbiter.close()` ends requests not yet
   sent as `cancelled`, and the scheduler failed their items `cancelled_by_engine`: a Booth line
   queued behind the one in flight came back failed. Decision: while the scheduler is closing, an
   item whose command was never sent (`cancelled_at: queued`, or `GpuRefused("shutting_down")`)
   goes back to `queued` (`WorkStore.undispatch`, no attempt spent).
9. **§4.6 step 2 "CPU work finishes within 10 s".** `Scheduler.shutdown(timeout)` (the part's
   `shutdown()` engine-shutdown expected) stops dispatch and waits up to 10 s for running items,
   never cancelling them; the drain calls it before step 4 stops the hosts (0 s after stdin EOF),
   and `stop_services` calls it again. Items still queued in the arbiter aren't waited for.
10. **§10.5.6 `restart` and the owner's resume.** The scheduler only resumed a lane paused by the
    owner, so a lane paused for `restart` (work queued at start) stayed paused after the owner
    resumed the queue. Decision: the queue's resume also resumes a lane paused for `owner` or
    `restart`, through `procedure.resume()` (which runs an owed canary first). The procedure's
    pauses (breaker, failed canary, versions changed, lease problem, wedged previous run) still
    need the lane's own resume (`POST /api/v1/gpu/lane/resume`).
11. **`shutdown_mode` (routes-admin).** `session_ending` makes the drain stop waiting for commands
    in flight, as stdin EOF does (§4.6, §10.4.7); `graceful` is the normal drain.
12. **Admission budgets (§10.7.3).** `need_mb` is the registry's `vram_budget_mb` (no perf store in
    M0); `ram_peak_mb` is the default for 0 weight bytes (2 GiB) until the model manifest's
    weights are read; `own_mb` and the idle models come from the pool. Follow-up for the perf store
    unit (M1a/M4): measured peaks and the manifest's weights.
13. **Engine-shutdown's drain read `pool.wedged()`.** `HostPool.wedged` is a property, so with the
    real pool the drain raised after closing the stack ("The drain failed") and `VP_EXIT` lost
    `wedged`. Fixed to accept both (the test stand-in's method and the property).
14. **`last_user_action` (§10.9.4).** Nothing records the last state-changing UI request yet, so
    the procedure's `last_user_action` is None, which §10.9.4 reads as unattended. Follow-up for
    app-core or the UI unit: record it in the request middleware.
15. **Events before serving.** Hooks fired during start-up (the scheduler pausing recovered items)
    publish nothing: no stream can exist before `VP_READY`, and building views for a large queue
    would cost the 5 s start budget.
16. **`idle_unload_s`.** routes-state's PATCH doesn't reach the pool; the wiring follows the
    `settings` events and calls `pool.set_idle_unload_s`. `nq_placement` is read at start only.
17. **For slice-t0 (`test_slice.py`, not edited here).** On the wired engine the test now gets past
    step 1 (202) and fails in step 2: its `POST /api/v1/queue/resume` has no body, which answers
    400 (§6.9's body is `{}`), so the queue stays paused and no take comes. A patched copy run in
    the scratchpad (2026-12-10) passed all nine steps in 27 s with these test-side changes:
    - send `{}` to `/api/v1/queue/resume`;
    - the work-item event's key is `work_item.state`, not `status`;
    - the take event's verdict is `take.nq.verdict`, not `nq_state`;
    - the 202's WorkItemView has no `seed`: compare the take's seed with `work_items.seed`;
    - step 4's FLAC is at its `work:` path, `<home>/work/takes/<project>/<chapter>/<take>.flac`,
      not under the library;
    - step 9's lock file is `lease.LOCK_NAME` (`nvidia0.lock`), not `gpu.lock` (the probe
      skipped silently);
    - step 3: the take writer maps the fake host's device `fake` to the host's ready device
      (`cuda`; recipes accept only `cuda`, `cpu` or `cloud`), with precision `fake` and
      `fake: true`. §9.10 says device `fake`: slice-t0 and the take writer's owner to settle it.
    "Lease acquired" is item 1's `work_item.progress` (`wait` null).
18. **§4.5 step 13 and a failing start decision.** Step 13's failures pause the GPU lane and never
    fail the start. If `procedure.at_start` itself raises (for example on an `incidents` row it
    can't read), the engine still starts: the lane is paused (`owner`) with the canary owed, so the
    owner's resume runs a test line before any GPU work.
