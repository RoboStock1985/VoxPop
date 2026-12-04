# VoxPop — status and how to resume

Last updated: **2026-12-04**, at the end of the first planning session.

## Where things stand

| Item | State | Where |
|---|---|---|
| Product decisions agreed with the owner | Done (see below) | `docs/PLAN.md` §3 |
| Research and audits | Done: 9 notes | `docs/research/2026-12-04-*.md` |
| Machine checks: GPU logs, ports, CPU/RAM, CUDA toolkits, disk | Done | `docs/PLAN.md` §5.4 |
| Plan | **Draft v0.2** written | `docs/PLAN.md` |
| Independent review of plan v0.2 (7 critics) | **Running or finished, not yet integrated** | see "In flight" below |
| Plan v0.3 (review findings integrated) | Not started | — |
| Owner's answers to the open decisions | **Waiting** | `docs/PLAN.md` §19 |
| `SPEC.md` (technical contract) | Not started; first task of Milestone 0 | — |
| Code | None yet. `git init` done, nothing committed (the owner commits) | — |

## Agreed with the owner (2026-12-04)
- **Product:** VoxPop is a new standalone repo, a "LyreBird for TTS", for use on the owner's machine only.
- **Primary uses:** professional audiobooks and testing new TTS models. Secondary: scripts, podcasts,
  multi-voice drama, and the owner's own recordings with improvement passes.
- **Carried over from ChapterStream/Serially, as copies with no runtime ties:** Soundbooth,
  NQ/Whisper checking, filters, speed, ACX check/fix, and podcast audio.
- **Engines:** ZONOS3-Mini, VoxCPM2, Qwen3-TTS 1.7B, Chatterbox Multilingual V3, Chatterbox as in
  Serially, Google TTS and ElevenLabs.
- **Several models loaded at once** is fine when there's room.
- **Claude and GPT** may be used where they help.
- **Design:** sleek and as simple as possible; it should make the user feel like a sound
  designer/voice artist.

## Key findings to keep in mind
- All four target models exist. Chatterbox "V3" is a GitHub-only checkpoint, and Chatterbox has
  been retired upstream since August 2026. ZONOS3's CUDA server is unproven on sm_120.
- **AI-narrated audiobooks can't go to Audible/ACX, or through INaudio** (it takes only untouched
  provider packages). They can go to Google Play, Kobo, Spotify (Spotify only), Apple (via a
  partner, labelled), Storytel, libraries and direct sales. The Audible route is the owner's own
  narration.
- On WSL, CUDA crashes when a second GPU process starts during generation. There is no Windows
  driver-reset trace, so the plan serialises GPU-heavy work machine-wide with a lease (PLAN §6).
- ChapterStream's NQ scores takes but never gates them, and chapters ship the last attempt.
  VoxPop adds gating and best-take selection.

## In flight when the session ended
- **Review workflow `voxpop-plan-review`**, run ID `wf_0a816b80-62c`. Seven critics are reviewing
  `PLAN.md` v0.2: traceability, fact-check, GPU/architecture, audiobook pro, UX simplicity, Lab
  rigour, and sequencing/scope.
- If its findings aren't yet in `docs/research/2026-12-04-plan-review.md`, recover them from the
  journal (one `result` line per critic):
  `C:\Users\david\.claude\projects\c--repos-MusicPrompter\64fdc0ed-9a5a-480e-99d6-0f8a4ddfa344\subagents\workflows\wf_0a816b80-62c\journal.jsonl`
- The workflow's full output may also be in the session's task output for task `wnfchp5af`.

## Next steps
1. Integrate the review findings into **PLAN v0.3**, and save them as
   `docs/research/2026-12-04-plan-review.md`.
2. Get the owner's answers to PLAN §19. The most important are WSL2 approval, sales channels,
   Serially voice import, the LyreBird lease patch and GPU probe timing.
3. Write `docs/SPEC.md`, the Milestone 0 contract, from PLAN v0.3 and the LyreBird reuse note.
4. Build Milestone 0: skeleton from LyreBird, pinned environments, Chatterbox parity, the NQ
   environment, the GPU lease, and probes run only with the owner's go-ahead.

## Rules for any session working on VoxPop
- Read this file, then `docs/PLAN.md`. Read `docs/research/` notes as needed. They are
  subagent-produced and point-in-time, so check file:line references before relying on them.
- Don't commit; the owner commits.
- Never call, start, stop or modify ChapterStream or LyreBird. A LyreBird lease patch needs
  explicit approval.
- Before any real GPU test, check nothing else is using the card and get the owner's go-ahead.
- Make no paid API calls (ElevenLabs, Google, Claude, GPT) without approval.
- Save progress to files as each phase finishes. The owner may run out of usage mid-session.
