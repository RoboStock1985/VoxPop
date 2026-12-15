# Errata: fault-engine-killed (§9.11 #6, §9.6.6)

- **E3 (adoption instead of quarantine, §13.5.2).** §9.11 #6 says a placed FLAC with no row
  (`take.file_placed`, `take.in_transaction`) is in `work/_quarantine/` and B's item is back in the queue. But §13.5.1
  registers the `take` intent before the rename, so recovery (§13.5.2 step 1) adopts that FLAC: B's take exists
  after recovery (`adopted='crash'`) and its item is `done`. Only `take.part_written` (before the intent) leaves
  a `.part`, which step 4 sweeps, and B goes back to the queue. Decision: the test pins the adoption rule:
  `part_written`: no take, item back in the queue (`queued`/`waiting`), `restart_recovery`;
  `file_placed`/`in_transaction`: exactly one adopted take, item `done`, nothing in `_quarantine`;
  `committed`: one take already. Never two, no `.part`, FLAC count equals row count. After resume B has exactly one take.
- **E4 (circled, D20).** The circle route is M1a. A's take is circled by the engine's own NQ auto-circle
  (`circled_by='nq'`, `scheduler._circle_best`); the test waits for it and checks it is intact after engine 3 starts.
- **Hosts' logs.** §9.11 says the hosts' logs end with the drain line. A host's stderr is a pipe to the engine, so once
  the engine is SIGKILLed the line has nowhere to go. Decision: the test asserts the hosts' pids are gone (seen
  while engine 2 ran, none left after it died; nothing in the test signals them) and `assert_none_left` for the root.
- **Pause reason.** At `take.committed` recovery changes nothing, so the queue's reason is the scheduler's
  `restart`, not `restart_recovery`; both are non-empty and the queue is paused. Asserted per point.
- **Field names.** The queue's reason is `work.paused_reason`.
