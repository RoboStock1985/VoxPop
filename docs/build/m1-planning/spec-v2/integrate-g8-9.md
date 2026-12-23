# Integration ledger: §8 and §9 (group g8-9)

Integrator for SPEC v2 draft 1, 2026-12-23. Files edited: `spec-v2/work/08.md` (§8) and `spec-v2/work/09.md` (§9),
both identical to v1.1 (`spec-v2/spec-v1.1.md`) before this step. Blocks taken: every block in `amend/A1.md`–`A10.md`
and `amend/A10-listings.md` whose heading names §8 or §9 (41 blocks). `registry-issues.md` read; its items that touch
§8 or §9 are under "Registry issues" below.

**Status: complete** (2026-12-23). 41 blocks: 38 applied, 3 merged, none rejected. Both files keep v1.1's
numbering: one sub-section is new (§8.7.9, at the end of §8.7) and none is renumbered, so no reference elsewhere
changes. Every `§n.m` reference in `08.md` and `09.md` was checked against the headings of `work/*.md` and the
blocks' new sub-sections: all resolve. Rows marked "(integration)" or noting an "integration edit" are changes of
mine that the merge needed (a cross-reference, a title or a lead-in a block made untrue); they add no rule.

## Blocks

| Block | Result | Where | Note |
|---|---|---|---|
| A2 §8.5 `ready.tasks` lists `pitch` (A-039, A-122) | applied | §8.5, the `ready` field table's `tasks` row, replaced | |
| A1 §8.6 The measured manifest is read where it ships (A-084) | applied | §8.6, the bullet "No file means the probes haven't run…", replaced | "(6.8; §15.8)" written "(§6.8; §15.8)", as the rest of §8 cites. Agrees with A1's §15.8 block (g13-17's) and with A2's §8.6 rows, which touch other rows |
| A2 §8.6 A model with no weights of its own (A-039, A-122) | applied | §8.6, ModelInfo rows `task`, `weights`, `model_rev`, replaced | |
| A2 §8.6 `installed` and `languages` for a model with no weights (A-039) | applied | §8.6, ModelInfo rows `installed`, `languages`, replaced | the M0 marker (backend-chatterbox) in `installed` kept as the block gives it |
| A2 §8.6 `progress` names commands (carry-list C17) | applied | §8.6, ModelInfo row `progress`, replaced | the block quotes the row before the fold's fix step reworded it ("lists one call"; v1.1: "lists at most one call (`chatterbox-mtl-v2`'s list is `[]`, §15.8)"); the row is the only `progress` row, and the new text keeps the `[]` case. Agrees with A1's §15.8 block (`["tts.generate"]`) |
| A2 §8.6 What a model with no weights of its own is (A-039; spec-b G3) | applied | §8.6, new paragraph after "*Decided here:* a seed is an integer…", before **ParamSpec v1** | wrapped at 100 columns like the rest of §8; words unchanged |
| A2 §8.7 The `pitch.track` command in the command table (A-039) | applied | §8.7, command table, new row after `asr.transcribe` | |
| A2 §8.7.1 `load` for a model with no weights (A-039) | applied | §8.7.1, new bullet after "Weights load offline from…" | |
| A2 §8.7.9 `pitch.track` (A-039) | applied | new §8.7.9 after §8.7.8 | no renumbering: §8.7.9 is new at the end of §8.7. §8.8 rule 1's "(§8.7.1–§8.7.8; …)" now reads "§8.7.1–§8.7.9" (integration edit, a cross-reference) |
| A2 §8.9.2 The VAD's intervals are filled from M1a (A-122) | applied | §8.9.2, the `vad` bullet, replaced | M0 marker (backend-faster-whisper) kept inside it, as the block gives it |
| A2 §8.11.2 Bounds for `pitch.track` (A-039) | applied | §8.11.2, limits table, new row after `transcribe_*` | |
| A2 §8.11.2 The client's duration for `pitch.track` (A-039) | applied | §8.11.2, the sentence "For `asr.transcribe` it takes `duration`…", replaced | §8.13's option comment for `audio_s` now names `pitch.track` too, with "§8.11.2" (integration edit: it defined `audio_s` for `asr.transcribe` alone, which the new sentence contradicts) |
| A2 §8.16 `pitch.track` is built; `vad.detect` stays reserved (A-039, A-122) | applied | §8.16, its paragraph, replaced | heading "8.16 Reserved names (M1+)" kept: the rest are still reserved. Agrees with §22.3.1 and registry OB-3 (the VAD stays inside `asr.transcribe`) |
| A5 §8.12.3 A host that fails to start isn't a device incident (A-125, QA-8) | applied | §8.12.3, inside the bullet "Every other CUDA error is fatal:", in place of the M0 marker sentence (w2-spike-zonos3-cuda) | kept as the bullet's continuation, as the block's "as above" needs. Carries the "*Default adopted (QA-8), owner to review:*" marker (indexed by A10's §20.4; §20.5 row 21). It replaces a v1.1 marker: see "For other integrators" |
| A5 §8.12.3 A failed load frees its frames (X-129) | applied | §8.12.3, first bullet, new first sub-bullet after "…retries once (PLAN §6 Rule 5; §10)." | code citations checked: `gpu_worker.py:551-559` is `TtsHost._load`'s except path (`raise failure from None`), `backends/chatterbox.py:321` is `traceback.clear_frames` |
| A4 §9.3.2 What the fake says, from M1b (B-249) | applied | §9.3.2, the sentence "The text is whatever the host receives: from M1 …", replaced | |
| A7 §9.3.2 Pauses stay exact zeros except under `hiss` (B-173, B-235) | applied | §9.3.2, the property bullet on the grid, peak and pauses, replaced | re-wrapped at 100 columns |
| A2 §9.3.4 The sidecar's new fault records (A-123, B-238) | applied | §9.3.4, new bullet after the `asr` bullet | agrees with §22.11.2's "Placement" bullet (a top-level `pitch`; `asr.written` in catalogue order, which the §9.5.3 rows keep) |
| A1 §9.4 The fake ASR finds a fixture clip's sidecar (A-106) | applied | §9.4, step 1, replaced | its "(below)" is A1's fixture-clips paragraph at the end of §9.4 |
| A2 §9.4 The fake ASR applies the written-form faults (B-226, B-238) | applied | §9.4, step 5, replaced | |
| A2 §9.4 The fake pitch tracker and the written forms replace the "M1+" note (A-039, B-226) | merged | §9.4, the last paragraph's opening words ("M1+: …for NQ's matching, and") | merged with A7's block on the same paragraph, as both planned: A2's words up to "M1 also adds", then A7's |
| A7 §9.4 A master's own sidecar replaces the composed sidecars (B-159; spec-b C2) | merged | §9.4, the last paragraph's closing words ("composed sidecars, with a key that survives gain, for assembled masters."), replaced | joined to A2's opening ("M1 also adds two more kinds of sidecar, for masters (M1b). …"). Keeps its "*Decided here:*" marker (indexed in A10's §20.4) |
| A1 §9.4 Fixture clips for uploaded test clips (A-106) | applied | §9.4, new paragraph at its end, after the merged paragraph above | |
| A3 §9.5.1 Tokens in a manuscript are lifted out at import (B-239) | applied | §9.5.1, new bullet after "In fake mode the dispatcher removes every token …" | cited §24.11, §24.6.4 and §24.4.9 exist in `work/24.md` |
| A2 §9.5.2 Placement of the `pitch` stage's fault (A-039) | applied | §9.5.2, the "ASR faults" bullet, replaced | |
| A7 §9.5.2 Faults of the `master` stage ride on `tts.generate` (B-160) | applied | §9.5.2, new bullet after the ASR bullet as A2 rewords it | agrees with §28.15.3 (the master's audio unchanged; only its sidecar) |
| A2 §9.5.3 The `gap` fault under gate v1 (A-108, A-035) | applied | §9.5.3, catalogue row `gap`, replaced | |
| A10-listings §9.5.3 M1's faults in the catalogue (A-108, A-123, A-125, B-160, B-226, B-238, B-232), rows (a) | applied | §9.5.3, nine pointer rows after `asr_hang` | follows RI-15: no `edge_click` or `no_bed` rows (§28.15.3 defines neither) |
| A10-listings §9.5.3, paragraph (b) | applied | §9.5.3, new paragraph after "The fake TTS applies the generate, load and prepare faults …" | "§9.5.2 as amended" and "§9.5.1 as amended" written "§9.5.2" and "§9.5.1": in v2 those sub-sections are the amended text, so "as amended" would point at nothing |
| A2 §9.5.3 The NQ worker applies M1a's NQ faults (A-123, B-238) | merged | §9.5.3, new paragraph after the M0 marker paragraph (nq-worker-fake) | merged with A10's rows: its clause "§22.11.2 defines M1a's NQ faults, `invent`, `pitch_jump`, `pitch_fail` and the six `asr_*` written-form faults" restated what A10's rows now say (each points at §22.11.2), so it is left out; the rest stands as A2 wrote it: "From M1a the NQ worker also applies … (§22.11.2); §22.11.4 says how gate v1 reads every fault above." |
| A10-listings §9.6.5 The engine-job step delay among the fake seams (D7), the row | applied | §9.6.5, the variables table, new row after `VOXPOP_FAKE_TIME_SCALE` | agrees with §34.4 (0 to 10, default 0). The closing paragraph's "the engine reads only `VOXPOP_FAKE_TIME_SCALE`" now adds "and, from M1b, `VOXPOP_FAKE_JOB_STEP_S`, which only its engine jobs use (§34.4)" (integration edit: the new row made that sentence untrue) |
| A10-listings §9.6.5, the sentence | applied | §9.6.5, after the list of scaled timers (before the M0 marker paragraph) | placed after the list rather than straight after the table, so it reads as the list's M1b addition ("also scales …") instead of coming before the list it adds to; words unchanged. Agrees with §27.16 ("Fake time") |
| A5 §9.6.6 Crash points for a run (B-232, X-119) | applied | §9.6.6, M0's table, two rows after `take.committed` | the table's lead-in "M0's points, called by §13's take pipeline (`takes.py:153-195`):" now ends "…, and from M1b a Perform's two (§26.13):" (integration edit: the table no longer holds M0's points alone). Agrees with §26.13 |
| A5 §9.6.6 What a run's crash points leave (B-232) | applied | §9.6.6, new paragraph after "A crash at `take.part_written` …" | |
| A6 §9.6.6 Crash points for the master and the mirror (B-232, B-242; X-119) | applied | §9.6.6, lead-in, table and paragraph after A5's paragraph, before "A section adds its points …" | the block's own anchor; A5's paragraph comes first because A5's rows sit in the table above it. Agrees with §27.11.7 |
| A3 §9.6.6 The import confirm's crash points (B-031, B-032) | applied | §9.6.6, new paragraph after "A section adds its points with `faults.register_crash_point` …" | "A10 keeps this section's full list" written "the index at the end of this section lists every writer's points": an author's id isn't a spec reference, and the index is A10's block below. Agrees with §24.11's table |
| A7 §9.6.6 Crash points for the chapter proof and the approval (B-157, C-063; X-119) | applied | §9.6.6, after A3's paragraph | cited steps checked against §28.9 (steps 2–4) and §30.3.2–§30.3.5 |
| A10-listings §9.6.6 Every crash point, by writer (B-232, X-119) | applied | §9.6.6, at its end, after every block above | "Two writers that no block above lists" written "Two writers that the tables above don't list": a block is a draft's unit, not the spec's. The index's rows agree with the tables above and with §21.3, §21.6, §23.8, §24.11, §25.14, §26.13, §27.11.7, §28.9, §30.3, §30.10 and §34.4 |
| A1 §9.10 The M1a slice test (A-107) | applied | §9.10, at its end, after M0's step 9 | first of the three M1 tests, in slice order (A8's block asks to follow A1's and A5's). Step 12's "On stop, step 9 above holds" written "On stop, the M0 slice test's step 9 holds": this test has a step 9 of its own (the circle), so "step 9 above" was ambiguous |
| A5 §9.10 The M1b chapter test (B-225, B-232, B-233, B-234) | applied | §9.10, after the M1a slice test | applied as written; registry **OB-2 is open on its step 5** (see "Registry issues") |
| A8 §9.10 M1c: a chapter through Review by keyboard alone (C-105, C-115, C-113, C-039, C-042) | applied | §9.10, after the M1b chapter test | "PLAN §15 M1, lines 1694–1696" written "lines 1697–1700": in PLAN v0.3 as it stands, "keyboard triage works" is line 1699 of "M1 is done when" (1697–1700); 1694–1696 is M1c's own done-when. "PLAN §4.3, lines 225–234" checked: right |
| (integration) §9.10's title and §9's opening | applied | §9.10 heading; §9's first paragraph | §9.10 "The M0 slice test" renamed "The slice tests", and its first paragraph led by "**The M0 slice test.**", as the three M1 tests are led by theirs; §9's opening "the M0 slice test" reads "the slice tests (M0's and each M1 slice's)". No renumbering, so no reference changes: every "§9.10" elsewhere still points here |
| A5 §9.11 M0's fault tests with a chapter run in flight (X-119, X-118, B-101) | applied | §9.11, after the tests table, before "M4 adds a fake ZONOS3 HTTP server test" | §10.11.2's test 13 (suspend, then resume) checked in `work/10.md`. Heading "9.11 The nine M0 fault tests" kept: the nine are still M0's, with a variant |
| A10 §9.12 Exit checks: a fixture at every slice exit, and one name for the upgrade-check tool (X-019, X-021) | applied | §9.12, its table, replaced whole | keeps its "*Decided here:*" marker (indexed in A10's §20.4). §9.13's script table row "`tools/make_fixture_db.py`, `tools/check_upgrade.py`" now names `tools/db_upgrade_check.py` (integration edit: the block drops `check_upgrade.py`) |

Counted as merged: the two §9.4 blocks that share the last paragraph (A2's opening, A7's closing) and A2's §9.5.3
NQ-worker paragraph, shortened against A10's rows. The ledger has 44 rows for 41 blocks: A10-listings' §9.5.3 and
§9.6.5 blocks each have two parts, and one row records the §9.10 title edit.

## Conflicts between blocks

None that the definer rule had to decide. Where several blocks met at one place, they fitted together:
- §9.4's last paragraph: A2 and A7 each wrote half of it, by design (A7's block says so).
- §9.5.2's list: A2 rewords the ASR bullet, A7 inserts the `master` bullet after it.
- §9.5.3: A2 (the `gap` row, the NQ worker's paragraph) and A10 (the pointer rows, the stages paragraph) agree; one
  clause of A2's that A10's rows restate is left out (row above).
- §9.6.6: five writers' blocks (A5, A6, A3, A7, A10) at the section's end, kept in their anchors' order: A5's and A6's
  before "A section adds its points …", A3's, A7's and A10's index after it. Their points and A10's index agree.
- §9.10: A1's, A5's and A8's tests in slice order (M1a, M1b, M1c), as A8's anchor asks.

## Registry issues that touch §8 or §9

| Issue | State | In §8–§9 |
|---|---|---|
| OB-2 (open; A5, A7) | **not settled here** | A5's M1b chapter test (§9.10, its steps 3 and 5). The chapter keeps two narrated lines with no usable take: the `{{fault:silent}}` line with no clause mark (`failed` after the ladder) and the quarantined `{{fault:cuda}}` line. §27.7.2 (QB-5's default) masters each as a bed-only gap with a blocking "line missing" flag, and the proof then fails (§28.19 item 8), so step 5's "passes its proof … passes QA" can't hold; step 3's "Every narrated line has a circled take" doesn't hold for the quarantined line either, which has no take. The registry recommends step 5 expect the proof to fail with exactly those two lines as `missing_line` and Build chapter files to give that chapter no file (`proof_failed`), with §28.16's `test_chapter_delivery.py` keeping the passing case. Against that, PLAN §15 M1b's done-when (lines 1678–1681) asks for a master that passes proof and QA "on fakes in the test suite", so the fixer may prefer the test to mend the two lines before mastering (an edit that removes their tokens, then Perform again) and keep step 5. Left as A5 wrote it: the registry assigns it to A5 and A7, and it is a choice between two designs, not a name |
| OB-30 (open; A2) | **not settled here** | §9.4 has no sentence for a calibration plant's fake sidecar (§31.5.6); the registry's one sentence ("the fake ASR reads a planted file's fake sidecar as it reads a take's") is in no block. §9.4 step 1's audio-key lookup already finds such a sidecar |
| OB-3 (open; A2, A9) | consistent here | §8.16 keeps `vad.detect` reserved and §8.9.2 puts the VAD's intervals inside `asr.transcribe`, as §22.3.1 does; §31.5.2's wording is §31's to change |
| OB-31 (open; §0, §17) | for the §0–§9 fixer | §9 says "a window the owner gives" too (its opening, §9.7's table, §9.7.3 item 1, §9.13's T2 comment); it should follow whatever rule 14's fix says |
| RI-15 (settled) | followed | §9.5.3 lists no `edge_click` or `no_bed` |
| RI-2, RI-4, RI-6, RI-9, RI-13, RI-17, RI-22 (settled) | followed | §9.6.5 dates the job-step seam M1b (RI-6); the crash-point index names §24.11's and §25.14's points by their kinds (RI-4); none of the other settled names appears in §8 or §9 (checked: no `encode_failed`, `job_running`, `chapter:<chapter_id>` for non-line items or old job kinds) |
| RI-29 (settled; for §20's integrator) | see below | §8.12.3 and §8.6 replace v1.1 text that §20 indexes |

## For the §0–§9 fixer: gaps the blocks leave in §8 and §9

Not changed here, because no block covers them and each needs a rule, not a reference. Each follows from a block
applied above.
1. §8.1's process table: both NQ worker rows still say they serve `asr`; from M1a they serve `pitch` too (§8.5's
   `tasks`, A2).
2. §8.4: a work item's request id is `<work item id>:<n>`, but §22.3.2's example is `w_…:1.pitch`, a form §8.4
   doesn't define (it fits §1.2.3's characters).
