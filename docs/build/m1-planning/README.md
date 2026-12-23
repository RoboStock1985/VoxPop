# Planning M1: working folder and resume note

Started 2026-12-22 after the owner said "Do it" (plan M1). M1 is planned the way M0 was: the spec first, then
small restartable build units, then the owner's review. **No M1 code starts until the owner has reviewed the
spec changes and the unit plan.**

## The four workflows

| # | Workflow | Writes | State |
|---|---|---|---|
| 1 | **Gather** (`voxpop-m1-gather`): M1's requirements from PLAN, the M1 contracts SPEC v1 already fixes, the ChapterStream code to port, what M0 built, and every open follow-up | `inputs/` | started 2026-12-22 |
| 2 | **Fold** (`voxpop-spec-fold`): the 150 M0 errata files folded into SPEC.md, so it describes M0 as built (v1.1) | `errata/`, `spec-work/`, then `docs/SPEC.md` | started 2026-12-22 |
| 3 | **Write** the M1 sections of SPEC.md (v2 draft), with independent reviews | not started: designed from 1's `inputs/INDEX.md` |
| 4 | **Split** M1 into build units: `docs/build/M1-PLAN.md` and `docs/build/m1-units.json`, then check them | not started |

Workflows 1 and 2 run at the same time; they write to different files. 3 waits for both. 4 waits for 3.

Launched 2026-12-22 about 15:20 (session `0d2c1463-8958-40b1-975b-1859db45a4c0`; scripts under that session's
`workflows/scripts/`):
- Gather: run `wf_9d60d677-729`, script `voxpop-m1-gather-wf_9d60d677-729.js`.
- Fold: run `wf_bccbe317-0da`, script `voxpop-spec-fold-wf_bccbe317-0da.js`. After its Assemble step,
  `docs/SPEC.md` is the master and `spec-work/` is stale (`spec-work/STALE.txt`).

## Progress snapshot, 2026-12-22 15:33 (the owner was running low on usage)

Checked on disk and in both workflow journals:
- **Gather:** 12 of 12 readers **done**; all 16 files saved in `inputs/` (req-m1a/m1b/m1c/cross `.json` and `.md`,
  spec-a/b/c, port-text, port-audio, baseline-engine, baseline-ui, carry-list). The two critics (coverage, accuracy)
  were **running**; then come Fix (writes `inputs/gaps.md`) and Synthesize (writes `inputs/INDEX.md`). Critics
  write no files: their findings live only in the journal until Fix writes `gaps.md`.
- **Fold:** 4 of 8 classifiers **returned**; all 8 `errata/classified-<n>.json` files exist, but the 4 still running
  may be incomplete. The Fold, Check, Assemble, Review and Fix steps had **not started**: `spec-work/` is unchanged
  since the split, and `docs/SPEC.md` is still identical to `spec-v1-draft1.md`.

**15:40–20:00:** the 5-hour limit refused the remaining agents (gather: both critics and INDEX; fold: every fold
agent and everything after). Nothing was half-written: no fold edits, no ledgers, `docs/SPEC.md` unchanged.

**Resumed 20:00** (same run ids). Checked in the journals: gather's 12 readers and fold's 8 classifiers replayed
from cache and did not run again. The fold script was edited first so its groups run in three waves of five, the
sections M1 builds on first: wave 1 §12, §6–7, §8, §13, §15–16; wave 2 §18, §9, §10–11, §4, §5; wave 3 §14, §17,
§0–1, §2–3, then §19/§20/pre/PLAN §5.4 (meta). Each wave folds and checks its groups before the next starts. Then
Assemble, the two reviews and Fix.

**Wake-up set for 2026-12-23 01:01** (owner's request; job `5d8ae506`, session-only, so it's lost if this Claude
session closes). It resumes whichever workflow stopped, and once both are done it verifies the outputs and starts
workflow 3 with INDEX.md's defaults for the owner's questions, each recorded in STATUS.md for the owner to review.

