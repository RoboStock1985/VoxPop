# Fix ledger: SPEC v2 §0–§9 and the opening (fix:f0-9)

Workflow 3 (`wf_87b689f7-0d3`), Fix step, group f0-9. Started 2026-12-23. Files fixed: `spec-v2/work/pre.md`,
`00.md` to `09.md` only. Each finding is checked against the spec (v2 draft 1 in `work/` and `docs/SPEC.md`),
INDEX, PLAN and the code before anything changes. Cross-section changes are reported, not made.

## Status

- [x] trace-3, consistency-15, build-m1b-4 (§9.10 M1b chapter test)
- [x] build-m1c-9 (§9.10 M1c keyboard e2e)
- [x] consistency-18 (§6.2 last user action)
- [x] consistency-24 (§9.6 fake compute_type and versions)
- [x] consistency-25, build-m1a-7 (§6.16 TakeView nq)
- [x] consistency-32, build-m1b-20 (§6.16 TakeView retry_step)
- [x] build-m1b-22 (§6.16 SegmentView preview_of)
- [x] build-m1a-28 (§6.14 upload exemption)
- [x] consistency-33 (§8 pitch.track and request-id suffixes)
- [x] experience-2 (§4.5 queue built paused)
- [x] "Open for review" sub-sections in my files (none)
- [x] Integrators' hand-offs to the §0–§9 fixer (integrate-g8-9, integrate-g6-7) and registry OB-30, OB-31

## Open for review

Searched pre.md and 00.md–09.md (`grep -i "open for review"`): none of my files has an "Open for review"
sub-section, so there is nothing to settle there.

## Findings

### trace-3, consistency-15, build-m1b-4: §9.10's M1b chapter test can't pass (applied)

Checked: holds. Step 1 planted `{{fault:silent}}` (no clause mark, fails every rung) and `{{fault:cuda}}`
(quarantined, no take); by §27.7.2 (QB-5) the silent take is assembled and the quarantined line becomes a `gap`,
both `missing_line` (§28.5.2 row 2), never covered (§28.5.4), so step 5's passing proof, and §28.10.1's chapter
file, could not happen. Step 3's "every narrated line has a circled take" was false for the quarantined line.

Fix (09.md, §9.10, the M1b chapter test), trace-3's and consistency-15's design, with `until` (§26.13) so the two
lines can be mended:
- Step 1: the failing line is `{{fault:silent}}{{fault:until=4}}` on a line with no clause mark (its ladder ends at
  attempt 3, so only the owner's attempt 4 is clean); the cuda line is `{{fault:cuda}}{{fault:until=2}}` (the
  requeue keeps attempt 1, so it is quarantined; the owner's retry is attempt 2, `scheduler.py:382-399`).
- Step 3: every narrated line but the `cuda` line has a circled take; the retry moved to step 6.
- Step 5 (new wording): the first master's proof is `fail` with exactly two blocking differences, both
  `missing_line`, `reasons_json` beginning with the `blocking` reason (not asserted alone, since two missing lines
  may also take the match rate under 0.97), and Build chapter files is 409 `chapter_files_not_ready` with
  `proof_failed`.
- Step 6 (new): retry the quarantined item and Perform again the failing line; once the current master holds both
  lines, the `line_missing` flag is `withdrawn` (§29.5.3), the NQ flag `fixed` (§29.4.3), the proof `pass`, the
  timing map's 95% within 0.5 s, and Build chapter files encodes once with QA passing. Noted as M1b's form: from
  M1c chapter files come only from approved masters (§28.10.1), and §30's `test_approval.py` checks them.
- Steps renumbered 7–12; step 10 (cancel) now runs on a fresh root (on the main root every line already has a
  circled take, so a Perform would be `nothing_to_perform`, §26.3.3); step 11 (retry) cites steps 3, 6 and 10.

Not taken: build-m1b-4's second chapter. It makes Perform of chapter 1 a checkpoint run of both chapters (§26.7.2,
the book being under 900 s) and leaves the refusal-then-mend path untested; one chapter end to end keeps PLAN §15
M1b's shape. Cross-section: §28.19 item 8 and §28.16's "M1b on fakes" row (f27-30).

### build-m1c-9: §9.10's M1c keyboard e2e can't pass (applied)

