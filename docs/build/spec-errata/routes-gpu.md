# routes-gpu: spec errata

- **§6.11 wiring (not specified).** The routes read `engine.parts["gpu_stack"]` (a `GpuStack`),
  `["guard"]`, `["unload_idle"]`, optional `["incident_folder"]`. Without a stack `GET /gpu` is the
  idle view; mutating routes that need one answer 503 `unavailable`. The module installs
  `parts["gpu_status"]` (shared with state/admin routes) when none is set.
- **lane/resume 409.** "Isn't paused" is: arbiter `paused` None, lane `pause_reason` None and lane
  state not `paused`. "Wedged" is `arbiter.wedged` or lane state `wedged`.
- **guard/decisions.** `app` must be a `foreign_apps.APPS` key or `unknown`, else 400 `bad_request`.
  Publishes a `settings` event. "Written into later incident notes" is the notes writer's job.
- **host decision.** Not `hung` (or a `PoolError` not_hung/conflict) is 409 `conflict`; an unknown
  host is also 409 (it isn't hung).
- **incident reveal.** No folder on disk is 409 `conflict` (no folder to show).
- **guard/check** runs `guard.run("requested")` in a thread; a guard failure is logged, not an error.
