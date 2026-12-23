# VoxPop — Technical Spec (v1)

v1.1 · 2026-12-22 · M0 as built: the build's errata are folded in (docs/build/m1-planning/errata/),
and the fold was reviewed on 2026-12-23 (§20).
Draft 1 was written 2026-12-08 against PLAN v0.3. · status: M0 was built against it, and the owner
still reviews it (PLAN §15; §20 lists every decision to review).

**How to use this spec.** `PLAN.md` says what VoxPop does and why. This spec is the technical
contract that says exactly how: M0 was built against it, and later milestones extend it. If code and
spec disagree, one of them is fixed deliberately, never left to drift. If the spec and the plan
disagree about what the product should do, the plan wins and the spec is corrected. Read §0 and §1
first, because every other section follows them; then read the sections your work touches.

- **Citations.** "(PLAN §6 Rule 1)" names the plan rule a contract comes from; "§12" inside this
  spec means SPEC §12. LyreBird code is cited by path and line in `c:\repos\MusicPrompter` at commit
  `b9f631f` (LyreBird's own docs call the folder `c:\repos\LyreBird`, which doesn't exist).
  ChapterStream code is cited by path and line in `c:\repos\ChapterStream` as read on 2026-12-08
  (HEAD `a371cc2`, with uncommitted changes in its working tree). VoxPop's own code is cited the
  same way, as built at M0's exit (v1.1).
- **Milestone tags.** An untagged rule holds from M0. "M1+" (or M2+, …) marks a contract fixed now
  so that a later milestone only adds to it; M0 doesn't build it. M0 runs on fake workers, and its
  real-GPU steps run only in windows the owner gives (§17).
- **Decisions.** "*Decided here:*" marks a choice the plan left open, with its reason in one line.
  "*Decided in the M0 build (\<unit>), owner to review:*" marks a rule the M0 build settled where
  this spec was silent or the code had to differ; the unit's erratum
  (`docs/build/spec-errata/<unit>.md`) gives the reason. "*Decided in the fold's review
  (\<finding>), owner to review:*" marks a choice the review of v1.1 made where two sections
  disagreed and neither the code nor an erratum settled it, or where the code was found wrong. §20
  lists every one for the owner's review: draft 1's in §20.2, the M0 build's and the fold review's
  in §20.3, with the open questions in §20.1, and §20.4 lists where M0 falls short of this spec. Nothing
  here decides what the plan reserves for the owner: real GPU runs, paid calls, and any change to
  LyreBird beyond the approved lease patch (§11).
- **Testable.** Every rule is written to be checked by a test, a script or a review step. §9 says
  which test tier checks what.

## Contents

| § | Section | Main plan sources |
|---|---|---|
| 0 | Ground rules | PLAN §2, §6, §14 |
| 1 | Conventions (names, ids, times, errors, versions, ports, paths) | PLAN §3, §5.1, §5.3 |
| 2 | Repository layout and ownership | PLAN §5.2 |
| 3 | Processes and runtime layout | PLAN §5.1, §6 |
| 4 | Engine CLI, start-up and the launcher | PLAN §5.1, §5.2, §15 |
| 5 | Auth, secrets and paid calls | PLAN §2 rule 7, §14, §19.5 |
| 6 | HTTP API v1 | PLAN §5.1, §7, §19.7 |
| 7 | Events (SSE) | PLAN §4.2, §5.2 |
| 8 | Worker protocol v1 (TTS hosts and the NQ worker) | PLAN §5.2, §6, §7, §10 |
| 9 | Fake workers, test tiers, the e2e harness and dev commands | PLAN §2 rule 12, §15 |
| 10 | GPU safety (lease v1, arbiter, no-kill rules, foreign-GPU guard, incidents, budgets, evidence trail) | PLAN §6 |
| 11 | The LyreBird lease patch | PLAN §6 Rule 4, §19.6, §19.12 |
| 12 | Database schema v1 and migrations | PLAN §5.2, §5.3, §8 |
| 13 | Storage, provenance, mirrors, backups and retention | PLAN §2 rules 5–6, §5.3 |
| 14 | Environments, locks and the model cache | PLAN §2 rule 8, §3, §7 |
| 15 | The parity engine (Chatterbox) | PLAN §7, §19.15 |
| 16 | NQ in M0 (the nq worker's role, the placement probe and its decision rule) | PLAN §6 Rule 2, §10 |
| 17 | GPU windows: probes and engine spikes | PLAN §5.4, §15, §19.8, §19.11 |
| 18 | Studio shell (design tokens, fonts, icon and splash, primitives, gallery, status chip, Settings drawer) | PLAN §4 |
| 19 | Module map | PLAN §5.2 |
| 20 | Open questions and decisions taken in this spec | PLAN §19 |

---