Checked: holds. After step 8's Esc the paused playhead stays in line 5's old piece; step 9's move puts it at the
start `a` of line 5's new piece, its key having changed (§29.8.3); the fixed stop is `max(0, a − 5)` (§29.12.2),
behind the playhead, and J looks only forward, so it would read "No more flags". Step 4's Space straight after the
mark could leave the playhead within 0.25 s of the mark, which K skips.
Fix (09.md): step 10 presses K, with the reason; step 4 pauses only once the playhead is at least 0.5 s past the
mark's `at_s` (read from its `flag` event).

### consistency-18: two definers of `last_user_action_at` (applied in §6.2; rest cross-section)

Checked: holds. §6.2's row stated its own rule (every state-changing app request, none of the launcher's), while
§10.9.4 (INDEX §3.3: A-095, X-120) now defines the record with the opposite answer on both counts and says it
replaces §6.2's row. Fix (06.md, §6.2 "Last user action"): the row now names the value, says §10.9.4 defines which
requests set it and that §10.9.4 and §26.10 read it, notes that §10.9.4 replaces the fold's as-built:B20 rule, and
keeps its as-built sentence (§20.4 quotes it). Cross-section: §20.3's as-built:B20 row (M1a replaces it, §10.9.4),
and §10.14 item 1 struck (f10-20).

### consistency-24: the fake seams can't drive §10.11.2's tests 16–18 (applied in §9.6; rest cross-section)

Checked: holds. §9.6.3 made the fake compute-app listing always empty and every version source `fake`, so
§10.8.2's type read never sees a fake process and §10.10.5's comparison never changes on fakes.
Fix (09.md): §9.6.1 gains the field `versions` (M1a; the version record's shape without `recorded_at` and
`sysmem_fallback`, every key optional, a missing key `fake`; set, a fake start compares and stores as a real one;
null, no fake start compares, so no other test starts paused) and a paragraph giving a `windows`-side
`foreign_procs` record an optional `compute_type`; §9.6.3's rows list every such record in the fake listing (pid,
name, `[N/A]` memory) and the fake process table (its `Type`), and report `versions` in place of `fake`. A record
without `compute_type` is listed nowhere, so M0's guard tests keep their evidence lists.
Cross-section: §10.11.1's bullet says a record without `compute_type` "is listed as `C+G`": it should say it isn't
listed (§9.6.1); §10.14 items 2–3 struck (f10-20).

### consistency-25, build-m1a-7: TakeView's `nq` lacks the gate, the shown score and the reason code (applied)

