# VoxPop — status and how to resume

Last updated: **2026-12-08, evening.** The first planning session was on 2026-12-04; the build
session started on 2026-12-08.

## Where things stand

| Item | State | Where |
|---|---|---|
| Research and audits | Done: 9 notes | `docs/research/2026-12-04-*.md` |
| Review of plan v0.2 | **Done** (2026-12-08): 8 critics and 8 verifiers, 119 findings (50 major, 69 minor, no blockers after verification) | `docs/research/2026-12-08-plan-review.md` (what v0.3 did with each finding) and `…-plan-review-interim.md` (the first synthesis, superseded) |
| Plan | **Draft v0.3** (2026-12-08): review applied (93 findings applied, 18 partly, 7 deferred to SPEC, 1 not applied) and the owner's decisions folded in | `docs/PLAN.md` (2,100 lines) |
| Owner's decisions | §19 items 1–9 **answered** 2026-12-08 (5, cloud accounts, still open). Items 10–24 **open**; Claude adopted their defaults while the owner was AFK | `docs/PLAN.md` §19; "Decided by Claude" below |
| Model weights | **Done** (2026-12-08 13:43): 9 models, 59.8 GB, all verified | "Model downloads" below |
| `SPEC.md` (technical contract) | **v1 draft 1 assembled** (2026-12-09): 9,603 lines in §0–§20, with 184 decisions indexed in §20 (owner to review). The cross-section integration and the two reviews did **not** run; mismatches are fixed as the build finds them and logged in `docs/build/spec-errata/` | `docs/SPEC.md` |
| M0 build | **Starting** (2026-12-09): units with done-markers, at most 3 at a time | `docs/build/` |
| Code | `setup/` download tooling only. The owner committed the plan and notes on 2026-12-04 (`0c6308c`); the owner commits | — |

## Agreed with the owner
- **Product:** VoxPop is a new standalone repo, a "LyreBird for TTS", for use on the owner's machine
  only. Primary uses: professional audiobooks and testing new TTS models. Secondary: scripts,
  podcasts, multi-voice drama, and the owner's own recordings with improvement passes.
- **Carried over from ChapterStream/Serially, as copies with no runtime ties:** Soundbooth,
  NQ/Whisper checking, filters, speed, ACX check/fix, and podcast audio (PLAN §16 has the port
  ledger).
- **Engines:** ZONOS3-Mini, VoxCPM2, Qwen3-TTS 1.7B, Chatterbox Multilingual V3, Chatterbox as in
  Serially, Google TTS and ElevenLabs. Claude and GPT may be used where they help.
- **Design:** sleek and as simple as possible; it should make the user feel like a sound
  designer/voice artist.
- **The 2026-12-08 decisions** (PLAN §19 items 1–9):
  - WSL2 is approved.
  - Sell on every channel, including Audible with the owner's own narration, which is now M3.
  - Serially voices: start fresh, no import.
  - Library: `C:\Users\david\Music\VoxPop`.
  - LyreBird lease patch: approved, with the diff shown to the owner first.
  - ChapterStream gets wired in later, as a client of VoxPop's engine API.
  - GPU work waits for windows the owner gives.
  - Non-commercial Lab scorers are allowed, lab-only.
  - Still open: cloud accounts (item 5).

## Decided by Claude (owner to review)
The owner went AFK at about 18:00 on 2026-12-08 and said: "you can make sensible decisions without
asking - we can always fix later."
- **PLAN §19 items 10–24: every default adopted, except item 15.** Item 15: narration on the parity
  engine is English `t3_cfg` only, but Multilingual V2 stays available as an experimental, Lab-only
  voice. The owner named "Chatterbox v2 (as in Serially)", and its weights are already on disk.
  PLAN §7 and §19.15 say so.
- **Review notes:** both are kept. The interim synthesis (written at 12:58, before the usage limit
  stopped that run) is labelled as superseded by `2026-12-08-plan-review.md`. That note says PLAN
  §19 wins where they differ.
- **Updated by the owner late on 2026-12-08:** "you can run GPU tests and make the lyre bird
  changes. you should be able to manage almost everything without the paid API calls."
  - Claude may run GPU tests, probes and spikes, but only after checking the card is idle. It
    never runs `wsl --shutdown`, and never kills a process VoxPop didn't start.
  - Claude may apply the LyreBird lease patch to `c:\repos\MusicPrompter` and run LyreBird's tests
    on fakes. The owner commits it.
  - **Still gated on the owner:** paid API calls (cloud accounts, PLAN §19.5), commits, and any
    change to ChapterStream.
  - SPEC.md was written while GPU windows were "given by the owner"; read that as "run by Claude
    when the card is idle" (PLAN §15, §19.8).