**21:09 snapshot (owner at 79% usage; progress kept modular):**
- Every piece of work is its own file, so a cut-off loses at most the agents running at that moment:
  - gather: the 16 reader files; `inputs/critics-findings.json` (both critics, 52 findings); `inputs/gaps.md` (the fix
    step, in progress); `inputs/INDEX.md` (not started);
  - fold: one ledger per section group (`errata/folded-<group>.md`, with the checker's "Check" section appended) and
    the section files themselves; `errata/fold-results.json` (every fold and check report, plus 181 cross-section
    notes for the consistency review).
- **Fold groups finished and checked (final for this fold):** §12, §6–7, §8, §13, §15–16 (wave 1).
  **Folding at 21:09:** §18, §9, §10–11, §4, §5 (wave 2). **Not started:** wave 3 (§14, §17, §0–1, §2–3, meta),
  then assemble, the two reviews and the fix.
- `python docs/build/m1-planning/snapshot_journals.py` refreshes `progress.json` and the two JSON files from the
  journals at any time; run it first when resuming.

**21:15–01:00:** the limit cut both off again. Gather: 15 of 16 done (readers, both critics, the fix: `inputs/gaps.md`
42 KB); INDEX.md was part-written (7 KB). Fold: wave 1 done and checked; wave 2's five folders were cut off part-way
(ledgers of 20–42 KB; §4, §5, §9, §10 and §18 edited); wave 3 and everything after never started. SPEC.md unchanged.

**Resumed 2026-12-23 01:01** by the owner's wake-up (same run ids; checked: only `synthesize:INDEX` and wave 2's five
folders restarted, everything finished replayed from cache). Wave 2's folders continue their own ledgers.

**02:00: gather (workflow 1) COMPLETE**, 16 of 16 agents: `inputs/INDEX.md` (96 KB, the brief for workflow 3: 729
requirements, 39 owner questions, sections §21–§34, ten authors) and `inputs/gaps.md`. **Workflow 3 is drafted**,
not launched: `wf3-spec-v2.js` in this folder (launch with `Workflow({scriptPath: "<this folder>/wf3-spec-v2.js"})`
once the fold has finished; its Integrate step checks that and stops otherwise). Its helpers: `spec_parts.py` (split
and join SPEC by top-level section) and `coverage_check.py` (every requirement claimed exactly once). The owner
questions' defaults are recorded in STATUS.md ("Decided by Claude", 2026-12-23).

**~02:00: workflow 3 LAUNCHED** (owner: "Continue"), in parallel with the fold's last waves: run `wf_87b689f7-0d3`,
script `wf3-spec-v2.js` in this folder. Its ten authors write `spec-v2/new/21.md`–`34.md`, `spec-v2/amend/<A#>.md`
and `spec-v2/coverage/<A#>.json`; they read v1.1 from `spec-work/` until the fold assembles `docs/SPEC.md`. Its
Integrate step waits (every 10 minutes, up to 6 h) for the fold to finish before touching `docs/SPEC.md`.
`snapshot_journals.py` now covers it too (`spec-v2/agent-results.json`). To resume either: same session,
`Workflow({scriptPath, resumeFromRunId})`; the fold must finish before workflow 3's integration can.

**Wake-up set for 2026-12-23 06:01** (owner's request; job `45fdc39b`, session-only): it snapshots all three runs,
resumes whichever stopped (the fold first), and once SPEC v2 is finished verifies it and starts workflow 4 (the unit
split). No further reminders unless the owner asks.

**02:15, owner at 91% usage: workflow 3 STOPPED on purpose** (TaskStop), before its ten authors had saved any file
(`spec-v2/new`, `amend` and `coverage` were empty), so the window's last usage goes to the fold's wave 3, which saves
as it goes. Nothing of workflow 3 was lost. The 06:01 wake-up resumes it (`resumeFromRunId: "wf_87b689f7-0d3"`); its
authors then start fresh. Fold at 02:15: 28 of 42 agents done (waves 1 and 2 folded and checked; wave 3 folding).

**02:30–06:00:** the limit cut the fold off again: 29 of 38 agents done (waves 1 and 2 folded and checked; wave 3's
§0–1 folded but unchecked; §2–3, §14, §17 and meta folded part-way, ledgers saved). SPEC.md unchanged.

**Resumed 2026-12-23 06:01** by the owner's wake-up: the fold first, then workflow 3 (its authors start fresh, as
none had saved anything before the 02:15 pause). Workflow 3's integration waits for the fold.

**06:01–06:46:** both ran, then the limit cut them off at about 06:46 (resets 11:00). Fold: 36 of 42 done (only
the §14 and meta checks, assemble, the reviews and the fix left). Workflow 3: none of the ten authors finished, but
they saved 13 of 14 new sections (`spec-v2/new/21–29, 31–34.md`; §30 not started), 9 amendment files and 9 coverage
files (A7 has §28 only).

**Resumed 14:15.** Both scripts first gained hand-off guards: the fold won't assemble while any group is unfolded or
unchecked; workflow 3 stops after the authors if any is missing, after the registry if it failed, before the join
if any integrator failed, before the fixes if the join or any review failed, and before the final step if any fixer
failed. So a cut-off can't make a later step run on incomplete work; resume the same run to finish.

