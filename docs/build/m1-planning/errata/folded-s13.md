# Errata folded into SPEC §13 (spec-work/13.md)

Folder for §13 (Storage, provenance, mirrors, backups and retention). Started 2026-12-22.
Only `docs/build/m1-planning/spec-work/13.md` and this ledger are edited.

**Status: complete.** All 41 items are in the ledger: 23 applied (20 spec_gap/spec_change items,
and 3 already_in_spec items folded anyway because the code says more than the spec did), 8
secondary items partly applied (§13's part only), 8 needing no change (already in spec or
superseded) and 2 code follow-ups. Three owner-review markers were added (nq-gate 9, 11 and 15);
w1-golden 5's marker belongs in §17. All 11 "*Decided here:*" markers and every M1+ reservation are
kept. Nothing outside `spec-work/13.md` and this file was changed.

## Ledger

| Errata file and item | Kind | Outcome | Where | Note |
|---|---|---|---|---|
| backup-disk.md 3 (§13.3.5: `db_uuid` null in a backup sidecar) | spec_gap | applied | §13.3.5; §13.8.3 (below) | Added: a `backup` sidecar's `db_uuid` is read from the copy and is null without a `db_uuid` property (`backup.py:69-86`). Also stated that a backup has no row and so no intent: its sidecar is written just after it (§13.8.2 step 5), which §13.3.5's "under the same intent" didn't allow for. |
| nq-gate.md 11 (§13.3.6 rows "validated before they are written") | spec_gap | applied, owner-review marker | §13.3.6 | §8.9.2's rules as re-applied by `nq.word_rows_problem` (`nq.py:229-253`) and the VAD check (`nq.py:313-317`); breaking rows give `not_run` (`bad_output`) and no file. Also stated, from the same code: `segments` stored as given (non-objects dropped) and `transcript` = the non-empty trimmed words joined by single spaces. |
| library-paths.md 5 (§1.8.8 never overwrite: hard link, fallback, `-2` fitting) | spec_gap | applied | §13.4.1 | Hard link then unlink, fallback check + `os.replace` (`library.py:318-333`). Corrected the fold: `Library.place` cuts the `-<n>` name to keep the stored path within 200 characters (`room`, `library.py:268-279`), not 255; compound suffixes kept whole; 10,000 alternatives then `FileExistsError`. Record-id and stamp names never change: a clash fails the write. |
| take-writer.md §13.4.3 (the atomic-write function) | spec_change | applied | §13.4.3 | `Library.place` has no M0 caller; the take writer and backups use `library.py`'s private helpers; the NQ word-rows writer has its own copies (`nq.py:486-515`). Code follow-up (already open in followups-open §2): make the helpers public and have `nq.py` use them. |
| take-writer.md §13.4.4 (`apply_json`) | spec_gap | applied | §13.4.4 step 2 | `{"take", "recipe", "item", "dispatch_n"}`, the take columns without `peaks` (`takes.py:354-363`); `files_json`'s `path`/`part` are stored paths. Added the failure rule (a failed step or a late result deletes the `.part`, any placed file and the intent), true of both M0 writers. |
| nq-gate.md 15 (§13.4.4: the `nq_words` intent) | spec_gap | applied, owner-review marker | §13.4.4 | `apply_json` `{"nq_check": <row>}`, applied by `nq.apply_check_cx` with the intent's `dispatch_n` (`nq.py:435-469`, `recovery.py:191-201`); `not_run` has no file and no intent. Added "M0 writes only `take` and `nq_words` intents". |
| audio-flac.md (§13.4.5 `silence_frac`) | spec_gap | applied | §13.4.5 | Whole 10 ms windows, RMS over all channels, below −60 dBFS; partial window ignored; shorter than a window gives 0 (`audio.py:242-250`). |
| audio-flac.md (§13.4.5 "peak above 0 dBFS") | spec_gap | applied | §13.4.5 | Magnitude above 1.0; exactly 1.0 gets no gain (`audio.py:273-280`). |
| audio-flac.md (§13.4.5 `peak_dbfs` and `rms_dbfs`) | spec_gap | applied | §13.4.5 | Measured on the written 24-bit file after any gain (`audio.py:284-292`); added the rounding (2 decimals) and the exact `qc_json` keys: `dc_offset` (4 dp), `silence_frac` (4 dp), `encode_gain_db` (3 dp, 0 when none), `fault` (list or null), `notes` (`takes.py:330-335`). |
| audio-flac.md (§13.4.5 the error type) | already_in_spec | no change | §13.4.5 | Checked `audio.py:236-271`: `BadAudio.code == "bad_audio"`, unreadable/empty/non-finite. The class is an implementation detail. |
| audio-flac.md (LyreBird QC helpers kept) | already_in_spec | no change | — | `_frames`/`analyze` unchanged; `encode_take` checks finiteness first. No SPEC impact. |
| nq-gate.md 9 (§16.5 `qc`: no list of flags) | spec_gap (secondary) | partly: §13's part applied, owner-review marker | §13.4.5 (new **QC flags** bullet) | §13's part: which `qc_json` keys are flags (`nq.py:267-286`). Consequence written in: the take writer writes no `flags` or `clipped_samples`, so `encode_gain` is the only flag a written take can carry and every overshoot take that is checked ends `listen` (`qc`). The §16.5 row itself is §16's (cross-section). |
| take-writer.md §13.5.1 step 2 (the host's output after a failure) | spec_change | applied | §13.5.1 (step 2 cell, new paragraph under the table) | The output stays in `tmp/` after any failure in steps 2–7, not only `bad_audio`/`provenance_mismatch` (`write_failed` and `internal_error` don't remove it either, `takes.py:177-194`); deleted only on a late result and after a commit. An `out_wav` outside `tmp/` (or none) is `bad_audio`, checked before step 1, and left alone (`takes.py:238-250`). Corrected the erratum's "maintenance sweeps it": M0's maintenance has no `tmp/` sweep, so it is start-up's emptying (§13.5.2 step 5) or, later, §13.9.4's sweep. Step 8's cell changed to match. |
| take-writer.md §12.5.2 mismatch | spec_change (secondary) | partly: §13's part applied | §13.5.1 step 2 | A result `frames` other than the file's is `bad_audio` (`takes.py:165-167`). The §12.5.2 bullet (fields compared are the caller's `expected`, plus the file's rate and device/precision validity) is §12's. |
| take-writer.md §13.5.1 step 7 and §12.7 (the completion transaction) | spec_gap | applied | §13.5.1 step 7 | Runs inside the writer's re-entrant `db.write()` so `take.in_transaction` falls before COMMIT (`takes.py:185-195`); a database error deletes the file and intent and fails the item `internal_error`. The late/duplicate cell now also deletes the host's output (`takes.py:196-201`) and says nothing is stored (the compare-and-set comes first, so there is nothing to roll back). Listing `internal_error` in §12.6.2 is §12's (cross-section). |
| take-writer.md §13.10 floor (the take writer waits) | spec_gap | applied | §13.5.1 step 4; §13.10 floor row; §13.11 constants | Waits while `writes_wait`, polling each second, at most 600 s, then `write_failed`; `stop` doesn't affect it (`takes.py:116-117`, `267-274`). Code follow-up: the engine never builds a `disk.DiskMonitor`, so in a running engine the writer has `disk=None` and never waits (see the follow-ups below). |
| take-writer.md §9.6.6 `take.part_written` | spec_change (secondary) | partly: §13's part applied | §13.5.1 (crash-point paragraph) | Where the four crash points fall in the table and what each leaves (`takes.py:169-195`). Said "start-up recovery sweeps it" for the `.part` (the erratum said maintenance; after a crash it is the next start-up, §13.5.2 step 4). The §9.6.6 table is §9's. |
| db-states.md 6 (§12.7 item 3: the queued check and mirror items) | spec_gap (secondary) | partly: §13's part applied | §13.5.1 step 7; §13.6 "When" | Step 7 names what the transaction writes; §13.6 says M0 already queues the paid take's mirror item (see the §13.6 row). The SQL comments are §12.7's. |
| fault-engine-killed.md E3 (adoption, not quarantine) | spec_change (secondary) | partly: §13's part applied | §13.5.2 (fault-test paragraph) | As built the test kills only at the four `take.*` crash points (not "at each step of this list"), and checks what `test_fault_engine_killed.py:153-200` checks; the rest of the list is covered by `tests/test_recovery.py` (incl. a second run changing nothing). The §9.11 #6 text is §9's. |
| fault-engine-killed.md (the queue's pause reason after a restart) | spec_gap | applied | §13.5.2 step 7 | Always paused; `<check>_failed` (M0: `lease_dir_failed`, `__main__.py:385-405`, `494-502`), else `restart_recovery`, else `restart`. |
| recovery.md §13.5.2 step 1: `takes.adopted` and `TAKE_COLUMNS` | code_followup | code follow-up | — | No spec change. Shim `recovery._adopted_column` (`recovery.py:156-167`); `states.TAKE_COLUMNS` (`states.py:194-198`) still lacks `adopted`. Open in followups-open §2. |
| recovery.md §13.5.2 step 1: a take intent's peaks | spec_gap | applied | §13.5.2 step 1 | Recomputed from the FLAC (`recovery.py:170-176`). Also stated the item's `result_json` `{"adopted": "crash"}` and that the adopted take's NQ check item is queued as for any take (`recovery.py:178-181`). |
| recovery.md §13.5.2 step 1: other intent kinds | spec_gap | applied | §13.5.2 step 1 | Only `take` and `nq_words` applied; other ready kinds left in place; lost ones deleted as any other (`recovery.py:209-238`). |
| recovery.md §13.5.2 step 1: a late intent | already_in_spec | applied (small) | §13.5.2 step 1 | Already said; added "or the apply fails", since an exception while applying also counts as lost (`recovery.py:222-224`). |
| recovery.md §13.5.2 step 2: waiting items don't count for step 7 | spec_change | applied | §13.5.2 steps 2 and 7 | `reset_waiting` isn't in `RecoveryReport.changed` (`recovery.py:56-60`). Step 7 now lists exactly what counts. |
| recovery.md §13.5.2 step 2: a dispatched item with a cancel requested | spec_gap | applied | §13.5.2 step 2 | Becomes `cancelled`, paid or not (the cancel is checked first), with the same message (`recovery.py:249-252`). Also added: a local requeue clears `started_at` and `wait_reason` (`recovery.py:258-260`). |
| recovery.md §13.5.2 step 7: start paused | already_in_spec | applied (rewritten with the pause-reason item) | §13.5.2 step 7 | Notice fields as built: `level` `warn`, `code` `restart_recovery`, `adopted`, `requeued`, `held`, and the discarded writes counted in the message (`recovery.py:70-86`). |
| recovery.md §13.5.2 step 4: the library's VoxPop folders | spec_gap | applied | §13.5.2 step 4 | `library.LIBRARY_FOLDERS` (`library.py:31`) plus all of `work:`; `<name>.<8 hex>.part`; the placeholder removed only when empty (`recovery.py:299-320`). |
| recovery.md §13.5.2 step 3: finishing a purge | already_in_spec | no change | §13.9.3 | `recovery.py:274-296` matches §13.9.3 steps 2–3, and §13.2.3 names sidecars `<file name>.json`. |
| db-settings.md (`library_root_win` validation) | spec_gap (secondary) | partly: §13's part applied | §13.2.3 ("Not in OneDrive") | §6.7 now points to §13 for "whether the folder exists on a local drive". As built: the setting checks the form only (`settings.py:24`, `71-74`); at start-up `config._check_library` (`config.py:201-218`) requires `/mnt/<letter>/…` and refuses any folder starting `onedrive` with `library`; existence isn't checked, the folders are created (`Library.ensure_dirs`), failure `library`. "§4's library-root setting" reworded to "§4's library-root rules" (the refusal is §4.3's, at start). |
| routes-booth.md §6.10 missing file | spec_change (secondary) | partly: §13's part applied | §13.7 "When" | The audio route sets a `present` take whose file can't be stat'ed (or whose path doesn't resolve) to `missing` with `file_state_at`, no flag, no restore (`routes/booth.py:195-214`). The §6.10 rows are §6's. |
| backup-disk.md 1 (§13.8.2/db-core: premigrate name and sidecar) | already_in_spec | no change | §13.8.1 | Checked `backup.py:41-46`, `133-139`, `db.py:179-184`: `voxpop-<stamp>-premigrate-v<N>.db` with its `.db.json`. |
| backup-disk.md 2 (§13.8.2 step 1: where the temporary copy goes) | already_in_spec | applied: classifier partly wrong | §13.2.4; §13.8.2 step 1 | The default is `<app home>/db/` (`backup.py:112`) and the premigrate backup uses it (`db.py:183`), but the engine's daily backup passes `tmp_dir=<app home>/tmp` (`__main__.py:545-546`). Spec now says: `daily` copy in `tmp/`, `premigrate` copy in `db/`. Also "on the read-only connection" became "through a read-only connection of its own" (`db.py:251-273` opens one per backup). Code follow-up (minor): a `premigrate` copy left in `db/` by a crash is never swept (start-up empties only `tmp/`). |
| backup-disk.md 4 (§13.8.1 pruning: files without a sidecar) | spec_gap | applied | §13.8.1 | Still counts toward the kept number (`backup.py:177-196`). Also stated: "readable" = JSON with `kind` `backup` and a `record` object (`sidecar_ok`, `backup.py:154-160`); names that don't match are never touched; pruning runs after every backup and a failed delete is logged. |
| backup-disk.md 5 (§13.10 GiB, unknown readings; same-second backups) | spec_gap | applied | §13.8.2 step 4; §13.10 | Same-second refusal (`backup.py:114-115`, `128-130`) and the `daily` treating it as done (`backup.py:199-210`) in step 4; GiB and unknown readings in §13.10 (see below). Also added the notice code `daily_backup_failed` (`__main__.py:552`). |
| backup-disk.md 6 (§13.10 estimates and Settings → Storage help) | already_in_spec | no change | §13.1, §13.10 | Estimates and help are M1b; only `would_cross_stop` exists (`disk.py:125-130`). But the classifier missed that none of `disk.py` is wired into the engine (no `DiskMonitor` anywhere outside `disk.py`), so M0's "disk readings and `stop` level" (§13.1) don't act in a running engine: listed as a code follow-up, spec kept. |
| library-paths.md 6 (§13.13 LyreBird take/sidecar/export naming dropped) | already_in_spec | no change | §13.13 | `library.py` has no `master_paths`, `write_sidecar` or `export_filename`; §13.13's first row already covers it. |
| db-core.md (§12.2 step 6 backup) | superseded (secondary) | no change | §13.8.1 | Superseded by backup-disk (row 1 above). Its still-true part (no backups folder fails step 6) is in the engine-startup row. |
| engine-startup.md 3 (§4.5 steps 9–11: the migration happens inside the open) | spec_change (secondary) | partly: §13's part applied | §13.8.1 `premigrate` row | Says the backup is made by the open itself, into the library's `Backups`, so the library must be known before the database opens (§4.5). The latent bug (a stored-only library opens with no backups folder, `__main__.py:461-462`) stays a code follow-up, already open (followups-open §2, "the first schema change must read the stored library before opening the database"). §4.5's steps are §4's. |
| w1-golden.md 5 (renders over full scale written clipped) | already_in_spec (secondary, owner_review) | no change in §13 | §13.4.5 | §13.4.5 already answers the take path: one constant gain to −0.1 dBFS above full scale, never a clip (`audio.py:273-280`). The finding's own decision (spike renders kept clipped and counted) is §17.1/§15.10's, so its owner-review marker belongs there (cross-section). Consequence noted under nq-gate 9: with 46 of 114 `golden_a` renders past full scale, many real takes will carry `encode_gain` and so end `listen` (`qc`). |
| library-paths.md 4 (§1.8.8/§13.4.1 folder fsync failures ignored everywhere) | code_followup | code follow-up | §13.4.1 (kept) | No spec change: §13.4.1 keeps "ignored on drvfs and only there". `library._fsync_dir` (`library.py:342-353`) and `nq._fsync_dir` (`nq.py:505-515`) swallow every failure, on ext4 too, which breaks §13.4.2's "folder fsynced" before a row commits. |

## Changes made without an erratum item

Found while checking the code for the items above; each is a statement of what M0 does, in a passage the items already touched.

| Where | Change | Evidence |
|---|---|---|
| §13.2.3 | "Not in OneDrive" split into two bullets: the OneDrive refusal at start-up, and the other checks on the root (form only in the setting; `/mnt/<letter>/…` at start; folders created, failure `library`) | `config.py:201-218`, `settings.py:24`, `71-74`, `__main__.py:475-480` |
| §13.4.4 | `files_json` paths are stored paths; the failure rule for a failed step or a late result | `takes.py:149-152`, `365-371`; `nq.py:542-579` |
| §13.5.1 step 6 | failure cell (was blank): an I/O error or the name taken is `write_failed`, with the `.part`, any placed file and the intent deleted | `takes.py:173-182` |
| §13.5.2 intro | runs after the library's folders exist; a failure stops start-up with `db` | `__main__.py:475-491` |
| §13.5.2 step 1 | intents oldest first; a renamed `.part`'s folder is fsynced | `recovery.py:146-148`, `210` |
| §13.5.2 step 5 | `tmp/` emptied of files and folders | `recovery.py:323-334` |
| §13.8.1 `daily` row | M0's maintenance is one run after `VP_READY`; a `daily` is made only if none exists for the UTC day | `__main__.py:541-554`, `825`; `backup.py:199-205` |
| §13.8.2 steps 2, 5; failure paragraph | the copy's `user_version`/`db_uuid` go into the sidecar; `-wal`/`-shm`/`-journal` beside the copy deleted; the `daily_backup_failed` notice | `backup.py:69-86`, `140-144`; `__main__.py:550-554` |
| §13.12 | Take writer, Crash safety, Intents, Backups and Disk rows aligned with the tests that exist | `tests/test_takes.py`, `tests/test_recovery.py`, `tests/scenarios/test_fault_engine_killed.py`, `tests/test_backup.py`, `tests/test_disk.py` |

## Code follow-ups (no spec change)

1. **Wire `disk.DiskMonitor` into the engine.** Nothing outside `disk.py` builds one (grep): the scheduler never calls `DiskStatus.admits`, so the `stop` level (§13.10, in M0's scope per §13.1) never holds an item back; `Flow` builds the `TakeWriter` with no `disk` (`scheduler.py:708-709`), so the floor wait never happens in a running engine; there is no 60 s reading, no `low` notice and no chip figure. take-writer's done file asked engine-startup for `disk=monitor`; it isn't in `followups-open.md`. Backups and the NQ word-rows writer don't check the floor either.
2. **Folder fsync failures** (library-paths 4): ignore them only under `/mnt/<drive>`; on ext4 treat them as write failures (`library.py:342-353`, `nq.py:505-515`).
3. **`states.TAKE_COLUMNS` lacks `adopted`** (recovery): drop the `recovery._adopted_column` shim once added (`recovery.py:156-167`, `states.py:194-198`). Already open.
4. **Make `library._fsync_file`, `_link_no_clobber` and `_fsync_dir` public**, and have `nq.py` use them instead of its copies (`nq.py:486-515`). Already open (take-writer).
5. **Read the stored library before the database opens** (engine-startup 3): a stored-only library opens with no backups folder (`__main__.py:461-462`), so the first schema change's premigrate backup would fail with `db`. Already open.
6. **The M0 mirror item** (db-states 6): `states._queue_item` gives it `paid = 1` and the generate item's priority (`states.py:217-227`, `275-277`). §13.6 wants it below every item you're waiting on, and §13.5.2 step 2 holds any paid `dispatched` item as `check_before_resend`, which suits a paid send, not a file copy. For the M1b mirror unit; §13.6 was not changed to say `paid = 1`.
7. **A `premigrate` backup's temporary copy left in `<app home>/db/` by a crash is never swept** (start-up empties only `tmp/`); the `daily` copy already goes in `tmp/`. Minor.
8. **A database error while registering a take intent** (§13.5.1 step 5, `takes.py:171`, `354-363`) isn't caught by the writer: the scheduler fails the item with `internal_error` (`scheduler.py:614-618`) and the `.part` stays until the next start-up's sweep. Minor.
9. **Takes aren't checked to be mono**: `audio.encode_take` keeps the host WAV's channel count (`audio.py:284-292`), while §13.4.5 says takes are mono. Minor; hosts write mono today.

## Cross-section notes

- **§16.5** (nq-gate 9, owner review): the `listen` row's `qc` reason and the flag list are §16's. Consequence to weigh there: the take writer writes no `flags` or `clipped_samples`, so `encode_gain` is the only flag a take can carry, and every checked take brought down from an overshoot ends `listen` (`qc`); w1-golden 5 found 46 of 114 `golden_a` and 11 of 30 `golden_b` renders past full scale.
- **§17.1 / §15.10** (w1-golden 5, owner review): the decision to keep spike renders clipped and counted needs its "*Decided in the M0 build (w1-golden), owner to review:*" marker there; §13.4.5 needs no change.
- **§12.7 item 3** (db-states 6): if §12's folder names the mirror item's columns, note that `paid = 1` (and the copied priority) looks wrong for a file copy: recovery would hold it as `check_before_resend` (code follow-up 6 above).
- **§12.6.2** (take-writer step 7): list `internal_error` among the failure codes; the take writer uses it for a database error in the completion transaction (`takes.py:191-194`), and the scheduler for any unexpected exception (`scheduler.py:614-618`).
- **§12.5.2** (take-writer mismatch): the mismatch bullet itself; §13.5.1 step 2 now carries only the `frames` → `bad_audio` rule.
- **§9.6.6 and §9.11 #6** (take-writer `take.part_written`, fault E3): the crash-point table and the test's "Must hold" are §9's; §13.5.1 and §13.5.2 now say where the points fall and what the test checks, consistently with the folds proposed for §9.
- **§6.10** (routes-booth): the route's 404 and 304 rows are §6's; §13.7 now records the `missing` marking.
- **§4.5** (engine-startup 3): the step 9/11 wording and "Why this order" are §4's; §13.8.1 only says the library must be known before the open.

## Check

Independent check of the fold, 2026-12-22. I re-derived every applied and partly applied item from
its erratum and the code (`takes.py`, `recovery.py`, `backup.py`, `library.py`, `nq.py`,
`audio.py`, `states.py`, `disk.py`, `db.py`, `config.py`, `settings.py`, `scheduler.py`,
`wiring.py`, `events.py`, `__main__.py`, `routes/booth.py`) and from the tests that §13.5.2 and
§13.12 name (`test_takes.py`, `test_recovery.py`, `scenarios/test_fault_engine_killed.py`,
`test_backup.py`, `test_disk.py`). Then I read the new text against them and against the folded
§4, §6, §7, §8, §9, §12 and §16 files. Only `spec-work/13.md` and this ledger were edited.

### Verified

- **The 23 applied and 8 partly applied items are true to the code**, apart from the corrections
  below. That covers:
  - backup-disk 2 to 5 (for item 2, see correction 5);
  - library-paths 5, where the 200-character `room` is right and the classifier's 255 was wrong;
  - all seven take-writer items, including that the host's output stays after every failure in
    steps 2 to 7 (`takes.py:177-194`);
  - the seven applied recovery items;
  - the three audio-flac items;
  - nq-gate 9, 11 and 15;
  - both fault-engine-killed items, whose test assertions match the fault-test paragraph
    (`test_fault_engine_killed.py:154-200`);
  - the §13 parts of db-states 6, db-settings, routes-booth and engine-startup 3.
- **Citations.** Every `file:line` citation the fold added points at the code it names.
- **The 8 no-change calls hold.** I re-checked each one. `library.py` has no `master_paths`,
  `write_sidecar` or `export_filename` (`fake_tts.write_sidecar` is the fake TTS's own).
- **The 2 code-follow-up calls hold.**
  - library-paths 4: ignoring an ext4 folder-fsync failure breaks §0 rule 3 ("Nothing silent") and
    §13.4.2's "folder fsynced" before a row commits.
  - recovery: `states.TAKE_COLUMNS` still lacks `adopted` (`states.py:194-198`), and the shim is at
    `recovery.py:156-167` (followups-open.md:53).
- **The folder's 9 code follow-ups are real.** For the first one, only `disk.py` and a docstring
  (`takes.py:110`) name `DiskMonitor`. `wiring.build` builds `Flow` without `disk`
  (`wiring.py:722`), and `Flow` builds the writer without it (`scheduler.py:708-709`).
- **Markers.** There are still 11 "*Decided here:*" markers and the 3 owner-review markers. No
  milestone reservation was lost; two were added (`M1+`, `M1b+`).

### Corrected in 13.md

1. **§13.5.2 step 7, the pause reason.** "M0 checks only the lease directory" was wrong.
   `wiring.build` adds the lease checks and the version record (`wiring.py:614-621`, `657-665`),
   and `GpuWiring.start` adds the kernel log (`wiring.py:289-290`), but none of them sets the
   queue's reason. A failed lease check or a version change pauses the GPU lane itself (§10), and
   the kernel log's state only shows in the GPU status. Only `gpu_checks`'s `lease_dir` can set the
   queue's reason (`__main__.py:385-404`, `495-498`). The text now says "in M0 that can only be `lease_dir_failed`", as §6.9 does.
2. **§13.5.2 step 7, the notice.** The notice is published whenever steps 1–3 changed anything,
   even when a failed check gives the reason (`recovery.py:354-361` never looks at the reason).
   "With `restart_recovery`, a notice" became "Whenever steps 1–3 changed anything, whichever
   reason the queue shows, a notice".
3. **§13.5.2 step 1, "Any file lost".** Step 1 never requeues (`recovery.py:235-238`). Step 2
   requeues the item if it is still `dispatched`. A late intent's item, which has moved on, is
   left alone.
4. **§13.5.1, the crash-point paragraph.** "recovery adopts both" could be read as "both the file
   and the intent". It now says "in both cases recovery adopts the file through its intent".
5. **§13.2.4 and §13.8.2 step 1, the temporary copy.** The fold named a folder only for `daily`
   (`tmp/`) and `premigrate` (`db/`), so `approval`, `prerestore` and `manual` were left with none.
   SPEC had said `db/` for every backup, and the code's default is still `db/`
   (`backup.py:112`). The text is now: `db/` unless the caller names another folder, and `daily`
   uses `tmp/`.
6. **§13.8.2 step 4, the same-second refusal.** I reworded "and version", which was unclear. I
   added that the name is also checked before any copy is made (`backup.py:114-115`), and fixed
   the citation for the no-clobber link (`129-130`).
7. **§13.8.1, pruning.** "such a file still counts toward its reason's kept number" now says what
   the code does. The kept number counts the newest backups by name, sidecar or not, and an older
   one with a bad sidecar stays as well (`backup.py:184-188`; `test_backup.py:110-128` leaves 11 of
   12).
8. **§13.4.5, QC flags.** `nq.qc_flags` also reads `gain_db` when there is no `encode_gain_db`, and
   an `encode_gain` entry in a `passes` list (`nq.py:280-281`); both are now listed. "neither of
   the last two keys" became "of these keys the take writer writes only `encode_gain_db`": the
   writer moves its passes out of `qc_json` into `passes_json` (`takes.py:331`).
9. **§13.3.5, `db_uuid`.** It is also null when the property's value isn't a string
   (`backup.py:81`).
10. **§13.2.3, the library-root checks.** The `/mnt/<letter>` and OneDrive refusals apply only to a
    real engine; for a fake engine `_check_library` returns before them (`config.py:210-213`). The
    text now says "a real engine" and points a fake engine to §4.3's fake-mode rule.
11. **§13.9.4, maintenance.** It still said maintenance runs at start-up and then every 6 hours,
    with nine parts, while the folded §13.8.1 says M0's maintenance is one run. I added that M0
    runs it once after `VP_READY`, with one part, the daily backup and its pruning
    (`__main__.py:541-554`, `825`).
12. **§13.5.2, the fault-test paragraph.** The engine SIGKILLs itself at the crash point
    (`VOXPOP_FAKE_CRASH_AT`, `faults.CrashPoints`); nothing kills it from outside. Reworded to say
    so.

### Left open

**New code follow-ups found by this check.** None of them is in followups-open.md.

10. **The recovery notice is lost.** `recovery.recover` publishes it at start-up step 12
    (`__main__.py:484-486`), before any event loop has served a stream, so `EventBus.publish`
    drops it (`events.py:152-154`). Nothing reads `engine.parts["recovery_report"]`, so the owner
    never sees the notice; only the queue's `paused_reason` shows `restart_recovery`. The
    `daily_backup_failed` notice (`__main__.py:550-554`) is published just after `VP_READY`, so it
    probably reaches no stream either: §7 doesn't hold a plain notice for a stream that opens
    later.
11. **The NQ writer can leave a file and an intent behind.** If its apply transaction raises
    (§13.4.4 step 4; `nq.py:574-575`), the placed word-rows file and its intent stay. The check
    item fails with `internal_error` (`scheduler.py:615-618`), and the next start-up's recovery
    deletes both as a late intent. §13.4.4's failure rule, which the take writer follows in step 7,
    deletes them straight away. This and follow-up 8 are the two places where the code breaks
    that rule. The rule stays as the contract; the folder's ledger row says the rule is true of
    both writers, which is not quite so.
12. **The take writer can delete someone else's file.** After a name clash in step 6, `_cleanup`
    deletes `final`, the file that already held the name (`takes.py:173-174`, `180-181`,
    `365-371`). That breaks §13.4.1's never-overwrite rule. It can't happen with fresh 64-bit take
    ids, but the writer should delete only what it placed.

**Other notes:**

- The folder's follow-up 4 is only half open: followups-open.md:67 asks for the helpers to become
  public, not for `nq.py` to use them.
- **Fake mode only.** Step 5 empties `tmp/`, which holds the default fake lease directory
  (`config.py:259`), and step 13 creates it again. A leftover fake host still holding the old
  `nvidia0.lock` would then not keep the new engine out. This is for the owner of §4.3 and
  §10.2.1.

**Cross-section notes, added to or updating the list above:**

- **§12.7 item 3, now folded.** Its SQL comment gives the mirror item `paid = 1`, and its paragraph
  says the queued items copy the generate item's `priority`. That is what the code does (follow-up
  6), but it contradicts two rules:
  - §13.6, which puts the mirror item below every item you're waiting on;
  - §13.5.2 step 2, which holds a paid `dispatched` item as `check_before_resend` (§12 allows that
    status only when `paid = 1`).

  One side has to change. This check reads the code as wrong.
- **§1.8.8.** "a clash becomes `-2`, `-3`, …" needs the exception that §13.4.1 states: a record-id
  or stamp name never changes, and a clash fails the write.
- **§7.2.** The `restart_recovery` notice carries `adopted`, `requeued` and `held`, which §7.2's
  notice shape doesn't list. Neither it nor `daily_backup_failed` carries `ref`, `alert_key` or
  `at`.
- **§6.10.** Its missing-file row points to "§13's reconcile", but the route marks the take itself,
  outside reconcile (§13.7, **When**).
- **§4.5 step 12.** It says "M2+: paid items in flight wait in check before re-sending", but M0's
  recovery already holds them (§13.5.2 step 2). It also sweeps every `.part` file, not only stale
  ones.
- **§20.** Its copies of §13.4.4's paragraph and of §12.7's late result ("the transaction rolls
  back") were made before these folds.
- **Already done by their own sections:** §12.6.2 lists `internal_error`, §12.5.2 has the mismatch
  bullet, and §6.10 has the 404 and 304 rows.
- **Still to do:**
  - §9.6.6 and §9.11 #6: 09.md is unchanged and still says quarantine;
  - §4.5 steps 9 and 11;
  - the marker for w1-golden 5: neither 15.md nor 17.md has it.