## Auto-continue chain (owner's request, 2026-12-09)
- Claude wakes just after each new 5-hour usage window starts, for 10 windows. The first wake-up is
  at 5:02pm on 2026-12-09.
- Each wake-up first schedules the next one: the current time rounded down to the half-hour, plus 5
  hours, plus 2 minutes. Then it carries on the work.
- The chain lives only in the Claude session that set it up. If that session is closed, the chain
  stops: say "continue VoxPop" in a new session.

## In flight (updated 2026-12-09, 22:05)
- **M0 build: running** (workflow `voxpop-m0-build`, run `wf_d4d7ed8a-992`).
  - A planner writes `docs/build/M0-PLAN.md` and `docs/build/m0-units.json`: units of about 10–15
    minutes, each owning its own files, with dependencies and tests.
  - A pool then builds them, at most 3 at once. Each unit writes code as it goes, records spec
    problems in `docs/build/spec-errata/<unit>.md`, and writes `docs/build/done/<unit>.md` when its
    acceptance criterion is met.
  - **To restart after a cut-off:**
    - In this session: `Workflow({scriptPath: "...\workflows\scripts\voxpop-m0-build-wf_d4d7ed8a-992.js",
      resumeFromRunId: "wf_d4d7ed8a-992"})`.
    - In a new session: re-run the same pool over `docs/build/m0-units.json`. Units with a done file
      return at once, and partly built units continue from their files on disk.
  - **The done-list is the folder `docs/build/done/`.**
  - **13:04:** the plan was saved: 146 units (11 of them GPU), an estimated 2,022 minutes of agent
    time.
  - **13:15:** the build resumed from a patched script to cut usage (decided by Claude, owner to
    review):
    - each unit reads only its own spec sections, through `docs/build/spec_excerpt.py`;
    - mechanical units run on Sonnet;
    - units touching SPEC §8, §10, §11 or §15–§17, and GPU units, run on the default model (Opus);
    - at most 3 run at once.
  - **2026-12-09, 17:05 (wake-up 1):** 33 of 146 units were done (`docs/build/done/`). The 13:15
    run reached 32 before the 5pm usage limit cut off 6 units in progress; they continue from
    their files. Resumed with the done list passed in, so finished units aren't re-spawned. Next
    wake-up: 22:02.
    - *Decided by Claude, owner to review:* `skel-engine-media` was accepted as done, even though
      `tests/test_auth.py` can't run until `tests/test_api.py` (a later unit) exists. Its done file
      makes that test a required follow-up. Leaving it partial would have blocked 5 units.
  - **2026-12-09, about 19:00 (owner reported 82% usage):**
    - 52 of 146 units are done: 19 since 17:05, and none failed.
    - Running: `gpu-worker-host`, `arbiter-lane` and `nq-gate`.
    - Queued: `ui-tokens` and `env-clone-tools`. The 5pm limit cut them off, their partial files are
      on disk, and they haven't restarted yet.
    - 94 units are left, 11 of them GPU units, which run last. The pace so far is about 10 units an
      hour.
    - The `test_auth` follow-up is closed: `auth-requests` and `auth-sessions` made
      `tests/test_auth.py` pass, and the full suite passed 855 tests.
    - If usage runs out, wake-up 2 (cron `f3a716d5` at 22:02, checked at 18:55) resumes the run with
      the done list.
  - **2026-12-09, 22:05 (wake-up 2):**
    - The usage limit stopped the run at about 19:35. At that point 60 of 146 units were done,
      including `arbiter-lane`, which wrote its done file just before the cut-off.
    - Eight units were cut off and will continue from their files: `launcher-look`,
      `chatterbox-patches`, `env-clone-tools`, `server-shim`, `window-rules`, `lb-patch-lease`,
      `ui-icons` and `nq-worker-fake`.
    - LyreBird (`c:\repos\MusicPrompter`) is still untouched: its working tree is clean at b9f631f.
    - Resumed as task `w4wrbks4c`, with the 60-unit done list.
    - Wake-up 3 is cron `237f9d56` at 03:02 on 2026-12-10.
    - *Decided by Claude, owner to review:* the unit prompt gained step 0a. Each unit now reads the
      Follow-ups in its dependencies' done files and says which it did. Before this, follow-ups only
      reached later units when an agent happened to look; `app-core` did wire `AuthMiddleware`
      outermost, as `auth-requests` had asked.
    - Also decided: `m0-fake-exit` now goes through every done file's follow-ups and lists any still
      open in `docs/build/followups-open.md`.
    - The script's pre-patch copy is saved next to it as `.bak-2202`.

