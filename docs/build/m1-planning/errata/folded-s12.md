# Fold ledger: SPEC §12 (spec-work/12.md)

Started 2026-12-22. One row per item given to this fold; "where" names the §12 subsection changed. Items whose
change falls outside §12 are listed under **Cross-section** at the end for the owning fold.

Status: DONE (see the end of this file).

| Errata file and item | Kind | Result | Where | Note |
|---|---|---|---|---|
| db-records.md: §12.1 "one fixture voice": no definition | spec_gap | applied | §12.1 (note under the table) | Defined as `records.py:150-170` builds it. Added that only the tests make it: the M0 Booth performs with `{"preset": "default"}`, which has no `voices` row (the M0 fixture DB has 0 voices). |
| db-core.md: public lock helpers `write()` and `read()` | spec_gap | applied | §12.2 Connection; §12.11 row | `db.py:291-308`. |
| db-core.md: §12.2 step order vs "Nothing was changed" | spec_change | applied | §12.2 open sequence (steps 2 and 3 swapped), sentence under it, "Classification (step 2)" | `db.py:132-152`. No other section cites §12.2 steps 2 or 3 (grep). |
| db-core.md: §12.2 classification of non-SQLite and unmarked files | spec_gap | applied | §12.2 classification table and the line under it | `db.py:136-148`: "not a database"/"malformed" give `unreadable`; VPOP id with `user_version` 0 also falls in "anything else". |
| db-core.md: §12.2 "set by migration 1" | spec_gap | applied | §12.2 pragma table (`application_id` note); §12.9.1 first bullet | `db.py:64-65`, `102-106`, `186-193`. "Tuple" became "list"; `SCHEMA_VERSION` kept as the spec's name and tied to `db.schema_version()` (no such constant exists in the code). |
| db-core.md: §12.3 rules 2, 4 and 5: layer checks | spec_gap | applied | §12.3 rules 2, 4, 5 | `ids.py:43-53`, `78-81`, `137-152` (fullmatch; instants and dates must also be real). |
| dbcheck.md: Search: what "removal" means | spec_gap | applied | §12.4.3 Search bullet; §12.10.1 Search row | `dbcheck.py:40-77`: AND-ed quoted prefix terms, only letter/digit runs survive, `state <> 'removed'` unless `include_removed`. |
| nq-gate.md 3: §16.5 `not_run` vs `judge_id NOT NULL` | spec_gap (secondary, owner review) | partly | §12.4.5 NQ bullet (owner-review marker) | §12's part only: a check whose worker never reported a judge uses §16.3's `none` judge. The judge's shape is §16.3's (cross-section). |
| nq-gate.md 4: §16.5's fields have no columns in `nq_checks` | spec_gap (secondary, owner review) | partly | §12.4.5 NQ bullet (same owner-review marker as nq-gate 3) | §12's part only: a pointer to §16.5 and "score and thresholds_version are null in v0" (`nq.py:414-432`). The column mapping itself is §16.5's (cross-section). |
| nq-gate.md 5: §16.5 what reasons look like | spec_gap (secondary, owner review) | no change in §12 | — | §12.4.5's "a `not_run` check must give a reason" already agrees (`nq.py:361-366`, exactly one reason). The reason shapes are §16.5's (cross-section). |
| scheduler-items.md: §12.6.2 priority | spec_gap (secondary) | partly | §12.4.6 Work items bullet | §12's part: `priority` = 4 − rank (`scheduler.py:55-58`). The SQL comment "§10 sets the bands" is left alone (the SQL blocks must equal `schema_v1.sql`). §10.5.2's sentence is cross-section. |
| incidents-procedure.md: §10.9.1 every record gets a row | spec_change | applied | §12.4.6 Incidents bullet (owner-review marker) | `incidents.py:2106-2136` (`_open_record` saves a row for every kind). |
| incidents-procedure.md: §10.9.1 the incidents row | spec_change (secondary, owner review) | partly | §12.4.6 Incidents bullet (owner-review marker extended to `proceed_unproven_json`) | §12's part: a pointer to §10.10.6's mapping, and `proceed_unproven_json` = remembered choices ∪ apps run beside unproven (`incidents.py:1291-1337`). The schema already matches; the mapping text is §10.10.6's (cross-section). |
| incident-notes.md: §10.10.6 the incidents row | spec_change (secondary, owner review) | no change in §12 | — | §12.4.6's table is what was built (`schema_v1.sql:624-647`); the fix is §10.10.6's (cross-section). |
| admission.md: §10.7.6 possible spill, 20 earlier generations, strictly above 2× | spec_gap (secondary) | partly | §12.4.6 metrics table, `rtf` row | §12's part: "about twice" made exact (`admission.py:791-797`). Nothing calls `possible_spill`/`SpillWatch` yet: wiring follow-up (below). |
| admission.md: §10.7.4 vs §12.4.6, RAM keyed by model or by engine | spec_gap (secondary, owner review) | partly | §12.4.6 (owner-review marker after the metrics paragraph) | M0 records no RSS or load metric (`wiring.py:391` passes the 2,048 MiB default); the keying stays open. Adding the question to §20 is cross-section. |
| db-states.md 8: §12.4.6 measurements | spec_gap | applied | §12.4.6 paragraph after the metrics table | `states.py:123-162`, `281-292`. `sec_per_char` divides by the take's `spoken_text` length. |
| db-records.md: §12.5.1/§9 base_seed "stored with the project", no column | spec_gap | applied | §12.5.1 (new "Base seed" bullet) | `records.py:31-33`, `48-49`, `65-70`. |
| seeds-nq-text.md: `new_base_seed()` mints a project's base seed | already_in_spec (secondary, owner review) | no change | — | Checked: §17.7 already says 0–4,294,967,295 at creation; §12.5.1's new bullet says where it is stored. Two minting functions exist (`seeds.new_base_seed`, `records.mint_base_seed`), both `secrets.randbelow(2**32)`. Any owner-review marker for the minting rule belongs in §17.7 (cross-section). |
| db-records.md: Booth folder is `Projects/booth_<id6>` | already_in_spec | no change | — | Checked `records.py:48`; the M0 fixture's Booth folder is `Projects/booth_c927ba`. |
| backend-chatterbox.md 2a: §12.5.2 how the take writer builds `host_version` | spec_gap (owner review) | applied | §12.5.2 `host_version` row; owner-review bullet under the table | `takes.py:307-308`; `ready` carries `app_version` (`protocol.py:1119-1126`) but no `adapter_version` (`gpu_worker.py:719-737`). |
| take-writer.md: §12.5.2 `host_version` | spec_change | applied | §12.5.2 `host_version` row | Same fold as backend-chatterbox 2a, also noting that a `ready.host_version` would be used as is. |
| backend-chatterbox.md 2b: `ready` doesn't carry `patch_set` and `adapter_version` | code_followup (secondary) | code follow-up | — | `patch_set` row left as the contract ("the host's `ready`"); real takes record `patch_set` null until `build_ready` passes both keys (and §8.5 lists them). |
| take-writer.md: §12.5.2 `device` | spec_change | applied | §12.5.2 `device` row | `takes.py:91-98`, `296-298`. |
| slice-t0.md Run 2: device `cuda`, not `fake` | spec_change (secondary) | partly | §12.5.2 `device` row | §12's part (a fake's `fake` recorded as its `ready` device). §9.10 step 3 and §9.3.1 are cross-section. |
| e2e-slice-status.md 3: §9.10 step 3 device is `cuda` | spec_change (secondary) | partly | §12.5.2 `device` row | As slice-t0 above; §9.10 and §9.3.1 cross-section. |
| take-writer.md: §12.5.2 mismatch | spec_change | applied | §12.5.2 "As run" bullet; `model_rev` and `sample_rate` rows | `takes.py:38-40`, `165-167`, `287-300`; `scheduler.py:880-884` (expected = model_key, native rate, pin or 40 zeros). The `bad_audio` line for `frames` is also wanted in §13.5.1 step 2 (cross-section). |
| take-writer.md: §12.5.2 `runtime` | code_followup | code follow-up | — | Row left as the contract. No caller passes §10's version record (`scheduler.py:878-887`), so `cuda`, `cudnn`, `driver` and `gpu` are null and a driver change starts no new recipe. |
| e2e-slice-status.md 1d: a take's `voice` is null | code_followup (secondary) | code follow-up | — | `provider_voice_id` row left as the contract ("a preset's name"); the Booth's `{"preset": "default"}` isn't recorded (`scheduler.py:878-887` passes none), so TakeView.voice is null. |
| db-records.md: recipes immutable; id_collision forced; exactly the 20 fields | spec_gap | applied | §12.5.2 (bullet under the table); §12.10.1 Derived ids row | `records.py:23-27`, `88-108`. |
| db-records.md: §12.5.3 judges need only model_key, model_rev, compute_type, device | code_followup | code follow-up | §12.5.3 states the full rule | `records.check_judge` (`records.py:28`, `128-133`) checks 4 keys; every judge the engine stores goes through `nq.judge_record` (`nq.py:105-140`) first, so stored judges meet §16.3. Follow-up: make `records.check_judge` apply §16.3's rules. |
| nq-gate.md 2: §16.3 the rules a record must meet | spec_gap (secondary, owner review) | partly | §12.5.3 (owner-review marker) | §12's part: `config_json` is §16.3's 15-field record, GPU fields null on a CPU judge. The rules themselves are §16.3's (cross-section). |
| db-states.md 1: §12.6.1 rows 3–5 "active" | spec_gap | applied | §12.6.1 row 5 | `states.py:26`, `53-58`; row 4's set already matched (`states.py:27`, `51`). |
| db-states.md 2: §12.6.1 row 6 "last generate item" | spec_gap | applied | §12.6.1, paragraph under the table | `states.py:44-48`, `61-64`. |
| db-states.md 3: §12.6.1 row 2, a segment with no block | spec_gap | applied | §12.6.1 row 2 | `states.py:33-43` (LEFT JOIN, `COALESCE(b.narrate, 1)`, no `blocks.removed_at`). |
| db-states.md 4: §12.6.1 row 8 "unresolved flag"; trashed takes | spec_gap | applied | §12.6.1, paragraph under the table | `states.py:28`, `59-60`, `70-75`; no engine code reads `trashed_at`. Worded as a rule: trash never changes a segment's state. |
| ui-mock.md 6: `#fail` token; a cancelled line's segment state | code_followup | code follow-up | — | §12.6.1 gives `pending` (now explicit under the table); the mock (`ui/mock/server.ts:189-197`, `470-478`) should leave a cancelled line `pending` with `last_error` null. |
| db-states.md 7: §12.6.2 seq from an in-memory counter | superseded | partly | §12.6.2 "(new) → queued" row | The classifier said the text stands, but items queued inside a completion transaction (`states._queue_item`, `states.py:185-188`, 217-227) take `MAX(seq)+1`, not the counter; the scheduler's counter takes `max(counter, MAX(seq))+1` (`scheduler.py:114-115`, 215). Reworded to say both. |
| scheduler-items.md: §6.9 pause | spec_gap (secondary) | partly | §12.6.2 `queued` → `waiting` and `waiting` → `queued` rows | §12's part (`scheduler.py:304-311`, 458-487). §6.9's paragraph is cross-section. Also noted `backoff` release (`scheduler.py:329-336`) and recovery's release of waiting items (`recovery.py:265-270`). |
| engine-wiring.md 8: a never-sent item goes back to `queued` at quit | spec_gap (owner review) | applied | §12.6.2 new `dispatched` → `queued` row (owner-review marker) and the sentence under the table | `scheduler.py:268-271` (`undispatch`), 594-597, 645-651. |
| recovery.md: §13.5.2 step 2, a dispatched item with a cancel requested | spec_gap (secondary) | partly | §12.6.2 `dispatched` → `cancelled` row | §12's part. Also added the missing row for recovery's local requeue (`dispatched` → `queued`, "Interrupted by an engine restart", `started_at` cleared: `recovery.py:244-262`), which §13.5.2 step 2 already describes. §13.5.2's sentence is cross-section. |
| scheduler-items.md: a GPU `cancelled` outcome with no cancel request | spec_gap | applied | §12.6.2 new `dispatched` → `failed` row (`cancelled_by_engine`); the quit row above | `scheduler.py:645-656`. |
| incidents-procedure.md: §10.9.3 the quarantine reason | spec_gap (secondary, owner review) | partly | §12.6.2 `dispatched` → `quarantined` row (owner-review marker) | §12's part: `error_code` `suspected_crash_trigger` (`incidents.py:235`, 258-285; `scheduler.py:361-365`). The message's exact form and its owner-review marker are §10.9.3's (cross-section). |
| take-writer.md: §13.5.1 step 7 and §12.7, the completion transaction | spec_gap (secondary) | partly | §12.6.2 `dispatched` → `failed` row (`internal_error`); §12.7 item 3 | `takes.py:185-194`; also `scheduler.py:618`, 834, 840. §13.5.1 step 7's cell is cross-section. |
| scheduler-items.md: §6.9 cancel of a running item | spec_gap (secondary, owner review) | partly | §12.6.2 `dispatched` → `cancelled` row (owner-review marker) | `scheduler.py:491-502`; `mid_call_cancel_kinds` empty (`scheduler.py:419`, 431). §6.9's paragraph is cross-section. |
| incidents-procedure.md: §10.9.3 the owner's retry | spec_gap (secondary, owner review) | partly | §12.6.2 paragraph under the table (owner-review marker); §12.4.5 Attempts bullet | `scheduler.py:382-400`. No M0 route calls it yet. §10.9.3's sentence is cross-section. |
| scheduler-items.md: §12.6.2 owner retry of a quarantined item | spec_gap (secondary) | partly | §12.6.2 paragraph under the table; §12.4.5 Attempts bullet | Next `attempt`, same planned `seed`. §10.9.3's sentence is cross-section. |
| routes-booth.md: §6.10 missing file | spec_change (secondary) | partly | §12.6.3 lead and `file_state` row | §12's part: the audio route marks a `present` take `missing` with `file_state_at` (`routes/booth.py:195-214`). §6.10's rows are cross-section. |
| views.md: TakeView `audio_state` and `mock` | spec_gap (secondary) | no change in §12 | — | Both are views over §12's columns (`views.py:279`, 284); no §12 text describes them. §6.16 is cross-section. |
| views.md: SegmentView `engine_key`, `model_key`, `voice` | spec_gap (secondary) | no change in §12 | — | §12.4.3 says nothing about a segment's recipe; §6.16 is cross-section. |
| fault-cuda-incident.md 5: request ids | already_in_spec (secondary) | no change | — | Checked: §12.6.2's dispatch row and §1.2.3 already give `<id>:<dispatch_n>`, separate from `attempt`. |
| e2e-slice-status.md 4: §9.10 step 2 state words | already_in_spec (secondary) | no change | — | Checked: §12.6.2's states are what WorkItemView shows. |
| ui-booth.md: §12 work-item state words | code_followup (secondary) | code follow-up | — | §12.6.2 lists the states; `BoothPreview.tsx:36-50` should map `dispatched` and `quarantined`. |
| db-states.md 5: §12.7 item 3, duplicate completion | spec_gap | applied | §12.7 item 3 (text under the SQL) | `states.py:202-214`, 247-256. "The transaction rolls back" became "nothing is written": the compare-and-set runs first, so nothing precedes it. |
| db-states.md 6: §12.7 item 3, the queued check and mirror items | spec_gap | applied | §12.7 item 3 (SQL comments and the text under them); §12.6.2 open list of `reason`s | `states.py:217-227`, 270-279; callers pass `check_lane="cpu"` (`takes.py:188-189`, `recovery.py:180-181`); the GPU placement moves the check to lane `gpu` afterwards (`scheduler.py:864-871`). Also `kind = 'generate'` added to the compare-and-set, as `states.py:249` has it, and in §12.6.2's open list of reasons `nq_check` and `mirror` added and `booth` replaced by `perform`, the reason a Booth line's generate item has (`scheduler.py:795`; nothing uses `booth`). |
| nq-gate.md 13: §12.7 item 4, which check decides the take's verdict | spec_gap (owner review) | applied | §12.7 item 4 (and its two owner-review bullets); §12.4.5 NQ bullet | `nq.py:464-466`; the circle runs after, in its own `db.write()` (`scheduler.py:897-922`, 981-982). The general rule (circle, flags, retries inside the NQ transaction) is kept as the M1 contract, with M0's difference marked. |
| nq-gate.md 14: §12.7 item 4, the check item | spec_gap (owner review) | applied | §12.7 item 4 (first sentence, owner-review bullet) | `nq.py:443-457` (CAS `WHERE kind = 'check' AND status = 'dispatched' AND dispatch_n = ?`), `record_check` removes the file on a non-stored outcome (`nq.py:576-578`). |
| pipeline-flow.md: §12.7 item 4, the best take | spec_gap (secondary, owner review) | partly | §12.7 items 4 and 5 | §12's part: item 4 now cites §16.5's best-take rule, and item 5 says M0's circle (NQ only) queues no mirror item (mirroring is M1b). The rule itself and its owner-review marker are §16.5's (cross-section). |
| fault-engine-killed.md E4: A's take is circled by NQ, not through §6 | spec_change (secondary) | partly | §12.7 item 5 | §12's part: M0 circles only by NQ (`scheduler.py:897-922`). §9.11 test 6's wording is cross-section. |
| db-states.md 9: §12.7 item 4 out of scope | superseded | no change | — | Checked: built by nq-gate (`nq.py:435-467`), folded above under nq-gate 13 and 14. |
| recovery.md: §13.5.2 step 1, `takes.adopted` and `TAKE_COLUMNS` | code_followup (secondary) | code follow-up | — | Shim `recovery._adopted_column` (`recovery.py:156-167`); add `adopted` to `states.TAKE_COLUMNS` (`states.py:194`). §12.7 item 3 needs no change. |
| window1-steps.md 14 (D12): `gpu.idle_baseline` as its own settings row | spec_gap (owner review) | applied | §12.8 new "Internal rows" bullet (owner-review marker); §12.3 rule 9 | `tools/gpu_window.py:3276-3305` writes it through `db.Database` holding the engine lock; `wiring.py:139-146` reads `gpu.*` rows as stored; `incidents.py:1223-1253` writes and deletes `gpu.wedged_at`. Rule 9 now allows deleting an internal row (the wedge marker's clear). |
| guard.md: §10.8.3 where `gpu.idle_baseline` lives, and when it is stale | spec_gap (secondary, owner review) | partly | §12.8 "Internal rows" bullet | §12's part: an internal row, never editable, read on every guard run (`wiring.py:672-674`). Validity, staleness and the fake baseline are §10.8.3's (cross-section). |
| engine-wiring.md 7: `gpu.*` aren't settings keys; the version record isn't stored | code_followup (secondary, owner review) | code follow-up | §12.8 states the contract | Nothing writes `gpu.versions` (`wiring.py:658-662` only compares), so `versions_changed` never fires; and `settings.get_settings` logs "unknown key" for every `gpu.*` row (`settings.py:157-159`). Follow-up: skip `gpu.*` rows silently in `get_settings` (or move them to `properties`, an owner choice) and store the version record at start. |
| evidence-trail.md: §10.10.5 `gpu.versions` isn't stored | code_followup (secondary, owner review) | code follow-up | — | Same follow-up as engine-wiring 7. |
| incidents-settle.md: §10.9.6 `gpu.wedged_at` isn't in the settings registry | code_followup (owner review) | code follow-up | §12.8 states the contract | `DbWedgeMarker` (`incidents.py:1223-1253`) works; only the "unknown key" warning on each `get_settings` read remains (`settings.py:157-159`). Same follow-up as engine-wiring 7. |
| db-settings.md: §12.8 `db_uuid` | already_in_spec | partly (precision) | §12.8 properties table, `db_uuid` row | The engine mints it at every open that finds none (`__main__.py:463`, `settings.py:256-265`), not at creation as such: a database the GPU-window tools create has none until the engine opens it. |
| skel-engine-paths.md 3: config dropped LyreBird settings, added `work_dir` and `models_dir` | already_in_spec (secondary) | no change | — | Checked: none of the dropped keys is in `settings.py`'s registry, and §12.8 never had them. |
| db-schema.md: §12.9.1 "inserts its migrations row" | spec_gap | applied | §12.9.1 second bullet | `db.py:184-201`. |
| db-schema.md: §12.9.1 `migrations.app_version` | code_followup | code follow-up | §12.9.1 now says `app_version` is the VoxPop version (§1.6) | The code records the constant `db.APP_VERSION = "0.0.0"` (`db.py:26`, 184, 201; the M0 fixture's row says `0.0.0`); it should record `config.VERSION` ("0.0.1"). |
| db-schema.md: `application_id` set twice | already_in_spec | no change | — | Checked: block 1 of §12.4 holds the PRAGMA, and §12.9.1 now says the runner also sets it. |
| db-schema.md E1: §12.4 placeholders | already_in_spec | no change | — | Checked: eight `sql` blocks, no `<<SQL`; `test_db_schema.py:68-74` compares them with `schema_v1.sql`. No edit was made inside §12.4's SQL blocks, and the `### 12.4 Schema v1` and `### 12.5 ` headings the test looks for are unchanged. |
| db-schema.md: `sqlite_master` equality test | spec_gap | applied | §12.10.1 Schema row | `test_db_schema.py:42-45`, 91-104. |
| db-schema.md: line endings of `schema_v1.sql` | already_in_spec (secondary) | no change | — | Checked: the comparison collapses whitespace. |
| db-core.md: §12.2 step 6 backup | superseded | no change | — | Checked: `db.py:179-184` calls `backup.premigrate_backup` (§13.8's name and sidecar). Its remaining truth (no backups folder fails step 6) is now in §12.9.1 (engine-startup 3, below). |
| db-core.md: §12.2 step 9 (properties row, Booth) | code_followup | code follow-up | — | §12.2 step 9 and §12.10.1's "after any number of opens the Booth exists exactly once" left as the contract. As built nothing writes `last_open` or `created_version` (so SQLite's version isn't recorded at each open, as §12.2 Requirements says), and the Booth is made at the first Perform (`scheduler.py:782`). |
| engine-startup.md 3: §4.5 steps 9–11, the migration happens inside the open | spec_change (secondary) | partly | §12.9.1 fourth bullet | §12's part: the open itself runs steps 1–8, so it needs the backups folder; an older database opened without one fails step 6 (`db.py:179-181`, `__main__.py:460-461`). §4.5's table is cross-section. The follow-up (read the stored library before the open, before the first schema change) stays with §4.5's fold. |
| backup-disk.md 1: premigrate name and sidecar | already_in_spec (secondary) | no change | — | Checked: §12.2 step 6 only cites §13.8; the code now follows §13.8.1. |
| dbcheck.md: "each take's NQ columns equal its deciding check" | spec_gap | applied | §12.10.1 consistency-check table, `take_nq` | `dbcheck.py:135-156`. |
| dbcheck.md: "each recipe's columns equal its JSON" | spec_gap | applied | §12.10.1 table, `recipe` | `dbcheck.py:166-208`. |
| dbcheck.md: "every time and id follows §1.3 and §1.2.1" | spec_gap | applied | §12.10.1 table, `ids_times` | `dbcheck.py:23`, 211-264. Also states the `perf_stats.voice_id` `''` exemption, which the code lacks (fixture-db 1, below). |
| dbcheck.md: Paths: which columns are stored paths | spec_gap | applied | §12.10.1 table, `paths` | `dbcheck.py:24`, 221-233. |
| dbcheck.md: Block "newest revision" | spec_gap | applied | §12.10.1 table, `segment_text`/`block_text` | `dbcheck.py:103-121`. |
| dbcheck.md: `state_mismatches` uses `db.write()`; the check uses `segment_state` read-only | already_in_spec | no change | — | Checked: `dbcheck.py:124-133`, 292-302; added "in one read transaction" while editing the paragraph (`dbcheck.py:296`). |
| fixture-db.md 1: `perf_stats.voice_id` `''` and dbcheck | code_followup | code follow-up | §12.10.1 table, `ids_times`, states the exemption | `dbcheck.py:23` doesn't skip it; `tests/test_db_upgrade.py:29-34` filters the finding. Follow-up: skip the sentinel in dbcheck, then drop the filter. |
| fixture-db.md 2: JSON summary rows vs the copy-hygiene test | spec_gap | applied | §12.10.2 Fixture databases bullet | `tools/make_fixture_db.py:34`, 136-141. Also corrected, in the same sentence, the names and shape as built and as §9.12 already gives them: `m<k>-exit.db`/`.json`, `"milestone"`, `rows` keyed by table (up to 3 each), and "the milestone's scenarios (M0: §9.10's slice and fault test 2)" for "every table the milestone uses" (M0's fixture has no voices row). |
| ui-settings.md: 18.9.3 General `reduce_motion` | code_followup (secondary) | code follow-up | — | Not a §12 matter: `settings.py`'s registry should gain `reduce_motion` (bool, default false) as §18.9.3 defines it. |

## Cross-section (for the owning folds; not changed here)

| Item | Section | Note |
|---|---|---|
| take-writer.md: §12.5.2 mismatch | §13.5.1 step 2 | Add: a result whose `frames` differs from the encoded file's is `bad_audio` (`takes.py:165-167`). |
| take-writer.md: §13.5.1 step 7 and §12.7 | §13.5.1 step 7 | "On failure" should add: a database error rolls back, deletes the placed file and the intent, and fails the item with `internal_error` (`takes.py:185-194`). §12.6.2 and §12.7 item 3 now name `internal_error`. |
| slice-t0.md Run 2; e2e-slice-status.md 3 | §9.10 step 3, §9.3.1 | Device `cuda`, precision `fake`, recipe `fake: true`; §12.5.2's `device` row now says how a fake's `fake` is recorded. |
| fault-engine-killed.md E4 | §9.11 test 6 | A's take is circled by its NQ result (`circled_by = 'nq'`); §12.7 item 5 now says M0 circles only by NQ. |
| pipeline-flow.md: the best take | §16.5 | Add the best-take bullet (rank `pass` < `listen` < `retry` < `not_run`, then `wer`; never over the owner's circle; `circled_reason` "best take by NQ gate v0: <state>"); §12.7 item 4 already cites §16.5 for it. |
| nq-gate.md 2, 3 | §16.3 | The record rules and the `none` judge; §12.5.3 and §12.4.5 point to §16.3 and carry §12's part. |
| nq-gate.md 4, 5 | §16.5 | The `nq_checks` column mapping and the reason shapes; §12.4.5 points to §16.5. |
| guard.md: §10.8.3 `gpu.idle_baseline` | §10.8.3 | Validity, staleness (`"stale": true` or another driver), `not_measurable`, the fake baseline. §12.8's new "Internal rows" bullet is the storage side; §10.8.3 can cite it. |
| window1-steps.md 14 | §10.8.3, §10.10.5 | Where they say "stored as the setting `gpu.*` (§12)", cite §12.8's "Internal rows". |
| incidents-procedure.md: incidents row; incident-notes.md | §10.10.6 | Replace the row's column list with §12.4.6's names (`opened_at`, `closed_at`, `state`, `host_key`, `kernel_log` `captured`/`unavailable`/`fake`, no path or `device_incident` column, `notes` never written). §12.4.6 now points to §10.10.6 for the mapping. |
| incidents-procedure.md: quarantine reason; owner's retry; scheduler-items.md: owner retry | §10.9.3 | The `error_message` form and the excerpt rule; the retry as a new item carrying `infra_attempts` and `incident_ids_json`, taking the next `attempt` with the same `seed`. §12.6.2 carries the status side. Also §10.9.3 still says `infra_incidents` where the column is `infra_attempts`. |
| scheduler-items.md: §12.6.2 priority | §10.5.2 | Add: the class is stored as `work_items.priority`, `recovery` 4 … `background` 1 (§12.4.6 now says so). |
| scheduler-items.md: §6.9 pause and cancel | §6.9 | Pause/resume via `lane_paused`; in M0 no kind uses the per-step hook (owner review). §12.6.2's rows carry the status side. |
| recovery.md: §13.5.2 step 2 | §13.5.2 step 2 | Add: a `dispatched` item with `cancel_requested_at` set becomes `cancelled`. §12.6.2 now has both recovery rows. |
| routes-booth.md: §6.10 missing file | §6.10 | The `Missing file` and `If-None-Match` rows; §12.6.3 now lists the audio route's `present` → `missing`. |
| views.md: SegmentView; TakeView | §6.16 | No §12 change needed. |
| engine-startup.md 3 | §4.5 steps 9 and 11, "Why this order" | §12.9.1 now says the open runs the migrations and needs the backups folder. |
| admission.md: §10.7.6 spill; §10.7.4 RAM keys | §10.7.6, §10.7.4, §20 | The exact spill rule (§12.4.6's `rtf` row now matches); M0 records no RAM figures; add the engine-or-model keying question to §20. |
| seeds-nq-text.md: base seed | §17.7 | Already states the rule; an owner-review marker for the minting, if wanted, goes there. §12.5.1 now says where it is stored. |

## Observations (outside the items; not folded, for the review step)

1. §12.8 `last_daily_backup` says "`YYYYMMDD`", but `__main__.py:548-549` stores `now_iso()` (an instant; the M0 fixture holds `"2026-12-15T19:42:34.577Z"`). The due check reads the backup file names, not the property (`backup.py:199-210`). Spec or code to be settled.
2. §12.2 steps 5 and 8 run only for an existing database: a new one gets neither `quick_check` nor the post-migration checks (`db.py:163-177`), although step 8 says "after any migration".
3. `perf_stats` is written but never read in M0: `states.get_perf` has no caller, so ETAs, admission (registry budgets, engine-wiring 12), disk estimates and the spill flag don't use it yet.
4. `tools/db_upgrade_check.py` doesn't exist and no Settings route runs `dbcheck`; the consistency checks run only in the tests (§12.10.1 and §12.10.2 name both; M1's exit needs the tool).
5. Recipe `params` (§12.5.2: "after defaults", "the request as validated") is the result's `params_resolved` when it is an object, else the item's `params_json`, which holds the params as given (`takes.py:309-311`, `scheduler.py:798`). Worth checking against §8.9.3.
6. While an item waits for the GPU lease it stays `dispatched` (engine-wiring 1), so §12.6.1 row 3 reads `rendering` during a lease wait, and `wait_reason` `lease` is unused in M0.
7. Unchanged by this fold and left as the contract (code follow-ups above): §12.2 step 9 and Requirements (no `last_open`/`created_version` written, Booth made lazily), §12.5.2 `patch_set`, `runtime` and `provider_voice_id`.

Status: DONE 2026-12-22. 87 rows for 87 items. spec-work/12.md: the eight §12.4 SQL blocks are unchanged and still equal `schema_v1.sql` (checked), the `### 12.4 Schema v1` / `### 12.5 ` headings the schema test reads are unchanged, all 13 "*Decided here:*" markers are kept, 12 owner-review markers were added, and `assemble_spec.py --check` passes.

## Check (independent review of this fold, 2026-12-22)

Method: every applied or partly applied row was re-derived from its erratum and the code (`db.py`, `ids.py`,
`records.py`, `states.py`, `scheduler.py`, `takes.py`, `nq.py`, `dbcheck.py`, `settings.py`, `wiring.py`,
`incidents.py`, `recovery.py`, `routes/booth.py`, `__main__.py`, `tools/make_fixture_db.py`,
`tools/gpu_window.py`, the tests, and the committed `m0-exit.db`/`.json`, read only), then the new text was
read against it and against the rest of 12.md and the already-folded 06, 13 and 16.

**Verified, no change.** §12.1 fixture-voice note; §12.2 step order, the WAL reason and the `unreadable`
refusal; §12.3 rules 2, 4, 5 and 9; §12.4.3 search; §12.4.6 `priority` 4 to 1; §12.5.1 base seed; §12.5.2
`host_version`, `device`, `model_rev`, `sample_rate`, the 20 fields and the backend-chatterbox marker;
§12.6.1 rows 2 and 5 and row 6's rule; §12.6.2 pause and resume, the quit row, recovery's cancel, the
per-step-hook marker and the open list of reasons (`perform`, `nq_check`, `mirror`); §12.6.3; §12.7 item 3's
compare-and-set and outcomes, item 4's compare-and-set and verdict rule, item 5; §12.8 internal rows and
`db_uuid`; §12.9.1; §12.10.1 Schema, Derived ids, Completion, Search, Measurements and the `take_nq`,
`recipe`, `paths` and `ids_times` checks; §12.10.2; §12.11. The eight §12.4 SQL blocks are byte-identical
to the pre-fold file and still equal `schema_v1.sql` under the test's normalisation; the `### 12.4 Schema
v1` and `### 12.5 ` headings are unchanged; 13 "*Decided here:*" and 12 owner-review markers;
`assemble_spec.py --check` passes.

**Corrected in 12.md.**

| Where | What and why |
|---|---|
| §12.2 step 2; classification table | "with read-only pragmas only" was inexact: the step also reads `sqlite_master` (`db.py:136-148`). The step now names the three reads, the table's column is `sqlite_master` (empty or any, which is what the code tests, not "tables"), and the last row reads as one clause |
| §12.2 Connection | the added sentence restated the one before it; now one clause each for `write()` (also: rolls back on any exception) and `read()`, cited as `voxpop_engine/db.py:290-308`, because bare `db.py` in this bullet means LyreBird's |
| §12.4.5 Attempts; §12.6.2 paragraph | the owner's retry keeps the **quarantined item's** seed, not "the planned seed": the seed schedule depends on the attempt (`seeds.py:1-15`, §17.7) and the retry takes a new attempt (`scheduler.py:382-399`). Also noted that a quarantined item still holds its attempt in the unique index, and split "A generate item carries … and `reason` says why it exists" so that `reason` is every item's (the list now includes check and mirror reasons) |
| §12.4.5 NQ marker | "a check whose worker never reported a judge is stored against the `none` judge" omitted fake mode and `ready.judges`; now §16.5's order: the fake judge in fake mode, else the judge `ready` reported, else `none` (`scheduler.py:968-975`), as 16.md already says |
| §12.4.6 Incidents | the list after the colon left out a non-device `host_died` (§10.9.1: device only if CUDA was initialised); rewritten so every kind is covered. Added that the row is upserted at each change and `notes` is never written (`incidents.py:1136-1166`, 2174-2180) |
| §12.4.6 `rtf` row; measurements paragraph; admission marker | "a generation strictly more than 2.0 ×" had no subject (now "whose `rtf` is more than"); the ride-along sentence was hard to parse and is now one list with `states.py:282-292`; the marker now also says `vram_peak_mb` has generates' readings only (nothing calls `update_perf` outside `complete_generate`) |
| §12.5.2 "As run" | "`device` and `precision` are the host's choice" was an invented reason; the fact is that the request names neither (§8.7.4; `scheduler.py:878-887`), so they are checked for validity only |
| §12.5.3 | the 15-field rule and the CPU-judge nulls were stated twice in a row; now once, inside the owner-review marker, with `nq.judge_record` as where §16.3's rules are applied |
| §12.6.1 paragraph | "trash never changes a segment's state" was broader than the code shows (it would bind M1's trash design); now "`trashed_at` isn't an input of the state" (`states.py:31-79`) |
| §12.6.2 `seq` row | "never falls below it" was vague; now testable: one more than the larger of the counter and `MAX(seq)`, or `MAX(seq) + 1` inside a result's transaction, so every seq is above every existing one |
| §12.6.2 `queued` → `waiting` | "an item enqueued while the queue is paused waits the same way" is false for the check and mirror items a result's transaction queues: they stay `queued`, and `tick` dispatches nothing while paused (`scheduler.py:565-566`). Said so |
| §12.6.2 recovery row | `wait_reason` is cleared too (`recovery.py:258-260`; §13.5.2 step 2 already says so) |
| §12.6.2 quarantine row | added that `infra_attempts` and `incident_ids_json` change as for a requeue (`scheduler.py:361-365`), which the retry paragraph relies on |
| §12.6.2 `internal_error` | it also covers the scheduler's catch-all, not only "the take or check pipeline" (`scheduler.py:615-618`) |
| §12.6.2 `cancelled_by_engine` | "and the engine isn't quitting" was inexact: the quit exception is only for a command never sent (`scheduler.py:647-657`); the `error_message` is now given |
| §12.7 item 3 | the SQL comment also names `req_id` (from the item) and loses a nested parenthesis; "a database error" became "any error inside the transaction (a database error, an id collision)", since `IdCollisionError` from `ensure_recipe` takes the same path (`takes.py:186-194`) |
| §12.7 item 4 | "whether to requeue or quarantine after a crash is the scheduler's decision" was inexact: a CPU-worker crash is a `not_run` check (`worker_crashed`) and ends the item `done`; a GPU host's incident records no check and the incident procedure decides (`scheduler.py:642-643`) |
| §12.10.1 Opening | the new `unreadable` refusal had no test listed; `test_db.py`'s non-SQLite file test is now named, and the LyreBird-shaped case says "id 0 with tables" |
| §12.10.1 `segment_text` | only the block half was spelled out; the segment half (`text_rev` equals the newest revision; none means `text_rev` 0, `dbcheck.py:80-100`) added |
| §12.10.1 `ids_times` | the search index's tables are left out (`dbcheck.py:211-214`) |
| §12.11 new row | LyreBird line citation added (`db.py:652-670`) |

**Calls that hold.** Every code follow-up stands: the spec is the contract and the erratum or code shows the
code short of it (2b `patch_set`, `runtime`, the Booth preset's `provider_voice_id`, `records.check_judge`,
the mock's cancelled line, the Booth status map, `adopted` in `TAKE_COLUMNS`, the `gpu.*` warnings and the
unstored `gpu.versions`, `migrations.app_version`, step 9, the `perf_stats.voice_id` sentinel,
`reduce_motion`, the unwired spill flag). Step 9 note: if the owner prefers the Booth made at first Perform,
§12.2 step 9, §12.5.1 and §12.10.1's Opening row change together. Every "no change" row holds. Nothing was
rejected.

**Cross-section status.** Already present in the other section files (no further change): §6.9 pause and
cancel, §6.10 missing file and `If-None-Match`, §6.16 views (06.md); §13.5.1 steps 2 and 7, §13.5.2 step 2
(13.md); §16.3 rules and the `none` judge, §16.5 reasons, column mapping and best take (16.md). Still
needed: §9.10 step 3 and §9.3.1; §9.11 test 6; §10.8.3, §10.9.6, §10.10.5 (cite §12.8 "Internal rows");
§10.10.6 incidents row; §10.9.3 (and `infra_incidents` → `infra_attempts`); §10.5.2 priority; §10.7.6 and
§10.7.4 with the §20 question; §4.5 steps 9 and 11; §17.7's citation. New from this check: §20's §12 list
quotes three lines whose wording changed; §6.9 needs the same pause precision as §12.6.2; §16.4's "If the
GPU judge fails, its checks are `not_run`" isn't what the GPU lane does (below).

**Left open (for the review step; not changed here).**

1. The fold's observations 1–7 stand as written above.
2. New, code: a recipe's `params` include `seed`, because `takes._recipe` takes the host's `params_resolved`,
   which §8.6 fills with the seed (`takes.py:309-311`). §12.5.2 says "never the text, the seed or a fault",
   and recipes are meant to be shared (PLAN §5.2 item 1): the M0 fixture has 4 takes and 4 recipes, each
   with its own seed in `params`. Follow-up: drop `seed` (and any fault) from `params` in the take writer.
3. New, code: `{backups}` in §12.2's messages should be a Windows path, but the engine never passes
   `backups_display`, so the WSL path is shown (`db.py:108`, `__main__.py:460-461`).
4. New: `last_clean_shutdown_at` (§12.8) is never written either; only `db_uuid` and `last_daily_backup` are.
5. New, code or §16.4: on the GPU placement a check whose host answers with an error that isn't an incident
   fails the check item with the host's code (`scheduler.py:658-661`); no `not_run` check is stored and
   the take is never circled. In M0 the GPU placement runs only in the probe.
6. When the e2e-slice-status 1d follow-up lands, §12.5.2's `provider_voice_id` "Comes from" needs "or the
   request's preset", because M0's `{"preset": "default"}` has no `voices` row.

Status: CHECK DONE 2026-12-22.
