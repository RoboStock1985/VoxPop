# Integration ledger: §13–§17 (SPEC v2 draft 1)

Written 2026-12-23 by the integrator of §13, §14, §15, §16 and §17. The blocks come from
`spec-v2/amend/A1.md`–`A10.md` and `A10-listings.md` (every block whose heading names §13–§17: A1 4, A2 7, A3 2,
A4 2, A5 1, A6 41, A7 1, A9 17; A8, A10 and A10-listings have none), applied to `spec-v2/work/13.md`–`17.md`,
which held v1.1's text exactly as `docs/SPEC.md` (= `spec-v1.1.md`) had it when this run started. The blocks quote
v1.1 as the stale `spec-work/` files held it; where the fold's fix step had since changed an anchor's text, the
fix step's wording is kept and the block's change made on it ("merged"). Settlements of
`spec-v2/registry-issues.md` (RI-n) are applied where they name these sections; its open items (OB-n) that touch
these sections are listed at the end, applied only where the registry gives them to this integrator.

Status: complete (2026-12-23). The five work files hold §13–§17 of v2 draft 1; `docs/SPEC.md` isn't touched.

| Block | Outcome | Where | Note |
|---|---|---|---|
| A6 §13.1 What M1 builds in storage | merged | §13.1's table, the three rows replaced | The fold's fix step had changed the first row's Built cell to "M0; as built not wired (§13.10): a code follow-up, due before M1b's renders"; A6's row moves the "not acting" fact into the Part cell, and the merged row keeps the fix step's "a code follow-up, due before M1b's renders". The sub-section's heading "What M0 builds" is kept (it already listed later milestones) |
| A6 §13.2.2 The cache's files | applied | §13.2.2's tree, the `cache/` line replaced by three | |
| A6 §13.2.2 Calibration measurements | applied | §13.2.2's tree, after the `nq/` line | |
| A6 §13.2.2 The cache is rebuilt, never reconciled | applied | §13.2.2, after the "no sidecars" bullet | |
| A6 §13.2.3 Changing the library root | applied | §13.2.3, after "Other checks on the root" | RI-25 (the root checks are M1a, with the checklist) is already met by the block's own "(M1a, with the first-run checklist)" |
| A6 §13.2.3 The calibration sets' folder | applied | §13.2.3's tree, after the `Lab\` line | |
| A6 §13.2.4 M1's temporary files | applied | §13.2.4, after the `tmp/` bullet | |
| A6 §13.2.5 Calibration files at a glance | applied | §13.2.5's table, after the Lab report row | |
| A6 §13.2.5 Working masters are never deleted automatically | applied | §13.2.5's table, the Working master row replaced | QB-15: PLAN §5.3 followed; the marker is §13.9.1's |
| A6 §13.2.5 Logs at a glance | applied | §13.2.5's table, after the Quarantined file row | |
| A6 §13.3.4 The master's passes and the gap piece | applied | §13.3.4, its first two bullets replaced | The tiling bullet stays: a `gap` position has no `render_segments` row, so "every `render_segments` row has its `take` piece" still holds |
| A6 §13.3.1 An export's source is a take or a master | applied | §13.3.1's table, the Export row replaced | |
| A6 §13.3.5 The export, asset and calibration sidecars | merged | §13.3.5's table, the `export` and `asset` rows replaced and the `nq_calibration` row added after them | **Conflict, the definer wins:** A6's `export` row gave a chapter file `master` `{"id", "audio_sha256"}` and listed no `source` or `preset`; §23.8 (the exports contract's definer, INDEX §3.4.1) gives every export sidecar `source` (the take or master, with `kind`) and `preset`, and a take's `qa` too, and RI-24 settles on §23.8's shapes. The merged row names `source` and `preset` (§23.8), a take's keys with `qa` (§23.8) and a chapter file's (§28.10.5); `master` is dropped. OB-19 (the waived approval's shape) is met by citing §28.10.5. Also added, by OB-25's alignment with §30.3.3 (its definer), a pointer in the `master` row: a frozen master's sidecar adds `frozen_from`, `approval`, `proof` and `gate` (§30.3.3) |
| A6 §13.3.5 Who writes each sidecar | applied | §13.3.5, after "A sidecar holds no absolute path…" | |
| A6 §13.4.1 The placeholder claim for human-named library files | applied | §13.4.1, the Human-named bullet replaced | |
| A6 §13.4.3 M1's writers | applied | §13.4.3, its last sentence replaced | |
| A6 §13.4.4 The intent kinds M1 adds and their appliers | merged | §13.4.4, its last paragraph replaced by the paragraph, "The kinds M1 adds" and the table | Op keys named as their definers name them: `clip_upload` and `voice_reference` (§21.3, §21.6; §21.15 item 6, which registry Part C marks met), `take_export` (§23.8); §28 names no op for a chapter file, so its row cites §28.10.4. **Conflict, the definer wins (OB-25):** the `freeze` row's replayed transaction read "approval's copy"; §30.3.4 (the approval transaction's definer, INDEX §3.5) replays the approval transaction with its re-check first, so the cell now cites it |
| A6 §13.4.5 One peaks format for masters too | applied | §13.4.5, the end of the Peaks bullet | |
| A6 §13.5.2 Step 1: every kind applied | applied | §13.5.2 step 1, the M0 bullet replaced | |
| A6 §13.5.2 Step 2: a master build cut short | applied | §13.5.2 step 2, its last sentence | |
| A6 §13.5.2 Step 3: deletions by hand finished | applied | §13.5.2 step 3 replaced | |
| A6 §13.5.2 Step 4: an empty placeholder alone | applied | §13.5.2 step 4, its last sentence | |
| A6 §13.5.2 Step 8: reconcile, then the mirrors and failed masters | applied | §13.5.2 step 8 replaced | Trigger `recovery` checked against §27.3.2's table |
| A6 §13.6 Mirroring through the `io` runner | merged | §13.6, the whole sub-section replaced | **Conflict, the definer wins (OB-25):** the Library unavailable bullet had "every item that writes into the library (mirrors, encodes, approval's copy) waits"; §30.3.1 refuses Approve with 409 `library_unavailable` and §30.3.6 fails a running approval with the reason, *decided there* never to wait. Now: mirrors and encodes wait; a route that writes at once (a clip upload, §21; Approve, §30.3.1) answers 409, and an approval already copying fails with the reason (§30.3.6) |
| A6 §13.7 Reconcile in two parts, its report, and deep verify | merged | §13.7, the whole sub-section replaced | Added one paragraph, "Restoring from the other copy": the restoring transaction calls `review.on_file_restored_cx` (§29.4.1 move 9). §29 (the flags' definer) already says "§29.4.1 move 9, which §13.7's restore calls", so without it that cross-reference had no target (OB-21; registry recommendation adopted) |
| A6 §13.8.1 Daily, approval and manual backups | applied | §13.8.1's table, the `daily`, `approval` and `manual` rows replaced | `premigrate` and `prerestore` rows unchanged, as the block says |
| A6 §13.8.2 One backup at a time, its version, and its failure notice | applied | §13.8.2, its last paragraph replaced | Recorded for the review step, not changed here (not this integrator's file): §34.4's "One at a time" bullet says §13 names "a backup, a restore and a maintenance run" as kinds that never overlap, whose start you make is refused 409 `job_running`; §13.8.2 (the kinds' owner, to whom §34.4 delegates the rule) instead has a backup wait behind another (phase `waiting`), and §13.12 tests Back up now waiting during a maintenance run's backup. §34.4's parenthetical should read as §13.8.2 does |
| A6 §13.8.3 Restoring, as an engine job | merged | §13.8.3, the whole sub-section replaced | **Conflict, the definer wins:** the block had the restore wait, `queued`, until every other engine job ended; §34.4 (the definer of how engine jobs run; RI-1–RI-6 make A10 the definer of §34's mechanisms) has an *alone* kind first cancel every other engine job and wait for each to end (one already in its last transaction finishes it). The sentence now says so, citing §34.4 |
| A6 §13.9.1 No master file is purged automatically | applied | §13.9.1's table, the two master rows replaced by one | QB-15 written as the task requires: PLAN §5.3 followed, marked "*PLAN §5.3 followed (QB-15), owner to decide:* recommended instead: delete a superseded working master's file 1 h after a newer master replaces it". The old row's *Decided here* goes with it (RI-29: §20.2's entry for §13.9.1 is §20's integrator's to remove). Noted for the review step: A10's §12.6.4 block repeats the same QB-15 marker; the rule's home is §13.9.1 |
| A6 §13.9.1 Log retention | applied | §13.9.1's table, after the Quarantine row | |
| A6 §13.9.2 The structural test knows M1's references to takes | applied | §13.9.2, the end of the structural-test paragraph | |
| A6 §13.9.3 When the purge runs, `last_purge`, and the preview | applied | §13.9.3, its last paragraph replaced | |
| A6 §13.9.4 The maintenance loop | applied | §13.9.4, its paragraph replaced (heading kept) | "§34.4's *alone* rule" for a run due during a restore agrees with §34.4 (a job the engine starts waits) |
| A6 §13.9.5 Superseded masters, by hand | applied | new §13.9.5, after §13.9.4 | Number as the block gives it; other sections already cite §13.9.5 |
| A6 §13.10 Disk levels during a run | applied | §13.10, after the levels table | The fold's "As built … a code follow-up, due before M1b's renders" paragraph stays above the readings: it is M0's state, and the new paragraph is M1b's contract |
| A6 §13.10 The estimate and the refusal before a run | applied | §13.10, the Estimates paragraph replaced | Style: the one remaining "Settings → Storage" in §13.10 now reads "Settings › Storage", as A6's blocks and the rest of v1.1 write it |
| A6 §13.11 Constants | applied | §13.11, the constants paragraph replaced | The 1-hour grace for superseded masters goes, with QB-15 |
| A6 §13.12 M1's storage tests | merged | §13.12's table and its opening sentence | The ten rows are added after "Paths and sidecars", except that two of them take the place of v1.1 rows they wholly restate (nothing said twice): "Mirroring (M1b)" replaces v1.1's Mirroring row, keeping its "it never overwrites", and "Reconcile (M1b)" replaces v1.1's Reconcile row. v1.1's Disk row loses "a render whose estimate crosses `stop` is refused", which "Disk during a run" now tests as a Perform (D1). The block's note "Each row is T0 on fakes unless it names another tier" goes into the opening sentence, which also says the Windows paths row meets drvfs for real, in e2e |
| A6 §13.14 Storage routes and views | applied | new §13.14, at the end of §13 | Codes and kinds checked against §34.4: `job_running` `{"job_id"}` (RI-1), kinds `backup`, `restore`, `quarantine_delete`, `masters_delete`, `db_check` (RI-4), a restore's scope `{"type": "backup", "id"}`, `project_id` null (RI-5) |
| A6 §13.15 Settings › Backups and › Storage | applied | new §13.15 | |
| A6 §13.16 Storage notices | applied | new §13.16 | Codes as INDEX §3.4.2 names them |
| A2 §14.1 What `nq` provides for M1's checks | applied | §14.1's table, the `nq` row replaced | The block's row keeps v1.1's cell word for word and adds gate v1's sentences; §14 was final in v1.1 (the fold had finished: `errata/FOLD-SUMMARY.md`) |
| A3 §14.1 `control`'s document readers | merged | §14.1's table, the `control` row's What it holds cell | Merged with A3's rule 7: the same row's What runs in it cell now names the reading helper, `python -m voxpop_engine.manuscript_read` (§24.4.4; rule 7), since rule 7 says the readers are imported only by it, in `control`, and A6's §3.3 block runs it there |
| A3 §14.1 Rule 7: the document readers | applied | §14.1, rule 7 after rule 6 | |
| A1 §15.6 The composite reference and its derivation version | applied | §15.6, the "given the reference file unchanged" bullet replaced | |
| A5 §15.7 The retry's sampling band | merged | §15.7, after the `seed` bullet | Merged with §15.7's table: the `top_p` row's "the retry policy may vary it" now reads "the retry keeps it (below)", because the block (the retry band's definer, INDEX §3.3) moves `temperature` only and keeps `top_p`. The `temperature` row ("the retry policy may vary it") stays true |
| A1 §15.8 The measured manifest served | applied | §15.8, its first paragraph replaced | |
| A4 §15.8 Parity's safe length counts the spoken text from M1b | merged | §15.8's table, the Safe call length row | The block's row carried the stale `spec-work` wording "*Decided in the M0 build (pipeline-flow, chatterbox-patches)…* refused by the engine with 400"; the fold's fix step had made it "(chatterbox-patches) … refused by the engine (the check pipeline-flow built) with 400". The fix step's wording is kept and A4's M1b clause added after "fault tokens removed" |
| A1 §15.8 The watermark row | applied | §15.8's table, the Watermark row replaced | Closes §21.15 item 12 |
| A1 §15.8 ModelInfo's `progress` names its command | applied | §15.8, the ModelInfo paragraph replaced | |
| (integrator) §15.8 presets, for QA-6 | merged | §15.8's table, the "Design, presets, direction tags" row | No block touched this row, but A1's §6.9 block ("a real Chatterbox lists none (§15.8)") and §23.2's preset row ("a real Chatterbox lists none (§15.8; 23.11's QA-6)") cite it for a rule it contradicted ("the built-in voice is listed as the preset `default`, §6.8"). The row now says a fake engine lists `default` and, from M1a, a real Chatterbox lists none, citing QA-6's marker in §23.11 (its definer, A1) rather than restating it. §6.8's presets row (v1.1: "fake or real") is the §6 integrator's to align |
| A2 §15.10 Regression rule 5 under gate v1 | applied | §15.10, the regression rule's item 5 replaced | The M0-build bullet "Conditions 4 and 5 are `not_run` until … gate v1 (M1) exist" stays: rule 5 now says when (once the manifest holds `gate_v1`), which A9's window-3 step `golden_v1` writes (§17.9; this meets OB-11) |
| A2 §16.1 The NQ worker also tracks pitch | applied | §16.1's second bullet, its first sentence replaced | |
| A2 §16.2 The NQ models' `progress` names their command | merged | §16.2, the ModelInfo bullet replaced | The block's text had the stale `max_chars` 0 "(no text limit)"; the fold's fix step had made it "(an `asr` model takes no text; never checked, §8.6)", which is kept, with A2's `progress` change and its `librosa-pyin` sentence |
| A7 §16.3 The proof's judge: input `master_window` | applied | §16.3, after the "exactly these 15 fields" bullet | |
| A9 §16.4 `nq_placement`'s values, and how it changes from M1c | applied | §16.4, the `nq_placement` bullet replaced | Question 38 (carry-list D8) marked "*Default adopted (carry-list D8), owner to review:*" where the rule is stated. The block turns v1.1's "*Decided in the M0 build (window-rules, w1-decide, engine-wiring), owner to review:*" marker into "The M0 build decided the same (…)": for §20's integrator, §20.3's rows for those units still stand |
| A9 §16.4 Queued checks follow a placement change | applied | §16.4, the check-lane bullet replaced | Covers a clip's transcript (§21), so OB-9's ask of §31.12.3 is already met here |
| A9 §16.4 A failing GPU judge records `not_run` | applied | §16.4, the "CPU NQ is a measured, recorded choice" bullet replaced | For §20's integrator: §20.4's §16.4 code follow-up ("As built, a GPU-lane check … fails its item … code follow-ups") is now an M1c contract |
| A9 §16.4 When `gpu_fp16` runs | applied | §16.4's table, the `gpu_fp16` row replaced | |
| A2 §16.5 Gate v1 judges every new check | applied | §16.5, its opening paragraph replaced | |
| A4 §16.5 The expected text from M1b | applied | §16.5, the "In M0 the expected text" bullet replaced | |
| A2 §16.5 Where gate v1's rules are | applied | §16.5, a paragraph at its end, after the Best take bullet | |
| A9 §16.8 From M1c, calibration re-decides the placement | applied | §16.8, the Output bullet's sentence replaced | |
| A9 §16.9 Turbo is measured again in M1c | applied | §16.9, the sentence replaced | |
| A9 §16.10 The calibration's labelled set as fixtures | applied | §16.10, after the `planted` bullet | |
| A2 §16.12 Gate v1's tests | applied | §16.12's table, after its last row | |
| A9 §17 M1's windows | merged | §17's opening: the first paragraph reworded, the block's paragraph after it | Merged with OB-31, which the registry gives to the integrator of §17: v1.1's "Real GPU work in M0 happens only in windows the owner gives" now reads that real GPU work happens only in GPU windows, each run by Claude once the card has been checked idle, with nothing else using the GPU (PLAN §15; §19.8; `docs/STATUS.md:67-68`: "read that as 'run by Claude when the card is idle'"). The block's own "each run by Claude once the card has been checked idle (…)" moved into that sentence with its citations, so it is said once, and the block's paragraph keeps the windows 3–5 and the §33.5 pointer. Citation fixed: the block's "PLAN §15, lines 1588–1590" is lines 1591–1593 of `docs/PLAN.md` as it now stands (1588–1590 hold a blank line, "For every milestone" and the fakes rule). Left as it was, for the review step: "ZONOS3 may need a third (PLAN §19.11)" now sits beside M1's window 3; window 2 gave ZONOS3's ggml server a verdict ("works", `docs/STATUS.md`), so no third M0 window is planned, but a reader could take "a third" for plan `w3` |
| A9 §17.1 The plans of M1's windows | applied | §17.1's subcommand table, the `run` row replaced | |
| A9 §17.1 M1's later-day steps | applied | §17.1, the `run` refuses bullet's parenthesis replaced | Rewrapped only |
| A9 §17.1 Engine steps | applied | §17.1, after the GPU-heavy-step bullet | |
| A9 §17.1 Windows stop writing `nq_placement` in M1c | applied | §17.1, the "A window changes only" bullet replaced | |
| A9 §17.4 M1's plants: invented audio and derailment | applied | §17.4, after the planted-defects paragraph that ends "…each signature as a count." | `intended_type` values checked against §16.10's defect list |
| A9 §17.8 Tests of M1's window tooling | applied | §17.8, after its last bullet | |
| A9 §17.9 Window 3: your voice on the real path | merged | new §17.9, at the end of §17 | Citation fixed: "PLAN §15 M1a, lines 1655–1661; §15, lines 1588–1590" is "lines 1658–1664; … lines 1591–1593" in `docs/PLAN.md` as it now stands (M1a's bullet is 1658–1664, the windows rule 1591–1593) |
| A9 §17.10 Window 4: a chapter end to end | merged | new §17.10 | Citation fixed: "PLAN §15 M1b, lines 1662–1678" is lines 1665–1681, and "§15, lines 1588–1590" is 1591–1593 |
| A9 §17.11 Window 5: the GPU judge's checks | merged | new §17.11 | Citation fixed: "§15, lines 1588–1590" is 1591–1593 |

Totals: 75 blocks, 60 applied as written, 15 merged, none rejected; one change made by the integrator alone (the
§15.8 presets row), recorded above.

## Open items of `registry-issues.md` that touch §13–§17

| Item | Status here | Note |
|---|---|---|
| OB-31 (§0 rules 14–15 and §17's opening: "windows the owner gives") | applied, for §17 | Given by the registry to the integrator of §17 (see the A9 §17 row). §0 rule 14's wording is §0's integrator's |
| OB-25 (§13 and §30: the frozen master's sidecar keys, approval's copy and the library, the `freeze` applier) | applied | Two parts were conflicts with §30, the definer of the approval transaction, and are resolved by the definer rule (§13.6's Library unavailable bullet; §13.4.4's `freeze` row); the third is a pointer in §13.3.5's `master` row to §30.3.3's keys |
| OB-21 (storage flags; the restore calls `review.on_file_restored_cx`) | applied | §29 already cites "§29.4.1 move 9, which §13.7's restore calls"; §13.7 now says it. The categories were already §29.3.1's in A6's text |
| OB-19 (the export sidecar's `approval` for a waived approval) | met by reference | §13.3.5's `export` row cites §28.10.5, which holds the shape |
| OB-9 (a placement switch moves queued clip transcripts) | met in §16.4 | A9's §16.4 block moves "`check`, `proof` and a clip's transcript"; §31.12.3's own sentence is A9's |
| OB-11 (the CPU-only step that computes the golden takes' gate-v1 verdicts) | met in §17.9 | Window 3's `golden_v1` step does it, and §15.10 rule 5 reads its `gate_v1` verdicts; §33.5 may cite it |
| OB-1 (the intent kind and op for a calibration build's files) | left for the review step | Needs A9's and A6's choice. The recommendation, an `asset` intent with op `nq_calibration` whose applier returns `late`, would be one more row of §13.4.4's table; §13.3.5 already has the `nq_calibration` sidecar and names §31's build as its writer |
| OB-8 (the clip heard-words path, and `library:` inputs for clip jobs) | left for the review step | The `library:` inputs are §27.5.1's, not here. For §13: `work:nq/voices/<voice id>/<work item id>.json` (§21.5) is in neither §13.2.2's tree nor §13.7's table; as written, §13.7's row "A file in `work:` with no row and no intent … otherwise moved to `work:_quarantine`" could quarantine a clip's heard words, which only `voice_clips.gate_json` names; §21.15 item 5 proposes keeping such a file while its item is `done` |
| OB-10 (§13.3.6 points to §22.7.4's three word-rows keys) | left for the review step | One sentence in §13.3.6; §22.7.4 already extends §13.3.6's document by reference, and §21.5 adds the `clip_words` variant |

## For other sections' integrators and the review step

- §34.4 (A10): its "One at a time" bullet says §13 names "a backup, a restore and a maintenance run" as kinds that
  never overlap and are refused 409 `job_running`; §13.8.2 has a backup wait behind another (phase `waiting`), and
  §13.12 tests a manual backup waiting during a maintenance run's backup. §34.4 delegates the rule to §13, so its
  parenthetical should follow §13.8.2. (§13.8.3's restore now follows §34.4's *alone* rule, as §34.4 defines it.)
- §20 (RI-29 and the like): §20.2's entry for §13.9.1's old *Decided here* (the 1 h purge) goes, QB-15's marker
  replacing it. §20.4's code follow-ups for §15.8 (`registry.DEFAULT_CAPABILITIES_DIR`; the `["synthesize"]`
  progress) are now M1a contracts, and §16.4's ("a GPU-lane check … fails its item …") an M1c one; §20.4's §13.1
  entry quotes the row as v1.1 had it. §20.3's rows for window-rules, w1-decide and engine-wiring at §16.4 still
  stand, though §16.4's marker for them now reads "The M0 build decided the same".
- §12.6.4 (A10's block) repeats QB-15's marker; the rule's home is §13.9.1, which carries it.
- §6.8 (v1.1's presets row: the built-in voice listed "fake or real") is for the §6 integrator to align with QA-6
  (§23.11), as A1's §6.9 block and §15.8 now read.
- §0 rule 14's "windows the owner gives" (OB-31) is for the §0 integrator.
- PLAN line numbers: A9's blocks cited `docs/PLAN.md` three lines low throughout; the six in §17 (its opening,
  §17.9, §17.10, §17.11) are re-anchored on PLAN as it now stands (1591–1593 for the windows rule, 1658–1664 for
  M1a, 1665–1681 for M1b). Other authors'
  PLAN line citations in other sections weren't checked here.

## Checks run on the five files

- Every `§n.m` these files cite resolves to a heading in `spec-v2/work/` (v1.1's §0–§20 and the new §21–§34); the
  only misses are PLAN sections (PLAN §19.11, §19.15, §19.20), which v1.1 already cited.
- Every `§13.x`–`§17.x` cited anywhere in `spec-v2/work/` and `spec-v2/amend/` resolves to a heading here, so the
  new sub-sections keep the numbers other sections use (§13.9.5, §13.14–§13.16, §17.9–§17.11); nothing was
  renumbered.
- No owner question's default is changed here. Markers in these files: QB-15 (§13.9.1, "*PLAN §5.3 followed
  (QB-15), owner to decide:*", as the task requires) and question 38 (§16.4, "*Default adopted (carry-list D8),
  owner to review:*"); QA-6 is cited in §15.8 and marked in §23.11, QA-2 in §17.9 and marked in §33.5.2.
