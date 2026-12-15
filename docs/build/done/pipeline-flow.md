# pipeline-flow: done

Perform, take, check and verdict (SPEC §6.9, §16.1, §15.8-§15.9).

## Built
In `engine/voxpop_engine/scheduler.py`:
- **`WorkStore.batch()`**: one transaction for the caller's rows and the items it enqueues;
  `on_change` fires after the commit. **`WorkStore.announce(id)`**: an event for an item that a
  result's application moved. `Scheduler._finish` now announces an item the take writer or the NQ
  gate already made `done`, so the `take` event comes before that `work_item` event.
- **`LineError(code, message, **details)`** and **`Flow`**:
  - `perform_line(...)`: validates (NFC, fault tokens, the 350-character limit as
    `text_too_long`, `lab_only` refusal, the one M0 voice, params as `param_not_supported` /
    `bad_request`, seed range), then writes the Booth segment, its text revision and the
    `generate` item in one transaction. Seed: given, else `seeds.seed_for(project base seed,
    segment id, attempt 1, model seed range)`. Priority `interactive`.
  - `build_request(item)`: `tts.generate` (clean text, faults placed by stage, `out_wav` in tmp,
    `req_id` `<item>:<n>`), or the `asr.transcribe` for a GPU check.
  - `apply(item, result)`: the take writer for a generate (provenance as run; the check/mirror items
    announced; check moved to the GPU lane under `nq_placement` `gpu`), the verdict for a GPU check.
  - `run_check(item)`: the CPU lane runner on `pool.cpu_nq()`; reads, verifies (sha256) and deletes
    `out_json`; a worker error becomes a `not_run` check.
  - `_circle_best`: M0's best-take rule (see errata).
  - Events through `publish("take", ...)`: first when the take exists, again with the verdict.

`engine/tests/scenarios/test_pipeline.py` (26 tests): real `gpu_worker --fake` Chatterbox host and
fake NQ worker (CPU, and GPU placement) behind the real arbiter and pool.

## Tests
- `... py.sh -m pytest -q tests/scenarios/test_pipeline.py`: 26 passed (about 100 s).
- `... py.sh -m pytest -q`: 2349 passed, 1 failed (999 s). The failure is the known
  `test_hygiene::test_no_sister_app_names_outside_docs` (make_icon, tools/lease_conformance.py,
  kit/fields.tsx; none of this unit's files).

## Acceptance
One line gives exactly one take with full provenance (recipe: engine, model, rev, host, env,
runtime, device, precision, params, fake) and one gate-v0 check (judge `asr: fake`);
`{{fault:garble}}` gives `listen` with a `mismatch` reason.

## Decisions
See `docs/build/spec-errata/pipeline-flow.md`.

## Follow-ups from dependencies
- take-writer: `context` for `TakeWriter.apply` is built by `Flow._context` (**done**). Start-up
  recovery of a `take` intent, public `_fsync_*` names, cloud fields: left for recovery / M4b.
- nq-gate: finishing a check with `nq.check_take(..., work_item_id, dispatch_n)`, the judge
  choices and `env_lock_sha256` (**done**); take-writer's `qc` flags reach the gate (**done**, seen
  working for `garble`); `nq_words` recovery left for **recovery**.
- worker-client: out_json read, sha256 verified, file deleted (**done**); minting judge ids from
  `ready.judges` (**done** via `judge_from_report` when real); the locking left for host-pool.
- faults: `strip_faults` / `place_faults` in the dispatcher (**done**); main.py's `CrashPoints` /
  `FaultError` mapping left for startup/API units.
- scheduler-items: `WorkStore`/`Scheduler` wiring is `Flow.build_scheduler` (engine-startup should
  call it); pause/resume/cancel left for routes-queue.

## Follow-ups
- **engine-startup:** build `Flow(db, lib, paths, pool=stack.pool, fake=..., publish=..., 
  nq_placement=<setting>)` and `flow.build_scheduler(stack.arbiter, on_change=...)`; `scheduler.start()`.
- **routes-booth:** call `flow.perform_line`, map `LineError.code`/`details`, and the `take` and
  `work_item` events to SSE topics (`booth`, `segment:`); `when` / `switch_needed` is not handled here.
- **arbiter owner:** `at: load` faults can't ride on the arbiter's own `load` (placed on generate).
- **A GPU check that errors** fails its item instead of a `not_run` check (`_run_gpu` has no hook).
- **recovery:** a `queued` check in lane `cpu` left over from a GPU-placement run isn't re-laned.
- **Voices (M1a):** `voice_id`, `prepare` on `GpuRequest`, and `<id>.r2` are not built here.
