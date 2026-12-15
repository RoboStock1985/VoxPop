# fault-vram-poison (done)

Fault tests 3 and 4 (SPEC §9.11 #3-#4 with §10.11.2 #3-#4), in-process on fakes like test 2.

Files: `engine/tests/scenarios/test_fault_vram_never_settles.py`, `engine/tests/scenarios/test_fault_poison_pill.py`.

- Test 3: `device.json` `settle: false`; a line with `{{fault:cuda}}` wedges the lane after the (scaled) settle deadline.
  Asserts the lane is `wedged`, a `gpu_wedged` notice names the WSL restart, no host runs and no canary entered a
  section, a probe `flock(LOCK_NB)` on the lease file fails (held), and a CPU NQ check queued meanwhile completes.
  A second `wiring.build` on the same root with `settle: true` comes back paused with `wedged_previous_run`.
- Test 4: P (`{{fault:cuda}}`), Q, R. P enters a section exactly twice, `infra_attempts == 2`, two notes
  (`requeued`, then `quarantined` with `text_excerpt` and engine `chatterbox`), P never dispatched again, Q and R done.

Tests: the two files pass together (3 tests, ~70 s). Full suite result: see the end of this file.

Decisions and errata: `docs/build/spec-errata/fault-vram-poison.md` (both dispatches are `:1`; fake baseline set so the
guard doesn't excuse the leaked VRAM).

Follow-ups: dependency slice-t0's follow-ups were for the SPEC owner and the setup/ owner, none for this unit.
For the SPEC owner: the two errata above.
