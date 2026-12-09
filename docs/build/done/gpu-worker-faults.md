# gpu-worker-faults: done

## What it builds
`engine/tests/test_gpu_worker_faults.py`: 23 tests of real fake-mode TTS hosts (subprocesses) on a
temporary lease dir, re-using `Host` and fixtures from `test_gpu_worker_fake.py`. The test plays
the engine on the shared open file description; a second OFD plays the sister app.
- Cancel: queued, lease_wait (lease never taken), section (step; no output, ledger closes),
  after_call (swallowed stop; via a launcher), finished/unknown (found false).
- Faults: `oom` (not fatal, model stays); `cuda` at generate/load/prepare (fatal, exit 2, no event
  after, lease still held, ledger section open); `crash` (-9, no terminal event); `hang`
  (SIGUSR1 stacks, SIGTERM and cancel ignored until it ends).
- Lease waits: `waiting` and `holder` events, `acquired` with waited_s, `lease_wait_s` ->
  `lease_timeout`.
- Drain: stdin EOF (with model, none, mid-generation with a queued command -> `shutting_down`),
  SIGTERM and SIGINT, SIGTERM mid-generation, a drain waiting for another app's section with no
  limit, never `LOCK_UN`, teardown holder note deleted.
- Parent gone at start (exit 3); PDEATHSIG with stdin open (exit 4); an engine SIGKILLed (exit 4).

## Files
- `engine/tests/test_gpu_worker_faults.py` (new)
- `docs/build/spec-errata/gpu-worker-faults.md`

## Tests (2026-12-09)
- `... py.sh -m pytest -q tests/test_gpu_worker_faults.py`: **23 passed** in about 81 s.
- `... py.sh -m pytest -q`: **1728 passed, 1 failed** in 320 s. The failure is
  `test_hygiene.py::test_no_sister_app_names_outside_docs`, caused by another unit's file
  (`setup/make_icon.py:311` names LyreBird in a comment), not by this unit.
- No leftover host process. Fakes only.

## Acceptance: met (every fault and drain case of §9.7.1 row 2; only the test's own hosts signalled)

## Decisions: see the errata file.

## Follow-ups
- Owner or skel-install unit: fix `setup/make_icon.py:311` so the hygiene test passes.
- A real "call"-mode model or `ping`-during-hang semantics may deserve SPEC wording.
- The suite is timing-sensitive under parallel load (a few 0.3-3 s sleeps, a 2 s cancel bound).