3. §8.7.1's reset bullet and §8.9.3's `rss_mb`, `rss_peak_mb` row reset the RSS peak before `load`, `tts.generate`
   and `asr.transcribe`; §22.3.2's `done` reports `rss_peak_mb` "(§8.9.3)" for `pitch.track`, whose peak is then
   not its own unless the reset names `pitch.track` too.
4. §8.12.1: the `not_loaded` and `bad_request` rows name `asr.transcribe` but not `pitch.track`, whose errors
   (§22.3.2) include both.
5. §8.13: `WorkerClient` has no method for `pitch.track`, and `request()`'s comment lists five commands; the CPU
   NQ worker's client needs one or the other (the `audio_s` option already names `pitch.track`).
6. §8.15: the `backends/*.py` row names `chatterbox.py`, `chatterbox_patches.py` and `faster_whisper.py`; A10's §19.2
   block adds `backends/librosa_pyin.py`, which `code_sha256` covers through `backends/*.py` but the row and "The NQ
   adapter" paragraph don't mention (how `nq_worker` builds the pitch adapter isn't said).
7. §9.5.1's token grammar takes only unsigned values (`=([0-9]+(?:\.[0-9]+)?)`), but §28.15.3's `hiss` value is a
   dBFS level in [−80, −10] (default −40), so `{{fault:hiss=-50}}` is a malformed token. Either the grammar takes a
   sign, or `hiss` is given as an unsigned level below full scale. (The protocol's `fault` field takes any finite
   number, §8.7.)
