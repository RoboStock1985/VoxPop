# engine-shutdown: done

## Built
SPEC §4.6 steps 1-6 and §10.4.7 in `engine/voxpop_engine/__main__.py`:
- `Drain` (step 1 pause scheduler and GPU lane with `quit`; step 2 the command in flight runs to its end, phase
  `draining`; step 3 phase `hung`, waiting on the owner, 60 s log reminder, stdin EOF leaves the host running and
  lists it; step 4 `stopping_hosts` through `gpu_stack.close()`, with stdin EOF giving a started teardown at most 125 s
  more). Nothing signals a process.
- `stopping_payload` (VP_STOPPING body; the hung deadline is `since + bound_s * (1 + waits)`, so Keep waiting extends
  it), `drain_seconds` (the `admin_drain` part's `bound_s`), `serve` returns `(reason, left_running, wedged)`,
  `VP_EXIT` carries `left_running` when non-empty, `closing` then closes SSE, HTTP (5 s), db, pidfile, lock.
- `app.py`: `Engine.stdin_eof` event; `request_shutdown` no longer closes SSE early; later reasons are logged.
- A failed `VP_*` write swaps stdout for devnull (no exit 120) and later emits return False.
Files: `engine/tests/test_shutdown.py` (new), `engine/voxpop_engine/__main__.py`, `engine/voxpop_engine/app.py`.

## Tests
- `pytest -q tests/test_shutdown.py`: 12 passed (8 drain tests with stand-ins and a real `sleep` process as a host
  that is never signalled; live engines for admin, stdin EOF, SIGTERM and closed stdout, all exit 0 with `VP_EXIT`).
- Related files (test_main, test_startup, test_app, test_routes_admin) with it: 116 passed.
- Full suite: 2637 passed, 5 failed before the final fixes. Two were mine and are fixed (a double-started live engine
  in my test, which cascaded into two port-8692 startup tests; `test_failed_write_logged_once`). Left:
  `test_hygiene::test_no_sister_app_names_outside_docs` (`setup/make_icon.py:311`, `ui/src/kit/fields.tsx:130` say
  "LyreBird"; not my files). The full suite takes ~21 min with other agents running.

## Decisions
See `spec-errata/engine-shutdown.md` (8 items).

## Follow-ups
- GPU-stack wiring unit: put `gpu_stack` (`.arbiter .pool .sleep .procedure .lease`) in `engine.parts`; the drain
  uses it as is. Real-host (not stand-in) quit is covered by test_host_pool; an end-to-end live test with a slow
  fake host needs that wiring. Consider `GpuStack.close(abandon_inflight=True)` to replace the drain's duplicate.
- routes-admin: add a literal `drain_s` to the shutdown response (today `drain.bound_s`).
- Scheduler CPU work "finishes within 10 s" is left to the scheduler part's `shutdown()`.
- Owner: reword the two hygiene hits above.
