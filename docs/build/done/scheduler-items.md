# scheduler-items: done

## Built
`engine/voxpop_engine/scheduler.py`:
- `WorkStore`: §12.6.2 as `TRANSITIONS` (every other move raises `TransitionError`, code `conflict`); `enqueue` (seq from an in-memory counter at MAX(seq)), `wait`/`unwait`, `dispatch` (commits before send, `dispatch_n`, `req_id`, `started_at`), `finish`/`fail`/`mark_cancelled` (compare-and-set on `dispatch_n`), `check_before_resend`/`resolve_check`, `request_cancel`, `pause_queued`/`resume_queued`, `release_backoff`. Each move recomputes the segment state in the same transaction. Implements `incidents.WorkItems` (`item`, `requeue`, `quarantine`) plus `infra_failure` (requeue at the first incident, quarantine at the second) and `retry_quarantined`.
- `Scheduler`: GPU lane through the arbiter (`build_request`, `apply` injected; depth 2) and CPU lane through runners (1 slot, beside the GPU lane); priority classes then `seq`; starts paused (queued items wait `lane_paused`); `pause`/`resume`/`cancel`/`close` (close pauses with `quit` and awaits, never cancels). An `outcome.incident` is left to the incident procedure; a non-fatal error fails the item; no cancel watchdog.

`engine/tests/test_scheduler.py`: 21 tests (transition table exhaustively, priorities, cancel, quarantine, retry, pause/resume, lanes, GPU outcomes, close) on a stub arbiter.

## Tests
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_scheduler.py`: 21 passed.
- Full suite: 2284 passed, 1 failed (901 s). The failure is the known `test_hygiene` one (`setup/make_icon.py:311`, `ui/src/kit/fields.tsx:130`, a follow-up of icon-mark and kit-buttons-fields), not this unit.

## Decisions
See `docs/build/spec-errata/scheduler-items.md`.

## Follow-ups from dependencies
- db-states: `WorkStore` replaces `next_seq` with the in-memory counter (done); segment state recompute on every move (done). Left for others: NQ-result, circle, new-text-revision transactions.
- db-settings: not for this unit.
- arbiter-hosts, for this unit: `prepare` on voiced generates and `<id>.r2` retry ids belong in the `build_request` the dispatcher supplies (left for engine-startup / routes-booth, which build the command); `outcome.incident` is not failed (done).

## Follow-ups
- engine-startup: build `WorkStore(db)`, pass it as `items=` to `wire_gpu` and to `Scheduler(db, store=..., arbiter=stack.arbiter, build_request=..., apply=...)`; call `scheduler.start()`; on quit `await scheduler.close()`.
- routes-queue: `pause`/`resume`/`cancel` map to `Scheduler`; `SchedulerError.code` is the route's error code; `status()` feeds WorkSummary.
- start-up recovery (§13.5.2) uses `check_before_resend` for paid items in flight.
- Cloud and io lanes have no runner yet; add to `runners`/`slots` when those units land.
