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
