# Spec errata: recovery

- **§13.5.2 step 1 / §12.7 / `states.TAKE_COLUMNS`.** `takes.adopted` is immutable after insert (trigger
  `takes_provenance_immutable`), but `complete_generate` refuses `adopted` (not in `TAKE_COLUMNS`). Decision:
  `recovery._adopted_column()` adds the name for the one call (recovery runs alone, before any thread).
  Proper fix: add `adopted` to `states.TAKE_COLUMNS`; the shim then does nothing.
- **§13.5.2 step 1, `take` intent.** `apply_json` has no `peaks` (the writer drops the blob). Decision: recompute
  `peaks` from the placed FLAC with `takes.peaks_blob` when adopting.
- **§13.5.2 step 1, other intent kinds** (`render`, `export`, `mirror`, `asset`, `listening_copy`): no M0 unit applies
  them. Decision: files resolved (a matching `.part` is renamed); ready ones leave the intent in place
  (`report.deferred_intents`); lost ones are deleted like any other. Their owners add an apply branch.
- **§13.5.2 step 1, late intent.** If the compare-and-set fails (item moved on), the intent counts as lost (as the
  spec says): files and intent deleted; the item is then handled by step 2.
- **§13.5.2 step 2.** `waiting` items go back to `queued` (wait_reason cleared) but do not count as a change for
  step 7: a clean quit leaves items `waiting` with `lane_paused`, and a restart_recovery notice every start would
  be noise. The queue starts paused anyway (scheduler `start_paused`).
  Added: a `dispatched` item with `cancel_requested_at` becomes `cancelled` (not requeued).
- **§13.5.2 step 7 "start paused".** The scheduler's `start_paused=True` records reason `restart`; recovery returns
  `report.pause_reason == "restart_recovery"`. engine-startup should call `scheduler.pause("restart_recovery")` (or
  construct with that) when it is not None. The notice (`code` `restart_recovery`, level `warn`) goes to `publish`.
- **§13.5.2 step 4 "the library's VoxPop folders".** Taken as `library_root/{Projects,Voices,Recordings,Lab,Exports,Backups}`
  (`library.LIBRARY_FOLDERS`) plus all of `work:`; names must match `<name>.<8 hex>.part`. The claimed placeholder
  `<name>` is removed only when empty.
- **§13.5.2 step 3.** Purge finishing deletes the take's file, its mirror and `<mirror>.json` sidecar (sidecar
  naming guessed: `<file>.json`); then `file_state='purged'`, `mirror_state='none'`, `mirror_path=NULL`.
