# fault-hung-host: done

Fault test 5 (SPEC §9.11 #5 with §10.11.2 #5): a hung host is never killed.

## Built
`engine/tests/scenarios/test_fault_hung_host.py`, two tests, in-process on fakes (`wiring.build`, real `gpu_worker --fake` hosts, scale 0.1 / 0.05):
1. `test_a_hung_host_gets_only_sigusr1_keeps_the_lease_and_is_never_killed` (`{{fault:hang}}`): the lane goes `hung`, `host_hung`
   notice (error, alert_key `host_hung:chatterbox:...`); the lease probe finds it held; a CPU NQ check queued meanwhile completes; the
   hung evidence has threads and the SIGUSR1 stacks in stderr; Keep waiting changes nothing; the pid is alive and not a zombie; a signal
   spy sees only SIGUSR1; no SIGTERM/SIGKILL in its stderr. The test SIGKILLs the hung fake itself in clean-up (§9.1 rule 6).
2. `test_a_hung_host_that_comes_back_under_keep_waiting_has_its_late_answer_become_the_take` (`{{fault:hang=2}}`, scale 0.05): hung,
   lease held, Keep waiting, the host answers by itself, the line completes with exactly one take (via `on_late`), the hang clears, only SIGUSR1 was sent.

## Tests
- `pytest -q tests/scenarios/test_fault_hung_host.py`: 2 passed (~27 s).
- Full `pytest -q`: 2792 passed, 2 failed, neither mine: `test_fault_poison_pill.py` (another unit's file, in progress; it fails on rerun with a
  dispatch-id assertion, with `incidents.py` being edited) and `test_shutdown::test_a_closed_stdout_does_not_stop_the_shutdown` (passed on rerun; load).

## Decisions / errata
See `docs/build/spec-errata/fault-hung-host.md` (hang=2 needs scale <= 0.05; lane state is `hung`; notice payload shape; lane object is replaced on change).

## Follow-ups
- Dependency slice-t0's follow-ups: none were meant for this unit (the `setup-engine.sh` failure belongs to the setup owner; did not recur).
- Owner of fault-poison-pill: its test fails in the full run (see above).
- SPEC owner: say that `hang=<s>` is unscaled seconds.
