# Errata: fault-foreign-holder

- **§9.11 #1, "Tier 2 forced on, with both hosts resident".** Tier 2 is not built in M0
  (`HostPool.enable_tier2` raises `not_built`, §10.6.2; arrives with M4's residency probe).
  Decision: the test runs on Tier 1 with the same ten lines (8 Chatterbox generations, an NQ load
  and an NQ transcription, so both hosts are used and a switch happens). Each command waits on the
  engine's own lease request; "each waiting host's `lease waiting`" is checked as the arbiter's
  `lease` events (`waiting`/`holder`) and `lease_status()` naming the helper's pid and `otherapp`.
  Fix later: when Tier 2 lands, add a variant with both hosts resident.
- **§9.11 #1, cancelling "a line whose command is waiting".** A line that needs a host switch
  waits in the `switching` lane state (the teardown waits for the lease), not `waiting_lease`.
  Decision: the cancelled line is an NQ transcription sent to the already-resident NQ host, so
  its own command waits (`cancelled`, `at: "lease_wait"`).
- **§9.11 #1, the ledger.** `Rig.check_ledger` requires every entry to lie inside a VoxPop lease
  hold, which the helper's entries never do. The test replays the whole ledger for overlap and
  checks the coverage only for non-`otherapp` entries.
- **Flake, not mine:** `tests/test_host_pool.py::Sampler.scan` can raise `IndexError` if it reads a
  `/proc/<pid>/cmdline` ending in `--home` (a half-exec'd process). Seen once, when the helper was
  starting; follow-up for the host-pool owner (guard `index + 1 < len(args)`).
