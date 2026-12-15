# recovery: done

Start-up recovery, SPEC §13.5.2 steps 1-7.

## Built
- `engine/voxpop_engine/recovery.py`: `recover(db, lib, publish=None) -> RecoveryReport`.
  1. intents: final file with size+sha256 ready, else a matching `.part` renamed in; `take` intents applied through
     `states.complete_generate` (`adopted='crash'`, peaks recomputed), `nq_words` through `nq.apply_check_cx`;
     lost or late intents: files and intent deleted.
  2. dispatched local -> `queued` ("Interrupted by an engine restart", `dispatch_n` kept); paid -> `check_before_resend`;
     cancel-requested -> `cancelled`; `waiting` -> `queued`.
  3. `purging` takes finished. 4. `*.<8 hex>.part` + empty placeholders swept under `work:` and the library folders.
  5. `tmp/` emptied. 6. touched segments recomputed. 7. `report.paused` / `pause_reason='restart_recovery'` / `notice()`.
- `engine/tests/test_recovery.py`: 16 tests (every crash point of §13.5.1, `.part` rename, corrupt/missing/late
  intents, paid hold, waiting, cancel, nq_words adopted and lost, sweeps, purge, idempotent second run).

## Tests
- `pytest -q tests/test_recovery.py`: 16 passed.
- Full `pytest -q`: see the final report (run result recorded there).

## Decisions
See `docs/build/spec-errata/recovery.md`.

## Follow-ups
- Done from dependencies: take intent recovery (take-writer's), `nq_words` recovery (nq-gate's).
- **engine-startup:** call `recover(db, lib, publish=bus.publish-ish)` at §4.5 step 12, before building the
  scheduler; if `report.pause_reason`, `scheduler.pause("restart_recovery")` (or start paused with that reason).
- **states.py owner:** add `adopted` to `TAKE_COLUMNS` (recovery has a shim).
- **Left for pipeline-flow/scheduler:** a `queued` check in lane `cpu` left over from GPU-placement is not re-laned;
  recovery uses `check_lane="cpu"` for adopted takes.
- **M1b reconcile** (step 8) and other intent kinds: not here.