8. §9.6.5: no refusal is stated for a `VOXPOP_FAKE_JOB_STEP_S` outside 0 to 10 (the other variables' invalid values
   stop a start, `bad_environment` or `startup`); §34.4 doesn't say either.
9. §9.9.2's "`e2e/shots.ts` comes back with M1's walkthrough" now disagrees with §33.4 and A3's §18.11.3–§18.11.4
   blocks: M1's walkthrough is the shooter's room scripts on the mock (`mock/shoot.ts`) plus shots taken by hand.
10. Minor: §9.7.1's T0 inventory and §9.9.2's suites are M0's and don't list M1's new scenario and e2e files
    (`test_slice_m1a.py`, `test_chapter_slice.py`, `slice-m1a.e2e.ts`, `review.e2e.ts`); §9.7.2's fake round trip
    for `nq` (`asr.transcribe` only) doesn't include `pitch.track`, which §22.12's T1 row checks.
11. Minor: §8.6's ModelInfo row `devices` reads "asr: compute type per device"; §22.3.3 gives the pitch model
    `librosa-pyin` a `devices` value too (`{"cpu": "float64"}`).

## For other integrators and §20

- **§20 (RI-29).** A5's §8.12.3 block replaces v1.1's marker "*Decided in the M0 build (w2-spike-zonos3-cuda), owner
  to review:*" ("no kernel image" is fatal and a device incident) with QA-8's default; §20.3's row
  "w2-spike-zonos3-cuda | §8.12.3, §17.1, §10.9.1 | in spec | …" and §20.1's open question 11 should say so (A10's
  §20.1 block marks question 11 answered). A1's §8.6 block turns v1.1's code follow-up (the registry reads
  `<repo>/capabilities/`) into M1a's contract; the follow-up rows in `work/20.md` that quote it (its §8.6 and §19.1
  rows, `work/20.md:1041` and `:1116` before integration) should follow.
- **§19.5 (g18-20).** `tools/check_upgrade.py` is gone from §9.12 and §9.13; the tool is `tools/db_upgrade_check.py`,
  as A10's §19.5 rows have it.
- **§15.8 (g13-17).** A1's §15.8 block (`progress` `["tts.generate"]`) and A2's §8.6 `progress` row agree.
