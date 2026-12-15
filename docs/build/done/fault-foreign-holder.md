# fault-foreign-holder done
Built: `engine/tests/scenarios/test_fault_foreign_holder.py` (one test, ~28 s), on the
`test_arbiter_hosts.Rig` (real arbiter + host pool + fake hosts) with the real
`tests.helpers.lease_holder` subprocess (3 s x 5, 0.2 s gaps). No production file changed.
Checks: 10 lines queued (8 tts, NQ load, NQ asr) all complete with `lease_wait_s`; the lane shows
`waiting_lease` with the holder's pid and `otherapp` (status and lease events); the ledger
(helper included) never shows two processes in a section; VoxPop's sections lie inside its lease
holds; a second helper holds while an NQ line waits, cancel ends it `cancelled`/`lease_wait`
within 1.1 s, waiter note gone, no `acquired` and no ledger entry for it; the next line runs.
Tests: scenario file alone: 1 passed (3 runs). Full suite: see the end of this file.
Decisions/errata: `docs/build/spec-errata/fault-foreign-holder.md` (Tier 1 instead of Tier 2,
which is not built; cancel via a resident-host command).
Follow-ups (from slice-t0): none were for this unit. For the host-pool owner: Sampler.scan
IndexError guard (errata). For M4: a Tier 2 variant.