## Earlier (2026-12-08)
- **`docs/SPEC.md` v1: in progress** (workflow `voxpop-spec-v1`, run `wf_5f53c71e-191`, started
  about 18:15 on 2026-12-08). Working files are in this session's scratchpad (`...\scratchpad\spec\`).
  `spec-inputs.json` there gathers every SPEC item from the review.
  - A conventions author writes §0–§1 and the section map.
  - Seven authors write §2–§18.
  - An integrator assembles `docs/SPEC.md` and adds §19 (module map) and §20 (decisions and open
    questions).
  - Two reviewers check it: traceability to PLAN v0.3, and buildability against the LyreBird and
    ChapterStream code. A fixer applies the findings that hold up.
  - **If cut off in this session:** resume with `resumeFromRunId: "wf_5f53c71e-191"` and the script
    in `workflows\scripts\voxpop-spec-v1-*.js`; finished agents replay from cache.
  - **History:** the first attempt hit the 5-hour usage limit before any agent finished. It was
    restarted at 9:31pm, after the reset. At the owner's request, a continuation is scheduled in
    this session for 2:31am on 2026-12-09, after the next reset. It resumes the spec if it was cut
    off, then builds M0 in small, restartable units with a done-list here.
- **Then:** build M0 on fake workers (PLAN §15).
- **The owner asked to continue at 9.31pm on 2026-12-08.** A one-shot resume prompt is scheduled
  in this session for then. If the session was closed, say "continue VoxPop" in a new one.
- **Workflow records** (for recovery; each journal has one `result` line per finished agent), all
  under `C:\Users\david\.claude\projects\c--repos-VoxPop\0d2c1463-8958-40b1-975b-1859db45a4c0\subagents\workflows\`:
  - `wf_62a8c7a1-f7c`: the review;
  - `wf_7e1b22bc-3a0`: plan v0.3.

## Model downloads (done: 2026-12-08 12:44–13:43; all 9 verified)
- Every model is pinned to an exact Hugging Face commit in `setup/models.lock.json`:
  - Chatterbox `5bb1f6ee`: English, Multilingual V2 and V3;
  - faster-whisper large-v3 and large-v3-turbo;
  - VoxCPM2;
  - Qwen3-TTS 1.7B Base, CustomVoice and VoiceDesign, plus Tokenizer-12Hz;
  - ZONOS3-Mini, without its browser build.
- Chatterbox English + V2 and both Whispers were copied from existing caches; the rest was
  downloaded. 59.8 GB in all.
- **Where:** `~/.local/share/voxpop/models/hf/hub` in WSL, in the standard Hugging Face layout.
  `refs/main` points at the pinned commit, so offline loads resolve to it.
  `models/MANIFEST.json` records the verification.
- **Tool:** `setup\download-models.ps1` (keeps the PC awake) runs `setup/download-models.sh`
  (a hash-pinned tools venv from `setup/tools.lock.txt`) and `setup/download_models.py`.
  - Each file is checked against Hugging Face's size and SHA-256.
  - Re-running skips verified files and resumes partial ones; `--check` reports without
    downloading. Logs are in `~/.local/share/voxpop/logs/`.

## Rules for any session working on VoxPop
- Read this file, then `docs/PLAN.md`. Read `docs/research/` notes as needed. They are
  subagent-produced and point-in-time, so check file:line references before relying on them.
- Don't commit; the owner commits.
- Never call, start, stop or modify ChapterStream or LyreBird. The approved LyreBird lease patch is
  shown to the owner as a diff before it's applied.
- Before any real GPU test, check nothing else is using the card and get the owner's go-ahead.
- Make no paid API calls (ElevenLabs, Google, Claude, GPT) without approval.
- Save progress to files as each phase finishes. The owner may run out of usage mid-session.
