# routes-admin errata

- **§6.6 AdminStatus "memory only" vs `views.work_summary` / `Scheduler.status()` (both query the DB).**
  Decision: `routes/admin.py` has a `QueueTracker` (id -> status of queued/waiting/dispatched/check_before_resend
  items), stored as `engine.parts["queue_tracker"]`, fed by `WorkStore.on_change` (`attach(store)` chains any existing
  callback). `left` = items in those statuses; `busy` = left > 0 or a leased section in flight. It is seeded by one DB
  read when the routes register (start-up), never per request.
- **`close_behaviour` has no in-memory source.** Decision: read once at register, then follow `settings` events by
  wrapping `engine.events.publish` (state.py's PATCH publishes them).
- **`work.paused_reason`** reads `Scheduler._pause_reason` (no public accessor); follow-up: add one.
- **tooltip:** built with `chip.compose` from memory-only `ChipInputs` (stopping, paused, lines waiting, work in flight)
  then `chip.admin_tooltip`. Richer rows (wedged, hung, lease...) need engine start-up to supply more inputs.
- **`/admin/power` without a `sleep_watch` part:** suspend pauses the scheduler with reason `sleep`; resume does nothing.
- **`/admin/shutdown`:** pauses the scheduler (`quit`), records `engine.parts["shutdown_mode"]` (`graceful` or
  `session_ending`) for the drain to read, calls `request_shutdown("launcher" | "session_ending")`. The drain itself
  (§10, §4) is lifecycle's job. `drain` comes from optional part `admin_drain`, else the arbiter's `in_flight`
  (bound_s null).
- **`/admin/queue` without a scheduler part:** 503 `unavailable` (via `engine.part`).
- **`/admin/unload`:** calls optional part `unload_idle` (sync or async); GpuStatus from part `gpu_status` or the empty view.
