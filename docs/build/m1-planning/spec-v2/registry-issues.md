# Registry issues: SPEC v2 draft 1 (A10, pass 2)

Written 2026-12-23 by A10 (the registry) while checking every listing row of `amend/A10-listings.md` against its
defining section in `new/21.md`–`34.md` and `amend/A1.md`–`A10.md`. For the review step and the fixers.

- **Settled** items were decided by INDEX's definer rule (§3.3, §3.4: the section that defines a name decides it;
  A10 decides the schema, ids, versions, the listings and §34's mechanisms). Each says what A10 changed in its own
  files (`new/34.md`, `amend/A10.md`, `amend/A10-listings.md`) and which other sections' text must change to match,
  for the fixers. The listings already follow the settlement.
- **Open** items need a choice INDEX's rule doesn't make, or a change only the owning author can write. Each gives
  a recommendation.
- Part C answers every "Open for review" item of §21–§34, so the review step can tick them off.

## A. Settled

| # | Issue | Settlement | Changed by A10 | Text other sections must change |
|---|---|---|---|---|
| RI-1 | Engine jobs' refusals: §34.4's draft used 409 `conflict` with `details.reason` `job_running` / `not_cancellable`, but §13.14, §24.4.12, §24.12, §25.8, §25.11, §30.3.1, §30.7 and §30.11 use the codes 409 `job_running` (`details` `{"job_id"}`) and 409 `job_not_cancellable` | The two codes stand, as the sections use them: §34.4 (the definer) restores them, so every section already agrees | `new/34.md` §34.4 (routes, one at a time), §34.9, §34.10 item 4; §6.3 lists both | none |
| RI-2 | The topic of a book chapter's work items that aren't lines (`master`, `proof`, a chapter file's `encode`): §34.3 and §27.3.2 said `chapter:<chapter_id>`; §24.9, §28.13 and §29.7 say `project:<project_id>` | `project:<project_id>`. The Deliver step watches every chapter's encodes and a book can have more chapters than §7.2's 64 topics, while one book topic covers them all; a chapter's view also holds its book's topic (§18.6.11) | `new/34.md` §34.3, §34.5, §34.9, §34.10 item 7; §7.2's listing | §27.3.2 (its progress bullet: "under `chapter:<chapter_id>`" becomes `project:<project_id>`) and §27.19 item 6 |
| RI-3 | ChapterView's chapter-file field: §24.9 (ChapterView's definer, A3) names it `delivery`; §28.13, §29.19 item 2 and §30.3.5 ("whose `qa` row") call it `qa` | `delivery` (§24.9) | §6.16's listing | §28.13 ("`qa`, the chapter's ChapterFileRow" → `delivery`), §30.3.5's `chapter` bullet; §29.19 item 2 |
| RI-4 | Engine-job kind names: §34.4's draft table had `import_read`, `rederive` (as the normaliser upgrade), `storage_check` and `calibration_stats`, and lacked `approve` | The owner sections name their kinds (§34.4): `import_preview` and `import_confirm` (§24.4.1); `rederive`, a lexicon save of more than 2,000 lines, atomic (§25.8); `normaliser_upgrade`, stepwise (§25.8); `db_check` (§13.14); `approve` (§30.3.2); `calibration_build` and `calibration_report` (§31.5.4, §31.15) | `new/34.md` §34.3, §34.4's table, §34.5, §34.10 item 3 | none |
| RI-5 | JobView's `scope`: §34.4's draft had `{"kind", "id", "project_id"}`; §24, §25.8, §13.14, §30.3.2 and §31.5.4 write `{"type", …}` | `{"type", "id", "project_id"}`, as the sections write it and as a notice's `ref` is (§7.3) | `new/34.md` §34.4 | none (sections that omit `project_id` give it as null) |
| RI-6 | The engine jobs' slice: INDEX §3.4.1 tags the jobs routes M1a; §34.10 item 2 moved them to M1b | M1b (API 1.2): no M1a feature runs an engine job (§34.5) | §6.4's listing | none |
| RI-7 | `timing_maps`: migration 2's draft columns (`nq_check_id`, `version`, `word_count`, `timed_words`, …) differ from §28.8.4's (`proof_check_id`, `alignment_version`, `manuscript_rev_id`, `words`, `anchors_json`, `stats_json`) | Migration 2 takes §28.8.4's columns (§28 defines what the rows hold; the SQL follows it) | `amend/A10.md` §12.9.7, §12.10.1 | none |
| RI-8 | NQ calibration's tables: migration 3's draft (kinds `full`, `top_up`, `fresh`; states `awaiting_targets` …; items with ids, masters as items) differs from §31.2 (kinds `labelled_set`, `top_up`, `fresh_batch`; states `building`, `labelling`, `scoring`, `reported`, `cancelled`; an item keyed by calibration and position; masters in the manifest only) | Migration 3 is rewritten to §31.2's columns, kinds and states, with §31.20 item 8's CHECKs. Two points follow §12.3 rule 7 (A10's): `audio_path` and `report_path` hold stored paths (`library:Lab/nq-calibration/<stamp>/…`), so dbcheck's `paths` check covers them, while `folder` stays library-relative | `amend/A10.md` §1.2.2, §12.3, §12.9.8, §12.10.1, §12.10.2 | §31.2.2: `audio_path` "its file, `items/<position>.flac` in the calibration's folder" and `report_path` "library-relative" read as stored paths (§12.3 rule 7) |
| RI-9 | A failed ffmpeg run's work-item error code: §27.5.3 (the one runner's owner) records `ffmpeg_failed`; §28.10.4 and §28.12 say `encode_failed`; §23.16 item 13 asks | `ffmpeg_failed`, with `helper_timeout` and `helper_abandoned` (§27.5.3), for every job the runner runs, a chapter file's encode and a take export included | §6.3's listing | §28.10.4 and §28.12's sentence (`encode_failed` → `ffmpeg_failed`) |
| RI-10 | `work_items.run_id`: migration 2's draft refused any UPDATE naming it, but §26.2.3 sets a queued `master` item's null `run_id` when an active run covers its chapter | The trigger refuses only a change of a `run_id` already set; null → a run is allowed | `amend/A10.md` §12.3 rule 10, §12.9.7 | none |
| RI-11 | `POST /api/v1/engine-room/opened` (§33.2.3) answers 204, which §6.2 forbids ("No 204 responses"); the property `engine_room_opens` isn't in §12.8; and §23.10 (the Engine room, A1) doesn't say it calls the route | The route answers 200 `{"ok": true}` (§6.2); `engine_room_opens` joins §12.8's properties, written by §33.2.3 | `amend/A10.md` §12.8; §6.4's and §6.7's listings | §33.2.3 and §33.7's test (204 → 200 `{"ok": true}`); §23.10 (A1): opening the Engine room calls the route (§33.2.3) |
| RI-12 | The property `normaliser_version` (§25.8) and the notice `normaliser_updated` (§25.17 item 4) aren't in §12.8 or the notice list | Both listed: the property in §12.8 (written by §25.8's `normaliser_upgrade` job, and set to the current version by the open that creates a database), the notice in §7.3's list | `amend/A10.md` §12.8; §7.3's listing | none |
| RI-13 | The reason of a Booth line's first `generate` item: M0 writes `perform` (v1.1 §12.6.2; §23.2), INDEX §3.4.5 proposed `booth` and left the choice to A10 | `perform`: M0's code and the owner's real database already hold it, and the item's origin `booth` already says where it lives | §12.6.2's listing | none |
| RI-14 | Routes the families' definers added beyond INDEX §3.4.1: `POST /api/v1/lexicon/preview` (§25), `POST /api/v1/overnight/seen` (§26), `POST /api/v1/chapters/{chapter_id}/master` (§27), `POST /api/v1/storage/superseded-masters/delete` (§13), `POST /api/v1/renders/{render_id}/proof` (§28), `GET /api/v1/nq/calibrations`, `GET, HEAD …/items/{position}/audio`, `POST …/measurements/cancel`, `…/measurements/resume` and `…/cancel` (§31), `POST /api/v1/engine-room/opened` (§33) | Each family's definer may add to its family (INDEX §3.4.1's "Defined in"); all are listed in §6.4 with their slice | §6.4's and §6.1's listings | none |
| RI-15 | §27.16 names stage-`master` faults `edge_click` and `no_bed` as §28.15.3's; §28.15.3 defines no such faults and tests those QA cases on constructed masters | Not listed: §28.15.3 (the definer of the proof's faults) stands | §9.5.3's listing | §27.16's Faults bullet drops `edge_click` and `no_bed` |
| RI-16 | ChapterView field names asked by other drafts: `master` (§27.3.5), `proof` (§28.13), `delivery` (RI-3), `review` (§29.16), `approval` (§30.8) | All §24.9's, each object its section's | §6.16's listing | none |
| RI-17 | `voice_offer`: §34.10 item 10 found §29.13.5 calling it `owner_retake` | §29.13.5 and §29.19 now read `voice_offer` (§23.3), as §12.6.1's exception does | §12.6.2's listing | none |
| RI-18 | The Review family's slice: INDEX dates it M1c; §29.15 (its definer) puts `GET /api/v1/chapters/{chapter_id}/flags` and the `flag` event in M1b (B-223) | M1b for those two, M1c for the rest (§29.15) | §6.1, §6.4, §7.3 listings | none |
| RI-19 | §12.5.5's `nq_calibration_json`: §22.6.6 adds `cps_mean`, `cps_sd` and `source`; A10's §12.1 note put a voice's pitch history there too | The record holds the duration band only (§22.6.6); the pitch history is computed from the voice's recent checks (§22.6.5) | `amend/A10.md` §12.1, and a §12.5.5 block | none |
| RI-20 | Module names the feature drafts left open (§21's, §23's routes, §26's, §27's routes, §28's routes, §13's runners, §31's routes, and the Voices, first-run, Perform and calibration screens), while §32.10 item 2 asks §19 to record each section's choice | §19 names them, *decided here* (`voices.py`, `clips.py`, `routes/voices.py`, `runs.py`, `routes/runs.py`, `mastering.py` after §27's `mastering.touch_cx`, `routes/masters.py`, `routes/delivery.py`, `mirror.py`, `reconcile.py`, `maintenance.py`, `routes/storage.py`, `routes/calibration.py`, `exports.py`, `jobs.py`, `routes/jobs.py`; `screens/voices/`, `screens/first-run/`, `screens/perform/`, `screens/calibration/`); M1a's take routes, the first-run route and the GPU routes extend M0's `routes/booth.py`, `routes/state.py` and `routes/gpu.py`. A section may rename its module, and §19's row follows | `amend/A10-listings.md` §19 | none |
| RI-21 | The MP3 frame walker: §28.1 dates `mp3check.py` M1b, but §23.8's take exports (M1a) check an MP3's frames with it (§23.16 item 12) | M1a: a module lands with its first user, as §27's chain module does (INDEX §5 item 5) | §19.1's listing | §28.1's table (`mp3check.py`'s slice M1b → M1a) |
| RI-22 | The word for a `not_run` verdict (§29.19 item 9) | Already one answer: §22.6.10 now reads Not checked for `not_run` and Couldn't check for `not_measurable`, §18.7.3's badge words | none | none |
| RI-23 | The proof floor's thresholds record: §28.6.2's version 1 is `{"match_rate_floor": 0.97}` with its own evidence, while §22.8 (the record's shape, A2's by INDEX §3.5) gives every check one envelope (§22.14 items 5–6, §28.19 item 2, §31.20 item 4) | §22.8's envelope: `thresholds_json` `{"schema": 1, "check": "proof", "match_rate_floor": 0.97}` and `evidence_json` `{"schema": 1, "kind": "starting_values", "basis": …}`; §31.9's `calibrated` and `tuned` evidence adds `"schema": 1` | none | §28.6.2 (version 1's two objects), §31.9 (`"schema": 1` in its evidence) |
| RI-24 | One export spec and report: §28.10.5's `spec_json` example writes `source` as `{"render_id", "audio_sha256", "kind": "current"}` and lacks `steps`, and §28.11.4 says a take export's report lacks three keys; §23.8 (the exports contract's definer, INDEX §3.4.1) gives `source` `{"kind": "render", "id", "audio_sha256", "state": "current"}` (§13.3.5's sidecar `source`), `steps`, and a report with `kind`, `version` and `measured_at` | §23.8's shapes | none | §28.10.5's example (`source`, `steps`) and §28.11.4's sentence (one key a take export's report lacks, `approval`) |
| RI-25 | The library-root checks: A6 dates §13.2.3's root checks M1b, but the first-run checklist (M1a, §18.6.7) changes the root, and INDEX §5 item 14 puts the library-root rule in M1a (§24.14 item 14) | M1a | none | §13.2.3's block (A6): the root checks are M1a, with the checklist |
| RI-26 | §28.8.1 restates §25.3's word map (a line's manuscript words), §25.17 item 12 | §25.3 is the definer (D12, A4); §28.8.1 cites it | none | §28.8.1 (cite §25.3 instead of restating) |
| RI-27 | §29.13.3 restates the line editor's default scope, which §25.13 (the line editor's definer, A4) holds, and differs from it on a multi-word name and on opening a covering entry in its own scope (§25.17 item 13) | §25.13's rules | none | §29.13.3 (cite §25.13 for the editor's scope) |
| RI-28 | §6.12's action types: the row `chapter.render`, `book.render` stayed, though §26.3.4 defines `chapter.perform` and `book.perform` and §26.16 item 3 assumed A5's §6.12 blocks (none exists); §26.16 item 3 also proposed a `wait.pauses` kind `perform` | §6.12's row reads `chapter.perform`, `book.perform` (§26.3.4), and the field `run` is listed; `wait.pauses`' kind `render` stays, because API 1.0 serves it and a minor version only adds (§1.1.5's list of M0 names that keep their meaning) | `amend/A10-listings.md` §6.12; `amend/A10.md` §1.1.5 | none |
| RI-29 | §20.2's index of v1.1's markers keeps entries whose markers M1 blocks replace or reword: §1.2.2 (two free letters become one, A10), §7.7 (A5's one notification per alert), §10.7.3 (A5's headroom settings), §13.9.1 (A6: QB-15's marker replaces the 1 h purge), §18.6.5 (A3) | The integrator of §20 removes each such entry, or rewords it as its section now reads; §20.4 indexes the new markers | none | §20.2 at integration |
| RI-30 | In-memory ids: `est_` (§6.12; §20.1 question 2) and `imp_` (§24.4.12, §24.14 item 11) aren't in §1.2's tables, beside §34.4's `job_` | §1.2.2's table of entities without an id lists all three, *decided here* as never-stored ids | `amend/A10.md` §1.2.2; §20.1's listing | none |
| RI-31 | `perf_stats` metrics M1 adds (`start_s`, `shutdown_s`, `settle_s` §23.9; `prepare_s` §10.4.1; `audio_s_per_char`, `check_rtf` §26.8.1) and the RAM metrics keyed by engine and model (§10.7.4), for §12.4.6's table (§23.16 item 3, §26.16 item 4) | Listed in §12.4.6 (open enum, no migration) | `amend/A10.md` §12.4.6 | none |
| RI-32 | §12.7's list: §21.15 item 8 (a preview result sets `voices.preview_take_id`; a `voice_invalid` failure sets the engine record `failed`) and §26.16 item 6 (item 1's run rule for text revisions, §26.3.2) | Both rows written into §12.7's list of M1's transactions | `amend/A10.md` §12.7 | none |
| RI-33 | §32.3's library-version note named SB2 and SB3 as librosa rows; the clip gate and the composite reference run in numpy, and only the pitch tracker (NQ6) uses librosa (§21.15 item 11) | §32.3 corrected | `new/32.md` §32.3, §32.10 item 4 | none |

## B. Open

Each needs its owning author's text, or the owner's choice. "Owner" means the section's author unless it says *you*
(the product's owner).

| # | Issue | Owner | Recommendation |
|---|---|---|---|
| OB-1 | A calibration build places its files "under write intents" (§31.2.3), but no intent kind and op is named for them, and `file_intents.kind` is a closed CHECK (schema v1: `take`, `nq_words`, `render`, `export`, `mirror`, `asset`, `listening_copy`), so a new kind would rebuild the table | A9 (§31.2.3), A6 (§13.4.4) | `asset` with op `nq_calibration`, whose applier returns `late`, as §24's `manuscript_import` does: the build is an atomic engine job, so a crash before its transaction leaves nothing to replay and recovery deletes the files |
| OB-2 | §9.10's M1b chapter test (A5) expects the chapter's master to pass its proof, but the chapter keeps a `silent` line and a quarantined line, which are missing lines that fail the proof (§28.19 item 8) | A5 (§9.10), A7 | Step 5 expects the proof to fail with exactly those two lines as `missing_line`, and Build chapter files to give that chapter no file (`proof_failed`); §28.16's `test_chapter_delivery.py` keeps the passing case |
| OB-3 | The VAD command: §22.3.1 puts the VAD inside `asr.transcribe` and keeps `vad.detect` reserved, while §31.5.2's `measure` task names "§22's `vad` command" (§22.14 item 1) | A2, A9 | Keep §22's design; §31.5.2 says each judge's VAD intervals come in its own `transcribe` output and `measure` runs `pitch.track` and the audio checks only |
| OB-4 | TakeView's `nq`: whether it also carries `gate` and the shown score (§22.14 item 8) | A1, A2 | Add `gate` and `shown` (NqCheckView's names), so the Booth's card needn't read the check for its first line |
| OB-5 | The comparison passes §25 still needs from §22: a line's respelling edits as pairs; a Roman numeral heard for a spoken cardinal after a heading word; pass 15 with a possessive; any "to confirm" form of §25.5's table the cross-test finds (§25.17 item 7) | A2 (with A4) | Settle before M1a ships: after it, each is a new gate version (§22.1) |
| OB-6 | Lexicon preview lines in the Booth's list: SegmentView's `preview_of` `{"kind": "lexicon", "entry_id"}` (§23.16 item 5) against a field naming the line's purpose (§25.17 item 8) | A1, A4 | `preview_of` as §23.16 proposes, so the Booth leaves lexicon previews out of its list as it does voice previews |
| OB-7 | The `booth-line` chain's steps: `cut_plan`'s `mute_bursts` and its tiers (a Booth preview keeps a planned click a master removes), the limiter's `ceiling_dbtp`, the WAV encode through soundfile, and §27.5.4's timeouts in place of §23.8's and §21's (§23.16 item 8, §27.19 item 4) | A1, A6 | One `booth-line@1` definition in §23.6 with §27.4.2's step names, `noise` among its tiers, and §27.5.4's timeouts cited |
| OB-8 | Work paths and reads: `work:nq/voices/<voice id>/<work item id>.json` in §13.2.2 and §13.7 (§21.15 item 5); `library:` inputs for a clip's `decode`, `ffprobe` and `resample` jobs in §27.5.1 (§21.15 item 9) | A6 | Add both: the jobs only read |
| OB-9 | §31.12.3's placement switch moves queued `voice_transcript` items with the checks (§21.15 item 10) | A9 | Yes, as §21.11 and §26.4.1 already place them |
| OB-10 | §13.3.6 points to §22.7.4's three word-rows keys (§22.14 item 4) | A6 | One sentence in §13.3.6 |
| OB-11 | §22.6.5's golden baseline: the CPU-only step that computes the golden takes' gate-v1 verdicts for §15.10 rule 5, in the next window (§22.14 item 10) | A9 (§33.5) | A step of §33's first M1a window |
| OB-12 | §10.5.5's first bullet (A5) restates the rule for a wait with no measurement that §6.12 now holds (§23.16 item 3) | A5 | Replace its sentences with "A part with no measurements follows §6.12's rule for a wait with no measurement." |
| OB-13 | §24's block dry run answers StaleCount, the line editor wants the whole Impact; §24's revision transaction calls §25.7's re-anchoring and lists the edits that no longer apply; from M4 a narrator-engine change re-derives the book's lines (§25.17 item 9, §24.14 item 12) | A3, A4 | The block dry run answers §25.8's Impact, so the editor's sentence is the same for every scope |
| OB-14 | §25.9.5's `clause_point` (rung 3's split): prefer a sentence end inside the line, at least two words each side, null for a bare space (§26.16 item 9) | A4 | Adopt the three rules |
| OB-15 | Two departures from the brief's decisions, for your review: D3's clause-split take is a `render` take with its halves in `passes_json`, not source `derived` (§12.4.5's CHECK gives a derived take a parent take); D5's backpressure counts every production check, and proof windows age past production checks after 10 minutes (§26.16 items 12–13) | *you* (A5 wrote them) | Accept: both follow schema v1 and the one shared CPU judge |
| OB-16 | Clause gaps: PLAN §9.8 clamps only sentence, paragraph, dialogue-turn and scene gaps, so a clause gap between two lines split from one long sentence stays as the takes have it (§27.19 item 8) | *you* (PLAN) | Leave as written; change PLAN if M1b's real chapter sounds wrong |
| OB-17 | The queue's pause holds `master` and `encode` items in the ffmpeg slot, though they hold nothing on the GPU; §13.6 already exempts `mirror` (§27.19 item 9) | A5 (§26.5.1) | Exempt the ffmpeg slot's items too, so a fix made while work is paused still gets its master |
| OB-18 | Screens owned elsewhere: a chip row for items waiting with `disk_low` (§18.8.3, A5); the Cast step showing SoundView's narrator noise check (A3) (§27.19 item 14) | A5, A3 | Add both |
| OB-19 | The export sidecar's `approval` for a waived approval: `state` `not_approved`, `approved` or `approved_waived`, with `text`, `heard_frac` and `note` (§28.19 item 6) | A6 (§13.3.5) | Adopt §28.10.5's shape |
| OB-20 | §18.7.1's Menu: items with a one-character `key`, anchored without a trigger, holding the keyboard while open; the `projects` room script's Review steps; labels for §29.12.1's bindings in `KEY_MAP` (§29.19 item 3) | A3 | Confirm in §18.7.1 and §18.11.3 |
| OB-21 | Storage flags use §29.3.1's categories, and the transaction that restores a file from its other copy calls `review.on_file_restored_cx` (§29.19 item 4) | A6 (§13.6, §13.7) | Add the call to §13.7's restore step |
| OB-22 | §28's calls into §29: `review.covering_flag`, `review.proof_category`, `review.close_heard_fixes_cx` (§29.19 item 5) | A7 | Name them in §28.5.4, §28.7 and §28.9 |
| OB-23 | ListeningView's `bar_frac` (`FULL_LISTEN_BAR`, §30.1) for the header's meter (§29.19 item 7, §30.15 item 7) | A8 | Add `bar_frac` to ListeningView (§29.16) |
| OB-24 | §27 and §30: `mastering.touch_cx` does nothing for an approved chapter; the trigger `reopen` joins §27.3.2's list; how a new master is built when the current master's file is missing or corrupt though its inputs haven't changed (§30.15 item 2) | A6 | Add the no-op and the trigger; a missing or corrupt current master makes the next touch build again (`unchanged` doesn't apply when the file isn't `present`) |
| OB-25 | §13 and §30: the frozen master's sidecar keys (`frozen_from`, `approval`, `proof`, `gate`); §13.6's sentence that every library write waits for the library names "approval's copy", which instead fails with the reason; the `freeze` applier is §30.3.4's transaction with the re-check (§30.15 item 3) | A6 | Align §13.3.5, §13.6 and §13.4.4's `freeze` row with §30.3 |
| OB-26 | §24, §25, §26 and approved chapters: a re-import writes an approved chapter's block texts without re-segmenting or re-deriving (A3); §25.8's derivation runs as a dry run for one chapter and inside the reopen's transaction (A4); Perform queues no line of an approved chapter, and a chapter Perform of one is 409 `conflict` with `details.reason` `approved` (A5) (§30.15 items 4–6) | A3, A4, A5 | Each writes its sentence, citing §30.5.1 |
| OB-27 | Words for §30.9.4's approval states in D14's words table (§30.15 item 8); a list of the screen states that have no primary action, for X-004's check (§33.8 item 5) | A3 | Add both to §18 |
| OB-28 | §33's run record reads `approval.done_when` for its `approved` check (§30.15 item 10) | A9 | Cite §30.12 in §33.2.4 |
| OB-29 | `score` items in the queue: §26.4.1's lanes and §26.4.5's order (after `proof` in its class), and what R6's `later_pass: true` changes for a judge that can't keep up (§31.20 items 2 and 6) | A5 | Add `score` to §26.4.1's table and §26.4.5's order |
| OB-30 | The fake ASR reads a planted file's fake sidecar (§31.5.6) as it reads a take's (§31.20 item 10) | A2 (§9.4) | One sentence in §9.4 |
| OB-31 | §0 rules 14–15 and §17's opening read "windows the owner gives"; since 2026-12-08 GPU windows are run by Claude after the idle check (PLAN §15, §19.8) (§33.8 item 3) | the integrator of §0 and §17 (A9 for §17) | Align rule 14's wording with PLAN |
| OB-32 | The port ledger's proposals for your sign-off: `routers/soundbooth.py`'s endpoints adapted (SB8), `batch_producer.py`'s queue superseded and its runners moved to M7 (#57), `music_generator.py` dropped against the audit's Adapt (#52); `sentences.ts` adapted for its rules only; each parity row's tolerance (§32.10) | *you*; the porting sections for tolerances | Sign off §32.8's rows as listed (PLAN §19.16's default) |
| OB-33 | The model manager STATUS.md asks for (`E:\AI Models` as a root, more than one root, load times measured from `/mnt/e`) (§34.10 item 11) | *you* | Schedule it for the first unit that adds a model, as §34.10 says |

## C. Every "Open for review" item, and its answer

"Listed" means the name now has its row in A10's listings (`amend/A10-listings.md`) pointing at its definer; "met"
means another draft's text already does what the item asks.

| Section's item | Answer |
|---|---|
| §21.15 1 | listed: `voice_transcript`, `voice_reference` in §12.6.2 |
| §21.15 2 | listed: 409 `voice_not_ready` in §6.3 |
| §21.15 3 | listed: topic `voices` (§7.2), event `voice` (§7.3) |
| §21.15 4 | listed: notice `voice_reference_failed` (§7.3) |
| §21.15 5 | OB-8 |
| §21.15 6 | met: A6's §13.4.4 table has §21's `asset` ops |
| §21.15 7 | listed: `asset.*` in §9.6.6, at §13.5.1's points |
| §21.15 8 | RI-32 |
| §21.15 9 | OB-8 |
| §21.15 10 | OB-9 |
| §21.15 11 | RI-33 |
| §21.15 12 | met: A1's §15.8 block |
| §22.14 1 | OB-3 |
| §22.14 2 | RI-19 |
| §22.14 3 | met: migration 2's `nq_thresholds_sealed` and `nq_thresholds_approved_once` |
| §22.14 4 | OB-10 |
| §22.14 5, 6 | RI-23 |
| §22.14 7 | met for the signature (§25.17 item 7 accepts it); the passes still asked are OB-5 |
| §22.14 8 | OB-4 |
| §22.14 9 | listed: §9.5.3, §6.4, §6.16, §19.1, §19.2, §12.6.2; §32.3 holds the parity fixtures |
| §22.14 10 | OB-11 |
| §22.14 11 | met: A2's §16.1 and §16.2 blocks; A1's §15.8 block names `tts.generate` |
| §23.16 1 | met: A1's §6.12 block; listed in §6.4's estimates row |
| §23.16 2 | listed: `take_export` in §12.6.2 |
| §23.16 3 | RI-31; §10.5.5's sentence is OB-12 |
| §23.16 4 | listed: §6.16 |
| §23.16 5 | OB-6 |
| §23.16 6 | met: A6's §13.4.4 table has §23's `export` op |
| §23.16 7 | listed: `export.*` in §9.6.6 |
| §23.16 8 | OB-7 |
| §23.16 9 | RI-13 |
| §23.16 10, 11 | RI-24 |
| §23.16 12 | RI-21 |
| §23.16 13 | RI-9 |
| §24.14 1 | met: A3's §6.16 blocks; listed in §6.16's closing paragraph |
| §24.14 2 | met: A6's §13.4.4 row `manuscript_import` |
| §24.14 3 | met: A6's §13.2.4 block |
| §24.14 4 | met: A6's §3.3 and §10.4.8 blocks |
| §24.14 5 | RI-1, RI-4, RI-5 |
| §24.14 6 | met: §26.16 item 11 |
| §24.14 7 | met: A10's §12.6.1 block cites §24.7.1 and holds the `voice_offer` exception |
| §24.14 8 | met: §30.5.1's table; §24.6.4 |
| §24.14 9 | RI-3, RI-16 |
| §24.14 10 | met: A3's §6.8 block |
| §24.14 11 | RI-30 |
| §24.14 12 | OB-13 (the segmenter's offsets are met by §25.9.1) |
| §24.14 13 | met: VoiceView's `engines` (§21.10) |
| §24.14 14 | RI-25 |
| §24.14 15, 16, 17 | met: A3.md |
| §25.17 1 | RI-14 |
| §25.17 2, 3 | met: A4's §6.9, §6.16 and §6.3 blocks; listed in §6.1 |
| §25.17 4 | RI-4, RI-12 |
| §25.17 5 | met: A10's §12.9.7 bullet says "written before M1b" |
| §25.17 6 | listed: §19.1 |
| §25.17 7 | OB-5 |
| §25.17 8 | OB-6 |
| §25.17 9 | OB-13 |
| §25.17 10 | met: §26.3.2 queues them and they fail (`text_too_long`, listed in §12.6.2) |
| §25.17 11 | met: no writer of `pause_after_ms` until M2 |
| §25.17 12 | RI-26 |
| §25.17 13 | RI-27 |
| §25.17 14 | met: §30.6 re-derives in the reopen's transaction |
| §26.16 1 | listed: §6.3 |
| §26.16 2 | listed: §6.16, §6.4 |
| §26.16 3 | listed: §6.16, §7.3; RI-28 for the Estimate's `run` and the pause kind |
| §26.16 4 | RI-31 |
| §26.16 5 | listed: §9.6.6, §9.5.3 |
| §26.16 6 | met: migration 2, §12.3 rule 3, A10's §12.7 table; RI-32 |
| §26.16 7 | listed: §6.7, §7.3; §12.8's internal keys are A10's |
| §26.16 8 | met: §27.19 item 15; RI-10 |
| §26.16 9 | OB-14 |
| §26.16 10 | met: only §26.4.1's name remains |
| §26.16 11 | recorded, no action |
| §26.16 12, 13 | OB-15 |
| §27.19 1 | listed: `master_failed` (§7.3) |
| §27.19 2 | RI-14 |
| §27.19 3 | open for A2: storing the speech edges in the cut plan saves work but changes nothing else; no listing needed |
| §27.19 4 | OB-7 |
| §27.19 5 | RI-16 |
| §27.19 6 | listed: §12.6.2 (triggers and outcomes by pointer), §6.3 and §12.6.2 (error codes); the topic is RI-2 |
| §27.19 7 | listed: §9.6.5's sentence |
| §27.19 8 | OB-16 |
| §27.19 9 | OB-17 |
| §27.19 10 | listed: §6.3, §6.4, §7.3, §6.16 |
| §27.19 11 | RI-4 |
| §27.19 12 | met: migration 2 |
| §27.19 13 | RI-29 |
| §27.19 14 | OB-18 |
| §27.19 15 | recorded, no action |
| §28.19 1, 3, 5 | met (§27.19 item 15; §25.17 item 12; §23.8) |
| §28.19 2 | RI-23 |
| §28.19 4 | met: A3's §18.7.3 blocks |
| §28.19 6 | OB-19 |
| §28.19 7 | listed: §6.4 (RI-14), §6.3, §7.3, §9.5.3, §9.6.6, §19.1 |
| §28.19 8 | OB-2 |
| §29.19 1 | RI-18; listed: §6.3, §12.6.2 |
| §29.19 2 | RI-16 |
| §29.19 3 | OB-20 |
| §29.19 4 | OB-21 |
| §29.19 5 | OB-22 |
| §29.19 6 | met: the integrator keeps one statement of §12.7 items 4 and 5 (A2's and A8's blocks); A10's §12.7 table cites §29 |
| §29.19 7 | OB-23 |
| §29.19 8 | met: §29.3.1 |
| §29.19 9 | RI-22 |
| §30.15 1 | RI-4 |
| §30.15 2 | OB-24 |
| §30.15 3 | OB-25 |
| §30.15 4, 5, 6 | OB-26 (§24's refusal of edits is met by §24.6.4) |
| §30.15 7 | OB-23 |
| §30.15 8 | OB-27 |
| §30.15 9 | listed: §6.4, §6.3, §9.6.6, §19.1; A7's §12.7 block |
| §30.15 10 | OB-28 |
| §31.20 1 | listed: §12.6.2; RI-4 |
| §31.20 2 | OB-29 |
| §31.20 3 | met: A3.md |
| §31.20 4 | RI-23 |
| §31.20 5 | met: A6's §13.2.3, §13.2.5, §13.3.5 and §13.9.2 blocks |
| §31.20 6 | OB-29 |
| §31.20 7 | listed: §6.4, §6.16, §12.6.2; §6.7's `nq_placement` row and bullet; the folder is §31.2.2's stamp |
| §31.20 8 | RI-8 |
| §31.20 9 | listed: §19.1, §19.5 |
| §31.20 10 | OB-30 |
| §32.10 1, 3, 4 | OB-32 |
| §32.10 2 | RI-20 |
| §33.8 1 | RI-11 |
| §33.8 2 | met: A3's §18.11.3 blocks |
| §33.8 3 | OB-31 |
| §33.8 4 | listed: §19.5 |
| §33.8 5 | OB-27 |
| §34.10 1–10 | settled in §34.10 (RI-1, RI-2, RI-4–RI-8, RI-17) |
| §34.10 11 | OB-33 |