**Wake-up set for 2026-12-23 19:01** (owner's request; job `aa73f2e7`, session-only): it snapshots the runs, resumes
whichever failed or stopped at a guard (the fold first), and once SPEC v2 is finished verifies it and starts
workflow 4 (the unit split, with the same guards). No further reminders unless the owner asks.

**2026-12-23 evening.**
- **Fold: finished 15:59 (42 of 42 agents).** `docs/SPEC.md` is now **v1.1** (15,557 lines; M0 as built). Its
  record: `errata/FOLD-SUMMARY.md` (corrected 20:20: the §19–§20 check did run, 26 verified, 16 corrected) and
  `errata/fix-ledger.md`; `spec-work/STALE.txt` says the section files there are stale. Never run
  `assemble_spec.py` again.
- **Workflow 3:** the ten authors and the registry finished by about 15:50. Requirement coverage: **729
  requirements, 727 met, 2 deferred with a reason, 0 unclaimed, 0 claimed twice** (`coverage_check.py`). The
  integration's prep step did all its file work (v1.1 kept as `spec-v2/spec-v1.1.md`; v1.1 split into
  `spec-v2/work/`; §21–§34 copied in; the join check passes for §0–§34), then the 5-hour limit refused it at about
  16:01 before it returned.
- **20:18: workflow 3 resumed** (same run `wf_87b689f7-0d3`; the 11 finished agents replayed from the journal, and
  only the prep step re-ran). One guard added first: it stops after the join if the join didn't finish or
  `docs/SPEC.md` didn't become v2, so the six reviews can only ever read v2.
- **Next:** 7 integrators, the join (`docs/SPEC.md` becomes v2 draft 1), 6 reviews, 6 fixers, the final step
  (`spec-v2/SUMMARY.md`). Then workflow 4, the unit split.
- **~20:47: SPEC v2 draft 1 joined** (`docs/SPEC.md`, 31,905 lines, §0–§34; coverage 727 met, 2 deferred, 0
  unclaimed). The integrators applied 229 blocks and merged 80, rejecting none; the six reviews started.
