# routes-admin: done

Built `engine/voxpop_engine/routes/admin.py` (all seven launcher routes of §6.6, `QueueTracker`, `admin_status`)
and `engine/tests/test_routes_admin.py` (16 tests). `app.py` was not changed (`MODULES` already lists `admin`).
Every route needs `X-VP-Launcher` (auth middleware, §5.3.4); status is memory-only and answers in under 50 ms
with 10,000 queued items while `db.read`/`db.write` raise (test).

Tests: `pytest -q tests/test_routes_admin.py` passes (16). Full suite: 2539 passed, 1 deselected (1034 s). The deselected test is the known `test_hygiene` sister-app-names failure (make_icon.py, fields.tsx), not this unit.
Decisions: `docs/build/spec-errata/routes-admin.md`.

## Follow-ups from dependencies
Done: admission's `POST /admin/host` -> `WindowsMemory.report` (400 on ValueError); incidents-settle's `power` ->
`SleepWatch.suspend()` / `resume("launcher")`; app-core's admin module with nonces and shutdown ->
`engine.request_shutdown`; chip-engine's `admin_tooltip` for the tooltip.
Left: chip-engine's launcher 63-char cut and ui format tests (other units).

## Follow-ups
- engine-startup: put `scheduler`, `arbiter`, `windows_memory`, `sleep_watch`, `gpu_status`, `unload_idle` in
  `engine.parts` before `create_app` (or call `engine.parts["queue_tracker"].attach(store)` if the store is built
  later); optionally `admin_gpu`, `admin_alerts`, `admin_drain`, `admin_eta`.
- `__main__`/lifecycle: read `engine.parts["shutdown_mode"]` to cut the drain short for `session_ending`.
- scheduler: expose a public pause reason.
- `tests/test_app.py` registers its own demo `/admin/status` after this module; it still passes (admin's wins only if
  registered first; both present, first match is this module's).
