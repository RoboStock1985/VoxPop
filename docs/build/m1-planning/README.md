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

## If a session or the usage allowance ends mid-way

Every agent saves its file as it goes and, if its file already exists, continues it. In the same Claude session,
resume a workflow with its run id. In a new session, read this file and `docs/STATUS.md`, check which output files
exist, and re-run only the missing parts. Don't re-run the fold's assembly over a `docs/SPEC.md` that already has
the fold in it: compare it with `spec-v1-draft1.md` first.

This folder can be deleted once M1's plan is signed off; the owner commits.