Checked: holds. `nq` had no `gate` and no shown integer, so a take card either reads the check or rounds `score`
itself (JavaScript's `Math.round` takes 8.5 to 9, a Listen take, against §22.6.2's half-to-even 8). M0's
`nq_object` gives the first reason's `message`, else its `code` (`views.py:229-249`), so a `not_run` check's
`reason` is the worker's message, not a code, and §18.6.10's short form "from the code alone" can't work for it.
Fix (06.md, §6.16 TakeView `nq`): M1a (API 1.1) adds `shown` (the check's `components_json.score.shown`, null with
no score), `gate` (`v0`, `v1` or null) and `reason_code` (the first reason's code); `reason` is defined as M0
gives it (kept, since a minor version only adds); a client reads words from `reason_code` and shows `shown`, never
its own rounding. Not taken: build-m1a-7's "define `reason` as words": the words are §18.6.10's, one table in the
UI, and the engine would then hold a second copy. Cross-section: §22.14 item 8 closed (f21-23); §18.6.10's
"TakeView's `nq.reason`" becomes `nq.reason_code`, gate v0's `mismatch`, `gap` and `qc` get short and full words,
and its unit test covers §16.5's codes too (f10-20); §23.4's "Why" reads `nq.reason_code`, and its score shows
`nq.shown` (f21-23).

### consistency-32, build-m1b-20: TakeView's `retry_step` (applied in §6.16; the quarantine half cross-section)

Checked: holds. `takes.retry_step` is NOT NULL DEFAULT 1 (§12.4.5) and the take writer stores `retry_step or 1`
(`states.py:264`), so a first take and a rung-1 retry both read 1. Fix (06.md): TakeView's `retry_step` is the
take's `generate` item's `retry_step` (`takes.work_item_id` → `work_items.retry_step`, nullable), null on a first
take, a Perform again, an R and a recording; rungs 2–3 read the same either way, so §29.4.2's reads stand.
§26.6.5 already points to §6.16, so it needs no change. Cross-section (§26.5.4, f24-26): M0's `retry_quarantined`
copies every item column (`scheduler.py:390`), `retry_step` and `params_json` included, so an owner's retry of a
quarantined rung-2 item counts towards §26.6.1's limit (condition 5) and sets off §26.6.5's rung-2 flag; §26.5.4
should say which.

### build-m1b-22: SegmentView's `preview_of` names an entry nothing records (applied: entry dropped)

Checked: holds. The `lexicon_preview` reason names no entry, `work_items` has no column for one, a draft preview
has none, and the suggested `params_json.lexicon_entry_id` would reach the host as a generation parameter
(`scheduler.py:818` sends `params_json` as `params`), which the host refuses. Nothing reads the id: the Booth's
list leaves previews out, and the panel that asked holds the line from the route's answer (§25.11.1).
Fix (06.md): the lexicon form is `{"kind": "lexicon"}`, from the first item's reason, with a *Decided here*.
Cross-section: §23.16 item 5 and registry OB-6 settled by it (f21-23); §25.6.4's "the line stays in the Booth's
list like any other" contradicts §6.9, §6.16 and §23.11 (the list leaves previews out unless `previews=true`), and
§25.17 item 8 is answered by `preview_of` (f24-26).

### build-m1a-28: the upload exemption as path prefixes (applied)

Checked: holds. `RequestRulesMiddleware` exempts `path.startswith(raw_body_prefixes)` (`app.py:222-263`; M0
passes none, `__main__.py:510`). No prefix names `POST /api/v1/voices/{voice_id}/clips` without also exempting
the JSON routes that share its start (`PATCH …/clips/{position}`, `PATCH /api/v1/voices/{voice_id}`, the rights
route), and `/api/v1/imports` would exempt `…/{import_id}/confirm` and `/cancel`.
Fix (06.md): §6.14's Uploads bullet lists the exempt (method, whole-path pattern) pairs, `POST
^/api/v1/voices/[^/]+/clips$` (M1a) and `POST ^/api/v1/imports$` (M1b), says every other request keeps §6.2's
rules, with a *Decided here* and the as-built note; §6.2's Request bodies row says only those routes are exempt.
The pattern takes any one segment for `{voice_id}` (not `v_[0-9a-f]{16}` as suggested), so a malformed id still
reaches the route and is 404 by §6.2's path-id rule rather than 415 from the middleware.
Cross-section: §24.4.12 cites `raw_body_prefixes, app.py:222-235` (should cite §6.14), and §21.3's Size row says
the clip route is "the only route whose body may exceed §6.2's 1 MiB", untrue from M1b (f21-23, f24-26).

### consistency-33: §8 doesn't take in `pitch.track` or M1's request-id suffixes (applied)

Checked: holds; it is integrate-g8-9's hand-off items 1–6. Fix (08.md):
- §8.1: the CPU NQ worker serves `asr` and, from M1a, `pitch` (it runs every `pitch.track`, so it also runs under
  the GPU placement, holding `librosa-pyin` and no judge, §22.2); the GPU worker's row says its `ready` lists
  `pitch` but it is never sent `pitch.track`.
- §8.4: `.pitch` (M1a, §22.3.2) and `.h1`/`.h2` (M1b, §26.6.3; a half's `voice_unknown` retry adds `.r2`), each
  added as `.r<k>` is, with the 64-character cut.
- §8.7.1 and §8.9.3: the RSS-peak reset names `pitch.track`.
- §8.12.1: `bad_request` and `not_loaded` name `pitch.track` (§22.3.2's errors).
- §8.13: `WorkerClient.pitch_track`, and `request()`'s comment lists it.
- §8.15: `backends/librosa_pyin.py` in the `backends/*.py` row, and a "pitch adapter" paragraph (its
  `create_adapter`, `PitchAdapter`'s three methods, built in both placements, the fake tracker) with a
  *Decided here* (§20 needs its row: cross-section).

### experience-2: the queue is always built paused (partly applied: PLAN kept, the wait named; owner to decide)

Checked: the facts hold. §4.5 step 14 and §13.5.2 step 7 pause the queue at every start, an empty one included
(`wiring.py:722-726`, `__main__.py:494-502`), so every session opens at the chip's "Paused after a restart" and
the first Perform waits with nothing on its button: §6.12's `wait.kind` had no paused kind.
Not taken: starting the queue running when nothing is queued. PLAN §9.5 says "A restart comes back paused", and
where PLAN and SPEC disagree about what the product does, PLAN wins; the reviewer's reading of "restart" (one with
work to come back to) is a change of product behaviour for the owner, as QB-15 was.
Applied (04.md, 06.md):
- §4.5 step 14 keeps the rule and records "*PLAN §9.5 followed, owner to decide:* … recommended instead: start the
  queue paused only when there is work to come back to (an item `queued` or `waiting` once recovery has run,
  mirrors aside, recovery changed anything, or a start-up check failed), as §10.9.9 pauses the GPU lane"; §6.9
  points there.
- §6.12: `wait.kind` gains `paused` (M1a), first in precedence, for a paused queue or a paused GPU lane, with a new
  field `wait.paused_by` `{"scope": "queue" | "lane", "reason"}`, `min_s`/`max_s` null, `wait.reason` naming the
  pause in the chip's words, and the screen offering the resume that lifts it; a *Decided here (M1a)* for the
  precedence. (Named `paused_by`, not `pause`, beside `wait.pauses`, which means the opposite.)
Cross-section: §23.9 and §26.3.4 compose the note for `paused` ("waits: work is paused", with the button's Resume);
§18.8.3 row 11 gets words for a start that interrupted nothing (its `restart` detail "VoxPop restarted while work
was in progress" is untrue then) (f10-20, f21-23, f24-26); §20 indexes the new owner-decision marker and the two
new *Decided here* markers (§6.12, §8.15) and §6.14's and §6.16's (f10-20).

## Hand-offs from the integrators and the registry (not reviewer findings; addressed to this fixer)

Each checked against the files it names; small and within §0–§9, so applied:
- **OB-31 leftovers** (integrate-g8-9): §9's opening, §9.7's T2 row and §9.13's T2 comment said "a window the
  owner gives"; they now follow §0 rule 14 ("a GPU window, the card checked idle first"; PLAN §15, §19.8).
- **integrate-g8-9 item 7:** §9.5.1's token grammar now takes a minus sign (`=(-?[0-9]+…)`), so `hiss`'s dBFS
  value (§28.15.3, −80 to −10) can be written as a token; §9.5.3's value rules still refuse a negative value
  elsewhere.
- **item 8:** §9.6.5: a `VOXPOP_FAKE_JOB_STEP_S` outside 0–10 stops a fake engine's start (`VP_ERROR` `startup`),
  read once at start (*Decided here*; §20 needs its row).
- **item 9:** §9.9.2 no longer says `e2e/shots.ts` comes back; M1's walkthrough is the shooter's room scripts plus
  hand-taken real shots (§18.11.3, §33.4).
- **item 10:** §9.7.1's inventory and §9.9.2's suites gain a row for M1's slice files; §9.7.2's T1 round trip
  includes `pitch.track` for `nq` (§22.12's T1 row).
- **item 11:** §8.6's `devices` row covers the pitch model (`{"cpu": "float64"}`) and says TTS models carry null
  (`registry.py:221`, only `_whisper` sets it).
- **OB-30:** §9.4 gains the sentence that calibration's planted files carry sidecars the fake ASR reads as a
  take's (§31.5.6). §31.20 item 10 can close (f31-34).
- **integrate-g6-7, A1 (§23.9) for review:** §6.12's `wait.reason` gives words for a `model` holder ("<label> has a
  model loaded on the GPU"), since `eta_s` is null then.
- **pre.md:** the Decisions bullet now covers the "*PLAN §n followed …, owner to decide:*" marker with no question
  named (§4.5 step 14's).

Left: **OB-17** (exempt the ffmpeg slot's `master` and `encode` items from the queue's pause, as `mirror` is) is
A5's (§26.5.1, f24-26); if adopted, §6.9's sentence "From M1b, `mirror` items are the exception" needs the same
two kinds (reported below).

## Cross-section changes (reported, not made)

| Id | Section | Change |
|---|---|---|
| trace-3 | §28.19 item 8, §28.16 | Item 8 (registry OB-2) is settled by §9.10's M1b chapter test: step 5 expects the proof to fail with exactly two `missing_line` differences and Build chapter files to give `proof_failed`; step 6 mends both lines and expects proof, timing map and QA to pass. Strike item 8; in §28.16's "M1b on fakes" row replace "whose planted lines need §28.19 item 8" with "first failing on two missing lines, then passing once they are mended (§9.10 steps 5–6)" |
| consistency-18 | §20.3, §10.14 | §20.3's as-built:B20 row: from M1a §10.9.4's rule replaces it, and §6.2's row now points there. Strike §10.14 item 1 |
| consistency-24 | §10.11.1, §10.14 | §10.11.1's (M1a) bullet: a `foreign_procs` record without `compute_type` is listed nowhere (not "as `C+G`"), and only `windows`-side records are listed (§9.6.1, §9.6.3); test 18 uses §9.6.1's `versions`. Strike §10.14 items 2–3 |
| consistency-25 | §22.14, §23.4, §18.6.10 | Close §22.14 item 8 (OB-4): TakeView's `nq` has `gate`, `shown` and `reason_code` (§6.16). §23.4's "Why" builds the short form from `nq.reason_code` and the card shows `nq.shown`. §18.6.10: "only TakeView's `nq.reason`" becomes `nq.reason_code` |
| build-m1a-7 | §18.6.10 | Short and full words for gate v0's `mismatch`, `gap` and `qc` (§16.5), shown on the owner's gate-v0 takes from the real runs of 2026-12-17 to 22 (A-021's paging), and `words.test.ts` covers §16.5's codes as well as §22.7.3's |
| build-m1b-20 | §26.5.4 | Say what an owner's retry of a quarantined item does with `retry_step` and `params_json`, which M0's `retry_quarantined` copies (`scheduler.py:390`). Recommended: keep both (it is the same rung tried again, so a rung-2 take still goes to Review, PLAN §9.5), and count a quarantined item and its owner's retries as one retry in §26.6.1 condition 5 |
| build-m1b-22 | §23.16, §25.6.4, §25.17 | §23.16 item 5 (OB-6) settled: a lexicon preview's `preview_of` is `{"kind": "lexicon"}` (§6.16). §25.6.4's "the line stays in the Booth's list like any other" contradicts §6.9, §6.16 and §23.11: the list leaves previews out unless `previews=true`. §25.17 item 8 is answered by `preview_of` |
| build-m1a-28 | §24.4.12, §21.3 | §24.4.12: the import route is one of the upload routes §6.14 exempts from §6.2's body rules (drop `raw_body_prefixes, app.py:222-235`). §21.3's Size row: not "the only route whose body may exceed §6.2's 1 MiB" but one of §6.14's two upload routes |
| experience-2 | §23.9, §26.3.4, §26.11, §18.8.3 | §6.12's new `wait.kind` `paused` (with `wait.paused_by`): §23.9 (M1a types) and §26.3.4 (M1b types) compose its note ("waits: work is paused", or the lane's reason), and the take card and Perform step offer the resume that lifts it. §18.8.3 row 11 gets words for a start that interrupted nothing (its `restart` detail "VoxPop restarted while work was in progress" is untrue then) |
| experience-2 | §20 | Index the new owner decision at §4.5 step 14 ("*PLAN §9.5 followed, owner to decide:*", recommended: pause at start only with work to come back to) and the new *Decided here* markers: §6.12 (`paused` first), §6.14 (the upload exemption's pairs), §6.16 (`preview_of` names no entry), §8.15 (the pitch adapter), §9.6.5 (a bad job-step delay fails the start). §6.2's row no longer carries the B20 marker |
| OB-30 | §31.20 | Item 10 can close: §9.4 now says the fake ASR reads a planted file's sidecar as a take's |

Conditional, not reported as a change: if the f24-26 fixer adopts OB-17 (the queue's pause doesn't hold the ffmpeg
slot's `master` and `encode` items), §6.9's sentence "From M1b, `mirror` items are the exception" must name them too.

## Summary

14 findings, all checked and all holding; each is fixed in §0–§9 as far as these files go, and seven need changes
in other sections too (the table above). Parts not taken: build-m1b-4's second chapter (trace-3's and
consistency-15's mend-then-pass design instead), build-m1a-7's "`reason` as words", and experience-2's running
start for an empty queue (PLAN §9.5 wins; recorded for the owner at §4.5 step 14, and the wait is now named on the
button). No "Open for review" sub-section exists in
pre.md or §0–§9. Eight hand-offs from the integrators and the registry applied (OB-30, OB-31's leftovers,
integrate-g8-9 items 7–11, integrate-g6-7's `wait.reason` words). `spec_parts.py join … --check` passes (§0–§34).
