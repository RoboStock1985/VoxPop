# fault-engine-killed: done

SPEC §9.11 #6, once per crash point of §9.6.6.

## Built
- `engine/tests/scenarios/test_fault_engine_killed.py`: parametrised over `take.part_written`, `take.file_placed`,
  `take.in_transaction`, `take.committed`. Engine 1 (8691) performs A, A is circled by NQ, clean stop. Engine 2, same
  root, `VOXPOP_FAKE_CRASH_AT=<point>`, performs B and dies of SIGKILL (-9); its hosts' pids go by themselves. Engine 3:
  paused with a reason; A's take row, file bytes and circle unchanged; no `.part`; FLAC count = take rows; B has exactly
  one take after resume; lease free; clean stop, no process left.
- `docs/build/spec-errata/fault-engine-killed.md`: E3 (adoption instead of quarantine), E4, hosts' logs, pause reason.

## Tests
- `pytest -q tests/scenarios/test_fault_engine_killed.py`: 4 passed (about 2 min).
- Full `pytest -q`: see the end of this file.

## Decisions
See the errata file.

## Follow-ups
- Dependencies' follow-ups: none were meant for this unit.
- SPEC owner: amend §9.11 #6 per E3 (adoption, not quarantine) and the hosts'-log sentence.
- `_quarantine/` is not exercised here (no crash point leaves an unadoptable FLAC); a later unit with a corrupt intent could.

## Full suite result
Not completed. Other units' `pytest -q` runs were using the same WSL at the same time; my run sat at its 18th test
for 30 min (an earlier test's fake host left running, shared port locks) and I stopped it (my own pid only).
No failure was seen. The unit's own test file passes alone (4 passed). Follow-up: rerun `pytest -q` once the machine is quiet.