- **Before launching workflow 4, check the join's five problems are settled.** The join reported them, but they
  weren't passed to the reviewers. Check each in the final `docs/SPEC.md` and the fix ledgers
  (`spec-v2/fix-*.md`); settle any still open with a small targeted fix, recorded in `spec-v2/SUMMARY.md`.
  1. §12.8 says `last_daily_backup` holds the UTC day `YYYYMMDD` from M1a, but §20.3 still records the fold's
     B13 decision to keep the instant. The reversal has no marker and no §20.5 entry.
  2. §33.2.3 and §33.7 say `POST /api/v1/engine-room/opened` answers 204, but §20.5 quotes the settled 200
     `{"ok": true}` (registry item RI-11).
  3. Two §10 markers aren't in the "*Decided here:* <choice>. <reason>" form: §10.7.4 (its §20.5 entry is empty)
     and §10.8.2.
  4. §20.2 and §20.3 weren't updated after integration: 14 v1.1 markers changed or went, so their rows may be
     stale (B13's is). §20.4's rows keep v1.1's wording.
  5. The integrate ledgers' cross-group leftovers, e.g. §12.6.2's wait reasons not named in §10.5, `cpu_slots`
     against §26.4.1, and `title.ts` against `shell/routes.ts`.
- **Workflow 4 is written, not launched** (`wf4-units.js`; launch it with no args once SPEC v2 is finished and
  checked). An independent review on 2026-12-23 found 13 major problems in the first draft, all fixed and
  regression-tested (`t_units.py` in the session scratchpad: citations, paths, gates, wrong types; plus dry runs
  of the script's control flow with fake agents):
  - **Skeleton:**
    1. An architect writes `units/skeleton.json`: phases in slice order, carry-overs first, GPU-window phases last.
    2. Then, at the same time, three kinds of step. `units_tool.py place-reqs` puts each requirement in the phase
       citing where SPEC meets it, and an agent settles the rest. Six placers write
       `units/placement-p1..p6.json` for the 422 follow-ups. One agent writes `units/plan-head.md`.
    3. A critic runs `apply-placements`, then reviews; a fix step settles the skeleton to 0 errors.
  - **Plan:** one planner per phase writes `units/<tag>.json`, saving as it goes.
  - **Merge:** `units_tool.py` merges, checks and renders `docs/build/m1-units.json` and `docs/build/M1-PLAN.md`.
    The merge adds the deps that make each slice wait for the whole previous slice, and each GPU-window phase
    wait for the rest of its slice.
  - **Check, then fix:** ten reviews (units, by five phase groups; requirement, SPEC and follow-up coverage;
    order and the GPU; the runner). Then fixers by phase group, the final merge and `units/SUMMARY.md`.
  - **Restarts:** every agent continues from its own file. A step that finishes with a bad result is retried, up
    to 3 times. A step that dies stops the run at the next hand-off: resume it. No prompt holds a date, so resumes
    reuse every finished step. `args: {redo: ['<label>']}` forces one step (and those after it) to run again.
- **Wake-up set for 2026-12-24 01:11** (owner's request; job `267c6472`, session-only). It snapshots the runs and
  resumes whichever stopped. Once SPEC v2 is finished and checked, it launches workflow 4 (its `date` arg is
  now ignored) and records the run id here and in `snapshot_journals.py`.

### How to resume
- **Same Claude session** (`0d2c1463-…`): re-invoke each workflow with its `scriptPath` and `resumeFromRunId` (above).
  Finished agents replay from the journal; unfinished ones run again and continue their own saved files.
- **A new session** (the journals can't be resumed there): nothing finished is lost, because the outputs are files.
  - Gather: don't re-run the readers. Run only the critics, the fix and `INDEX.md` over the files in `inputs/`
    (copy the Check, Fix and Synthesize phases of the gather script).
  - Fold: re-run a classifier only for a batch whose `classified-<n>.json` is missing or doesn't parse
    (`python -c "import json; json.load(open(r'<file>', encoding='utf-8'))"`), or covers fewer files than its
    entry in `batches.json`. Then run the fold script's Fold-to-Fix phases, loading the items from the
    `classified-*.json` files instead of from the classifiers.
  - Check first that `docs/SPEC.md` still equals `spec-v1-draft1.md` (`cmp`). If it doesn't, the assembly already
    ran: never run `assemble_spec.py` again; carry on from the Review step on `docs/SPEC.md`.

## Files here

- `spec-v1-draft1.md`: a frozen copy of `docs/SPEC.md` as it was on 2026-12-22 before the fold. Workflow 1 reads
  this copy. `git diff --no-index docs/build/m1-planning/spec-v1-draft1.md docs/SPEC.md` shows what the fold changed.
- `spec-work/pre.md`, `00.md` … `20.md`: SPEC.md split at its 21 top-level sections (the split reproduces it
  byte for byte). The fold agents edit these; the assembly step joins them back into `docs/SPEC.md` in that order.
- `errata/batches.json`: the 150 errata files in 8 batches of about 69 KB; `errata/classified-<n>.json` and
  `errata/folded-<group>.md` are the fold's ledger.
- `inputs/`: workflow 1's outputs, one file per gatherer, then `gaps.md` and `INDEX.md`.
- `spec_parts.py` (split and join SPEC at its top-level sections), `coverage_check.py` (every M1 requirement claimed
  once), `snapshot_journals.py` (copies the journal-only results to files): workflow 3's tools.
- `spec-v2/`: workflow 3's work: `new/21.md`–`34.md` (the authors' new sections), `amend/` (their changes to
  §0–§20), `coverage/`, `registry-issues.md`, `spec-v1.1.md` (v1.1 kept), `work/` (v2's section files, which the
  integrators and fixers edit and the join turns into `docs/SPEC.md`), and at the end `SUMMARY.md`.
- `wf3-spec-v2.js`, `wf4-units.js`: workflow 3's and workflow 4's scripts.
- `units_tool.py`: workflow 4's checker (merge, check and render the units; it also lists every follow-up M1 must
  place, in `units/followups.json`). Tested 2026-12-23 on a synthetic plan, and on M0's plan: M0's 146 planned
  units pass every structural check; only the three units added during the build sit ahead of their deps.
- `units/`: workflow 4's work: `skeleton.json` and `plan-head.md`, one `<tag>.json` per phase, the reviews'
  `check-<lens>.json`, the fix ledgers and `SUMMARY.md`. Its outputs are `docs/build/M1-PLAN.md` and
  `docs/build/m1-units.json`.

## If a session or the usage allowance ends mid-way

Every agent saves its file as it goes and, if its file already exists, continues it. In the same Claude session,
resume a workflow with its run id. In a new session, read this file and `docs/STATUS.md`, check which output files
exist, and re-run only the missing parts. Don't re-run the fold's assembly over a `docs/SPEC.md` that already has
the fold in it: compare it with `spec-v1-draft1.md` first.

This folder can be deleted once M1's plan is signed off; the owner commits.
