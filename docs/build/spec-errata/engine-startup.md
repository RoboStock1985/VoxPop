# engine-startup: SPEC errata and decisions

1. **§4.5 step 7 vs §4.7: `stale_engine` or `engine_running`.** The step table says `stale_engine`; the
   error-code table says `engine_running`, and `lifecycle.StaleEngine.code` is `stale_engine`.
   Decision: the protocol table wins, since the launcher parses it. The engine prints `engine_running` for
   a stale engine after the sweep and for a held `engine.lock` (step 8). `StaleEngine.code` is unchanged.
2. **§4.7 `health_token` vs §5.3.2 `launch_token`.** `VP_READY` carries `health_token` (§4.7), but
   `GET /api/health` returns `launch_token` and no `health_token` (app-core, §6.5 draft). app-core's
   follow-up said to drop it from `VP_READY`; the existing main-cli test asserts it. Decision: keep it in
   `VP_READY` (43 characters, registered with the log redaction), leave `/api/health` alone, and keep it in
   `engine.parts["health_token"]`. The launcher unit decides which one it verifies.
3. **§4.5 steps 9-11: the library comes after the database, but the pre-migration backup goes in the
   library.** `Database()` migrates inside its constructor, so `VP_STARTING migrate` can't come before it.
   Decision: `migrate` is printed after the open, only when an older database was migrated
   (`db.migrated_from` > 0, never for a fresh one). When the library is only a stored setting (real mode,
   no `--library`, no env), the database is opened with no backups folder, so migrating an *older* database
   would fail with `db`. M0 has schema v1 only, so this can't happen yet. Follow-up for the first schema
   change: read the setting with a raw read-only query before the open.
4. **§4.3/§4.5 step 2: a stored library.** `config.default_paths` needs a library. When none of cli, env or
   default gives one (real mode), the engine resolves the other roots with a placeholder
   (`/mnt/c/Users/voxpop-pending/...`, never created) and re-resolves after the open with the stored
   `library_root_win` setting; none stored is `library`: "No library folder is set".
5. **§4.5 step 13: GPU checks.** `wire_gpu` needs ports (lease client, guard, admission, settle, notes) that
   no unit yet builds for the engine. Decision: M0's step 13 creates the lease directory (0700) and
   `nvidia0.lock`, records the result in `engine.parts["gpu_startup"]` (kernel log and version record are
   `not_run`), and a failed check pauses the lane with reason `<check>_failed`. No `gpu_stack` is built, so
   `GET /api/v1/gpu` shows the idle view. A follow-up unit wires `wire_gpu` and `procedure.at_start`.
6. **§4.5 step 14: scheduler.** Built with `start_paused=True` and no arbiter (so `start()` is not called),
   paused with `report.pause_reason` or `restart`, or `<check>_failed`. `Flow` is not built.
7. **§4.5 step 16: uvicorn.** `capture_signals` is replaced by a no-op and the engine installs its own
   handlers with `loop.add_signal_handler`, so a signal wakes the loop. `timeout_graceful_shutdown=5`.
8. **§4.5 step 2 logging order.** The credential WARNING is held until the file handler exists (step 4) so
   it reaches `engine.log` as well as stderr.
9. **§9.2 library refusal.** `config` refuses any fake library in a `/mnt/<d>/users/<u>/music` folder,
   which is wider than "equals the real library". Its error code is `library`, not `startup` (the
   code of `config.ConfigError`); §4.7's table lists "a root §4.3 refuses" under `library`. Kept.
10. **Shutdown.** `shutdown_engine` is minimal (database closed, pidfile removed, lock released,
    `VP_STOPPING closing`, `VP_EXIT`). The engine-shutdown unit replaces it with §4.6.
