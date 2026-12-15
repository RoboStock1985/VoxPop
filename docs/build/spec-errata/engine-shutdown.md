# engine-shutdown: spec errata

1. **§4.6 step 1 vs app-core.** `Engine.request_shutdown` closed the SSE streams at once; §4.6 says status and SSE
   keep working until step 5. Decision: it no longer closes the bus; `serve` closes it in the `closing` phase.
2. **§4.6 "later request is logged, except stdin EOF".** Added `Engine.stdin_eof` (a `threading.Event`, set by any
   `request_shutdown("stdin_eof")` even when another reason came first); the drain polls it.
3. **`VP_EXIT.reason` enum vs the admin route.** The route requests `launcher`/`session_ending`; `VP_EXIT` allows only
   `shutdown|stdin_eof|signal|error`. Decision: any other reason prints as `shutdown`.
4. **§10.4.7 `drain_s`.** The shutdown route (routes-admin, not mine) returns `drain: {leased_sections, bound_s}`.
   Decision: `serve` registers an `admin_drain` part whose `bound_s` is `drain_seconds()`; no new response field.
5. **GPU stack not wired at start (engine-startup).** The drain finds `gpu_stack` (`.arbiter`, `.pool`, `.sleep`,
   `.procedure`, `.lease`) in `engine.parts` and does nothing GPU-side when absent. Hung detection uses
   `arbiter.hosts_hung` + `pool.hung(host)`; the deadline is `since + bound_s * (1 + waits)`.
6. **Abandoning a command (stdin EOF).** `GpuStack.close()` awaits the arbiter task, which waits for the command, so
   the drain duplicates its steps without `arbiter.close()` when a command is abandoned or a host is left.
7. **A dead stdout makes Python exit 120 at flush.** On the first failed `VP_*` write stdout is replaced by devnull.
8. **CPU work in flight "finishes within 10 s" (step 2)** is left to the scheduler part's `shutdown()` (run by
   `stop_services` at server stop); the drain does not time it.
