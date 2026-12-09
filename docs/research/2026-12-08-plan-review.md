<!-- Review note: independent review of PLAN.md draft v0.2, and what draft v0.3 changes -->

> Review note, 2026-12-08. The review ran in the `voxpop-plan-review-v2` workflow (run `wf_62a8c7a1-f7c`; Claude Code subagents). Eight reviewers each read the plan through one lens, and adversarial verifiers re-checked their findings. Section editors in the `voxpop-plan-v03` workflow (run `wf_7e1b22bc-3a0`) then turned the verified findings, and the owner's decisions of 2026-12-08, into PLAN.md draft v0.3. This note records the findings and what v0.3 does with each. It replaces the 2026-12-04 review run (`wf_0a816b80-62c`), which was cut off before any reviewer finished and left no results, and an interim version of this note that the editors worked from. "PLAN.md:NNN" means draft v0.2 as committed in `0c6308c`. References are point-in-time: re-check them before relying on them.

> **Precedence.** Where this note and `docs/PLAN.md` §19 differ, PLAN.md is authoritative. They
> differ in two ways: this note numbers the owner questions Q1–Q11, while §19 numbers them 5 and
> 10–24; and §19.12's default for the LyreBird patch is to share the lease only, without unloading
> first. The interim synthesis is kept as `2026-12-08-plan-review-interim.md`.

# Review of PLAN.md draft v0.2, and what draft v0.3 changes (2026-12-08)

## 1. About this review

**What was reviewed.** `docs/PLAN.md` draft v0.2 (2026-12-04), all 1,120 lines. The reviewers checked it against:
- your asks and standing preferences;
- the source brief (*ChapterStream — Local narration upgrade, implementation brief*, 29 Nov 2026);
- the nine research notes in `docs/research/2026-12-04-*.md`, including their fact-check tables;
- read-only: LyreBird's code (`c:\repos\MusicPrompter` at `b9f631f`), ChapterStream's code and Chatterbox environment, and vendor references (ffmpeg, CTranslate2, mini-sglang, the Claude API reference).

Nothing touched the GPU, no service was started and no paid call was made. One side effect: a reviewer's read-only `wsl -e ls` booted the stopped Ubuntu distro, which stays up because `.wslconfig` sets `vmIdleTimeout=-1`. No GPU service starts at boot.

**The eight lenses.**

| Lens | Question it asked |
|---|---|
| traceability | Does the plan cover every owner ask and every brief requirement? |
| fact-check | Do the plan's claims match the notes and their fact-checks? |
| gpu-architecture | Is the GPU, memory and process design safe on this machine? |
| audiobook-pro | Would one person produce a book that passes professional QC? |
| ux-simplicity | Do first-time journeys work, and is the UI as simple as it can be? |
| lab-rigor | Can one listener make sound, repeatable model decisions in the Lab? |
| sequencing-scope | Does the milestone order deliver early and retire risk first? |
| m0-build | Could Milestone 0 be built from this plan? What must `SPEC.md` decide? |

**How the findings were verified.**
- The reviewers filed 119 findings: 9 blockers, 86 major and 24 minor.
- Adversarial verifiers re-checked all 95 blockers and majors against the plan, the notes and, where needed, the code:
  - 6 were confirmed as filed;
  - 89 were confirmed only in part: overstated, or with a fix that needed changing. Each got a corrected severity, a corrected fix, or both;
  - none was refuted.
- All 9 blockers came down to major, and 45 majors came down to minor.
- The 24 minor findings were not verified. The section editors checked them against the plan and the notes before acting on them, and section 3 says what they found.
- **After verification no blockers remain: 50 findings are major and 69 minor.**

| Lens | Filed (blocker / major / minor) | Verdicts (confirmed / partly / unverified) | After verification (major / minor) |
|---|---|---|---|
| traceability | 1 / 8 / 5 | 1 / 8 / 5 | 4 / 10 |
| fact-check | 0 / 7 / 8 | 1 / 6 / 8 | 3 / 12 |
| gpu-architecture | 3 / 12 / 0 | 2 / 13 / 0 | 8 / 7 |
| audiobook-pro | 1 / 11 / 3 | 0 / 12 / 3 | 8 / 7 |
| ux-simplicity | 0 / 13 / 2 | 0 / 13 / 2 | 5 / 10 |
| lab-rigor | 1 / 11 / 3 | 1 / 11 / 3 | 9 / 6 |
| sequencing-scope | 1 / 13 / 1 | 0 / 14 / 1 | 5 / 10 |
| m0-build | 2 / 11 / 2 | 1 / 12 / 2 | 8 / 7 |
| **Total** | **9 / 86 / 24** | **6 / 89 / 24** | **50 / 69** |

**From findings to draft v0.3.**
- Each finding was assigned to the plan section it named first. Seven section editors applied their findings to their sections, together with the parts of other findings that touched them and your decisions of 2026-12-08. A milestone editor then reworked §15 from the resulting scope changes.
- Where the verifier gave a corrected severity or fix, the editors used it.
- Where lenses conflicted, the editors decided, using the ground rules (§2) and your priorities: QC accuracy over speed; sleek and as simple as possible; standalone, with no runtime ties to ChapterStream or LyreBird. Each part of section 3 lists its calls.
- Implementation detail went to a list for `SPEC.md` (section 5), not into the plan, so v0.3 keeps requirements and their reasons.
- Every finding is accounted for (section 7).

**Your decisions of 2026-12-08** (§19 numbering; section 6.1 says where v0.3 applies each):
- **D1** WSL2 approved. The engine and GPU hosts run in WSL2 Ubuntu; the launcher and the Chrome app window run on Windows, as in LyreBird.
- **D2** All sales channels: Google Play, Kobo, Spotify, Apple Books (through a partner) and direct sales, and Audible with your own narration. Every delivery profile matters, and the own-voice path is a priority, not a late extra.
- **D3** Start fresh: no import of the 25 Serially voices, and no read of ChapterStream's database. Chatterbox parity is tested with a new reference clip.
- **D4** Library at `C:\Users\david\Music\VoxPop`.
- **D5** Cloud accounts: **still open**. Needed before the first real paid call.
- **D6** Patch LyreBird so both apps share the GPU lease. You see the diff before it is applied, and you commit it.
- **D7** ChapterStream may use VoxPop's engines later. Nothing in ChapterStream changes now, but VoxPop's engine API is designed for a future outside client.
- **D8** Ask first: build against fake workers, and ask you for a GPU window when the probes and the Chatterbox smoke test are ready.
- **D9** Non-commercial Lab scorers (SQUIM-MOS, NISQA, SpeechJudge) allowed in a clearly flagged lab-only mode, never in production QC.

**Facts since v0.2.**
- Every model's weights were downloaded and verified on 2026-12-08: 59.8 GB in VoxPop's own cache, `~/.local/share/voxpop/models/hf/hub`. The cache uses the standard Hugging Face layout, with `refs/main` at the pinned commit. Each model is pinned to an exact commit in `setup/models.lock.json`, and `models/MANIFEST.json` records the verification. The models:
  - Chatterbox at `5bb1f6ee` (English `t3_cfg`, Multilingual V2 and V3);
  - faster-whisper large-v3 and large-v3-turbo, copied from existing local caches rather than downloaded again;
  - VoxCPM2;
  - Qwen3-TTS 1.7B Base, CustomVoice and VoiceDesign, plus Tokenizer-12Hz;
  - ZONOS3-Mini, without its browser build.
- The download tool is `setup/download-models.ps1`. It runs `setup/download-models.sh` and `setup/download_models.py` in their own hash-pinned tools venv.
- Chatterbox's GitHub master is `ab55923` (2026-11-04). Its Multilingual V3 loader reads `t3_mtl23ls_v3.safetensors` with `ve.pt`, `s3gen.pt` and the tokenizer files.
- Building starts now, with Milestone 0.

**How to read section 3.**
- Severities are the verifier's corrected ones.
- Each item keeps its source ids, written `lens:Fnn`, with the verdict and any change of severity.
- Research notes are named without their `2026-12-04-` prefix. LyreBird paths are relative to `c:\repos\MusicPrompter`.
- Where one finding touched several sections, its parts are merged into one item, placed where most of the change lives. The other sections point to it.
- Each part numbers the lens conflicts it settled with its own prefix: A (§1–§4), G (§5–§6), E (§7–§8), P (§9), N (§10–§12), L (§13), K (§14, §16–§19) and S (§15).

## 2. Headline

The ten most important changes v0.3 makes, most important first.

1. **GPU safety comes first, built on fakes before any real render.** The LyreBird code v0.2 reused SIGKILLs workers in five places, and on this machine a hard kill is what leaves CUDA needing a WSL restart. Now a timeout marks a host "hung" and you choose what happens; PDEATHSIG becomes a drain; quit waits for the current line; the sweep never kills a lease holder. Incidents get a retry cap, quarantine, a settle deadline and a "GPU wedged" state in which the WSL restart is your action. Lease v1 closes the overlap windows, and a foreign-GPU guard looks for other apps' loaded models on both sides of WSL. (§6; 3.2)
2. **One NQ judge for every engine.** Whisper can't be co-hosted in ZONOS3's server or in the cloud engines, and mixing CUDA 12 and 13 in the parity environment is untested. NQ gets its own `nq` worker and environment with one pinned configuration, so a verdict means the same for every engine. CPU int8 is the provisional default; accuracy decides, measured in M0 against a rule written first. NQ is validated on each engine before its numbers are compared. (§6, §10; 3.2, 3.5)
3. **Your narration is a full path to Audible, and moves up to M3.** You record whole chapters on a teleprompter. VoxPop aligns them to the manuscript, checks every word with an NQ profile calibrated on your speech, and catches outtakes and re-reads through an edit list you approve. Quiet room, raw input, session room tone, one clean-up chain per recording setup, and a lock on generative passes protect the book. (§1, §4, §9–§11, §15; 3.5)
4. **No chapter is approved unheard or delivered unproofed.** Approval needs a full proof-listen or a waiver printed on the QA report, and one-key verdicts keep it quick. A chapter proof transcribes each master and blocks missing, repeated or out-of-order segments and words lost at splices. Deliverables are checked against their masters. A TTS fix re-takes only the flagged line. (§9.7–§9.9; 3.4)
5. **Milestones reordered: risk first, then audiobooks.** M0 builds the safety layer on fakes and, in two GPU windows you give, tests parity, NQ placement and every new engine on the 5090. M1 splits into three slices with a real calibration protocol. M2 delivers a book in every profile you chose, M3 is your voice, M4 the remaining engines with a thin Lab v1, and M5 the benchmark. Every milestone has an exit, an estimate of your time and a schema-upgrade test. (§15; section 4)
6. **Book-scale craft.** Pronunciation is researched before the full render. Each book's recipe is locked at the 15-minute checkpoint. Segments are level-matched, voice drift is flagged per segment, and dialogue gets its own pause classes. A constant bed sits under TTS speech, and the noise floor is computed directly. Book details are entered once and drive every package and label, and New project asks where the book will be sold. (§9; 3.4)
7. **A Lab that is easy to use and hard to fool.** A light shoot-out for everyday listening, ending in "Use this voice". A screen, benchmark, pilot and pre-declared scorecard only where a result could change production. Listening copies that can't give away the engine, a blind pronunciation probe, model and casting tracks, join metrics, reproducible records, and anchors that keep results comparable over time. (§13; 3.6)
8. **Parity defined at the model call, and voices that move between engines.** Parity copies ChapterStream's server call (its patches, TF32, sampler defaults and seeding), English `t3_cfg` only, and is checked by a golden set on a new reference clip. A voice becomes who it sounds like: a source, a rights record and per-engine records. The engine kit gains determinism and safe-length probes and a supervised-server template. (§7–§8; 3.3)
9. **Data safety and provenance from the first take.** Schema v1 records how each take was made. Circled, approved and paid takes are mirrored to the Windows library, restores are reconciled, and the purge spares anything a master or the Lab references. C:'s free space is the real disk limit. (§2, §5; 3.2)
10. **Secrets and paid calls.** Keys live only in a 0600 file and never reach workers, logs or errors, and dev mode keeps its Host/Origin checks. Claude's server-side fallbacks run only on interactive calls, recorded and priced at the serving model. Nothing paid runs until §19.5 is answered, and the Booth and Lab get a spend threshold. (§2, §14; 3.7)

## 3. Findings by plan section

One part per editor, in plan order. Each part lists the decisions of yours it applied, the lens conflicts it settled, its findings (major first), and the parts of other findings it applied.

### 3.1 §1–§4: what VoxPop is for, ground rules, defaults, the experience

Fifteen findings were primary here (3 major and 12 minor after verification), and 29 others touched these sections.

**Your decisions and new facts applied here.**
- D1: §3's runtime row is agreed.
- D2: §1 qualifies each sales route and makes your narration part of the primary audiobook job. §3 records the channels. §4 adds "Who narrates?" and the Record step.
- D3: rule 1 and §3 say nothing is read from ChapterStream. §4.4's empty Booth offers "Upload a reference clip".
- D4: §3 and §4.4 use the library path.
- D5 (still open): §3 marks it open, and rule 7 says it's needed before the first real paid call.
- D6: rule 1 names LyreBird's lease patch as the one change to another app. §3 gives the lease one fixed path, shared with LyreBird.
- D7: rule 1 keeps the engine API open to an outside client, and §1 lists ChapterStream integration as not in v1.
- D8: rule 12 runs real-GPU checks only in a window you give, and §4.4's engine checks never touch the GPU.
- D9: a §3 row.
- Weights: §3's model-weights row is done, and rule 8 says weights are verified against their hashes.

**Conflicts decided here.**

| # | Conflict | Decision | Why |
|---|---|---|---|
| A1 | Google Play "confirmed" (fact-check:F02) vs grouped with Kobo as "likely" (one reading of audiobook-pro:F11's correction) | Google Play and direct sales confirmed; only Kobo "likely" | The note's fact-check confirms Google; Kobo's verdict is "unverifiable" (`distribution-policy.md:165`) |
| A2 | X marks a line wrong (ux-simplicity:F10) vs M marks an issue at the playhead (audiobook-pro:F01) | One key, X, marks an issue at the playhead, with a category | One key does both jobs, in §4.3 and §9.7 alike |
| A3 | Enter approves every unflagged line (ux-simplicity:F10) vs a straight play-through (audiobook-pro:F01) | Review plays straight through; Enter only accepts a flagged line, and needs a reason | Heard, unmarked lines need no key. The reason keeps the audit trail and the calibration label |
| A4 | Rename the "Manuscript" step to "Script" (optional in ux-simplicity:F07) | Adopted. "Manuscript" stays the name of your text | One rail serves books and scripts; rule 4 keeps its meaning |
| A5 | A script and podcast rail without Review (ux-simplicity:F13's fix) | Review stays in every rail; Mix comes after it | Review is NQ proof-listening (rule 3) |
| A6 | Licence labels "OK to sell" (ux-simplicity:F12) | "Commercial use OK / Conditions apply / Testing only" | A model licence isn't a channel right: an MIT-licensed voice still can't go to Audible |
| A7 | "Not yet piloted" shown only in the Lab (ux-simplicity:F12's fix) | Shown where you pick a narrator; it informs and never blocks delivery | That's where the brief's "pilot before production use" matters |
| A8 | Re-master whenever a line changes (ux-simplicity:F04's fix) | Re-master after each render pass or fix | Avoids a two-pass loudnorm per segment, and competing with CPU NQ |

#### Major · Your narration: a full path to Audible (§1 and §4 parts)
- §1 now calls the audiobook job "voiced by AI or narrated by you", and makes your narration a priority (D2). It states the requirement: you record whole chapters against the manuscript, and VoxPop aligns them, checks every word as NQ does for TTS, catches outtakes and re-reads through an edit list you approve, and keeps clean-up non-generative.
- §4.2: New project asks who narrates. For you, Perform becomes **Record**, from a teleprompter.
- The full item, with its §9–§11 and §15 parts, is in 3.5.
- **Sources.** traceability:F07 (confirmed; major); ux-simplicity:F05 (partly; major).

#### Major · Environments, locks and caches
- **Issue.** The plan promised pinned sources and read-only shared caches. The LyreBird patterns it copies deliver neither: sources default to `main`, one backend uses a resolving install, setup writes into the shared Hugging Face cache, and workers get no cache settings.
- **v0.3.**
  - Rule 8 pins models, code and packages to an exact commit or hash, never a branch, and builds each environment from a hash-checked lock.
  - §3 records the weights as done: pinned in `setup/models.lock.json`, verified in `models/MANIFEST.json`, and loaded offline at the pinned commit. Shared caches are only read, and every tool cache points inside the app home, which gains `python/` and `cache/`.
  - §7's engine kit gives every engine a pinned environment lock and a `setup/models.lock.json` entry. The parity clone has its own procedure (3.3).
  - To `SPEC.md`: the M0 environments, one VoxPop-owned Python per minor version (not one for all, which contradicted "target the oldest"), the lock format, uv settings, cache variables and the worker import rule.
- **Sources.** m0-build:F05 (partly; major).

#### Minor findings
- **Several models at once** (traceability:F04; partly, major → minor). It was not a reinterpretation: you agreed "loaded together when there's room". §3 now says it plainly: several engines stay loaded when VRAM and RAM allow, once a residency probe has passed for that pair, but they generate one at a time; concurrent generation needs its own probe and your switch. §19.14 asks you to confirm. §4.3 announces engine swaps before they happen. M0 and M5 disagreed about Tier 2; it is now switched on per host pair as each pair's probe passes (G5). The reuse note's shared "tts-core" environment is not adopted: it breaks per-engine isolation, and the pins conflict.
- **Qualified sales routes** (fact-check:F02 and audiobook-pro:F11; both partly, major → minor). §1, §9.10 and §17 keep the list but qualify each route, and §19.2 points to §1:
  - Google Play and direct sales: direct and confirmed (A1);
  - Kobo: direct and likely, on search-index evidence only. Its two label wordings are marked unverified;
  - Spotify for Authors: Spotify only. UK eligibility, and whether a self-hosted model counts as a provider, are unconfirmed;
  - Apple, Storytel and libraries: only through a distributor. PublishDrive is the first to ask, and a distributor's profile is built only after its written confirmation (§9.10's new "Distributors" bullet, §17's retailer row, and an M2 gate).

  ACX's "working to accept third-party TTS" (no date) is noted, and the ACX block is kept. No AI-voiced VoxPop book can use INaudio. Books you narrate can, and §9.10 has a profile for them; §19.21 asks you to confirm the channel scope. Each store's label wording is stored with its source and date.
- **First run and empty states** (ux-simplicity:F03; partly, major → minor). New §4.4:
  - a skippable one-page checklist: the library path prefilled (D4); engines found by checks that never touch the GPU (§7's health checks); keys, with Claude in the same form (§14); and a mic check once recording lands;
  - one action per empty room, matched to what's built. The Booth offers "Upload a reference clip", because nothing is imported (D3);
  - a Continue card and an overnight summary when you come back. Incidents, a paused GPU lane and finished runs raise a tray or Chrome notification (gpu-architecture:F12).
- **A simpler rail** (ux-simplicity:F04; partly, major → minor; its main claim refuted). Review already played mastered audio, but the rail read Review → Master. v0.3:
  - Master is no longer a step. Chapters re-master in the background on the CPU lane after each render pass or fix (A8), showing "master updating". Pauses, room tone and the processing chain sit in a Sound panel (§4.2, §9.8).
  - Approving a chapter freezes its master and runs the ACX checks. Deliver still checks the encoded files.
  - The rail is Script → Cast → Perform (Record when you narrate) → Review → Deliver. Scripts and podcasts add Mix after Review (A5).
- **Calm status, announced waits, honest tags** (ux-simplicity:F12; partly, major → minor).
  - One status chip in plain words. It keeps the GPU and queue figures and has a details popover. Lease and foreign-GPU details come forward only when they block work.
  - Engine swaps, reloads after the idle unload, and ZONOS3's first-start compile are announced on the button before you press it (§4.3, §6 Rule 2).
  - Licences read in plain words (A6). Under Advanced: GPU policy, one "Keep models loaded between jobs" switch once a residency probe passes, and each LLM stage's model and effort.
  - A per-engine "Not yet piloted" tag replaces the global "experimental" badge (A7; detail in 3.3).
- **Fake workers and test tiers** (m0-build:F08 and m0-build:F09; both partly, major → minor). Rule 12: tests load no real model, not even small CPU ones such as Silero VAD, so the fakes are driven by a sidecar of what they "said". Real-GPU checks (smoke tests and probes) are a separate tier that runs only in a window you give (D8), under the real lease. The fault field, the fakes, test tiers T0–T2 and isolation go to `SPEC.md`.
- **"Sleek and simple" is never checked** (traceability:F12; unverified, minor; checked against PLAN.md:147, :925, :963, :975 and :995-997, and it holds). §4 now opens by saying it describes the finished studio, that §15 says when each part arrives, and that every screen follows the rules from its first version. M1's exit adds a one-sitting test and a walkthrough you sign off (3.8).
- **One vocabulary, four rooms** (ux-simplicity:F14; unverified, minor; checked against PLAN.md:117, :127, :147-151, :168-169 and :657, and it holds). §4.1 doubles as the glossary:
  - cast, perform and record, take, circle, fix, pickup and review; a line is a segment inside VoxPop; Script is the step that prepares the manuscript;
  - NQ verdicts read Pass / Listen / Retry, so "review" means only the step;
  - "slate" is gone. The ON AIR tally is red and lit only while a mic is live, and rendering shows in the status chip.

  There are four rooms, Booth, Projects, Voices (the old Cast room) and Lab, plus Settings and search. Ctrl+K search replaces the Library room, which no milestone scheduled (sequencing-scope:F15), and lands in M1b. The casting-mode names are §9.3's (3.4).
- **Paid calls in the Booth** (ux-simplicity:F15; unverified, minor; checked against PLAN.md:88-91 and :147, and it holds). Rule 7:
  - the estimate shows on the button for a single line;
  - the Booth and Lab draw on a monthly studio budget;
  - chapter- and book-scale runs, and runs over a threshold you set, ask first. Until you set one, every paid run asks.

  §19.5 asks you for the threshold, alongside the cloud accounts (D5).
- **Copy hygiene** (m0-build:F15; unverified, minor; checked: LyreBird's `candidate_ports` (`__main__.py:163-175`) falls back to preferred+1…+N, so dev port 8690 would walk into the test ports). §3: dev and test ports bind exactly, with no fallback, and ports are re-checked at every start. Port ranges, identity renames, font pins and third-party notices go to `SPEC.md`.

**Parts of other findings applied here.**
- traceability:F01: Serially-style show audio in §1's table, and the Mix step (main item in 3.5).
- traceability:F06: rule 10 shows a control only after a capability test shows it has a measurable effect.
- traceability:F09 and fact-check:F01: §3's runtime row is agreed (D1) and makes no torch claim (3.7).
- fact-check:F15: §3 re-checks ports at every start, rather than resting on an unrecorded check.
- audiobook-pro:F01 and ux-simplicity:F10: §4.3's keys (A2, A3). Review plays straight through. Enter accepts a flagged line, with a reason; X marks an issue at the playhead, with a category; R makes a new take of this line only; E chooses where a fix applies (this line, this book, everywhere, or the manuscript as a new revision); C circles; A compares; P records a pickup on the teleprompter. The 1–5 ratings leave Review.
- ux-simplicity:F01: the Lab's quick shoot-out default, with a time estimate, "Use this voice", and "send to the Lab" from the Booth (3.6).
- ux-simplicity:F02 and ux-simplicity:F08: each voice shows the engines it's available on, and the Booth's Clean up is one button that asks what the recording is for.
- ux-simplicity:F07: the Script step, and E's scopes (3.4).
- ux-simplicity:F09: the red ON AIR tally, for a live mic only (3.5).
- ux-simplicity:F11: New project takes the book details, prefilled from the file (3.4).
- ux-simplicity:F13: per-voice speed, pitch and tone in Cast, per-line effects in the line editor, and the project kind proposed when a file is dropped.
- lab-rigor:F12: rule 8 covers quantised builds. VoxPop makes them from the official weights and records the method and hash; a community quantisation needs your exception.
- m0-build:F06: one fixed lease path, shared with LyreBird; tests use their own.
- m0-build:F10: rule 6 records how each take was made (environment lock, device, precision, seed and settings), from the first take.
- sequencing-scope:F03 and sequencing-scope:F06: the M1 Booth needn't have the quick controls, and the pilot tag never blocks delivery.
- traceability:F03 is overtaken by D3: nothing is imported.

### 3.2 §5–§6: architecture and storage; GPU and memory policy

Twenty-four findings were primary here (15 major and 9 minor after verification), and 13 others touched these sections.

**Your decisions and new facts applied here.**
- D1: §5.1 says the engine and GPU hosts run in WSL2, and the launcher and Chrome window on Windows.
- D4: §5.3 names the library, `C:\Users\david\Music\VoxPop`.
- D6: Rule 4 records the approved LyreBird patch, with the diff shown first and committed by you.
- D7: §5.1 makes the engine HTTP API versioned and documented, so ChapterStream can use it later through VoxPop's queue and lease. Nothing in ChapterStream changes now.
- D8: every probe still runs only with your go-ahead, and the Tier 2 probe leaves M0.
- D9: §5.1 marks the non-commercial scorers lab-only.
- D2 and D3 needed no change here, and D5 is still open.
- Weights: §5.3 and §5.4 record the 59.8 GB pinned, verified cache.
- Chatterbox: §5.1 pins Multilingual V3 to GitHub master `ab55923`.

**Conflicts decided here.** G1 and G5 also settle the same conflicts in §15.

| # | Conflict | Decision | Why |
|---|---|---|---|
| G1 | A per-engine "NQ placement" field (sequencing-scope:F02) vs one judge (gpu-architecture:F01, m0-build:F02) | One judge, one global placement | Rule 3: NQ numbers must compare across engines (§13.5 pilot) |
| G2 | A co-hosting probe in the cu130 parity clone (fact-check:F03) vs no co-hosting | No co-hosting in v1; the probe isn't run | One judge; the CUDA 12/13 mix is untested |
| G3 | PDEATHSIG as an allowed kill (m0-build:F01) vs a SIGTERM drain (gpu-architecture:F03) | SIGTERM drain | A hard kill mid-kernel needs a WSL restart, which VoxPop may not run (rule 9) |
| G4 | A yield or ticket file for fairness (m0-build:F06) vs no ticket protocol (gpu-architecture:F06) | A brief yield after release when another app waits; no ticket protocol | Polling acquires can starve without a yield; tickets are over-engineering |
| G5 | The Tier 2 probe in M0 (v0.2, traceability:F04) vs later (m0-build:F14, sequencing-scope:F12) | Per real host pair, once two exist; each pair switched on and monitored as it passes. M5 records a decision per pair | M0 has no real pair; it also shortens the M0 GPU window (D8) |
| G6 | ZONOS3 "only on an empty card" (fact-check:F03 as filed) vs a measured budget | Set `--memory-ratio` from the budget at each launch; refuse, saying why, if it doesn't fit | ChapterStream's idle pool would otherwise block ZONOS3 all day |
| G7 | Wait whenever foreign memory is resident (gpu-architecture:F02 as filed) vs usability | Wait and say why, with a remembered "proceed while <app> is loaded (unproven)" | Honest and usable; §19.13 asks you |
| G8 | Takes on the Windows drive (reuse note; fact-check:F10 option) vs ext4 | Keep the ext4 working set, and mirror the takes that matter | Small-file speed, without a single point of failure |

#### Major · No hard kill inside a GPU section
- **Issue.** Rule 5 forbids hard kills mid-generation, but the LyreBird supervision v0.2 carries over SIGKILLs workers in five places: command timeouts, `stop()`, the 10 s cancel watchdog, PDEATHSIG and the start-up sweep. A call that never returns has no end state. On this machine a hard kill is what leaves CUDA needing a WSL restart.
- **v0.3.**
  - §6 Rule 5 gains "Never kill inside a GPU section". A timeout marks the host "hung", and you choose Keep waiting or Stop. Cancel works at a segment boundary, and a per-step hook may stop a call sooner.
  - PDEATHSIG becomes a drain (G3). Quit waits up to the call's expected time, then treats the host as hung.
  - The sweep never kills a lease holder. It kills only lease-free orphans from an earlier run, and logs each one.
  - §5.2 item 4 names the five kill paths, §18's no-kill lesson lists them, and §17's WSL row says nothing is killed inside a GPU section.
  - `SPEC.md` gets the mechanics: the launcher's grace timers, `faulthandler`, Chatterbox's token hook, and timeouts that start at "acquired".
- **Sources.** gpu-architecture:F03 (partly; blocker → major); m0-build:F01 (partly; blocker → major).

#### Major · Incidents: caps, a deadline and an end state
- **Issue.** In-flight segments were requeued after every incident with no cap, so one "poison" line could halt a book or loop all night. The only breaker (3 incidents in 10 minutes) misses slow faults. "Wait for VRAM to settle" had no deadline, though memory held by a crashed process has needed a WSL restart here. Sleep and resume weren't covered.
- **v0.3.** Rule 5 adds:
  - a settle deadline, and a canary line after each restart;
  - at most 2 infrastructure retries per segment, then quarantine;
  - a breaker for slow repeats while you're away, and back-off between restarts;
  - a "GPU wedged" state: the WSL restart is your action, the notice lists what it would also stop, and VoxPop comes back paused;
  - sleep and resume handling.

  A new evidence bullet records that a hard kill can wedge the card. `SPEC.md` sets the numbers.
- **Sources.** gpu-architecture:F07 (confirmed; major); fact-check:F05 (confirmed; major).

#### Major · Lease v1: close the overlap windows
- **Issue.** The lease design had six gaps:
  - CUDA work can still be queued when the lock is released;
  - teardown isn't covered by the dying process's own lock;
  - a blocking `flock` can't see a cancel or a shutdown;
  - a fork shares the lock;
  - the JSON note goes stale;
  - the lease covers one distro and one user, and its fixed path makes tests contend with real renders.

  A polling acquire can also let one app starve the other.
- **v0.3.** Rule 1 states lease v1's rules:
  - a section ends when the GPU has finished;
  - the lease covers a host's start, stop, unload and crash, until it exits and VRAM settles;
  - waits are visible and cancellable, and timeouts start at "acquired";
  - the apps take turns at segment boundaries (G4);
  - the scope is stated, and tests use their own lease directory.

  LyreBird's patch follows the same contract. `SPEC.md` gets the mechanics: `LOCK_NB` polling, a shared open file description, `O_CLOEXEC` and the spawn start method, `/proc/locks`, the note schema, and the rule that a host never re-takes the lease during an engine-held shutdown.
- **Sources.** gpu-architecture:F05 (confirmed; major); m0-build:F06 (partly; major).

#### Major · One NQ judge for every engine
- **Issue.** Tier 1 put faster-whisper "in each engine's environment" or on the CPU. Co-hosting fails three ways:
  - ZONOS3's GPU work runs in Zyphra's uv-locked server;
  - cloud engines have no local process;
  - the cu130 parity clone is untested with CTranslate2's CUDA 12 Blackwell builds.

  Choosing the placement per engine would give each engine a different judge and confound the §13.5 pilot and the M5 recommendation. And M0's probe promised "verdict agreement" and "accuracy decides" (PLAN.md:307, :914), which both need M1's NQ port and your labels.
- **v0.3.**
  - §6 Rule 2 adds "NQ: one judge for every engine":
    - its own `nq` worker and environment, with Whisper and Parakeet, batched per chapter. faster-whisper is never installed in an engine environment;
    - one global placement, never per engine (G1). Provisionally CPU int8, with no CUDA device visible;
    - if GPU fp16 proves materially more accurate (rule 3), every engine moves to a GPU `nq` host, which runs chapter-level passes under Tier 1;
    - every verdict records its judge, thresholds are set per judge, and a change of judge marks earlier comparisons as not comparable.
  - §10 gains the same "One judge" block. CTranslate2 4.9.2 is pinned exactly, and NQ is re-calibrated rather than assumed equal to ChapterStream's 4.8.0. large-v3 is pinned in `setup/models.lock.json`; large-v3-turbo is a faster candidate that becomes the judge only if it proves as accurate.
  - M0's probe compares CPU int8 with GPU fp16 on throughput, WER on a labelled human-read set, and agreement on fixed renders, against a decision rule written into `SPEC.md` first. It saves the first NQ fixtures. Calibration stays in M1c, and can move NQ to the GPU.
  - §5.1 shows the `nq` worker, and §5.2 keeps generating and checking as separate work items. Rule 6 now bans silent device, precision or model fallback for every model.
  - Co-hosting is dropped from v1 (G2).
- **Sources.** gpu-architecture:F01 (partly; blocker → major); m0-build:F02 (partly; blocker → major); sequencing-scope:F02 (partly; major; its per-engine field not adopted); fact-check:F03 (partly; major; co-hosting part); gpu-architecture:F15 (partly; major → minor; Rule 6's wording and the no-CUDA CPU worker).

#### Major · ZONOS3: a server lifecycle and a real memory budget
- **Issue.** ZONOS3 runs in Zyphra's Mini-SGLang server, but the lease, stop, sweep and VRAM rules assumed one VoxPop worker:
  - a supervisor crash or an HTTP timeout would drop the lease while the server is still computing;
  - an orphaned server keeps port 8686 and its VRAM;
  - start-up compiles for minutes;
  - "`--memory-ratio` 0.5 = 16 GB" misreads what is a share of the memory free at start, and leaves out about 9 GB of weights.
- **v0.3.** New Rule 7, which also covers the ggml fallback:
  - the lease is held from launch to ready and around every GPU-touching request, health checks included unless they're proven not to generate. After a crash or timeout it stays held until every server process exits and VRAM settles;
  - the server runs in its own process group and is stopped as a group;
  - the sweep finds it by its environment path, and never kills a listener VoxPop didn't start;
  - its budget is measured once, device-wide, and sets `--memory-ratio` at each launch. If the budget doesn't fit, the server doesn't start and VoxPop says why (G6);
  - it compiles once, at setup, with your go-ahead and capped jobs;
  - it takes one request at a time, with streamed liveness. A 5xx or a dropped connection counts as a possible incident.

  Rule 3 points to Rule 7. §7's ZONOS3 row points to it, and the kit's supervised-server template follows it (3.3).
- **Sources.** gpu-architecture:F04 (partly; major); fact-check:F03 (partly; major; memory part).

#### Major · A foreign-GPU guard that sees loaded models
- **Issue.** Tier 1's safety claim is about one GPU process alive at a time, but other apps keep models loaded while idle:
  - LyreBird, for 10 minutes, or indefinitely in performance mode;
  - each ChapterStream pool instance, at about 5 GB;
  - ChapterStream's Windows Whisper, for 180 s after each use.

  VoxPop starting a context beside them is the unproven case, even with a shared lease. Rule 4's guard checked only for "busy", left LyreBird out of its names, couldn't see Windows-side apps, and no milestone built it. §19.6's promise that the apps "can't crash each other" overclaimed.
- **v0.3.** Rule 4:
  - the guard runs before each context creation, and before taking the lease after a foreign holder;
  - it reads Windows `nvidia-smi.exe` against an idle baseline measured in M0, and scans WSL and Windows processes, with LyreBird added;
  - it waits and names the app, offering a remembered "proceed while <app> is loaded (unproven)" that every incident note records (G7);
  - it is in place before the first real render, and M0 builds it.

  The approved LyreBird patch is described honestly: it makes the apps take turns, but doesn't make residency safe. §19.6 drops "can't crash each other", §17 gains a row for other apps' resident models, and §19.12 asks whether the patch should also unload LyreBird before it hands over the lease; its default is to share the lease only, as you approved. §19.13 asks about "proceed (unproven)".
- **Sources.** gpu-architecture:F02 (partly; blocker → major); m0-build:F12 (partly; major); sequencing-scope:F12 (partly; major; guard and patch part).

#### Major · Tier 2 probe: honest bounds, real pairs, monitored switch-on
- **Issue.**
  - 500 clean alternations still allow about 0.6% failures per alternation (the rule of three), against thousands of alternations per book.
  - Missing cases: teardown beside a resident process, the real environment pairs, and a soak run.
  - "Repeated runs" was undefined.
  - M0 has only the parity environment, yet v0.2 ran the probe there and switched Tier 2 on in M5.
- **v0.3.** Rule 2:
  - the probe has cases (a)–(d), including teardown and a soak of 3 hours or more;
  - a pass is zero incidents over at least 3 runs and about 3,000 alternations, which can build up across sessions. Even that only bounds failures below about 1 in 1,000, at 95% confidence, and the plan says so;
  - it runs per pair once two real host environments exist, in the engines milestone (G5);
  - a pair is switched on in monitored mode, and drops back to Tier 1 at its first incident;
  - after that, Settings shows one "Keep models loaded between jobs" toggle.
- **Sources.** gpu-architecture:F14 (partly; major); m0-build:F14 (unverified, minor; checked against PLAN.md:916 and :993: M0 has only the parity environment); traceability:F04 (the M0/M5 mismatch); sequencing-scope:F12 (per-pair switch-on, "repeated runs").

#### Major · Keep the takes that matter safe; C: is the real disk limit
- **Issue.**
  - Every take, including circled, approved and paid ones, lived only in the WSL virtual disk, and only the database was backed up.
  - The purge didn't spare takes that a master's manifest references, and restores weren't reconciled.
  - "718 GB free in WSL" is room inside `ext4.vhdx`, a file on C: that grows but doesn't shrink by itself.

  Masters survive on Windows; the take layer and paid takes didn't.
- **v0.3.** §5.3:
  - the ext4 working set stays, for small-file speed (G8);
  - circled, approved and paid takes are mirrored to `Library\Projects\<book>\takes\` in the background;
  - every database commit is flushed to disk;
  - backups also run on chapter approval and before migrations;
  - files are reconciled at start-up and after a restore;
  - the purge spares manifest-referenced, Lab and pilot takes (the benchmark archive), waits for an age floor, and keeps each purged take's row and recipe;
  - disk checks use C:'s free space, and reclaiming space is a step you run.

  §5.4 is corrected. A read-only check found `ext4.vhdx` (315 GB) on C:, with 557 GB free at 16:45 on 2026-12-08, after the downloads. The fact-check's 577 GB wasn't reproduced, and another read-only check that day found about 519 GB: the figure moves, which is why disk checks read it live. Weights are now measured at 59.8 GB. The reviewer's total of about 100 GB with the environments is unverified: §5 doesn't cite it, and §17 gives it as an estimate.
- **Sources.** gpu-architecture:F10 (partly; major); fact-check:F10 (unverified, minor; checked read-only); lab-rigor:F08 (purge part); gpu-architecture:F11 (durability part; main item in 3.4).

#### Major · Schema v1 carries full provenance from day one
- **Issue.** The only schema draft, in the reuse note, lacks parts the plan needs:
  - rule-6 provenance on takes: model revision, environment lock, host version, device, precision, passes and the generative flag;
  - an incidents table;
  - the plan's "block" level.

  Provenance can't be back-filled once real takes exist.
- **v0.3.** §5.2 item 1 says schema v1 records each take's full provenance from day one, and §15 makes it an M0 item, with voices stored as a source, a rights record and per-engine records (3.3). The columns, the incidents table, the block decision, root-relative paths and later migrations go to `SPEC.md`. The library path is now decided (D4).
- **Sources.** m0-build:F10 (partly; major).

#### Minor findings
- **Switch costs** (gpu-architecture:F06; partly, major → minor). Rule 2 announces engine switches, idle reloads and ZONOS3's first compile on the button, with three choices (Now / After this chapter / Queue), and keeps a minimum residency. Lease waits are logged, and long ones raise a notice. There is no ticket protocol: the long-call figures were maximum audio per call, not call time. The same switch cost shows on previews that need another host (§9.5) and on GPU clean-up passes (§11). Also ux-simplicity:F12 (announced waits; one residency toggle) and traceability:F04 (switch time).
- **RAM loading peak** (gpu-architecture:F08; partly, major → minor). Rule 3 budgets each host's loading peak, and expendable helpers mark themselves first in line for the OOM killer. ZONOS3 compiles once, with capped jobs. §17's RAM row matches. `VmHWM`, the `oom_score_adj` values and mmap loading go to `SPEC.md`.
- **VRAM pressure and silent spill** (gpu-architecture:F09; partly, major → minor). Admission was already predictive. The free-VRAM check is now stated as device-wide and read cheaply in WSL. Incident notes tag "memory pressure", a possible spill is flagged from the real-time factor, and §5.4 lists the driver's sysmem-fallback setting as not yet recorded.
- **Observability** (gpu-architecture:F12; partly, major → minor). The kernel log is streamed from start-up, and a 60-minute rolling record goes with every incident note. Rule 6 adds lease logs, tray notifications, a version check that asks you to re-run the smoke tests, and incident counts per engine for the Lab. The verifier found `kernel.dmesg_restrict=0` on 2026-12-08, so the kernel log is readable now.
- **Worker protocol v1** (m0-build:F07; partly, major → minor). §5.2 notes that LyreBird's messages assume music, so `SPEC.md` defines protocol v1. The CUDA-context self-check runs in each engine environment (T1), not in the torch-free control venv (m0-build:F09, test-tier part).
- **Reuse-note errata** (m0-build:F13; partly, major → minor). §5.2 cites LyreBird as `c:\repos\MusicPrompter` at `b9f631f`, and `SPEC.md` carries an errata appendix; the plan wins where they differ. `c:\repos\LyreBird` doesn't exist (checked). The stale path is in LyreBird's own docs and in the "LyreBird scope" entry of Claude's memory index, not in the reuse note; that entry needs correcting by whoever maintains it.
- **Crash cause and machine baseline** (fact-check:F15; unverified, minor; checked against the plan and `lyrebird-reuse.md:286`, where a TDR is an unverified hypothesis). "The fault is inside WSL's GPU paravirtualisation" went beyond the evidence; the plan itself records a single-process failure and one at 31.8 of 32 GB. v0.3 says "the cause is unknown" and keeps capturing evidence on both the Linux and Windows sides. The raw 2026-12-04 outputs were never saved, so M0 re-runs the read-only checks, adding the driver's sysmem-fallback setting and the VHDX location, and saves them as a dated research note cited from §5.4. §3 re-checks ports at every start.

**Parts of other findings, touched lightly here.**
- m0-build:F11 (confirmed; major): §5.2's auth carry-over keeps the Host/Origin checks in dev mode. The main item is in 3.7.
- m0-build:F03 (partly; major): §5.1's parity host line now reads "English `t3_cfg`; §7". The main item is in 3.3.

### 3.3 §7–§8: voice engines; Cast (voices)

Nine findings were primary here (3 major and 6 minor after verification; three of the minor ones unverified and checked here), and the §7–§8 parts of 16 others were applied.

**What changes the picture since the review.**
- **D3 (start fresh)** overtakes the Serially import, and parity is checked on a new reference clip.
- **D8 (ask first)** means every smoke test and probe runs in a GPU window you approve. Everything else is built and tested against fake workers.
- **D7** keeps the engine API open to a later outside client. Each engine's manifest and `ParamSpec` are part of that versioned API, so ChapterStream would see the same controls.
- **The 2026-12-08 downloads** pin every local engine's weights in `setup/models.lock.json`, and workers load them offline at the pinned commit. Chatterbox V3's code is pinned at GitHub master `ab55923` (2026-11-04); its loader reads `t3_mtl23ls_v3` with `ve.pt`, `s3gen.pt` and the tokenizer files.

**Conflicts decided here.**

| # | Conflict | Decision | Why |
|---|---|---|---|
| E1 | A badge for every engine with one graduation test (traceability:F10) vs a tag only for new local engines (ux-simplicity:F12) | Every engine except parity starts "Not yet piloted", cloud engines included. Passing a §13.5 pilot clears it, whenever that runs, and it never blocks delivery | Honest (rule 2). Never blocking takes away the cost of including cloud engines |
| E2 | Drop Multilingual V2 from parity, or label it experimental (m0-build:F03) | Drop it, and ask you to confirm | Simplest; it truncates speech (rule 3). V3 covers multilingual work |
| E3 | Parity accepted on imported Serially voices, as an M1 exit (traceability:F03, traceability:F10, sequencing-scope:F03) vs D3 | A golden set on a new reference clip in M0. An ABX ear check against Serially is optional, among M5's "More tests" | D3 removed the imported voices; M1 stays smaller |
| E4 | "Preview on every engine" as a wizard step (ux-simplicity:F08) vs load times and paid calls | An optional button with estimates; local engines only unless you ask | Tier 1 loads take 62–112 s each; rule 7 |
| E5 | Chirp 3 HD's determinism checked in M2 (fact-check:F08) vs by the kit's probe (lab-rigor:F10) | One kit probe, run with a cost estimate and your approval. No auto-retry until then | One mechanism, and it errs on the side of spending nothing |
| E6 | Rename the licence classes (ux-simplicity:F12) vs class names used in §13.6 and §17 | Keep the class names, and show plain labels in the UI (A6) | No churn across sections |

#### Major · Parity is defined at the model call
- **Issue.** "Same text, voice and seed should sound like Serially" couldn't be checked. VoxPop may not call ChapterStream, Serially's finished audio is post-processed, and after D3 no Serially voices exist in VoxPop. The patch list also missed three server settings that change the output: TF32, `min_p` 0.08 / `top_p` 0.92, and seeding just before `generate`. Multilingual V2 truncates real speech under chatterbox-tts 0.1.7.
- **v0.3.** §7 defines parity as the same model call as ChapterStream's server. It copies the environment, the five server patches and those settings, and keeps raw output, with no peak normalisation. `SPEC.md` lists the exact set.
  - Parity is English `t3_cfg` only (E2), and §19.15 asks you to confirm dropping Multilingual V2. §5.1's host line matches.
  - An M0 golden set on a new reference clip is the regression baseline. It is compared by tolerance (duration, WER, speaker similarity), never by audio hash, because GPU output isn't bit-exact.
  - An optional ABX ear check against lines you render in Serially yourself (E3).
  - The frozen parity engine is the Lab's fixed anchor (3.6).
- **Sources.** m0-build:F03 (partly; major). The verifier corrected the V2 mechanism to stock 0.1.7's two-token repetition rule, which fires with or without the attention patch, and swapped hashes for tolerances. Also traceability:F10, parity part (unverified; the claim holds against PLAN.md:395 and the narration audit), and sequencing-scope:F03, parity part.

#### Major · The engine kit measures what the retry rules and the Lab assume
- **Issue.** The smoke test only checked for finite, non-empty audio. But §9.5's retries and §13.4's seed lists assume seeds that work, and Qwen3-TTS has no seed argument. Google was assumed deterministic. §9.4 bounded Qwen and VoxCPM2 "per measurement" without a procedure. Only ZONOS3 had a pattern for engines that ship as servers.
- **v0.3.** Three changes to the kit (§7):
  - A **determinism probe** classes each engine. The class goes in its capability manifest, and retries and seed lists follow it.
  - A **safe-length probe** sets the §9.4 limit, provisionally until the long-form pilot confirms it.
  - One **supervised-server template**, generalised from ZONOS3 and run under the lease (§6 Rule 7). Served engines report per-request time, and device-wide VRAM measured alone, with pre-allocated memory flagged.

  On paid engines the probes are paid calls, so they need a cost estimate and your approval. The Seed column now says what each engine documents, and the probe decides. `SPEC.md` gets the procedures and the per-take seed schedule. The consumers follow: §9.4's lengths and §9.5's retry limits (3.4), and §13.4's seed lists and §13.2's server measurements (3.6). Health checks never do GPU work.
- **Sources.** lab-rigor:F10 (partly; major). The out-of-process point was overstated, because the pattern existed for ZONOS3. The verifier added the provisional safe length and approval for Google's probe. Also gpu-architecture:F04 (§7 part).

#### Major · A voice is who it sounds like, and moves between engines
- **Issue.** "A voice is an engine, a source and settings" tied each voice to one engine. Using one narrator on several engines, or moving a book to the engine the Lab picked, meant rebuilding the voice by hand to each engine's reference rules.
- **v0.3.** §8 redefines a voice as a source, a rights record and optional per-engine tweaks.
  - Clones and locked designs move between engines: VoxPop derives each engine's reference from the clips. Presets and cloud voices stay with their engine.
  - The source picks Qwen's variant: Base for clones and locked designs, VoiceDesign only while designing, CustomVoice for its preset speakers. Chatterbox parity and V3 count as separate engines, with parameters mapped explicitly.
  - Tweaks and NQ calibration are kept per voice and engine, and the voice card shows readiness per engine (§4.2 shows the engines each voice is available on).
  - Moving a book's narrator to another engine re-stales its segments and repeats the 15-minute checkpoint.
  - "Hear on other engines" is optional, with a load-time estimate. Cloud engines join only when you ask, after a cost estimate, and cloud clones are made only on request (E4).
  - A Lab candidate is a voice on an engine, and the Lab's Production condition uses the reference each engine derives from the voice (§13.1, §13.4).

  This is an M0 schema decision. The derivation rules go to `SPEC.md`.
- **Sources.** ux-simplicity:F02 (partly; major). All four of the verifier's corrections are applied: the variant choice is Qwen's only, calibration is per voice and engine, segments are re-staled, and "Hear on other engines" shows estimates first.

#### Minor findings
- **Default engine and an honest tag** (traceability:F10; unverified, minor; holds against PLAN.md:367, :987 and §3).
  - No default narrator engine was named, and the "experimental" badge lifted only on the M5 pilot of "the strongest two", so most engines would have kept it for good.
  - §7 names Chatterbox parity as the default for new projects. Nothing changes it automatically; the benchmark informs your choice (§19.20 asks you to confirm).
  - The badge becomes a per-engine "Not yet piloted" tag, shown where a narrator is chosen (E1, A7). It clears when the engine passes a §13.5 pilot, which any engine can take at any time (3.6), and it never blocks delivery. Parity starts without it.
  - The splitter correction is §9.4's (P9). Also ux-simplicity:F12 and lab-rigor:F02, tag parts.
- **The parity clone procedure** (m0-build:F04; partly, major → minor). "Cloned from ChapterStream's working one" didn't say how. §7 now says the environment is re-homed as LyreBird's `setup-env.sh` does, and is never rebuilt or installed into. The procedure, the sha256-manifest lock, `KMP_DUPLICATE_LIB_OK` and `from_local` loading go to `SPEC.md`.
- **One "New voice" flow, with no consent paperwork for your own voice** (ux-simplicity:F08; partly, major → minor).
  - "Your own" voice was grouped with "signed consent", so your own clone couldn't be delivered until you filed consent for yourself.
  - §8 has one flow: record or upload; the clip gate on the *raw* clips, with plain-words re-record prompts; clone-reference clean-up as one toggle, with the chain behind "Adjust"; transcripts from the script or Whisper, checked; then rights, preview and save.
  - Rights default to "your own voice", with a one-tick declaration that counts as consent. Evidence fields appear only for someone else's voice.
  - Guided recording and the clean-up toggle need the recorder and §11's chain, so they land in M3. Until then the flow is upload only. The Booth's one-button "Clean up" is §11's (3.5).
- **The Serially import** (traceability:F03; partly, major → minor; overtaken by D3). §8's import bullet becomes "Starting fresh": the first voices come from clips you upload or record, engine presets and cloud voices. The parameter mapping goes to `SPEC.md` and `docs/engines/`, in case you ever want an import. The §19.3 rewrite and the M1 acceptance check are moot.
- **Cloud rows** (fact-check:F08; unverified, minor; holds against `cloud-tts-and-enhancement.md:28, :35, :41, :47` and `chapterstream-narration-nq-audit.md:37, :507-508`).
  - §7 splits Google into two rows: Chirp 3 HD with the legacy families, and Gemini-TTS.
  - Gemini-TTS has no seed, is prompt-driven and takes 4,000 + 4,000 bytes and about 655 s of audio, so it is treated as non-deterministic, with capped paid retries like ElevenLabs'. Its en-GB voices are Preview.
  - Chirp 3 HD counts as deterministic, from ChapterStream's experience, until the paid determinism probe confirms it (E5). It is never auto-retried while it counts as deterministic. No note documents Google as deterministic, so §9.5 gives a family the probe finds non-deterministic ElevenLabs' cap, and §10 item 8 takes determinism only from the measured manifest.
  - The ElevenLabs cost per finished hour is labelled an estimate, and budgets use your plan's real rate (§19.5). "Serially parity" becomes "Serially's choice".
- **Long-form WER figures** (fact-check:F14 and lab-rigor:F15 part (c); both unverified, minor; hold against `tts-evaluation.md:27-31` and :275, c2). §7's Qwen figure now reads "0.6B, worst of 10 seeds, single prompts; 1.7B not measured". VoxCPM2's row gains its worst case, 35% WER (mean 18%) at 1,300 words or more. Both are labelled single-prompt degradation, which VoxPop's segmentation avoids (lab-rigor:F06). §17's long-form row carries the same qualifiers (3.7).

**Parts of other findings applied here.**
- gpu-architecture:F04 (partly; major): the ZONOS3 row points to §6's server lifecycle; the kit's server template runs under the lease; health checks never do GPU work.
- audiobook-pro:F06 (partly; major): parity keeps raw output, with no peak normalisation. Narrator drift becomes a per-segment NQ Review trigger, against the reference and the chapter's running median (§8; main item in 3.4).
- audiobook-pro:F09 and lab-rigor:F09 (partly; major): cloud models can't be pinned, so every cloud take records model ID, voice ID, date and request IDs. A drift canary runs only with your approval, and the frozen parity engine is the Lab's anchor.
- m0-build:F05 (partly; major): the kit's pinned lock and `setup/models.lock.json` entry (3.1).
- audiobook-pro:F15, part (b) (unverified; holds against `distribution-policy.md:55-56` and :163-165): the rights record gains presentation (male, female, unspecified) and "based on a real person" (§8). They feed the store labels (3.4).
- ux-simplicity:F06 (partly; minor): cloning your own voice warns that its books are AI narration, so not Audible or INaudio. In a book meant for sale, evaluation-only and no-consent voices are greyed out, with a "test render only" override.
- ux-simplicity:F12 (partly; minor): plain licence labels (E6). The class covers the model's licence only; where a book may be sold is checked separately (§8, §9.10).
- ux-simplicity:F03 (partly; minor): engine health checks do no GPU work, so the first-run checks are safe; "Starting fresh" says where the first voices come from.
- sequencing-scope:F04 (partly; minor): every clip keeps a Whisper-checked transcript, so Qwen Base can use any clone.
- m0-build:F07 (partly; minor): `ParamSpec`'s bool and choice types and per-engine seed range go to `SPEC.md`.
- traceability:F02 (partly; minor): the Read Aloud note leaves §7, because it isn't an engine. §16, the port ledger and §19.16 drop it from v1, subject to your sign-off (3.7).
- Not applied here, because they belong to §15: sequencing-scope:F01 (M0 engine spikes; 3.8) and sequencing-scope:F15 (scheduling drift tracking; the per-segment trigger needs ECAPA outside the Lab, and lands in M2).

### 3.4 §9: audiobook production

Twenty-three findings were primary here. After verification 10 are major and 13 minor: one blocker came down to major, and seven majors came down to minor. With the §9 parts of other findings, they make 9 major and 8 minor items below. §9 grows from 196 to about 340 lines, so implementation detail goes to `SPEC.md`, and the plan keeps requirements and reasons.

- **Your decisions applied here.** D2: every channel, with your own narration for Audible as a priority path. D9: the lab-only scorers never gate a book. D3 needs no change in §9.
- **Questions this part raises:** proof-listening before approval (§19.19); channel scope beyond D2's list: Storytel, libraries, and INaudio for your narration (§19.21); line lists (§19.23).

**Conflicts decided here.**

| # | Conflict | Decision | Why |
|---|---|---|---|
| P1 | One head length for every channel (fact-check:F06) vs per-profile head and tail (audiobook-pro:F03) | One length: about 1 s of head and 2–3 s of tail. A profile sets only what fills them (the bed, or silence for Author's Republic and Google), plus size cap, names and format. Each package is still encoded once from the master | About 1 s satisfies ACX, Author's Republic and Spotify (`distribution-policy.md:172`). Rule 5 holds |
| P2 | Proof-listening required (audiobook-pro:F01) vs an optional "Full listen" mode (ux-simplicity:F10) | Required by default, with an explicit waiver. One-key verdicts keep it quick | Rules 2 and 3. It costs your time, so §19.19 asks you |
| P3 | Re-render a pickup's neighbours (v0.2) vs the flagged line only (ux-simplicity:F10) | TTS re-takes only the flagged segment, and neighbours are an option. The neighbour rule stays for pickups you record | TTS segments are separate calls. This protects circled takes and paid spend |
| P4 | Optional reason chips (ux-simplicity:F10) vs a required note (v0.2) | A flagged line needs one reason chip | Keeps the audit trail and M1's calibration labels |
| P5 | Lock the whole recipe (audiobook-pro:F09) vs fixing pronunciations mid-book | Lock voices, engine, settings and chain. Version the lexicon and normaliser, and propagate changes | Consistency without blocking fixes |
| P6 | A decision on every proper noun (audiobook-pro:F04) vs simplicity | Candidate terms only, with bulk confirm and "render anyway" | QC where it matters, with little friction |
| P7 | Four professional modes (audiobook-pro:F08) vs plain choices (ux-simplicity:F14) | Four modes with plain names | Credits and labels need the distinction; plain words keep it simple |
| P8 | Normalise every gap (audiobook-pro:F07) vs "clues, not orders" | Clamp only sentence, paragraph, dialogue-turn and scene gaps, measured from silences (lab-rigor:F14) | Lengthening comma gaps sounds mechanical, and Whisper's word timings were up to 0.83 s off on numbers |
| P9 | A Serially-compatible splitter option (traceability:F10) vs simplicity | No option. §9.4 says the splitter differs from Serially's, and parity is per model call | No owner ask needs whole-chapter Serially output |

#### Major · Proof-listening is a recorded gate; TTS pickups re-take only the flagged line
- **Issue.** A chapter could be approved unheard: approval needed only "no unresolved flags" (PLAN.md:538), and Whisper checks words, not performance. An NQ "Pass" never reached a listener. TTS pickups re-rendered the sentences either side. That is the Audible Studios rule for re-recording a human narrator (`production-spec.md:144`); for TTS it only adds cost and can replace circled takes.
- **v0.3 (§9.5, §9.7, §10).**
  - Review plays straight through and logs what you heard.
  - Approval needs a full QC listen (for your own narration, a full Edit pass too), or a waiver printed as "not proof-listened" (P2).
  - One-key verdicts: lines you hear with no flag need no key. Enter accepts a flagged line and needs one reason, which doubles as a calibration label (P4), and X marks an issue at the playhead, with a category (A2, A3). The flag list is the QC sheet.
  - TTS fixes re-take only the flagged segment, with "re-take with neighbours" as an option; changed neighbours are marked "listen again". Recorded pickups keep the neighbour rule, in a teleprompter overlay (P3).
  - A fix stays open until it has been heard in context, and the proof time shows beside the ETA.
  - §10 item 1 says a pass means only that NQ found nothing, and the chapter is still proof-listened.
  - Coverage of at least 98% at up to 1.25× speed goes to `SPEC.md` as the default.
- **Sources.** audiobook-pro:F01 (partly; blocker → major); ux-simplicity:F10 (partly; major).

#### Major · A chapter proof after mastering, and checks on what ships
- **Issue.** Excisions, seams, fills, mastering and bandwidth extension all change audio after take-level NQ, and nothing re-checked the words; an excision once deleted "eight" (`chapterstream-soundbooth-post-audit.md:432-433`). Bandwidth extension is generative, but only the rescue models had an ASR check. Pre-delivery QA was technical only, M1's Done-when relied on it, and there was no book-level summary.
- **v0.3 (§9.8, §9.9, §11).**
  - The NQ judge transcribes each master and aligns it to the expected text. A missing, repeated or out-of-order segment, or a word lost at a splice, blocks delivery. Other differences are flagged at their timecode.
  - The match rate starts at 97% or more and is calibrated in M1. A proof that didn't run shows "not run".
  - The timing map and sync files come from this alignment.
  - Every generative pass is re-checked against its text: NQ re-runs on every segment it touches, including those touched by bandwidth extension (§11).
  - Deliverables are checked against their masters, not by a second ASR pass, along with file list and order, mid-file silences, edge clicks and the cover.
  - One QC summary per delivery. Each file's offset from its master is kept, so store notes map back to lines.
  - Header recognition and a SHA-256 manifest are optional `SPEC.md` items. M1's exit includes the chapter proof (3.8).
- **Sources.** traceability:F08 (partly; major; its claim that pickups aren't re-checked is refuted, PLAN.md:536); audiobook-pro:F05 (partly; major → minor).

#### Major · Room-tone bed, mastering order and noise-floor measurement
- **Issue.** Digital silence was offered as the TTS bed. That makes the on/off background the plan forbids, and ACX says audio should never drop to absolute zero (`production-spec.md:191`). The bed's place in the chain was unstated, LUFS loudnorm levelled against RMS targets, and the ported noise-floor check passes a missing value.
- **v0.3 (§9.8).**
  - TTS gets one constant bed under the whole chapter, speech included, well below −60 dB, and never digital silence. Your narration is filled with the same session's room tone.
  - At casting, a voice too noisy for the bed is flagged; the bed is never raised to hide it.
  - Order: level-matched assembly and high-pass, static gain to about −20 dB RMS (compression only if needed), the bed, then a true-peak limiter. A missed target changes the speech gain. Loudnorm no longer levels, and denoise never runs on assembled TTS.
  - The noise floor is computed from the decoded samples between the first and last word. "Not measurable" is never a pass.
  - Levels and the astats caveat go to `SPEC.md`.
- **Sources.** audiobook-pro:F02 (partly; major); fact-check:F13 (unverified, minor; checked: holds, `production-spec.md:124, 191` and `chapterstream-soundbooth-post-audit.md:183-184`).

#### Major · Level-match segments, and flag voice drift per segment
- **Issue.** Segments weren't level-matched before assembly, so speech level could jump between sentences. Speaker similarity was tracked only per chapter and played no part in the gate or in choosing the best take, so a take with every word right but a drifted voice could pass, and even be circled.
- **v0.3 (§8, §9.6–§9.9, §10).**
  - Each segment is gain-matched to its voice's book level, with offsets for whispered or shouted lines. A large correction is flagged.
  - §10 item 10: per-segment ECAPA similarity (to the voice's reference and to the chapter's running median) and median-pitch offset become Review triggers, calibrated with the other NQ triggers. Pace reuses the duration band. §8 states the narrator-drift trigger, and chapter-level drift stays a Lab metric.
  - §10 item 2 ranks takes by: not derailed, then confirmed word errors, then consistency, then score.
  - Review shows voice-match, level and pace strips, and the QC summary shows the spread across the book.
  - The tolerances (±1 LU, a ±6 dB cap, segments under about 3 s measured with their neighbours) go to `SPEC.md`. The triggers need ECAPA outside the Lab, in the `nq` worker, and land in M2.
- **Sources.** audiobook-pro:F06 (partly; major; its pace point is overstated, since a duration z-score already exists).

#### Major · Pause classes for dialogue: clamp gaps, don't normalise them
- **Issue.** Every change of speaker starts a paragraph, so quick dialogue got the 0.9–1.4 s paragraph pause. Sentence packing left most sentence pauses to the engine, and pace was judged against a fixed band.
- **v0.3 (§9.4, §9.8).**
  - New classes: dialogue turn, narration to dialogue, and a change of voice inside a sentence.
  - Only sentence, paragraph, dialogue-turn and scene gaps are clamped (P8). Gaps are measured from the audio's silences, using alignment only to assign each silence to its boundary. Comma gaps are never lengthened, and edits inside a segment wait for a Lab A/B.
  - A quote and its tag stay in one segment when they fit, unless the voice changes or the Lab shows quotes destabilise the engine.
  - Pace is flagged against the book's own median, with 140–175 wpm as advice only.
- **Sources.** audiobook-pro:F07 (partly; major; its claim that quotes are split from their tags is refuted, PLAN.md:178, :486-487). Also lab-rigor:F14, §9 part (unverified; the 0.83 s error is for number words, `chapterstream-narration-nq-audit.md:464`, but word ends are still too coarse for comma pauses).

#### Major · Research pronunciation before the full render
- **Issue.** NQ can't hear pronunciation: a name read as spelt is still transcribed with the right spelling, and the second opinions compare spellings too. Heteronyms and US/UK variants look the same in writing, and the ported acronym expander turns "Henry VIII" into "V.I.I.I.", which NQ then passes.
- **v0.3 (§9.2, §9.5, §9.7, §10).**
  - A pronunciation gate on candidate terms before the full render (P6): scan suggestions, unknown capitalised words, Roman numerals and uncertain heteronyms, with bulk confirm, and "render anyway" noted on the QA report.
  - Roman-numeral rules run before acronym expansion, and British forms join the global lexicon.
  - The heteronym pass is on by default.
  - A concordance in Review, and the pronunciation sheet at the 15-minute checkpoint.
  - §10 item 4 says what NQ can't hear, and points here and to listening (§9.7). The Lab measures pronunciation with its own blind probe (3.6).
  - Entry statuses and the optional author query sheet go to `SPEC.md`.
- **Sources.** audiobook-pro:F04 (partly; major). Also lab-rigor:F01 (§10 part).

#### Major · Edits say where they apply, from one Script step
- **Issue.** "E: edit the performance text" had no scope, so a name fixed in one line stayed wrong in the next forty, and NQ's leniency on names may not catch them. The LLM prep stages had no shared review screen and no combined cost estimate (rule 7).
- **v0.3 (§9.2, §14).**
  - One "Prepare script" button, with one combined estimate, fills one Suggestions inbox.
  - An edit offers four scopes: this line, this book's lexicon, the global lexicon, or the manuscript as a new revision. Names default to a lexicon scope, and the editor shows how many segments go stale.
  - The rail step is renamed Script (A4), and E is §4.3's key.
- **Sources.** ux-simplicity:F07 (partly; major).

#### Major · Narration modes, character profiles and per-contributor credits
- **Issue.** There was no professional single-narrator mode, and "dual" was defined wrongly as dialogue casting. Credits and the narration record assumed one narrator, but ACX wants every narrator named, and each AI voice needs its own label.
- **v0.3 (§9.3, §9.5, §9.9, §9.10).**
  - Four modes with plain names (P7): One narrator (with character profiles), Two narrators by chapter or viewpoint, Narration and dialogue split, and Full cast.
  - Casting goes per section narrator, then per character. A character's profile sets its default direction.
  - The main characters are auditioned at the checkpoint.
  - Credits and the narration record list every contributor, with each one's share of the runtime.
- **Sources.** audiobook-pro:F08 (partly; major); ux-simplicity:F14 (plain-name part; unverified).

#### Major · A production lock for each book
- **Issue.** Retry step 2 could change Chatterbox's `cfg_weight`, its accent control, mid-paragraph. Nothing enforced a book's recipe, so a pickup months later could sound different, and cloud models change server-side.
- **v0.3 (§7, §9.5).**
  - The 15-minute checkpoint sets the lock: voices and references, engine, model revision, environment, settings and mastering chain. "Break lock" needs a note that the QA report shows.
  - The lexicon and normaliser are versioned and propagated, not locked (P5).
  - Retries vary only the seed and sampling, never `cfg_weight`, exaggeration or rate, and steps 2–3 always go to Review. Limits follow each engine's determinism class.
  - A canary paragraph checks for drift before each later pickup session. On paid engines it confirms the cost first (rule 7).
  - Every cloud take records model ID, voice ID, date and request IDs (§7).
- **Sources.** audiobook-pro:F09 (partly; major; locking the lexicon is refuted).

#### Minor findings
- **Head, tail, peak and file size** (fact-check:F06 and audiobook-pro:F03, both partly, major → minor; traceability:F13, unverified, checked: holds, and repeats fact-check:F06).
  - Issue: the 1.0–1.5 s head exceeded Spotify's recommended 0.5–1 s; QA set no minimums; and "sample peak ≤ −3.5 dBFS" measured on the decoded MP3 would fail files that pass ACX's −3 dB. Size caps, a rule for splitting long chapters and Google's bit depth were missing.
  - v0.3: a head of about 1 s and a tail of 2–3 s, with QA minimums and maximums; on Spotify a head over 1 s only warns. The limiter sits at −3.5 dBFS on the master, and the decoded file passes at −3 dB, with any overshoot reported. Size caps are per profile, long chapters split with a spoken "Chapter X, continued", and Google gets 16-bit FLAC.
  - Per-profile head lengths are not adopted (P1).
- **Render queue: paid re-sends and stale completions** (gpu-architecture:F11; partly, major → minor).
  - Issue: "nothing lost or duplicated" couldn't hold. Under `synchronous=NORMAL` committed rows can roll back, billed items are re-sent after a restart, and a take of edited text can complete.
  - v0.3 rewords §9.5: no circled or approved work is lost; local items may re-render; paid items are never re-sent without your OK. Every paid send counts as it goes out. After a crash, paid items wait in "check before re-sending" (ElevenLabs' history is checked first). Takes of changed text are kept as stale.
  - `synchronous=FULL` and compare-and-set completion go to `SPEC.md`.
- **A title record and Book details** (audiobook-pro:F12 and ux-simplicity:F11; both partly, major → minor).
  - Issue: there was no ISBN or store-ID field, no ℗, no MP3 tags and no abridged flag, and the publisher, copyright and ISBN were collected nowhere before Deliver.
  - v0.3: a title record ("Book details"), prefilled from the DOCX or EPUB metadata and the copyright page, and confirmed at New project. The opening and closing credits are chapters from the start, so they are performed, checked and reviewed with the book. Tags, file names, tables of contents and upload sheets come from the record; the closing credit carries ℗; skips beyond the conventions raise an "abridged" warning; chapter titles match their spoken headers.
- **Eligibility from the start** (ux-simplicity:F06; partly, major → minor).
  - Issue: nothing tied a book's choices to where it would be sold until Deliver.
  - v0.3: New project asks where you'll sell it, defaulting to D2's channels. The Cast step and the checkpoint show a one-line result. Choices warn on the spot: evaluation-only and no-consent voices are greyed out in books meant for sale (§8); a clone of your own voice is AI narration; and in a book you narrate for Audible, generative passes, TTS pickups and re-renders are locked, with the reason (§11). Deliver keeps the final check.
- **Labels for direct sales, voice types and replicas** (audiobook-pro:F15; unverified, minor; checked: holds, `distribution-policy.md:55, 65, 168, 170` and `production-spec.md:195`).
  - Issue: a direct edition could go out unlabelled, the narrator subtypes had nowhere to come from, and the ONIX detail for replicas was missing.
  - v0.3: direct editions default to the APA wording, and removing it is logged. Replicas carry ONIX code 08 with the person's real name. §8's presentation and "based on a real person" fields feed the Google, Kobo and ONIX subtypes. Whether the EU AI Act's Article 50 reaches AI narration is the note's own open question, so §9.10 says "may cover it".
- **Back matter and adaptations** (audiobook-pro:F13; unverified, minor; checked: holds, because the cited convention covers front matter only, `production-spec.md:105`).
  - Issue: back matter and print-only content had no rules, and audio-edition changes were untracked.
  - v0.3: back-matter and footnote defaults, changeable per item because they are conventions rather than sourced rules. Adaptations (replace, insert or skip a span, with a reason and an author-approved status) are tracked, NQ checks against the adapted text, and the QC summary lists them. An optional companion PDF.
- **Retail sample and Apple's preview start** (audiobook-pro:F14; unverified, minor; checked: holds).
  - Issue: the sample had rules but no mechanism. Apple's 90 s is where its preview starts by default (`distribution-policy.md:162`); the plan never stated it, so it was silent rather than wrong.
  - v0.3: Deliver proposes a sample for your approval, with an advisory screen and full file QA. The Apple track sets its preview start at chapter 1's narration and has credit chapters.
- **Line lists, as LyreBird does them** (traceability:F11; unverified, minor; checked: holds, PLAN.md:147, :443-446 and `lyrebird-reuse.md:67, 69`). **Not applied to §9.**
  - Issue: VoxPop had no line-list workflow, although `STATUS.md` calls it a "LyreBird for TTS".
  - A list of game or prompt lines is not audiobook production, so v0.3 doesn't add one to §9. §19.23 asks you instead, defaulting to a "Line list" project kind in the scripts milestone, and §15 lists it in M7.

**Parts of other findings applied in §9.**
- Your own narration (§9.6, §9.7): alignment to the manuscript, the human-narration NQ profile, repeated-read detection, plosives and consistency between sessions in the Edit pass, region edits, and same-session room tone (main item in 3.5).
- The distribution table (§9.10): see "Qualified sales routes" (3.1). INaudio is blocked for AI and clone narration, with a profile for your own narration; Storytel gets its replica label; each store's wording is dated and editable.
- Always mastered (§9.8): re-mastered on the CPU lane after render passes and review changes, with settings in the Sound panel; approval freezes the master; pre-delivery QA runs in Deliver (3.1).
- The engine kit (§9.4, §9.5): safe lengths come from the kit's probe, provisional until a long-form run confirms them, and retries follow each engine's determinism class (3.3).
- Smaller points: previews that need another engine host show the switch cost (3.2); direction notes are engine-neutral and rendered by each engine's adapter (lab-rigor:F05); §9.4 says the splitter isn't Serially's, so parity is per model call (traceability:F10, P9); the anchor accuracy bar (p95 ≤ 0.5 s) goes to `SPEC.md` and M1 (traceability:F05; 3.7).

### 3.5 §10–§12: NQ in detail; your voice (Booth); post

Seven findings were primary here (4 major and 3 minor after verification), and 19 others touched these sections.

**Your decisions and new facts applied here.**
- **D2** makes your own narration a priority, so §11 becomes a full path to Audible, not a toolbox.
- **D9** allows the non-commercial scorers in the Lab only. §10 opens by saying NQ is production QC, so it uses permissively licensed models only, and the lab-only scorers never feed a verdict.
- **D3:** nothing here imports Serially voices, and §12.1's show defaults are VoxPop's own.
- **Weights:** §10 names the pinned judge weights in `setup/models.lock.json`: faster-whisper large-v3, with large-v3-turbo as a faster candidate. Parakeet and the enhancement models are not in the lock file yet.

**Conflicts decided here.** The script and podcast rail keeps Review (A5).

| # | Conflict | Decision | Why |
|---|---|---|---|
| N1 | Serially's −14 LUFS as the podcast default (traceability:F01) vs the plan's Apple −16 LUFS | Apple −16 stays the default, −14 becomes a preset, and §19.22 asks you | The verifier showed −14 is Serially's streaming/YouTube target, which is wrong for Apple |
| N2 | Quiet room pauses only GPU work (ux-simplicity:F09's fix) vs heavy CPU work too | It also pauses heavy CPU work | CPU NQ may be the loud lane |
| N3 | A per-voice change to NQ's low-confidence penalty "lowers no threshold" (lab-rigor:F07) vs rule 3 | Allowed only with evidence and your approval | It does relax a threshold for that voice |
| N4 | Every own-voice tool now vs simplicity (audiobook-pro:F10) | The essentials are in. The extras are listed as "later", and automatic EQ matching of pickups waits for an A/B | Scope; the extras haven't proved useful yet |
| N5 | Which models the ACX clean-up preset may use (fact-check:F12) | DSP and DeepFilterNet3, with MossFormer2 SE for heavy noise. Demucs and RoFormer stay out until their licences clear | MossFormer2 SE is Apache-2.0 and clean-up only |

#### Major · Your own narration: a full path to Audible
- **Issue.** §1 said §11's tools were "built for that path too" (PLAN.md:55-56), but they weren't:
  - nothing aligned a recorded chapter to the manuscript or checked your words, and nothing caught outtakes or re-reads, which ACX lists among its rejection causes;
  - each take got its own processing chain;
  - room tone was one 10 s capture;
  - there were no manual edit tools, though mouth clicks "stay manual edits" (`cloud-tts-and-enhancement.md:91-92`);
  - the rail's "Render" step assumed TTS.
- **v0.3.**
  - §1 and §4 state the requirement, ask "Who narrates?" at New project, and turn Perform into Record (3.1).
  - §11, "Record a chapter": the manuscript scrolls as a teleprompter, and you record continuously with punch-and-roll and at least 5 s of pre-roll. VoxPop aligns the recording, splits it into segment takes and runs NQ on it. Flags go to Review, and the fix is to re-record.
  - Room tone is at least 30 s per session. Measurement picks one clean-up chain per recording setup per book, and every take and pickup inherits it; changing it means reprocessing the book, or a logged exception.
  - Each pickup scrolls on the teleprompter with the sentence before and after. It gets the chain of the take it patches, is level-matched to that session, and is filled with that session's room tone.
  - A non-destructive edit list, used in Review, re-maps timestamps: delete a region or replace it with room tone; reduce a breath; manual de-click and de-plosive; crossfade adjustment.
  - §10 item 11 runs NQ on your recordings with a human-narration profile calibrated on your speech. Word-accuracy rules are unchanged, and TTS thresholds never loosen. Nothing is auto-retried; flags go to Review and the teleprompter's pickup list. Re-reads and outtakes are detected, and the last clean read is kept through an edit list you approve.
  - §9.7: the Edit pass covers plosives and consistency between sessions, and approving a chapter you narrated needs a full Edit pass as well as the QC listen.
  - §11, "Books you narrate for Audible": generative passes, TTS pickups and re-renders are locked, with the reason shown. Clean-up stays adjustable, starting from the ACX preset.
  - Later, only if they prove useful: a session log, a reference read each session, character reference clips and a fluff-marker key (N4).
  - §15 makes this M3, straight after the first book (3.8). Its exit: a recorded test chapter with planted misreads and one re-read sentence has every misread flagged and the outtake removed, then passes after your full Edit and QC passes with clean-up passes only, and is packaged for ACX.
- **Sources.** traceability:F07 (confirmed; major); ux-simplicity:F05 (partly; major); audiobook-pro:F10 (partly; major).

#### Major · Protect the recording
- **Issue.** Three things could spoil a take:
  - rendering carried on while you recorded, so fan noise could come and go in takes and room tone;
  - Chrome's default echo cancellation, noise suppression and auto-gain still reach an AudioWorklet;
  - the amber tally meant "recording or rendering".
- **v0.3.**
  - §11 adds "Quiet room", on by default. Arming the mic pauses GPU work *and* heavy CPU work (CPU NQ, mastering, enhancement) at the next segment boundary, never mid-call, and shows how long until the room is quiet (N2). Disarming resumes the work.
  - Room tone is captured only once the noise floor has settled.
  - Input is raw, and labelled "Raw input".
  - The tally becomes a red ON AIR, lit only while the mic is live. Rendering shows in the status chip (§4.1).
- **Sources.** ux-simplicity:F09 (partly; major; its fix extended to CPU work, as the verifier asked).

#### Major · Serially's show and podcast audio
- **Issue.** You asked for all of Serially's podcast audio. v0.2 ported only file beds and SFX, new ducking, a −16 LUFS master and the script format, and never said the rest was dropped. M6 had no Done-when, and the rail had no Mix step.
- **v0.3.**
  - §1's table: scripts and podcasts are "mixed with beds, effects and stings as Serially does, and mastered to the destination's loudness". The rail adds Mix after Review (A5).
  - New §12.1. A show is a project and an episode is a chapter, with NQ and Review. It ports:
    - show defaults;
    - optional auto-cueing: the scene classifier becomes a Claude/GPT stage (§14) that gives you a cue list to review, with trigger-phrase locating and word realignment. The SFX ban list applies on every path, which fixes ChapterStream's multi-chunk bug;
    - the layered mix;
    - stings, per-segment SFX with trim ranges, padding and a looped underscore, with a segment order you set;
    - assets matched in Serially's order. Its MusicGen and AudioGen fallbacks become "import from LyreBird".
  - Not ported: SOF's room-tone pass. The cue sheet becomes an optional export.
  - §12, Mixing: the project's Mix step is a lanes view with faders and meters; beds, SFX and stings come from local folders, including LyreBird's exports; ducking is on by default; joins use the concat filter; the podcast master carries chapter markers.
  - Podcast loudness becomes a preset per destination: "Apple podcast", the default, at −16 LUFS ±1 with true peak ≤ −1 dBTP; and "Streaming/YouTube (Serially parity)" at −14 LUFS with true peak ≤ −1.5 dBTP (N1).
  - M7 gets a Done-when (3.8).
- **Sources.** traceability:F01 (partly; blocker → major); ux-simplicity:F13 (Mix part; partly, major → minor).

#### Major · Validate NQ per engine before comparing engines
- **Issue.** Yield, retry rate and effective RTF all come from NQ verdicts. NQ is calibrated on Chatterbox alone, and its penalties also catch style: low ASR confidence weighs ×3 and gaps over 0.6 s weigh ×2. So a more British or more expressive engine can look worse, and nothing measured what NQ misses.
- **v0.3.**
  - §10 item 6 validates NQ on each engine before its numbers are compared: your verdicts on every fail, plus a random sample of passes, give NQ's precision and recall on that engine. Yield and effective RTF are reported only where NQ is validated.
  - NQ's parts (confirmed word errors per 1,000 words, and gap counts) are shown beside the score.
  - The low-confidence penalty can change per voice only if recall on real defects is unchanged, and only with your approval (N3).
  - §13.5's pilot reports the defects NQ missed per finished hour and your QC minutes (3.6). M4's per-engine exit includes NQ's precision and recall (3.8).
- **Sources.** lab-rigor:F07 (partly; major).

**Major findings for these sections, merged elsewhere.**
- One NQ judge for every engine (§10's "One judge" block): 3.2.
- Voice consistency per segment (§10 items 2 and 10): 3.4, "Level-match segments, and flag voice drift per segment".
- What NQ can't hear (§10 item 4) and what "Pass" means (item 1): 3.4, the pronunciation and proof-listening items.
- Generative passes get a word check (§11): 3.4, "A chapter proof after mastering".

#### Minor findings
- **ChapterStream's silent Whisper fallback** (gpu-architecture:F15; partly, major → minor). §10 item 7 removes the fallback to the CPU `medium` model, and the path that returns an empty result. An ASR failure is "NQ not run", never shown as passed. An empty transcript where VAD finds speech is uncertain, and is derailed only if both ASRs hear nothing; the finding's "never derailed" was too absolute. Rule 6's wording is §6's (3.2).
- **Post has no home in projects** (ux-simplicity:F13; partly, major → minor). §12 opens with where post settings live: speed, pitch and a tone filter are per-voice settings in Cast, and the pace flag links there; one-off effects are per-line or per-character settings in the Review editor, grouped and collapsed; the Booth keeps quick controls. Review stays in the script and podcast rail; the fix had dropped it (A5).
- **Clean-up wording and model licences** (fact-check:F12; unverified, minor; checked against `distribution-policy.md:43`, `production-spec.md:52, 203` and `cloud-tts-and-enhancement.md:67-71`, and it holds). v0.2 stated "clean-up only, so Audible-eligible" as fact. §11's ACX preset is renamed "Audiobook (ACX)" and now "keeps to VoxPop's clean-up rule (§9.10)", noting that no store defines AI clean-up and that ACX's QA rejects over-processing. It uses DSP and permissive models only (N5). Every pass model gets a licence class, and Demucs and RoFormer stay evaluation-only until their weights' licences are cleared, which becomes an M3 task. §17's licence row adds RoFormer.
- **NQ gate v1 for M1** (sequencing-scope:F03, §10 part; partly, major → minor). §10 item 4 defines gate v1: Whisper alone; every uncertain mismatch goes to Review, never retried and never shown as passed; and the pitch check centres on the voice's pitch history, then the clip's median, until the voice is calibrated. Parakeet's second opinion arrives in M2, batched per chapter in the `nq` worker, and LLM adjudication with the LLM stages (3.8).
- **NQ fixtures** (sequencing-scope:F09, §10 part; partly, major → minor). §10 item 9: the M0 NQ probe and the parity smoke test save transcripts, word rows, audio hashes and your verdicts as the first NQ test fixtures.
- **One recorder** (sequencing-scope:F07, §11 part; partly, major → minor). One recorder serves chapters, pickups, podcasts and Cast's guided recording, so it must land no later than guided recording. §15 puts both in M3 (3.8).
- **Clean up is one button** (ux-simplicity:F08, §11 part). "Clean up" asks what the recording is for, and the chain sits behind "Adjust".
- **GPU passes show their switch cost** (gpu-architecture:F06, §11 part). GPU clean-up passes run under the lease, and say what a host switch costs before they start (§6).
- **Serially's breath gate and static EQ** (traceability:F02, §12 part). They come over as per-voice options, off by default, because a gate breaks §9.8's constant background (port ledger, 3.7).

**Not changed here.**
- traceability:F11 (line lists): a project kind and an open question, owned by §9 (3.4). §12 is unchanged.
- sequencing-scope:F13 (your time): belongs to each milestone in §15 (3.8). §10's calibration text needs no change.

### 3.6 §13: Lab (testing models)

v0.3 rebuilds §13 around two speeds. A light **shoot-out** is the everyday Lab. A **screen**, the **benchmark**, the long-form **pilot** and a pre-declared **scorecard** run only where a result could change production. The section keeps its numbering (13.1–13.6) and adds **13.7 Decisions and records**. It grows from about 1,000 to about 2,600 words; thresholds, statistics and record formats go to `SPEC.md`.

Eighteen findings were primary here (7 major and 11 minor after verification), and the §13 parts of 7 others were applied. The unverified minor findings were checked against the notes, and each says what the check found.

**Your decisions and new facts applied here.**
- **D9:** SQUIM-MOS, NISQA and SpeechJudge-GRM run in a flagged lab-only mode, never in production QC (§13.2). The evidence gives them no edge on audiobook speech, so their scores are descriptive only.
- **D2:** a backlog model's licence class must allow the channels you sell through. Higgs TTS 3 and IndexTTS become evaluation-only for retail until a legal read. Full MUSHRA is kept for clean-up passes on your own recordings.
- **D5 (still open):** paid Lab runs and cloud canaries run only within a budget you've approved (rule 7).
- **D8:** Lab tests use fake engines and fake scorers only. Real-GPU checks are one-off probes in a window you approve.
- **D3:** the frozen parity anchor uses the new reference clip.
- **New fact:** every v1 local engine's weights are pinned in `setup/models.lock.json`, ZONOS3-Mini included (`2921b88`). The system records therefore have a revision for each, and only cloud results stay unpinnable (§13.7).

**Conflicts decided here.**

| # | Conflict | Decision | Why |
|---|---|---|---|
| L1 | ECAPA in the shoot-out (ux-simplicity:F01) vs moving ECAPA to the benchmark milestone (sequencing-scope:F14) | ECAPA stays in the shoot-out; every other scorer moves to the benchmark | A shoot-out compares one voice across engines, so voice match is the number it needs most. ECAPA is Apache-2.0 and runs on the CPU, so Lab v1 gains one small environment. Production NQ also runs it from M2 |
| L2 | One `lab` host (§5.1, :199) vs one environment per scorer (§13.1, :766) | One shared lab environment; a scorer gets its own only where its pins conflict | What the evaluation note recommends (`tts-evaluation.md` §2, step 4); the simplest layout that works |
| L3 | A session consistency screen (lab-rigor:F13) vs "not a gate" (sequencing-scope:F14) | Repeats that disagree count as ties. A session with too many is left out of the ranking. Never a milestone gate | The screen protects the ranking; a gate would block on honest ties |
| L4 | Graduate on first-pass yield (traceability:F10) vs NQ-derived numbers only where validated (lab-rigor:F07) | The pilot passes on quality: over at least two chapters, unresolved flags and the defects NQ missed are no worse than parity's. Yield is reported, not gated | Rule 3, and "the production default never changes on speed alone" |
| L5 | Three UX tiers (ux-simplicity:F01) vs a five-stage funnel (lab-rigor:F02) | Four levels in one table: shoot-out, screen, benchmark, pilot | Keeps the light everyday path and the cheap screen, and drops the other stages |
| L6 | "Use this" sets the new-project default (ux-simplicity:F01) vs a one-seed run being too thin for that (verifier) | **Use this voice** sets one project's narrator, shows the engine's pilot status, and keeps the 15-minute checkpoint. The new-project default changes only through the scorecard, and only you change it | QC accuracy where it counts, simplicity elsewhere |

#### Major · Score pronunciation and accent directly
- **Issue.** §13.6 says British pronunciation must be tested here, but the only measure compared ASR spellings (:777). Heteronyms always pass, and errors on names like Magdalen come out inverted. Whisper's normaliser has no shillings or pence, so it can't score the suite's own £sd and weight items.
- **v0.3.** A pronunciation probe (§13.3). You hear each target word, cued with §9.2's word preview, and pick blind which of two readings it was: the expected one or the likeliest wrong one, in random order. It runs as written and respelled, and the "Comma Gets a Cure" words are rechecked across the long-form chapter. Items carry their answers (§13.4). Numbers are checked against accepted spoken readings, and WER is shown beside the human reading's (§13.2). Probe accuracy is a scorecard gate (§13.7). §10 item 4 now says NQ's second opinions compare spellings too (3.4).
- **Sources.** lab-rigor:F01 (partly; blocker → major); fact-check:F09, normaliser part (unverified; holds, `tts-evaluation.md:283`, c10).

#### Major · Pre-declare the decision rule
- **Issue.** "Overlapping confidence intervals treated as ties" (:829) is not a paired test, no sample sizes were set, and the 20% holdout is about 10 items. M5's recommendation (:990) had no rule behind it.
- **v0.3.** §13.7's scorecard: hard gates, one primary endpoint (blind paragraph-scale CMOS against the champion, with a margin set in advance), and a call made from the per-passage paired-difference interval. Trial counts are fixed in advance, not an SPRT followed by a fixed-sample interval. Everything else is descriptive. The holdout is a reversal check. Same-model, two-seed pairs join the swapped repeats to measure your noise floor (§13.3). Margins and trial counts go to `SPEC.md`, and M5's recommendation is the scorecard's output.
- **Sources.** lab-rigor:F03 (partly; major).

#### Major · Listening copies must not reveal the engine
- **Issue.** Native rates of 24, 44.1 and 48 kHz (:374-380) let an expert hear which engine is which. The evaluation note's "cut to the lowest shared bandwidth" (`tts-evaluation.md:215`) was dropped. Copies were raw outputs, not what ships.
- **v0.3.** Two modes in §13.3. **Matched** clips are band-limited to the lowest shared bandwidth, over one noise bed. **As delivered** clips go through mastering, the delivery encode and any bandwidth extension. Every copy has one format, opaque IDs and randomisation logged server-side, so nothing the browser receives reveals the engine or its rate. Lab v1 must pass a blinding test on fakes (3.8).
- **Sources.** lab-rigor:F04 (confirmed; major).

#### Major · Fair tests: two tracks, named conditions, long context and the brief's dimensions
- **Issue.** Preset and design-only voices can't share "the same 10–15 s reference" (:822), so mixing them with clones confounds the model ranking. One splitter and one clip ignore each engine's best setup. The brief's "sentence-level and longer-context modes" and its six listening dimensions were missing.
- **v0.3.** §13.4 has a model track (clones of one reference; the only input to the model ranking) and a casting track (presets, designs and cloud presets, compared as voices). It names four conditions: Controlled for every model, Production for finalists (each engine's best reference, measured safe length, engine-neutral direction and per-engine lexicon), As written for the short text-handling items only, and Long context for engines with that mode. Every engine, parity included, gets the same tuning budget on a dev set, with settings frozen before the run. §13.3 adds optional tags for the six dimensions, joins judged on excerpts that span several joins, and exportable listening packs. Paid long-context runs stay within an approved budget (§13.1). "One text splitter" and the overlapping-interval tie rule are removed.
- **Sources.** lab-rigor:F05 (partly; major); traceability:F06, §13 parts (partly; major; main item in 3.8).

#### Major · Long-form: measure the joins
- **Issue.** Segmented rendering's long-form risk is at the joins between pieces, and §13.2 measured only slow drift (:781). Ten seeds × two conditions of a full chapter is 8.6–17 h of audio per model, more than one listener can hear.
- **v0.3.** A **Joins** row in §13.2, with thresholds from the human reading cut at the same places. A Long context condition (§13.4). The 10 long-form seeds feed automatic metrics only, on pre-normalised text, for models that passed the screen. One chapter is proof-listened per pilot (§13.5). §17 names joins as a risk. The join details go to `SPEC.md`.
- **Sources.** lab-rigor:F06 (partly; major).

#### Major · Lab records that can be reproduced and re-scored
- **Issue.** The manifest (:762-763) omitted the inference stack, quantisation, environment lock, VoxPop's normaliser, splitter and lexicon versions, and the scorer versions. The only schema on file can't store a pairwise trial, and pilot takes could be purged (:247-249).
- **v0.3.** §13.7 **Records**: the system, its inputs, the scorer versions and every listening trial, defined in `SPEC.md`. Suite items use their revision and text hash, with no separate item versioning. Each run writes a dated report to the library's Lab folder (§13.1). Lab and pilot takes are never purged (§13.5 and §5.3). Lab tests use fakes only, and a real-scorer re-score is a one-off probe judged within a tolerance, in a GPU window you approve.
- **Sources.** lab-rigor:F08 (partly; major).

#### Major · Keep results comparable over time
- **Issue.** Rankings from different months shared no anchor, cloud models change server-side, VoxPop's own changes leak into the champion's numbers, and reusing the holdout leaks it.
- **v0.3.** §13.7, **Comparable over time**:
  - anchors in every session (the human reading, the frozen parity baseline and the champion), with parity fixed at 0 in one Bradley–Terry fit over all history;
  - champion against challenger;
  - a local canary set, re-run at low priority under the lease after any change;
  - the archive re-scored when a scorer changes;
  - cloud results kept as dated snapshots, with cloud canaries only on your approval (rule 7);
  - holdout rules: used for promotion only, every use logged, refreshed, never tuned on.
- **Sources.** lab-rigor:F09 (partly; major).

**Major findings for this section, merged elsewhere.**
- NQ validated per engine (lab-rigor:F07): 3.5. §13.5 takes its pilot outputs from it.
- Determinism and safe length (lab-rigor:F10): 3.3. §13.4's seed lists follow each engine's determinism class, worst-of-N is compared only at equal N, the Production condition uses each engine's measured safe length, and §13.2 measures engine-owned servers by device-level deltas taken alone, with pre-allocated memory flagged.
- Voices that move between engines (ux-simplicity:F02): 3.3. Lab candidates are voices on engines.
- Lab work across milestones (sequencing-scope:F14): 3.8. The shoot-out is thin, the scorer environments are settled (L2), and listener consistency is handled as ties, not as a gate (L3).

#### Minor findings
- **Two speeds: a light shoot-out and a short screen** (ux-simplicity:F01 and lab-rigor:F02; both partly, major → minor). §13.1 said "every comparison follows the same steps" with every scorer (:761, :766), named no default recipe, and had no way to adopt a result. v0.3 adds a levels table (L5):
  - the shoot-out (Lab v1): one pre-chosen seed each, pre-normalised text, a shared reference, WER, ECAPA, speed and VRAM, and blind CMOS with the forced choice. Other scorers run on request;
  - the screen: the kit probes, hard failures and the pronunciation probe on about 12 items, and a few paragraph-scale pairs. It stops a model only on hard failures or pronunciation, never on sentence-scale preference;
  - the benchmark, overnight; and the pilot, for any engine at any time.

  Every run first shows its GPU time (model loads included), your listening time and its spend. **Send to Lab** works on Booth takes, and **Use this voice** follows L6. Not applied: "A / B / Same", because the forced choice stays (`tts-evaluation.md:201`), and folding MOS into MUSHRA, which would change the method. ABX, MUSHRA and MOS sit under "More tests".
- **Define triage** (lab-rigor:F11; partly, major → minor). §13.2 defines triage as regression alarms within one engine and pointers to clips worth hearing, never a gate or a ranking column. Only Audiobox's CE and CU axes are reported. TTSDS2 gets a fixed British reference set, and stays lab-only until every model it downloads is licence-checked. The per-sentence 5th percentile moves to `SPEC.md`, labelled unvalidated. §17's metrics row matches.
- **Backlog licences and Drama 3** (fact-check:F07 and lab-rigor:F12, both partly, major → minor; lab-rigor:F15 part (b), unverified, holds against `tts-landscape.md:29, 94`). §13.6's licence cells:
  - Higgs TTS 3 and IndexTTS are evaluation-only for retail until a legal read, with the reason given;
  - Drama 3 carries its attribution and no-training terms;
  - the SwanBench note now reads "IndexTTS-2's audio quality (SQUIM-PESQ) flagged; 2.5 untested".

  Drama 3 is testable only from the official weights: by CPU expert offload, if a RAM probe shows it fits, or by VoxPop's own recorded quantisation, filed as its own system. Community quantisations break rule 8 and need your exception. The caveats go into each engine's licence record, and the licence filter is tied to the channels you sell through.
- **A UK board exists for preset voices** (traceability:F14, fact-check:F11 and lab-rigor:F15 part (a); all unverified; they hold, `tts-landscape.md:87`, C1, :108). "No public UK-specific ranking exists" (:841-842) was wrong. Artificial Analysis's Provider Voice board has a UK filter; only the cloned-voice board has no accent split. v0.3 says so, and uses the UK board to shortlist the preset-voice candidates (Kokoro, Phonon, Breeze). Cloned British narration is still tested here. The backlog order was not re-checked against the board, because that needs a fresh read of it.
- **Listening-test details** (lab-rigor:F13; unverified; holds, `tts-evaluation.md:204, 278`). ABX: a non-significant result is reported as "inconclusive". The arithmetic checks out: 16 trials have 45% power at a 70% hit rate, while 40 trials with at least 26 correct give p = 0.040 and 81% power. Full MUSHRA (3.5 and 7 kHz anchors and both screening rules, c5) runs only where a true reference exists: your clean-up passes, bandwidth extension, codecs and precision. TTS models are compared by CMOS. The numbers and the consistency threshold (about 75% sign agreement, L3) go to `SPEC.md`.
- **Pause metrics need reliable boundaries** (lab-rigor:F14; unverified; holds in part). The 0.83 s error is for the ends of numbers (`chapterstream-narration-nq-audit.md:464`), not every word end, but Whisper's timings are still too coarse for 0.15–0.35 s comma pauses. Pause lengths now come from VAD silences, matched to punctuation by Parakeet word times and cross-checked by Whisper, and count only once validated against hand-marked boundaries (§13.2). The MMS_FA aligner (non-commercial) is no longer needed and leaves the plan. §9.8 measures production gaps the same way (3.4).
- **Benchmark sources and the non-commercial predictors** (fact-check:F09; unverified; holds, `tts-evaluation.md:224, 237, 274, 283, 287`). Sources become "authors who died in 1955 or earlier", and "Comma Gets a Cure" keeps its copyright notice. On TTSDS2's audiobook (LibriVox) set, SQUIM scores 0.48 against Audiobox CU's 0.60 (c1, c14), so the non-commercial scores are descriptive only (D9). Not applied: DNSMOS as a CPU option. Two triage predictors are enough, and its ONNX models carry no licence of their own (:96, :264), so it can't be classed as permissive. §19.9's evidence line is overtaken by D9 (3.7).
- **A pilot any engine can take** (traceability:F10, §13.5 part; unverified; holds, :367, :987). The pilot is open to any engine at any time, cloud engines included within an approved budget, and §13.5 states its pass rule (L4). This is the pilot §7's "Not yet piloted" tag waits for (3.3). The 90,000-word estimate and "never on speed alone" are kept.
- **Your time** (sequencing-scope:F13, §13 part; partly, major → minor). Every Lab run shows your listening time beside GPU time and spend before it starts. The per-milestone time lines are §15's (3.8).

### 3.7 §14 and §16–§19: Claude and GPT; brief mapping; risks; lessons; decisions

Six findings were primary here (2 major and 4 minor after verification), and 28 others touched these sections.

**Conflicts decided here.**

| # | Conflict | Decision | Why |
|---|---|---|---|
| K1 | Schedule Read Aloud (traceability:F02) vs drop it | Dropped from v1, subject to your sign-off (§19.16) | Simpler. It was TrashFire's, TrashFire keeps it, and the Booth performs any line with real voices |
| K2 | A file-only hand-off package to ChapterStream (traceability:F05) vs no new scope | Not built unless you ask (§19.24) | Neither your asks nor the brief need it, and D7 gives ChapterStream engine access later |
| K3 | Turn Claude's server-side fallbacks off vs keep them (fact-check:F04) | Kept, on interactive calls only, recorded and priced | The verifier's corrected option (b) |
| K4 | The port ledger as a plan appendix (traceability:F02) vs in `SPEC.md` | The full ledger lives in `SPEC.md`; the plan lists only what is dropped or changed | Keeps the plan short |
| K5 | Milestone numbers in §16 and §17 vs names | After M0 and M1, milestones are named by role ("the engines milestone", "the benchmark milestone") | §15 may renumber them |

#### Major · Claude's server-side fallbacks: interactive calls only, recorded and priced
- **Issue.** v0.2 turned on server-side refusal fallbacks (PLAN.md:867). They are a beta that re-runs a refused request on another, pricier model ($5/$25 per million tokens, against $4/$20 for Opus 5.5), and can keep later calls there for about an hour. Nothing recorded or showed the switch, against ground rule 2. The Batches API also rejects fallbacks, so the batch default (:869) clashed with them.
- **v0.3.** §14 uses fallbacks on interactive calls only (K3). Every call records the model that served it, the stage output says "served by <model>", and estimates and the spend meter price the call at that model's rates. A refused batch item is marked, and can be re-run as a single call. `SPEC.md` labels the feature beta and records the one-hour stickiness. §17's spend row adds serving-model pricing.
- **Sources.** fact-check:F04 (partly; major).

#### Major · Keys, and the dev-mode back door
- **Issue.** Copied as is, LyreBird's auth and the planned key handling leak secrets. `--dev-no-auth` also drops the Host/Origin checks, workers inherit every exported key, exception text goes back to the UI, and ChapterStream's Google key travels in the URL, which httpx logs. A key exported in `~/.bashrc` never reaches an engine started from a non-login shell, so v0.2's "or set `ANTHROPIC_API_KEY`" would not have worked.
- **v0.3.**
  - §14: every key, Claude's included, is entered in one Settings form and lives only in the 0600 file: never in the database, backups, events or logs. `ant auth login` in WSL is the alternative for Claude, and setup installs `ant`. Shell exports aren't used.
  - Workers get an allowlisted environment, logs and errors are redacted, and no key goes in a URL.
  - Dev mode keeps the Host/Origin checks and runs on mocks (§5.2's auth carry-over says the same).
  - The details, and the threat model for `\\wsl$`, are `SPEC.md` items. §17 gains the risk of leaked keys, and §18 a "Keys" group of lessons.
- **Sources.** m0-build:F11 (confirmed; major).

#### Minor findings
- **The WSL2 case rested partly on a false premise** (traceability:F09 and fact-check:F01; both partly, major → minor). §16 said the Blackwell torch builds are Linux-only (PLAN.md:1006), but cu128 wheels exist for Windows too. WSL2 is still right, for other reasons, and §16's row now gives them and records D1:
  - ZONOS3's CUDA server and the Omni stacks are Linux-only;
  - on Windows, Qwen3-TTS's stock package ran about 10× slower than real time, and VoxCPM2's `optimize=True` breaks after a few generations;
  - one `flock` lease needs every GPU process in WSL;
  - LyreBird already runs this way.

  §3's runtime row is agreed, and §19.1 is shown as approved, not asked again.
- **A port ledger for "all of that"** (traceability:F02, partly, major → minor; sequencing-scope:F15, Read Aloud part, unverified; checked: Read Aloud is in no v0.2 milestone). Nothing let you check your second ask. Most drops were justified: Azure had no key, ChapterStream's Kokoro path was never installed, and ElevenLabs' Projects API never ran. Some were silent: Serially's breath gate and static 8 kHz EQ, and Soundbooth's "Generate a Chatterbox clip" and Google free-allowance meter. Read Aloud was "an optional extra" in no milestone. v0.3:
  - `SPEC.md` keeps the full ledger, one row per module in both audits' port-verdict tables, and each milestone's exit closes its rows (K4);
  - §16 lists what is dropped or changed, and §19.16 asks you to sign it off;
  - Read Aloud is dropped from v1 (K1), and its note leaves §7;
  - the breath gate and EQ become optional per-voice Post filters, off by default, because gating breaks the constant background and fails ACX QA (§12);
  - the allowance meter joins the spend meter, and "Generate a Chatterbox clip" is ported with the Soundbooth (a ledger row only).
- **Two brief rows were missing** (traceability:F05; partly, major → minor). §16 had no rows for brief §5 ("preserve sentence/segment identifiers and reader timing maps") or brief §7 ("existing providers and reader playback must pass regression tests"). VoxPop met most of this by implication, but set no sync-accuracy bar. v0.3:
  - two new §16 rows point to text revisions (§9.1), the timing map and chapter player (§9.7), WebVTT and SMIL (§9.9) and the regression tests, and say ChapterStream's reader stays untouched;
  - the sync bar is an M1 exit and a `SPEC.md` item: chapter anchors measured against a full word alignment of the mastered chapter, p95 ≤ 0.5 s (ChapterStream measured 0.48 s at 4-word anchors). It is re-run as each engine completes its chapter in M4, and the parity and Google regression tests re-run whenever an engine is added;
  - §19.24 asks whether you want a file-only hand-off package (K2).

**Parts of other findings applied here.**
- **§19** records D1–D9 as answered on 2026-12-08, apart from D5, which stays open and gates the first real paid call; everything is mocked until then (sequencing-scope:F08). D3 overtakes the §19.3 option rewrite, so §16's brief §3 row says Serially's voices stay in ChapterStream, and `docs/engines/` records the parameter mapping (traceability:F03). D9 overtakes the §19.9 point (fact-check:F09).
- **§19.2** records your answer and points to §1 for how firm each AI route is. §19.21 asks you to confirm Storytel, libraries and INaudio, and §19.17 asks you to write to PublishDrive (fact-check:F02, audiobook-pro:F11; see "Qualified sales routes", 3.1).
- **§19.6** no longer promises the apps "can't crash each other", and §19.12 asks whether the patch also unloads LyreBird before it hands over the lease (gpu-architecture:F02).
- **§19.8** and §15 say what a GPU-window request includes: a whole-session estimate, and asking you to stop ChapterStream and LyreBird and to be on hand to restart WSL (sequencing-scope:F12). **§19.14** asks you to confirm "loaded together, generating one at a time" (traceability:F04).
- **§14:** per-stage model and effort become advanced settings with working defaults (ux-simplicity:F12); the text-prep stages run together after one combined estimate, with one review list, and adjudication shows in the "why?" panel (ux-simplicity:F07); the Claude key goes in the same Settings form as the others (ux-simplicity:F03); the LLM checks are tested offline on recorded responses, and tests never make a paid call (sequencing-scope:F11).
- **§16:** the engine API row and the closing note record D7; the verify-releases, official-sources, environments and per-model-records rows record the 2026-12-08 downloads; milestones after M1 are named by role (K5, sequencing-scope:F14); the badge row is worded neutrally (ux-simplicity:F12).
- **§17:**
  - the Audible row makes the own-voice path a priority, and the retailer row requires a distributor's written confirmation before its profile is built (D2, audiobook-pro:F11);
  - the long-form figures carry their qualifiers (fact-check:F14, lab-rigor:F15), and joins between pieces are named as a risk, with join metrics as the mitigation (lab-rigor:F06);
  - "triage" is defined (lab-rigor:F11), and RAM is budgeted at the load peak (gpu-architecture:F08);
  - the faster-whisper row becomes one NQ judge for every engine (m0-build:F02);
  - ZONOS3's attempts are timeboxed (sequencing-scope:F01), and the Chatterbox row notes the weights are on disk at pinned revisions;
  - the WSL row says a wedged GPU needs a WSL restart only you may run, so nothing is killed inside a GPU section, and a new row covers other apps' resident models (gpu-architecture:F02, gpu-architecture:F03);
  - the licence row adds RoFormer's weights and the lab-only mode for non-commercial evaluators (fact-check:F12, checked against `cloud-tts-and-enhancement.md:71`; D9);
  - the disk row is redone: 59.8 GB of weights on disk, roughly 100 GB with the environments (an estimate), and C:'s free space as the real limit (fact-check:F10; checked read-only: `ext4.vhdx` lives under `C:\Users\david\AppData\Local\wsl`).
- **§18:** the no-kill lesson lists LyreBird's five kill paths (gpu-architecture:F03, m0-build:F01); the anchor lesson gains ChapterStream's measured p95 of 0.48 s (traceability:F05); `SPEC.md` is "written first in Milestone 0" (sequencing-scope:F09); a new "Keys" group covers a key in the URL, exception text reaching the UI, and shell exports (m0-build:F11); v0.2's "(§4)" pointer to the reuse note is corrected to §5.2.
- **Not acted on here:** ux-simplicity:F06 (New-project eligibility belongs to §4 and §9; 3.4) and m0-build:F14 (Tier 2 timing belongs to §6 and §15; 3.2). §19.8 keeps your wording, so it holds wherever the probe lands.

### 3.8 §15: milestones

Seventeen findings were primary here (6 major and 11 minor after verification), and 25 others touched §15.

**Your decisions and new facts applied here.**
- **D2:** delivery (M2) and your narration (M3) now come before the remaining engines. M2 builds a profile for every channel you chose, and M3 is the own-voice path, with an Audible exit.
- **D3:** M1 imports nothing. Parity is checked by a golden set rendered from a new reference clip in M0's first GPU window.
- **D5** is still open. It gates every real paid call; M2's script prep and M4b's cloud engines are built on mocks until then.
- **D6:** the LyreBird lease patch is an M0 item. You see the diff and commit it, and its scope follows §19.12.
- **D7:** M0 versions and documents the engine API. ChapterStream as a client is listed under "Later".
- **D8:** M0 is built on fakes. Its GPU steps are two windows you give, each requested with a whole-session estimate.
- **D9:** the non-commercial scorers join M5's scorer environment, flagged lab-only.
- **D1 and D4** are answered, so nothing is left to gate.
- **Weights:** every model is downloaded and verified, so M0's engine spikes cost only GPU time, and v0.2's "large-v3 copied from the Windows cache" is already done.

**Conflicts decided here.** The NQ placement (G1), the Tier 2 timing (G5), ECAPA in Lab v1 (L1) and the parity ear check (E3) were settled with their sections.

| # | Conflict | Decision | Why |
|---|---|---|---|
| S1 | Model testing early (v0.2's M2; §1 calls it a primary job) vs delivery and your narration first (sequencing-scope:F06, D2) | M2 first book out, M3 your voice, M4 the engines and Lab v1. §19.10 offers the swap | D2. M0's spikes retire the sm_120 risk anyway |
| S2 | A thin "Deliver v1" (sequencing-scope:F06) vs every profile (D2) | Every chosen profile in M2. The distributor routes wait for written confirmation | D2 makes every profile matter |
| S3 | Engine spikes in M0 (sequencing-scope:F01) vs a short M0 window (D8) | A second M0 window, timeboxed. A failure doesn't hold up M0, and M1 doesn't wait for the window. §19.11 asks you | Risk first, without blocking the build |
| S4 | The paid-call layer with the cloud engines (sequencing-scope:F11) vs with the first paid stage (§14) | Its core lands in M2, with script prep. M4b adds cloud TTS and the Booth and Lab | The guard must exist before the first real call, whichever comes first |
| S5 | Per-voice speed, pitch and tone with casting (M6) vs with the first book (M2) | M2. Per-line and per-character effects stay in M6 | §9.8 sets pace per voice, and M2's production lock freezes those settings |
| S6 | Segment level matching in M1's master vs with the voice-consistency triggers in M2 | M2. M1 masters without it | It's book-level consistency work; a single chapter passes QA without it |
| S7 | EPUB 3 Media Overlays in M6 (the reviewers' draft list) vs with the other sync files | M2, with WebVTT and SRT | Same alignment, one delivery milestone |
| S8 | "A new engine in a day" and ≥80% listener consistency as exits (sequencing-scope:F04, F14 as filed) | A target and a reported figure, not exits | The verifier: scope creep, and inconsistent pairs count as ties |
| S9 | Deferring DOC, RTF, ODT and PDF import (sequencing-scope:F05 as filed) | Every ported format in M1b | The verifier: deferring saves almost nothing |

#### Major · Retire the engine risk in M0
- **Issue.** v0.2 claimed to burn down "new engines on sm_120" first (PLAN.md:900-902), but no new engine touched the GPU before M2 (:941-944). ZONOS3's CUDA server is unproven on sm_120, and Qwen3-TTS's and VoxCPM2's speed here is uncertain. Finding out late costs schedule rather than rework, because each engine has its own environment.
- **v0.3.** M0's second GPU window spikes Chatterbox V3, Qwen3-TTS 1.7B Base, VoxCPM2 and ZONOS3: a pinned environment, the smoke test, start-up and load time, speed on a fixed passage, and peak VRAM and RAM. ZONOS3 tries both servers, each timeboxed to about a day. A failure is a documented blocker that doesn't hold up M0, and M1 doesn't wait for the window (S3). The verdicts are an M0 exit, the preamble is reworded, and full integration stays in M4. The weights are already verified, so the spikes cost only GPU time. The proposed check that Whisper can share each engine's environment is dropped, because Whisper never goes in an engine environment (3.2).
- **Sources.** sequencing-scope:F01 (partly; blocker → major).

#### Major · An NQ probe that can decide
Merged into "One NQ judge for every engine" (3.2). In §15, M0's first window runs the probe against a rule written into `SPEC.md` first and saves the first NQ fixtures; M1b keeps generating and checking as separate work items; and M1c's calibration can move every engine to a GPU `nq` host. The per-engine placement field isn't adopted (G1). **Source:** sequencing-scope:F02 (partly; major).

#### Major · M1 in three slices, with a real calibration protocol
- **Issue.** v0.2's M1 put the Booth, import, normalisation, a new scheduler, the NQ port, review, mastering and calibration behind one exit (PLAN.md:924-939): about 8,900 lines of ported Python, plus mostly new UI. Its calibration exit, "is recorded", couldn't fail.
- **v0.3.** M1a (Booth), M1b (one chapter end to end, accepted on fakes first, then on Chatterbox) and M1c (Review) each have an exit. M1's own exit is a chapter from import to an approved master in one sitting, on defaults, plus a walkthrough you sign off. Calibration becomes a protocol: about 300 labelled segments, with recall and false flags per type of defect, gated only on what NQ is built to catch, against targets you confirm first (§19.18). Every ported import format stays in M1b (S9).
- **Sources.** sequencing-scope:F05 (partly; major).

#### Major · GPU safety before the first real render
- **Issue.** No milestone had the foreign-GPU guard or the LyreBird lease patch, though ChapterStream shares the card daily and M1 starts unattended renders. Tier 2 waited for M5 even if its probe passed, and the M0 probe could pair only processes that existed in M0. M0's exit tested none of the lease, incident or hang paths, and fake-worker tests would have taken the machine-wide lease.
- **v0.3.** M0 builds lease v1, the arbiter, the residency-aware guard, incident handling and the evidence trail on fakes, before any real render, and schedules the LyreBird patch (D6). Its exit lists fault tests on fakes: a foreign lease holder; a CUDA incident; VRAM that never settles; a line that crashes its host twice; a hung host that is never killed; the engine killed mid-write; CPU NQ with no CUDA context. No test can reach the real lease, a real model or a paid API. The Tier 2 probe runs per real host pair from M4a; a passing pair is switched on and monitored, and M5 records a decision per pair (G5). Every GPU-window request gives a whole-session estimate, and asks you to stop ChapterStream and LyreBird and to be on hand to restart WSL.
- **Sources.** sequencing-scope:F12 (partly; major); gpu-architecture:F13 (partly; major → minor).

#### Major · A thin Lab v1, and the benchmark straight after the engines
- **Issue.** v0.2's M2 carried the whole scorer stack, about eight tools with known pin conflicts, on top of every engine, though the plan's own evidence says automatic naturalness scores are only good for triage. M5 had no exit and an unsized pilot, and came after milestones that add nothing to it. M6 had no exit either.
- **v0.3.** Lab v1 in M4a is the shoot-out: both listening modes, WER and CER, voice match, speed and VRAM, and NQ yield where NQ is validated. The scorer environments, screen, suite, tracks, conditions, joins, anchors and scorecard move to M5, straight after the engines. M5's exit: a frozen suite, fixed seed lists, a pilot of at least 3 chapters on each of two finalists, the labelled 90,000-word estimate, the scorecard's recommendation, a Tier 2 decision per pair, and each engine piloted or still tagged. M7 (v0.2's M6) gets an exit. Listener consistency is reported, not gated (S8).
- **Sources.** sequencing-scope:F14 (partly; major).

#### Major · Testable exits for the engines, casting and handover
- **Issue.** v0.2's M2 required each engine to "pass NQ", which the brief doesn't ask, and which pressures thresholds when a weaker model can't pass. It left out a reproducible install, restart recovery and a regression check on earlier engines, and its cloud chapters depended on D5. v0.2's M3 exits tested only packaging, its guided recording needed a recorder scheduled later, "two engines" was ambiguous, and an Apple Books check can't run on this Windows machine. The M5 handover lacked items the brief asks for.
- **v0.3.**
  - M4's exit, per engine, judges no quality: the smoke test; tested controls and the licence class; a rebuild from the lock; a preview; a chapter with every segment passed or flagged and no threshold changed; chapter proof, with 95% of anchors within 0.5 s; NQ's precision and recall from your verdicts; cancel and restart; §9.5's limits; and the parity regression passages in a real-GPU run you approve, with Google's on recorded responses. Cloud chapters wait for D5, robustness tests run on fakes, and "a new engine in a day" stays a target (S8).
  - M6 (Cast and multi-voice) is split from delivery (M2). Its exit tests attributed characters, a locked designed voice across 3 chapters, a book cast from two engines, and the LLM checks offline. The recorder and guided recording come first, in M3.
  - M4B chapters are checked with `ffprobe` and a parser for both chapter formats.
  - M5's handover adds configuration examples, sample audio, a short operator guide, unsupported features, unresolved NQ limits, the files changed outside VoxPop (the LyreBird patch) and the regression confirmation.
  - The finding's other parts are in §13 (the long-context condition, the six listening dimensions, listening packs; 3.6) and rule 10 (capability tests). Whether ZONOS3 takes phonemes from you is settled by its capability test (`SPEC.md`).
- **Sources.** traceability:F06 (partly; major); sequencing-scope:F04 (partly; major → minor); sequencing-scope:F07 (partly; major → minor).

#### Minor findings
- **M1 leaned on later work** (sequencing-scope:F03; partly, major → minor). Its "full NQ port" included Parakeet, then in the lab host, and a pitch calibration scheduled for v0.2's M3. Its voice import waited on D3, and no milestone accepted parity. v0.3: M1 runs NQ gate v1 (3.5). Parakeet's second opinion moves to M2, in the `nq` worker. D3 removed the import, M0's golden set is the parity check, and the ABX ear check is optional, in M5 (E3).
- **"M1 audiobooks" overstated M1** (sequencing-scope:F06; partly, major → minor). Credits, the retail sample, the M4B and labels came only after every engine. v0.3: the preamble says what each milestone delivers, M2 is "First book out, every delivery profile", and the "Not yet piloted" tag never blocks delivery (§7).
- **Open decisions had no entry gates** (sequencing-scope:F08; partly, major → minor). D1, D3, D4, D6 and D8 are answered. The open ones are gated where they bite: §19.5 before any real paid call; a distributor's written confirmation before the Apple, Storytel and library profiles; your channel-scope answer for Storytel, libraries and INaudio; and D7's client under "Later".
- **Hidden engineering work** (sequencing-scope:F09; partly, major → minor). `SPEC.md` v1 is M0's first deliverable, and every exit updates it and `STATUS.md`. Every exit also needs the schema upgrade to pass on the previous milestone's test database and on a copy of the latest backup. M0's first window saves the NQ fixtures, and M0 lists the end-to-end harness, `install.ps1` and the locks. The weight copy was done on 2026-12-08.
- **No milestone owned the look** (sequencing-scope:F10; partly, major → minor). M0's studio shell (colours, fonts, icon and splash, basic controls, the status chip and the Settings drawer) is shown on a gallery page you sign off. Heavier components come with M1's screens, and M1's exit includes a walkthrough you sign off.
- **The paid-call layer had no milestone** (sequencing-scope:F11; partly, major → minor). From M0, tests and dev mode can't make a paid call. M2 builds the layer with script prep (S4): keys, estimates and approval, budgets with a hard stop, the spend meter, the router and its cost log, and offline tests. Front/back-matter detection is one of its stages. M4b adds the cloud engines and the Booth and Lab's paid-call controls.
- **Your time wasn't budgeted** (sequencing-scope:F13; partly, major → minor). Every milestone states the time it needs from you, as estimates. You schedule windows and listening sessions while building carries on with fakes. In the Lab, every run shows your listening time before it starts (3.6).
- **Planned scope with no milestone** (sequencing-scope:F15; unverified). Ctrl+K search replaces the Library room (M1b). The Settings drawer and status chip start in M0's shell and fill in as features land. Production drift tracking is M2's per-segment trigger. Bandwidth extension for 24 kHz engines is A/B tested in M5. Retention is part of M1b's storage work, and casting suggestions are an M6 LLM stage. Read Aloud is dropped (K1).

**Parts of other findings applied in §15.**
- Your narration (M3): its exit has planted misreads and a re-read sentence, your full Edit and QC passes, clean-up passes only, "keeps to VoxPop's clean-up rule" rather than "stays Audible-eligible", and the ACX package (traceability:F07, audiobook-pro:F10, fact-check:F12).
- The chapter proof is in M1's exit (traceability:F08), and the sync bar is re-run for each engine in M4 (traceability:F05).
- The one-sitting test, and the walkthrough you sign off (traceability:F12).
- Tier 2 is probed per real pair and switched on monitored (traceability:F04, gpu-architecture:F14, m0-build:F14).
- M0's build: one NQ judge (gpu-architecture:F01, m0-build:F02); the no-kill supervision and its fault tests (m0-build:F01); the guard (m0-build:F12); the parity environment and golden set (m0-build:F03, m0-build:F04); environments and locks (m0-build:F05); the worker protocol, fakes and test tiers (m0-build:F07, m0-build:F08, m0-build:F09); schema v1 (m0-build:F10).
- The Lab: blinding and reproducibility tests on fakes in M4 (lab-rigor:F04, lab-rigor:F08); NQ validated per engine in M4 and M5 (lab-rigor:F07); the screen and the pilot tag (lab-rigor:F02); the scorecard behind M5's recommendation (lab-rigor:F03).
- M7 ports Serially's show audio and has an exit (traceability:F01), and each milestone closes its port-ledger rows (traceability:F02).

## 4. The new milestone list

What changed from v0.2:
- **Risk first.** M0 builds the GPU safety layer on fake workers. Then, in two windows you give, it tests the parity clone, where NQ should run, and every new engine on the 5090. The Tier 2 probe moves to the engines milestone, where real host pairs exist.
- **Audiobooks next.** v0.2's M1 splits into three slices, each with an exit. Delivery comes straight after the first chapter ("first book out", every profile you chose), then your narration for Audible.
- **Then model testing:** every engine and a thin Lab v1, then the benchmark, pilot and handover straight after.
- **Then the rest:** casting and multi-voice, then scripts and podcasts.
- **Every milestone** is built and tested on fakes first. Real-GPU steps run only in windows you give, each requested with a whole-session estimate, and asking you to stop ChapterStream and LyreBird and to be on hand to restart WSL. No real paid call is made before §19.5 is answered, and then only with your approval. An exit also needs `SPEC.md` and `STATUS.md` updated, the schema upgrade passing on the previous milestone's test database and on a copy of the latest backup, and its port-ledger rows closed. Your time is given as estimates.

| | Milestone | Waits on |
|---|---|---|
| M0 | Foundations, contract and risk spikes | Your GPU windows (D8). Questions: the second window (§19.11); the LyreBird patch's scope (§19.12) |
| M1 | First chapter on Chatterbox parity: M1a Booth, M1b one chapter end to end, M1c Review | The fake slice running; window 1 for the first real render. Questions: calibration targets (§19.18); the proof-listening gate (§19.19) |
| M2 | First book out, every delivery profile | A distributor's written confirmation before the Apple, Storytel and library profiles; your channel scope (§19.21); §19.5 before real Claude or GPT calls |
| M3 | Your voice, to Audible | Question: the milestone order (§19.10) |
| M4 | Every engine and Lab v1 (the engines milestone): M4a local engines, M4b cloud engines | §19.5 before any real cloud call; your approval for each paid probe |
| M5 | Benchmark, pilot and handover (the benchmark milestone) | Nothing new |
| M6 | Cast and multi-voice | Nothing new |
| M7 | Scripts, podcasts and drama (secondary) | Questions: the podcast loudness default (§19.22); line lists (§19.23) |
| Later | ChapterStream as a client of VoxPop's engines (D7); the file-only hand-off (§19.24); speed work; backlog models; §11's extras | Your say-so |

**M0 — Foundations, contract and risk spikes.**
- Built now, on fakes: `SPEC.md` v1 first, reviewed by you; the LyreBird skeleton, renamed, with `install.ps1` and the end-to-end harness; key containment; schema v1 with provenance, incidents and portable voices; engine API v1, versioned and documented; fake TTS and ASR workers and three test tiers; a studio shell on a gallery page you sign off; the `control`, `chatterbox-parity` and `nq` environments from hash-checked locks; GPU safety (lease v1 with the no-kill rules, the arbiter, the foreign-GPU guard, incident handling and the evidence trail); the LyreBird patch (diff shown first, you commit, scope per §19.12); the machine-baseline note.
- GPU window 1: the card's idle baseline; the parity smoke test with its probes and capability tests; the golden set from a new reference clip; the NQ probe (CPU int8 against GPU fp16, rule written first); each host's RAM at its loading peak and at rest. It saves the first NQ fixtures.
- GPU window 2: engine spikes for Chatterbox V3, Qwen3-TTS 1.7B Base, VoxCPM2 and ZONOS3 (both servers, about a day each), one at a time under the lease. A failure becomes that engine's documented blocker.
- Done when: on fakes, a line runs end to end and the fault tests pass; every environment matches its lock and self-checks without a CUDA context; in the windows, parity passes, the golden set is recorded, NQ's placement is set and every engine has a spike verdict.
- Your time (estimates): `SPEC.md` review 1–2 h; the gallery and the LyreBird diff, under an hour; a new reference clip; two GPU windows of a few hours each (ZONOS3 may need a third). M1 starts once the fake slice runs.

**M1 — First chapter on Chatterbox parity,** in three slices:
- M1a Booth: perform on parity with NQ gate v1; an upload-only first voice (clip gate, Whisper-checked transcripts, one-tick own-voice rights); no Serially import; waits shown on the button.
- M1b One chapter end to end: Projects and the rail; every ported import format plus EPUB; Roman-numeral rules; the persistent queue with generating and checking as separate work items; always-mastered chapters with the constant bed and the Sound panel; chapter proof, QA and the timing map; storage safety; Ctrl+K search. Accepted on fakes, then on Chatterbox, with 95% of anchors within 0.5 s.
- M1c Review: straight-through play, keyboard triage, fixes that re-take only the flagged line, and the approval gate with its waiver. The NQ calibration protocol: about 300 labelled segments, gated per type of defect against targets you confirm.
- Exit: a chapter from import to an approved master in one sitting, on defaults, without opening the Engine room, plus a walkthrough you sign off.
- Your time (estimates): 2–3 h labelling; about 1.2× the runtime for each chapter you proof-listen; the walkthrough.

**M2 — First book out, every delivery profile.**
- Book details and credits; front and back matter, footnotes and adaptations; the pronunciation gate and concordance.
- Consistency across a book: the production lock and canary; segment level matching; dialogue pause classes; the pace check; per-segment voice-consistency triggers; Parakeet's batched second opinion (its weights pinned first); each voice's speed, pitch and tone in Cast; the Booth's quick controls.
- Script prep with Claude or GPT (front/back-matter detection, pronunciation scan, heteronym pass), which brings the paid-call layer, on mocks until §19.5.
- Deliver: every chosen channel's package, the sync files (WebVTT/SRT, EPUB 3 Media Overlays), labels from the narration record, eligibility from New project, the ACX and INaudio blocks for AI narration, the retail sample, long-chapter splits and the QC summary.
- Done when a short test book with front and back matter and hard names is delivered in every chosen profile not waiting on a distributor; every chapter passes chapter proof, QA and the approval gate; labels match the narration record and the ACX and INaudio profiles refuse it; the M4B's chapters are verified with `ffprobe` and a parser; and the LLM stages pass their offline checks with no unapproved paid call.
- Your time (estimates): the checkpoint and pronunciation choices; about 1.2× the runtime to proof-listen the test book; writing to PublishDrive.

**M3 — Your voice, to Audible.**
- The recorder (raw input, ON AIR for a live mic only, Quiet room, at least 30 s of room tone); Record a chapter (teleprompter, punch-and-roll, alignment, the human-narration NQ profile, outtakes through the edit list, region edits); teleprompter pickups; one clean-up chain per recording setup; the `enhance` host under the lease; the Audible lock; the Demucs and RoFormer licences cleared, or those models kept testing-only; your clone (guided recording and the clone-reference toggle, labelled an Authorized Voice Replica).
- Done when a recorded test chapter with planted misreads and one re-read sentence has every misread flagged and the outtake removed; after your full Edit and QC passes it passes chapter proof and QA with clean-up passes only, keeping to VoxPop's clean-up rule, and the ACX profile packages it with credits you recorded; and the clone-reference preset gives a reference Chatterbox accepts.
- Your time (estimates): recording the test chapter and the credits; labelling your takes; an Edit pass of about 3× the runtime and a QC pass of about 1.2×; a GPU window for the `enhance` host.

**M4 — Every engine and Lab v1** (the engines milestone).
- M4a: Chatterbox V3, Qwen3-TTS 1.7B (Base, CustomVoice and VoiceDesign), VoxCPM2 and ZONOS3 (Rule 7, through the server template; its compile runs once, with your go-ahead), each through the kit: probes, capability tests, licence class, direction and long context, and `docs/engines/<name>.md`. Voices across engines, and design-then-lock. Announced engine switches. The Tier 2 probe per real host pair, monitored switch-on and the "Keep models loaded" toggle. Lab v1: the shoot-out in both listening modes, "Use this voice", "Send to Lab" and the starter shoot-out.
- M4b: ElevenLabs, Chirp 3 HD and Gemini-TTS, on mocks until §19.5. Paid probes need your approval. The Booth and Lab get their paid-call controls.
- Done when, per engine and with no quality gate: the smoke test passes; the engine has tested controls, a licence class and a pinned revision; it rebuilds from its lock; a preview renders; a chapter completes with every segment passed or flagged and no threshold changed, and passes chapter proof with 95% of anchors within 0.5 s; NQ's precision and recall come from your verdicts; cancel, restart and §9.5's limits work; the parity regression passes in a real-GPU run you approve, and Google's on recorded responses. Robustness tests, and Lab v1's blinding and reproducibility tests, run on fakes.
- Your time (estimates): a GPU window per engine; Tier 2 probes over several windows, with a 3-hour soak per pair; your verdicts on each engine's NQ fails and about 40 of its passes; spend approvals.

**M5 — Benchmark, pilot and handover** (the benchmark milestone).
- The scorers in one shared lab environment, the non-commercial ones flagged lab-only; the screen, the frozen suite and its holdout, the pronunciation probe, tracks, conditions, joins, anchors, the canary set, "More tests" (including the optional parity ear check) and the scorecard, written first; a pilot of at least 3 chapters on each of two finalists, with NQ validated on both; bandwidth extension for 24 kHz engines, A/B tested.
- Done when the suite is frozen and every system has run on its fixed seed lists; the pilot is done and the 90,000-word estimate is labelled as an estimate; the recommendation comes from the scorecard, and the default engine changes only if you choose; a Tier 2 decision is recorded per pair; each engine is piloted or still tagged; the parity and Google engines pass their regression set; and the handover report is written, including configuration examples, sample audio, an operator guide, unsupported features, NQ limits and the files changed outside VoxPop.
- Your time (estimates): 10–20 h of listening in 20–30-minute sessions; 1–2 h of reference readings; one chapter proof-listened per pilot engine; a GPU window for the scorers' smoke tests.

**M6 — Cast and multi-voice.** The four narration modes, section narrators and character profiles; attribution, with Claude or GPT for the lines the rules can't settle, and your review; auditions at the checkpoint; the remaining LLM stages (direction, casting suggestions, NQ adjudication, voice tags), tested offline; consent evidence for someone else's voice; the rest of the Soundbooth port; per-line and per-character effects; credits for several narrators. Done when an attributed multi-character chapter passes chapter proof and QA with no two speakers in one call; a designed, locked voice stays within a similarity band you agree across 3 chapters; a book voiced from two engines passes QA and its credits name every narrator; and the LLM stages pass their offline checks.

**M7 — Scripts, podcasts and drama** (secondary). The script format, multi-voice casting and ElevenLabs dialogue; the Mix step with ducking; loudness presets per destination; chapter markers; the show-audio port (§12.1); line lists, unless you say no (§19.23). Done when a real Serially episode script, exported once by you, is re-produced end to end; cues are auto-placed and you review them; ducking and chapter markers work; the master is within ±1 LU of its preset; ElevenLabs dialogue works on mocks plus one approved real call; and the podcast rows of the port ledger are closed.

**Later.** ChapterStream as a client of VoxPop's engines, through VoxPop's queue and lease (D7); the file-only hand-off, only if you want it (§19.24); speed work on slow engines, measured first; backlog models through the kit, with your say-so; §11's extras, if they prove useful.

## 5. What `SPEC.md` must decide

`SPEC.md` v1 is Milestone 0's first deliverable, and you review it before code depends on it. Section 5.1 lists what v1 must decide for M0. It merges the M0 implementer's fourteen decisions (m0-build) with the section editors' `SPEC.md` items, without duplicates, and keeps the starting values the review proposed. Section 5.2 lists the editors' items for later milestones, so nothing is lost before `SPEC.md` grows to cover them; each milestone's exit updates `SPEC.md`.

### 5.1 For Milestone 0

1. **M0 scope and exit.**
   - The end-to-end fake slice: perform-line API → arbiter → fake TTS host → fake NQ worker → FLAC take with its provenance columns and database row → event → playback in the UI. The e2e harness runs it with an isolated home, lease directory, caches and ports.
   - The fault tests (tier T0, on fakes):
     1. Another process holds the lease: VoxPop waits, shows the holder and never overlaps; a counter of processes inside a GPU section never exceeds 1.
     2. `#cuda`: all hosts stop, in-flight items are requeued with an infrastructure count, the breaker trips, and a canary runs before resuming.
     3. VRAM never settles: the "GPU wedged" state, a paused lane and a notice.
     4. A poison-pill segment is quarantined after 2 infrastructure retries, and the queue carries on.
     5. A hung host is marked hung and never killed; the lease is kept, stacks are dumped, other lanes run.
     6. The engine is SIGKILLed mid-transaction and mid-write: it restarts paused, with no duplicate take, no lost circled take, and `.part` files swept.
     7. A host forks a child, then dies: the engine keeps the lease until the host is reaped.
     8. The CPU NQ worker never initialises CUDA.
     9. Fake mode refuses the real lease path, and paid SDK constructors raise.
   - Exit checks for every milestone: save a fixture database; from M1 on, the schema upgrade passes on the previous milestone's fixture database and on a copy of the latest live backup; a newer schema is refused (as LyreBird's `db.py` does); `SPEC.md` and `STATUS.md` are updated; the milestone's port-ledger rows are closed.
   - The studio shell's gallery: tokens (graphite surfaces, off-white type, amber accent, red ON AIR tally, teal playback, green and red for pass and fail, reduced motion); vendored Inter and JetBrains Mono (OFL); the code-drawn icon and splash (`make_icon.py` and the launcher); primitives (button, field, segmented control, slider, dialog and popover, toast, status chip, the Settings drawer frame), captured by an adapted `mock/shoot.ts` in normal and reduced motion. The waveform, take card, VU meter, virtual list and keyboard help come with M1's screens.
   - The status chip's states and wording. Its popover shows VRAM per model, the lease holder and waiters, the NQ worker, and spend, with Google's free monthly characters left (Serially's meter: amber at 80%, red at 100%).
2. **GPU windows and engine spikes.**
   - Each window request lists its steps and a whole-session estimate, asks you to stop ChapterStream and LyreBird, and asks you to be on hand for a WSL restart. Results go into a dated note in `docs/research/`.
   - Window 1: the card's idle baseline for the guard (Windows `nvidia-smi.exe` memory, sampled with the card idle); the parity smoke test, its determinism probe, and capability tests for exaggeration and `cfg_weight`; the golden set; the NQ probe under its pre-written rule; each host's loading peak (`VmHWM`) and steady RSS. Transcripts, word rows, audio hashes and your verdicts become NQ fixtures.
   - Window 2, the spike procedure. Beforehand, build each pinned environment with `setup-engine.sh`, reading install scripts first (Chatterbox V3 at `ab55923`). In the window, one engine at a time, under the real lease and with the guard reporting idle, run the §7 smoke test and record: whether CUDA works; first-start (JIT) and load time; RTF on one fixed passage of about 200 words, after a warm-up; peak VRAM (in-process, or the device-wide delta for ZONOS3's server); and RAM at the loading peak and at rest. ZONOS3 tries Zyphra's CUDA server first, with `FLA_TILELANG=0 ZONOS3_USE_TRAINING_SONIC_EXPERTS=0`, then the ggml-CUDA server. Each is timeboxed to about a day, compiles with capped parallel jobs, and runs in its own process group with a sweep marker and a budget-derived `--memory-ratio`. The verdict is works, works with overrides, or blocked, with evidence. There is no Whisper co-hosting test.
   - The machine baseline: re-run the read-only checks (event-log query, port scan, `nvidia-smi`, `df`, CUDA and ffmpeg versions, VHDX location and size, the driver's sysmem-fallback setting) and save the raw outputs as a dated research note, cited from §5.4.
3. **Cancel, timeouts and kills.**
   - A timeout marks the host "hung", pauses the GPU lane and keeps the lease. `faulthandler` on SIGUSR1 dumps every thread's stack. You choose Keep waiting or Stop.
   - The 10 s cancel watchdog applies only outside GPU sections. Chatterbox's mid-call cancel uses T3's per-token hook, installed at `T3HuggingfaceBackend.__init__` as ChapterStream's `server.py:268-273` does.
   - Generate timeouts start at "acquired". Set a maximum hold per section.
   - PDEATHSIG is SIGTERM, handled as a drain: finish, or abort at the next step; synchronise; release; exit.
   - Quit: the launcher's quit chain (`LyreBird.cs:2489-2566`) waits while a leased section is in flight, bounded by an expected-time bound each host reports at "ready", and its grace timers derive from that bound. Only a Windows logoff or shutdown cuts the wait short.
   - The sweep never SIGKILLs a lease holder, nor an engine whose descendant holds the lease (checked in `/proc/locks`). It sends SIGTERM, waits for the drain, then reports. The only automatic kills are of lease-free orphans from a previous run, each logged.
4. **Lease v1, and the contract LyreBird's patch follows.**
   - Path: `~/.local/state/gpu-lease/nvidia0.lock`, fixed and shared with LyreBird. `VOXPOP_GPU_LEASE_DIR` is a dev and test override only, and fake mode refuses the real path.
   - Acquire: `LOCK_EX|LOCK_NB` polling about every 100 ms with backoff, on its own thread. Events: waiting, acquired, released, holder. A cancel or a shutdown aborts the wait.
   - Release: `torch.cuda.synchronize()` before unlocking. CTranslate2 and ONNX results must already be back in host memory.
   - Ownership: the engine opens one lease file description per host and passes it with `pass_fds`. It keeps the lease through host start, planned stop, idle unload, Tier 1 switch and crash, until `waitpid` returns and VRAM has settled. A host never tries to take the lease while the engine holds it for that host's shutdown, which would deadlock.
   - Inheritance: open with `O_CLOEXEC`; close in `os.register_at_fork(after_in_child=...)`; use the spawn or forkserver start method in every host.
   - Holder: read from `/proc/locks`, matched on the lock file's inode. The JSON note v1 is `{v, app, pid, pid_start_ticks, host, purpose, since}`, written via `.part` and rename. It is advisory only, and shown only when the pid and start ticks match. At start-up, check that LyreBird resolves the same inode.
   - Turn-taking: how a waiting app announces itself, and the brief yield a holder makes after release when another app waits. No ticket protocol.
   - Publish the same v1 contract for LyreBird's patch. Whether the patch also unloads LyreBird before handing over follows §19.12 (default: share the lease only).
5. **Incidents and observability.**
   - Infrastructure attempts are capped at 2 per item, then the item is quarantined with the engine and a text excerpt.
   - Breakers: 3 incidents in 10 minutes; 2 in 60 minutes while unattended; any incident within N segments of a restart. Exponential back-off between restarts.
   - A settle deadline of about 120 s, then "GPU wedged". After each restart and after resume, a canary renders a short line, which must give finite, non-empty audio. The launcher forwards suspend and resume events.
   - At start-up, check the engine can read the kernel log; if it can't, every incident note says "kernel log unavailable". Stream `/dev/kmsg` from start-up.
   - A rolling 60-minute record, sampled every 2–5 s: Windows `nvidia-smi.exe` memory, utilisation, temperature, power, clocks and throttle reasons; WSL `MemAvailable` and swap; the lease holder and waiters.
   - Log each lease's wait, hold, holder and purpose, with a notice threshold. Record the driver, WSL kernel and torch/CUDA versions. Tag "memory pressure" when a CUDA error happens above about 90% of device memory.
   - Notifications: a launcher tray balloon and a Chrome notification (LyreBird's `notify.ts`) for incidents, a paused GPU lane, a wedged GPU and the overnight summary.
6. **The foreign-GPU guard, memory and arbitration.**
   - Guard: before each context creation, and each lease taken after a foreign holder, sample Windows `nvidia-smi.exe` through interop for about 5 s. The card counts as shared if `memory.used` exceeds the M0 idle baseline plus VoxPop's own usage by more than about 1.5–2 GB, or a configured process is running. Scan WSL `/proc` and Windows command lines (through PowerShell interop) for LyreBird, ChapterStream's Chatterbox pool and Whisper, the Qwen LLM service and ComfyUI. Store the per-app "proceed (unproven)" choice, and write it into incident notes.
   - RAM: record each host's loading peak (`VmHWM`) and steady RSS; admission reserves the loading peak plus 4 GB. Expendable helpers (CPU NQ, Lab scorers, ffmpeg, DeepFilterNet3, JIT builds) set `oom_score_adj` between +500 and +800, and GPU hosts stay at 0. Prefer mmap or `low_cpu_mem_usage` loading. Optional: show Windows' available memory, and pause admission below about 2 GB.
   - VRAM: the free-VRAM check is device-wide, through WSL `nvidia-smi` or NVML, never `nvidia-smi.exe` per segment. Flag "possible VRAM spill" when RTF exceeds about twice the learned median for that model and voice. In M0, record the driver's CUDA sysmem-fallback policy, and check whether it affects WSL CUDA, without provoking a spill.
   - Arbitration: cost-aware dispatch (Now / After this chapter / Queue) with a minimum residency, for example 10 minutes, unless you force a switch. A dispatched command still waiting on a foreign lease can be withdrawn and re-dispatched in priority order. Interactive work shows wait estimates, opt-in long-context calls are capped while interactive work waits, and long waits raise a notice. Nothing pre-empts automatically.
   - Announced waits: expected load and reload times come from the measured per-engine load logs, and the button says what the action pauses (for example, the book render under Tier 1).
7. **The NQ judge and its M0 probe.**
   - The judge: faster-whisper large-v3 (`Systran/faster-whisper-large-v3` at `edaa852e`); the compute type per placement (CPU int8 or GPU fp16); `ctranslate2==4.9.2` exactly; `beam_size=5`, `condition_on_previous_text=False`, and fixed VAD and word-timestamp settings. A dedicated `nq` environment and worker, with Parakeet in it, or beside it if the pins conflict.
   - Every verdict records the judge: model and revision, compute type, CTranslate2 and cuDNN build, and device. A change of judge marks earlier comparisons as not comparable.
   - The CPU worker starts with `CUDA_VISIBLE_DEVICES=''` and `device='cpu'`, and a test asserts it never initialises CUDA.
   - Verdict states and transitions: pass, review, retry, uncertain and not run; "not run" is never shown as passed. Gate v1's behaviour before the second opinion exists. An empty transcript where VAD finds speech is uncertain, and derailed only if both ASRs hear nothing.
   - The probe, CPU int8 against GPU fp16: throughput against Chatterbox's generation rate; WER and CER on a labelled human-read set; transcript and word-timing agreement on fixed renders, including known-bad takes. Its decision rule, with starting values you confirm, is written before the run. large-v3-turbo (already downloaded) is only a candidate, adopted only if it proves as accurate as large-v3. No co-hosting in the cu130 parity clone.
   - NQ fixtures: their format, and their capture by the probe and the parity smoke test (script text, Whisper word rows with probabilities and timestamps, audio hash, your verdict).
   - Parakeet-TDT-0.6B-v2: add its weights to `setup/models.lock.json`, pinned to a commit (not downloaded yet). Its batching trigger and merge rule are needed by M2.
8. **The parity engine, its clone and the golden set.**
   - Static equivalence with ChapterStream's `tools/chatterbox_server/server.py`:
     - chatterbox-tts 0.1.7, English `t3_cfg`, with `ve`, `s3gen`, `tokenizer.json` and `conds.pt` from snapshot `5bb1f6ee`;
     - the patches: the T3 `max_new_tokens` cap (8× the text tokens, with a floor of 200), `output_attentions=False`, the `cfg_weight=0` guard, a conditioning cache, and the Perth watermarker on CUDA;
     - TF32 on; sampler defaults `min_p` 0.08 and `top_p` 0.92 (the library's are 0.05 and 1.0); `torch.manual_seed` immediately before `generate`;
     - raw float32 output with no peak normalisation; Multilingual V2 not loaded, unless you keep it (§19.15);
     - optional: the log-only repetition watcher and the start-up warm-up, neither of which changes seeded output.
   - The clone, with LyreBird's `setup-env.sh` as the template:
     - copy uv's CPython 3.12.13 into the app home and make a fresh venv;
     - `cp -a` the site-packages from `~/orpheus-tts-setup/chatterbox-env` (new inodes, never hard links into uv's cache), skip `bin/`, run everything with `python -m`, and never run uv or pip installs into it;
     - the lock is a sha256 manifest of every site-packages file, plus `pip freeze` and the recorded pin violations: the METADATA pins torch 2.6.0 and numpy<2, but torch 2.12.1+cu130 and numpy 2.4.4 are installed, with leftover cu12 dist-infos;
     - the smoke test verifies the manifest, torch's sm_120 arch list and the imports;
     - workers set `KMP_DUPLICATE_LIB_OK=TRUE`, and load the weights with `ChatterboxTTS.from_local(<snapshot dir>)` from VoxPop's cache, with `HF_HUB_OFFLINE=1`;
     - re-check the WSL-only facts (`pyvenv.cfg`, hard-link counts) before copying.
   - The golden set, in GPU window 1: about 10 texts × the new reference clip × 2–3 seeds. Store the audio, duration, and WER and CER from the NQ judge, and add ECAPA speaker similarity once the scorer exists. Compare by per-metric tolerances, never audio hashes. Re-run after any change to the parity environment, the NQ judge or a scorer.
9. **Environments, locks, caches and weights.**
   - The M0 environments: `control` (torch-free), `chatterbox-parity` and `nq`.
   - Python: one VoxPop-owned uv CPython per required minor version, pinned to a patch release (default 3.12.13) and copied into `~/.local/share/voxpop/python/`.
   - Locks: `uv pip compile --generate-hashes` with `uv pip sync --require-hashes` (the pattern `setup/download-models.sh` already uses for its tools venv), or an upstream `uv.lock` with `uv sync --frozen` or `--locked`. Sources at explicit commit SHAs in `setup-engine.sh`, never a `main` default.
   - `UV_LINK_MODE=copy` and a VoxPop-private `UV_CACHE_DIR`.
   - Caches: the Hugging Face cache under `$VOXPOP_MODELS/hf` (`HF_HUB_CACHE=$VOXPOP_MODELS/hf/hub` and `HF_XET_CACHE=$VOXPOP_MODELS/hf/xet`, as `download_models.py` sets), with `HF_HUB_OFFLINE=1` in workers. Per-worker `TORCH_HOME`, `TRITON_CACHE_DIR`, `TORCHINDUCTOR_CACHE_DIR`, `NUMBA_CACHE_DIR` and `XDG_CACHE_HOME` under `cache/`.
   - Worker-side modules import only the standard library, numpy and soundfile, and run on the oldest Python minor in use. Every environment contains numpy and soundfile.
   - Weights: `setup/models.lock.json` is the source of truth for revisions, and each engine the kit adds gets an entry; `models/MANIFEST.json` records verification; a revision change is deliberate and noted in `STATUS.md`. `t3_mtl23ls_v2.safetensors` is used only if you keep V2. Check whether master `ab55923` supports `from_local` with `t3_model='v3'`; if not, load offline with `from_pretrained`, since `refs/main` points at the pin.
10. **Engine-kit basics needed from the start.**
    - Health checks do no GPU work. Local engines: the environment exists and matches its lock, every pinned file is present according to `models/MANIFEST.json`, and an import self-check creates no CUDA context. Cloud engines: a key is present, with no paid call. The first-run checklist shows install size and expected time, and ZONOS3's compile warning until its compile cache exists.
    - The capability manifest includes the kit's probe results, and manifests and `ParamSpec`s are part of the versioned engine API.
    - `ParamSpec` v1 adds bool and choice types and a per-engine seed range; LyreBird's `MAX_SEED` of 2**63−1 doesn't fit every engine.
    - The seed schedule: seed = hash(base seed, item or segment id, attempt), recorded on every take.
    - The determinism probe (run on parity in window 1): the same text and seed twice in one process, and once each in two fresh processes. Classes: deterministic (identical, or within float tolerance); seed-reproducible (same transcript, duration within tolerance); seeded but not reproducible; seed-ignored. The class goes in the manifest. On paid engines, a cost estimate and your approval come first.
    - Capability tests (rule 10): rate changes the duration, pitch changes the median F0, and style is confirmed by your A/B. Set the threshold that counts as "measurable".
11. **Worker protocol v1.**
    - A `req_id` on every command and terminal event.
    - `ready` = {protocol, host, env_id, env_lock_sha, python, torch, cuda_available, cuda_initialized, tasks, models}, plus the host's expected-time bound.
    - M0 commands: `load{model_key, evict}`, `unload`, `voice.prepare`, `tts.generate`, `asr.transcribe`, `cancel`, `ping` and `shutdown`, plus lease events.
    - Result telemetry: sample_rate, duration, gen_s, rtf, vram_peak_mb, rss_mb, seed_used, model_rev, device and precision. Error codes add `voice_unknown`, `lease_timeout` and `hung`.
    - Hosts write float32 WAV on ext4 tmp; the engine runs QC, then encodes FLAC, recording any gain or clipping.
    - External servers start through a shim that arms PDEATHSIG (SIGTERM) and sets an ownership marker for the sweep.
12. **Fake workers.**
    - A `fault` request field (garble, truncate, repeat, insert, gap, oom, cuda, loadfail, slow, hang), honoured only by hosts started with `--fake`; real hosts reject it.
    - A deterministic, voiced fake TTS (harmonic bursts per word, gaps from punctuation, length from a per-voice characters-per-second band) that writes a sidecar of what it said, keyed by the audio's sha256.
    - The fake ASR gets only the WAV path and reads the sidecar, so the expected text never reaches it. Fake VAD and pitch are driven by the sidecar; pYIN may run on the voiced output, and Silero VAD is never loaded.
    - Fake incidents never read the real `dmesg` or Windows logs. A fake lease directory, and a `VP_FAKE_SEC_PER_SEC` speed knob.
13. **Test tiers and isolation.**
    - T0: the control venv with fakes, sockets limited to 127.0.0.1, and paid SDK constructors patched to raise.
    - T1, per environment: `<env>/bin/python -m voxpop_engine.gpu_worker --fake --selfcheck`, plus a torch import with `PYTORCH_NVML_BASED_CUDA_CHECK=1` that asserts no CUDA context. The CUDA self-check lives here, not in the torch-free control venv.
    - T2, opt-in (`--gpu`): refused unless your go-ahead flag is set, the real lease is acquired and the guard reports idle.
    - Isolate the home, lease directory, model and cache directories, and ports 8691–8694. Adapt LyreBird's e2e harness and the launcher's `--selftest`.
14. **Schema v1.**
    - Takes carry `engine_key`, `model_rev`, `env_lock_sha`, the host or patch version, device, precision, seed, the resolved parameters, `passes_json`, a generative flag and the spoken text (a sha256 is optional).
    - An incidents table, and a decision on the "block" level.
    - Voices: a source, a rights record and per-engine records (tweaks; NQ calibration such as pitch p95 and the characters-per-second band; readiness; derived reference artefacts). Presets and cloud voices bind to one engine.
    - The rights record: source type; label type (your own voice or a licensed person = Authorized Voice Replica; preset or designed = AI Voice; cloud); consent (a dated self-declaration, or whose voice, the signed consent file and its scope); a commercial-use flag; watermark; presentation (male, female, unspecified); based on a real person (who, and a consent reference). It maps to Google's narrator types and Kobo's options; ONIX is §9.10's.
    - Paths relative to named roots (`work:`, `library:`), and id prefixes.
    - SQLite `synchronous=FULL` for the whole database.
    - Later forward migrations: the spend ledger, the narration record, the title record and the Lab tables.
15. **Storage.**
    - Mirror circled, approved and paid takes in the background to `Library\Projects\<book>\takes\`, as FLAC keyed by take id (a content hash is optional).
    - Back up the database daily (14 kept), on chapter approval and before each migration.
    - Reconcile at start-up and after a restore: a missing file marks its take "audio missing", unknown files are quarantined, and approved segments are never regenerated automatically.
    - The purge keeps manifest-referenced, Lab and pilot takes, observes an age floor, and keeps the take row and recipe.
    - Disk checks read C:'s free space, because `ext4.vhdx` lives on C: and doesn't shrink by itself. Document a reclaim step you run (sparse VHD or compaction).
16. **Ports, identity and licences.**
    - Reserved ports as a set of ranges. Dev and test ports bind exactly, with no fallback. The launcher checks that ports are free on Windows' 127.0.0.1 and passes a candidate list, and `/api/health` returns a token that is new at each launch.
    - A rename checklist; a test that fails on `lyrebird|LB_|musicprompter` outside the docs; and a sweep test proving a LyreBird engine or worker `/proc` fixture is never matched.
    - Fonts: `@fontsource-variable/inter` and `@fontsource/jetbrains-mono`, or vendored woff2 files with OFL.txt; drop press-start-2p and vt323. Generate THIRD_PARTY_NOTICES from the npm and uv locks. VoxPop's own licence is private.
17. **Auth and the engine API.**
    - Renamed identifiers, and session rules. Dev mode (`--dev-no-auth`) keeps the Host/Origin checks that LyreBird's `auth.py:171` skips, refuses to load real keys and runs on mocks only.
    - The engine API is versioned and documented. v1 auth (launcher secret → nonce → cookie) leaves room for a separate token for a future outside client such as ChapterStream, whose work would go through VoxPop's queue and lease.
18. **Keys and secrets.**
    - Keys live only in a 0600 file in the WSL app home: never in the database (the settings table included), backups, events or SSE, logs or API responses. The UI only sees whether a key is set. One Settings form covers Claude, GPT, ElevenLabs and Google.
    - Redaction: a filter on log records and error messages. It covers exception text returned to the UI (LyreBird `app.py:130-135, 176-179`) and httpx's INFO request line, which logs full URLs under LyreBird's root INFO logger (`__main__.py:106`).
    - Worker and model-server environments are an explicit allowlist: PATH, HOME, LANG, cache variables such as `HF_HOME`, the worker settings and `VOXPOP_*`. Never cloud keys or HF tokens. This replaces LyreBird's `env = {**os.environ, ...}` (`worker_client.py:325`).
    - Google's key goes in the `X-Goog-Api-Key` header, never in the URL; ChapterStream's `google_tts.py:113-121` puts it in the query.
    - Claude's credentials come from the `ant auth login` profile in WSL (`~/.config/anthropic`; setup installs `ant`) or the key file, never shell exports. The launcher starts the engine with a non-login `wsl.exe --exec /bin/bash`, so exports never arrive, and the SDK lets `ANTHROPIC_API_KEY` override the profile, so the engine never exports one. Define which credential wins when both exist, and show the one in use in Settings.
    - Threat model: 0600 doesn't stop your own Windows processes reading the key file through `\\wsl$`.
19. **The paid-call guard.** Tests and dev mode refuse any real paid call: paid SDK constructors raise. After §19.5 is answered, a real call needs a one-shot approval from you. Record/replay fixtures per provider are hand-made until a real call has been approved and recorded.
20. **Appendices.**
    - **The port ledger.** One row per module in both audits' port-verdict tables (`chapterstream-narration-nq-audit.md:343-375` and `chapterstream-soundbooth-post-audit.md:376-415`). Each row gives the source module → VoxPop section and milestone, or "Dropped: reason". It includes rows for:
      - Soundbooth's "Generate a Chatterbox clip" (audit :62-63) → the Soundbooth port (§8);
      - the per-tier Google free-allowance meter, amber at 80% and red at 100% (audit :77) → the spend meter;
      - Serially's breath gate (`agate=threshold=0.06:ratio=2:attack=5:release=150`) and static EQ (`equalizer=f=8000:width_type=o:width=1.5:g=-4`) → optional Post filters, off by default;
      - `voices/*.wav` (25 files) → dropped (D3);
      - TrashFire's `useReadAloud.ts`, `sentences.ts` and `narrationSync.ts` → dropped (§19.16);
      - Azure, the Kokoro path, ElevenLabs' Projects API and its stock-voice list → dropped, with §16's reasons;
      - every Skip verdict → dropped, with the audit's reason.
    - **Errata to the LyreBird reuse note** (the plan wins where they differ): G5's "kill after 10 s… Verbatim" is superseded by the no-kill rule; "non-inheritable (Python's default)" holds only across `exec`; "pinned shallow clone" is wrong, because LyreBird defaults to `main`; the "`--no-deps` discipline" has one exception (a resolving MOSS install); "torch from the cu128 index" doesn't hold, because parity is cu130; `gpu.py`'s "utilization.gpu" is impossible in WSL (already overridden by §6). Cite LyreBird as `c:\repos\MusicPrompter@b9f631f`.
    - **The parameter mapping** for `docs/engines/`: parity maps Serially's settings 1:1 with `is None` checks; Chatterbox V3 takes the same plus `t3_model="v3"` and `language_id`; Google takes the voice name, `speaking_rate` and pitch (no pitch on Chirp 3 HD). It would also serve any later Serially import.

### 5.2 For later milestones

**M1: first chapter.**
- **One chapter-level alignment** serves the chapter proof, the sync files and, later, your recorded chapters.
- **Chapter proof.** The NQ judge, with NQ's settings, on the FLAC master, aligned to the expected spoken text. Blocking classes: a missing, duplicated or out-of-order segment, and words lost at splice points. Other differences are flagged at their timecode unless an accepted verdict covers them. The match-rate floor starts at 97% and is calibrated in M1c. A "not run" state, and a re-proof after master changes. The timing map, WebVTT/SRT and SMIL come from its alignment. Sync bar: anchors (every 4 words plus sentence starts) within p95 ≤ 0.5 s of the alignment; ChapterStream measured 0.48 s at 4-word anchors and 0.88 s at 10-word. Re-run as each engine completes its first chapter.
- **Mastering order.** Level match, then assemble with pauses; high-pass at 80 Hz; static gain to −20 dB RMS (ACX's definition), checking speech-only RMS too; compression only if the measured loudness range needs it; lay the bed at its absolute level; an oversampled true-peak limiter at −3.5 dBFS; encode, decode, measure. A missed target changes the speech gain and re-lays the bed. The output rate is pinned, and LUFS is reported only.
- **Bed and voice floors.** The TTS bed sits at about −68 to −64 dBFS RMS, never reaching −60; its source is your room tone or a synthetic bed. At casting, each voice's intrinsic floor after the planned gain is measured, and flagged above about −62 dBFS RMS.
- **Noise floor.** The minimum RMS over 0.5 s boxcar windows of the decoded samples, between the first and last aligned word, head and tail excluded. Not astats: its trough is an exponential average, and ffmpeg prints the label as "RMS through dB". A −inf, missing or unparsed value is "not measurable", and digital silence between the first and last speech is a bed fault.
- **Peak, head and tail.** The limiter ceiling is −3.5 dBFS true peak on the master; the decoded deliverable passes at sample peak ≤ −3.0 dBFS, with the overshoot reported. Head 1.0 s and tail 2–3 s in every profile. QA on the decoded files: head ≥ 1.0 s, tail ≥ 1 s, each ≤ 5 s, with tolerances for encoder delay so that a 1.0 s head passes both Author's Republic and Spotify; a Spotify head over 1.0 s is advisory. The fill is the bed (ACX, Spotify, Kobo, BookFunnel, INaudio) or digital silence (Author's Republic, Google).
- **Always mastered.** The debounce rule for re-mastering on the CPU lane, its priority against NQ, the "master updating" state, ACX meters in the Sound panel, freezing on approval, and which checks run on the frozen master and which on the encoded files in Deliver.
- **Render-queue durability.** Every paid send counts against the budget, retry cap and spend meter at send time, including infrastructure and post-restart re-sends. A "check before re-sending" state, with an ElevenLabs history lookup. Completion is a compare-and-set on (attempt, text_rev), and mismatched takes are stored as stale.
- **Retries.** Step 2 varies only temperature or top-p within a narrow band, never `cfg_weight`, exaggeration or rate. Takes from steps 2–3 always go to Review. Limits follow the determinism class: deterministic engines get 0; a Google family the probe finds non-deterministic gets 1.
- **Text.** Roman-numeral rules (regnal names, chapter and part headings) run before acronym expansion. Seed list for the global en-GB variant lexicon: schedule, lieutenant, aluminium, "zed". Edit scopes: line (performance layer), book lexicon, global lexicon or manuscript revision; proper nouns and repeated words default to a lexicon scope, and the stale count comes from the existing stale-segment logic.
- **Proof-listening gate.** At least 98% of the chapter's runtime heard, at up to 1.25×; for your own narration, an Edit pass and a QC pass. A log of played ranges, and the waiver text "not proof-listened". A patched span counts as heard only after a replay with at least 5 s of pre-roll and post-roll. Proof time is estimated at about 1.2× the runtime per pass.
- **Review keys.** Enter's reason chips (for example: Whisper misheard, fine as read, mispronounced, pacing, noise, other). The issue categories: pronunciation, performance, wrong voice, noise, join, pace; each mark becomes a QC-sheet row (chapter, mm:ss, snippet) and a fix item. An A/B key; 1–5 ratings in the Lab only.
- **NQ calibration protocol (M1c).** About 300 segments you label (pass or flag, and the type of defect), including planted derails, truncations, omissions and insertions, invented audio and hard names. Recall and false-flag rate per category, with confidence intervals. Gated categories: derailment, truncation, omission and insertion, invented audio, with starting targets of at least 95% recall and at most 20% false flags, confirmed by you before labelling. Heteronym and prosody misses are reported, not gated. Threshold changes are recorded per judge with the data behind them, and never loosened to let a model pass. The run sets the chapter proof's match-rate floor, and re-decides CPU or GPU NQ.

**M2: first book out.**
- **The title record.** Title, subtitle, series and number; contributors with roles, plus the narration record's voice labels; publisher or imprint; the audio edition's ISBN or store ID; language (en-GB); © and ℗ holder and year; release date; a base description plus per-store AI-disclosure lines; BISAC/Thema subjects and keywords; an explicit-content flag; a computed unabridged flag; chapter titles, each equal to its spoken header and at most 255 UTF-8 bytes. Prefilled from the DOCX core properties or the EPUB OPF, and from the detected copyright page.
- **Back matter and adaptations.** Narrate acknowledgements and about-the-author; skip, with a warning, the index, "also by" lists, excerpts, calls to action and URLs; skip, or move to the companion PDF, glossaries and bibliographies. A footnote policy per book: read as "Note: …" after the paragraph, or skip. The adaptation record: type (replace, insert or skip), span, reason and author-approved status. Skips beyond the front-matter convention, and skip adaptations, raise the "abridged" warning.
- **The pronunciation gate.** Candidates: the LLM scan's suggestions; capitalised words in no common-word or engine dictionary; Roman numerals; heteronyms the pass marks low-confidence (until the LLM pass exists, every occurrence of a fixed heteronym list). Decision states, bulk confirm, and the "render anyway" note. Lexicon entries carry a status (suggested, accepted, author-confirmed), a source and notes. An optional author query sheet (term, context sentence, proposed reading, answer). The concordance gives ±1 s of context, consistent-or-not marks, and counts as heard.
- **The production lock and canary.** The lock holds voice IDs and the reference clip's hash or embedding, the engine, the model revision, the environment-lock hash, the settings and the mastering-chain version. A "break lock" record with its note. The lexicon and normaliser are versioned, re-staling affected segments book-wide. The canary paragraph's metrics (speaker similarity, spectrum, pace) and drift thresholds; paid canaries confirm their cost first.
- **Segment level match.** Speech level measured on voiced frames and matched to the voice's book target, with per-direction offsets (whispered, shouted). Tolerance ±1 LU; gain only, capped at ±6 dB and flagged beyond. Segments under about 3 s are measured together with their neighbours.
- **Pauses and gaps.** Class ranges as in §9.8. Clamp only sentence, paragraph, dialogue-turn and scene gaps. Measure gaps from VAD and energy silences; alignment on the spoken form only assigns each silence to its boundary. Edit inside the longest silent run, keep breaths with their phrase, and use 10 ms fades. Edits inside a segment only behind a Lab A/B. The voice-change class applies only where a multi-voice split occurs.
- **Pace.** Flag a chapter whose articulation rate is more than ±6% from the book's median; 140–175 wpm is advisory. Correct pace per voice or project with the engine's native rate. Runtime estimates use about 9,300 words per finished hour.
- **Voice-consistency triggers and best take.** Per-segment ECAPA similarity to the voice's reference and to the chapter's running median, and the median-pitch offset from the voice's or character's baseline, with ECAPA running in the `nq` environment on the CPU. Until a voice is calibrated, the pitch check centres on its history, then the clip's median. Thresholds come from M1's calibration. Best take: not derailed, then confirmed word errors, then consistency (ECAPA similarity, pitch offset, duration z-score), then the score. NQ's parts shown beside the score: confirmed word errors per 1,000 words, and gaps over 0.6 s and over 2.0 s.
- **Parakeet's second opinion.** One batch per chapter in the `nq` environment, CPU by default: its batching trigger, and how its result merges into verdicts.
- **Delivery profiles.** Per profile: format, naming, head/tail fill, size cap (ACX 170 MB, units unclear; Kobo ≤ 200 MB per file) and package-total warnings (Kobo's 2 GB, offering a lower bitrate). Compute the CBR size before encoding. Split long chapters at the scene or paragraph break nearest the midpoint, adding a spoken "Chapter X, continued" header segment. Google's lossless files are 16-bit FLAC with TPDF dither. ID3v2 fields: title, album, author, narrator, track n/N, copyright. EPUB 3 Media Overlays join WebVTT and SRT.
- **Retail sample and Apple.** A 3–5 minute sample from chapter 1's first narrated sentence or a chosen scene, snapped to paragraph boundaries, with the profile's head and tail, 0.5 s fades, an advisory LLM screen for explicit content and spoilers, full file QA and your approval. Apple's `preview_start_index` is set to chapter 1's narration start on the partner sheet, with "Opening Credits" and "End Credits" chapters.
- **Deliverable checks.** Decoded duration within ±0.1 s of the master; channels; a decoded-against-master comparison, with no second ASR; the file list and order against the narrated sections, credits and sample; no mid-file silence over about 3.5 s outside approved scene breaks; an edge-click check (energy in the first and last 50 ms against the bed); cover checks (square, RGB, at least 3000 px, file size). Optional: header recognition, spot recognition, a SHA-256 manifest.
- **The QC summary,** per delivery (HTML or PDF): per-file results; chapter proof and listening coverage; accepted flags and waivers, with notes; adaptations; the book-wide spread of level, voice match and pace; the narration record and AI share; policy source dates. Plus a per-deliverable offset map, so outside "file + mm:ss" notes import into the pickup queue.
- **Labels and eligibility.** Each store's label wording is an editable value with its source and date; Kobo's variants are marked unverified. ONIX list 19 codes 05–08 with role E07; an Authorized Voice Replica uses code 08 with NameType 04 (the person's real name). Google's narrator subtypes and Kobo's options. Direct editions carry the APA wording in the spoken credits, the M4B narrator and description tags, ID3 comments and the BookFunnel description, removable only with a logged override. Eligibility: the per-book channel set (default: D2's channels); its inputs (narration record, licence class and consent, generative passes, TTS pickups in human-narrated books); the warning texts and the "test render only" override.
- **The LLM layer (§14).**
  - Server-side fallbacks: send `fallbacks: "default"` with the beta header `server-side-fallback-2026-07-01` on interactive calls only, never on Batches API requests, which reject it with a 400. Label it beta.
  - For every Claude call, store the requested model, `response.model` and any `fallback_message` in `usage.iterations`. Turns routed to the fallback model in the following hour carry no fallback block, so detect the switch by comparing `response.model` with the requested model. Show "served by <model>".
  - Price each call at the serving model's rates: fallback targets such as Opus 5 or 4.8 cost $5/$25 per million tokens, against $4/$20 for Opus 5.5, up to 25% more.
  - Refused batch items are stored as "refused (<category>)", with a one-click re-run as a single non-batch call, estimated first.
  - Model and effort per stage as advanced settings, with effort set explicitly, because Opus 5.5 defaults to "medium".
  - Record/replay fixtures per provider; coverage and insertion checks run offline.
  - The paid-call core: per-project budgets with a hard stop, the spend meter, and the router with its usage and cost log.

**M3: your voice.**
- **The recorder.** AudioWorklet PCM at 48 kHz/24-bit. `getUserMedia` with `echoCancellation`, `noiseSuppression` and `autoGainControl` all false, verified with `getSettings()`, with a warning if the browser ignored them. The ON AIR tally's state model.
- **Quiet room.** Which job classes pause (the GPU lane, CPU NQ, mastering, enhancement), pausing at the segment boundary, the time-to-quiet estimate, and the noise-floor settle rule before room tone. Session room tone is at least 30 s, looped with crossfades for fills.
- **Punch-and-roll.** At least 5 s of pre-roll, the key binding and the splice crossfade.
- **Recording setup and chain.** What defines a setup (mic, interface, gain, room); the chain and settings stored per book per setup; the reprocess rule; the logged-exception record; and how pickups are level-matched.
- **The edit list.** Delete; replace with room tone; breath reduction (default 6–12 dB); manual de-click and de-plosive; crossfade adjustment. Non-destructive storage, and timestamp re-mapping.
- **The human-narration NQ profile.** Which checks change (invented audio, duration band, gap thresholds, scene-break allowance); word-accuracy thresholds unchanged; no auto-retries; the calibration set from your recordings; the re-read and outtake detection algorithm, which keeps the last clean read, and the edit list it proposes.
- **Enhancement licences and the ACX preset.** DeepFilterNet3 (MIT/Apache-2.0), MossFormer2 SE/SR (Apache-2.0), LavaSR (Apache-2.0), Sidon (MIT) and UniPASE (MIT/Apache-2.0); Demucs weights (licence unclear) and audio-separator's RoFormer models (unstated) are evaluation-only until cleared. The preset: high-pass at 80 Hz, adeclip and adeclick, DeepFilterNet3 with atten-lim 12–20 dB, MossFormer2 SE for heavy noise, de-ess, two-pass loudnorm, the ACX check. Their weights join `setup/models.lock.json`.
- **Generative passes and the Audible lock.** NQ re-runs on every segment a generative pass touches, with a word-diff record for non-segment clips (for example, clone references against the guided script). In books you narrate for Audible, generative passes, TTS pickups and re-renders are blocked, with the message shown.
- **The test chapter.** Planted misreads (substitutions, omissions, a mispronounced name) and one re-read sentence; a full Edit pass (about 3× the runtime) and QC pass (about 1.2×); the ACX package with recorded credits; and a clone reference that passes the clip gate and loads in Chatterbox parity.

**M4: every engine and Lab v1.**
- **The safe-length probe.** The long-paragraph items rendered at 200, 350, 500, 1,000 and 2,000 characters × 3 seeds. The safe length is the longest at which skip and hallucination rates stay at the short-text rate (the Taming definitions: a skip is 10 or more consecutive deleted words; a hallucination is 20 or more consecutive substituted or inserted words). Three seeds catch only gross failures, so the value stays provisional until the pilot confirms it. Parity keeps ChapterStream's 350 characters.
- **The supervised-server template.** Per model: a config (command, a port in 8686–8689, environment), a `ParamSpec` and a lock file. It starts in its own process group, under the lease, with an ownership marker for the sweep. Stop = SIGTERM to the group, wait for every descendant to exit, then for VRAM to settle. Liveness only through an endpoint verified not to generate (an SGLang-style `/health` can run one); otherwise the check takes the lease. Server concurrency 1 where supported. Record wall-clock time per request and the device-wide VRAM delta measured alone, and flag pre-allocated memory. The same rules cover the ggml-CUDA fallback.
- **ZONOS3.** The engine, supervisor and server share the lease's open file description, and the supervisor locks it per request. The server runs in its own process group with recorded descendants, and stops by SIGTERM to the group, a wait for every descendant, then a VRAM settle. The sweep matches the `zonos3` environment path in the app home; the 8686 listener only corroborates, and its pid must be the supervisor's child. Streaming liveness: no audio for N s is a stall, and a 5xx or dropped connection is a possible incident. Memory: the budget is the device-wide delta with the server running alone (weights, KV cache, workspace; where the codec loads is unverified), measured once; `--memory-ratio` ≈ budget ÷ the free memory measured just before launch; refuse to start if the budget doesn't fit. The JIT warm-up runs once at setup with `MAX_JOBS` about 4 and its cache under the app home. Whether ZONOS3 accepts phonemes from you: if it does, map them through the lexicon's per-engine overrides; if not, mark them unsupported.
- **The Tier 2 probe.** Cases: (a) alternating generations; (b) context creation and load beside a resident idle process; (c) teardown beside a resident process; (d) a soak of 3 hours or more. Run it for every environment pair that would be enabled, including the cu130 parity environment and ZONOS3's server. Pass = zero incidents across at least 3 runs totalling about 3,000 alternations, accumulated across sessions. Monitored mode reverts the pair to Tier 1 at its first incident.
- **Derived references.** Chatterbox (parity and V3): a composite, primary clip first, then by SNR, with 0.25 s gaps and a 30 s cap. Qwen Base: the best 5–10 s clip plus its transcript, kept as a reusable clone prompt. VoxCPM2: 10–30 s, with the transcript for "ultimate" cloning or without it for controllable cloning. ZONOS3: a clip up to 60 s, or the saved 192-d `.npy` embedding.
- **Cloud engines.** Every cloud take stores the model ID, voice ID, request date and the provider's request IDs. Gemini-TTS's retry cap equals ElevenLabs' (1 by default, shown in the cost estimate). Chirp 3 HD is not auto-retried until the determinism probe classes it. In the Booth and Lab: the per-button estimate, a monthly studio budget, your confirmation threshold (unset means every paid run asks; chapter- and book-scale runs always ask) and Google's free allowance in the spend meter.
- **Per-engine acceptance.** As M4's exit in section 4, plus: rebuilding the environment from its lock gives an identical freeze. Regression: the parity engine's passages (M0's golden set) keep their NQ verdicts in a real-GPU run with your go-ahead, and Google's run against recorded responses unless you approve a real call.
- **NQ validation per engine.** Every NQ fail plus about 40 random passes per engine; the precision and recall calculation; the "validated" flag that gates reporting of yield and effective RTF; and the record of any per-voice change to the low-confidence penalty (value, evidence, your approval).
- **Lab v1.**
  - Listening copies: one format for every clip (48 kHz/24-bit FLAC), loudness-matched to −20 LUFS ±0.5 LU with true peak ≤ −3 dBTP, identical silence padding, opaque IDs, sides and order randomised server-side and logged, and the mode recorded on every trial.
  - Matched mode: every clip low-passed to the lowest shared bandwidth (about 11 kHz while 24 kHz engines are in the set), over the same constant bed at one fixed level. As-delivered mode: the default mastering chain and delivery encode, plus bandwidth extension where the production preset applies it.
  - Tests on fakes: nothing the browser receives (headers, URLs, file names, padding, metadata, silence durations) reveals the engine or its native rate; re-running a manifest with the fake engine and fake scorers reproduces identical records and reports. A real-scorer re-score check is a one-off probe within a stated tolerance, in a window you approve.
  - Shoot-out defaults: the passage-set size and the maximum number of candidates; the time estimate from measured load times (LyreBird measured 62–112 s per load), RTF and expected listening minutes. A small bundled starter set of public-domain British passages, with sources and licences recorded.
  - Records. System ID: a hash of the adapter version, model repo and revision (`setup/models.lock.json`), the weight-file SHA-256 where there's no HF revision (`models/MANIFEST.json`), quantisation, precision, the inference stack and its version, attention backend, environment lock hash, torch/CUDA/driver versions, settings and seed schedule. Input ID: the suite item's revision and text hash, the normaliser and splitter versions, the lexicon snapshot hash, and the reference clip's hash and transcript. The scorer-stack version (model, weights hash, library versions) is stored with every metric. Trial-level listening records (session, protocol, mode, both take IDs, sides and order, CMOS score, forced choice, dimension tags, replays, time), from which Bradley–Terry is refitted over all history. Each run writes a dated JSON report and a readable summary to `Library\Lab`.

**M5: benchmark, pilot and handover.**
- **The scorecard's statistics.** A bootstrap 95% interval of the per-passage paired CMOS difference: superiority when it excludes 0, non-inferiority when it lies within the stated margin. The trial count is fixed in advance, or a group-sequential design with pre-set looks and alpha spending; never an SPRT followed by a fixed-sample interval. About 47–49 non-tied forced choices detect a 70/30 preference at 80% power; about 85–90 for 65/35.
- **Your noise floor.** About 10% swapped repeats, and some same-model, different-seed null pairs, per session. The smallest meaningful CMOS difference is set above the null-pair spread. Repeats that disagree count as ties; a session whose repeats agree in sign less than about 75% of the time is flagged and left out of the fit.
- **Hard-gate margins.** The long-form catastrophic-failure rate uses the Taming definitions (skip, hallucination, and catastrophic = WER > 30%). Pronunciation-probe accuracy uses a Wilson interval, paired with the champion on the same targets. Defects NQ missed per finished hour are no worse than the champion's.
- **ABX and MUSHRA.** A non-significant ABX result is "inconclusive". A "no audible difference" claim needs 40 trials, where 26 or more correct rejects chance at p < 0.05 one-sided, with about 80% power at a 70% hit rate; 16 trials with 12 correct is only a quick check (45% power). MUSHRA runs only with a true reference (clean-up passes, bandwidth extension, codecs and bitrates, precision): at most 12 clips per trial, counting the hidden reference and both anchors (3.5 kHz and 7 kHz low-pass). A session is excluded if the hidden reference is rated below 90, or the mid anchor above 90, on more than 15% of items.
- **The pronunciation probe.** Each item holds the target word, the expected British reading (lexicon respelling and/or IPA), accepted variants and the likeliest wrong reading. The word is cued from word timestamps with §9.2's carrier and preview, at about 3 s per judgement. Results are per-engine accuracy with Wilson intervals, in both text conditions. Number, date and currency items store their accepted spoken readings (for example "three pounds four shillings and sixpence" and "three pounds four and six"), scored by exact match outside Whisper's normaliser; WER is reported relative to the human British reading's WER on the same item.
- **Join and pause metrics.** Per adjacent piece pair: |Δ median F0| in semitones, |Δ articulation rate|, |Δ integrated loudness| in LU, and ECAPA similarity across the join (only for pieces of about 3 s or more, or on windows spanning the join). Report the 95th percentile, and the share above thresholds set from the human reading, force-aligned and cut at the same boundaries. Joins are judged by ear on excerpts of at least 2 minutes spanning three or more joins. Pause lengths come from Silero VAD silences, with boundaries from Parakeet-TDT word timestamps on the spoken form, cross-checked with Whisper; validated once against about 50 hand-marked boundaries in the human reading, and reported only if the median boundary error is under about 50 ms.
- **Naturalness triage.** Report only Audiobox CE and CU: the per-sentence mean, and the 5th percentile labelled unvalidated. TTSDS2 gets a fixed, versioned British reference set (your recordings plus British LibriVox readers). List and licence-check every model TTSDS2 downloads; if any is non-commercial, TTSDS2 is lab-only.
- **Screen, seeds and tuning.** The screen: about 12 short items (names, numbers, heteronyms, dialogue) plus 2 long paragraphs × 3 seeds; it stops a model only on hard failures or pronunciation-probe accuracy, against the champion with set margins, and its paragraph pairs are descriptive. Seeds: 3 per short item and 10 for the long-form test, which feed automatic metrics only, on pre-normalised text; deterministic engines render once, and worst-of-N is compared only at a common N. Tuning budget per engine, parity included: for example at most 2 h of your time and a fixed render count, spent on a dev split kept apart from the suite and holdout, with settings frozen in the manifest before the run.
- **Canary set and holdout.** About 10 items with fixed seeds, queued at low priority under the lease after any change to an engine, environment, normaliser, splitter, NQ or scorer, shown in the queue and cancellable, and compared pairwise with the previous run against an alert threshold; a cloud canary runs only on approval, after a cost estimate. The holdout is about 20% of items, used only for promotion decisions; each use is logged, and it is refreshed with new passages after a set number of uses.
- **The pilot.** The NQ validation sample (every fail plus about 40 random passes per engine) gives precision and recall. Residual defects are typed as pronunciation, skip or insertion, artefact, or prosody. The pass rule: at least two chapters with unresolved flags and defects NQ missed no worse than parity's, within a set margin.
- **The lab environment.** One shared lab venv, split only where pins conflict. Known conflicts: Parakeet needs NeMo; SpeechBrain needs torch ≥ 2.7.1; TTSDS is tested only on Python 3.10–3.12; TorchCodec breaks older torchaudio I/O.
- **The handover report.** Each engine installed and tested, integrated but untested, or blocked; licences, ports, caches and rollback; configuration examples and sample audio; a short operator guide with start-up commands; unsupported features per engine and unresolved NQ limitations; the files changed outside VoxPop (the LyreBird lease patch); confirmation that parity and Google pass their regression set; the Tier 2 decision per host pair.

**M6: cast and multi-voice.**
- **The narration data model.** Book → section narrator → character voice or profile. Profile fields: the engine controls used, the minimum speaker similarity to the narrator, the pitch baseline for NQ, and the default direction, which per-line direction overrides.
- **Post settings.** Per voice (from M2): speed, pitch in semitones, tone filter, breath gate on/off, de-ess EQ on/off. Per line or character (M6): effect fields. Serially's values: agate threshold 0.06, ratio 2, attack 5, release 150; equalizer f=8000, width 1.5 octaves, g=−4.
- **The exit tests.** At least two attributed characters on different voices, with no two speakers in one call; a design-then-lock voice within a wSIM band you set, across 3 chapters; a book whose narrator and character voices come from two engines passes QA, with credits and labels naming every narrator; the LLM stages pass coverage and insertion checks on recorded fixtures, with no unapproved paid call.

**M7: scripts, podcasts and drama.**
- **Mix levels and timings,** from Serially (Soundbooth audit §2h and lines 309-314): music −28 dB base; ambience −22.78 dB with −4/−7 offsets; SFX −24.62 dB; stings −8 dB; segment SFX −12 dB. Music holds a mood for at least 20 s, with 1.2 s loop crossfades and 2 s mood crossfades. SFX last at most 5 s, with fades of at most 150/400 ms, placed 700 ms after the trigger. Beds fade in over 2.5 s and out over 4 s. The underscore sits at −19.42 dB, with 8 s fades and 10 s triangular loop crossfades. Stings as in Serially. The ducking parameters are VoxPop's own.
- **Asset resolution.** The local folder layout; an exact slug match, then fuzzy (Jaccard ≥ 0.35) in the same folder, then in sibling folders; LyreBird's export folder configured read-only.
- **Loudness presets.** Apple −16 LUFS ±1 with true peak ≤ −1 dBTP; Streaming/YouTube −14 LUFS with true peak ≤ −1.5 dBTP, LRA 11. Two-pass loudnorm with `-ar` pinned, measured after encoding. The podcast chapter-marker formats.
- **Auto-cueing and shows.** The ported prompts, with model and temperature through the §14 router; the cue-list schema; `sfx_banlist` applied after every path, single-pass and multi-chunk; coverage and insertion checks; a cost estimate. Show defaults: narrator, cast, default speed and filter, stings and their fades, segment padding and segment order.

**Later, only if §19.24 is yes: the file-only ChapterStream hand-off.** The chapter MP3 at 44.1 kHz, 192 kbps CBR; `narration_anchors` JSON `[{"w": word index, "t": seconds}]`, every 4 words plus every sentence start, strictly increasing, aligned to ChapterStream's display text; and the chapter-text hash that `register_audio` stores.

## 6. Decisions for you

### 6.1 Your answers of 2026-12-08

| §19 | Your answer | Where v0.3 applies it |
|---|---|---|
| 1. WSL2 | **Approved.** The engine and GPU hosts run in WSL2 Ubuntu; the launcher and the Chrome app window run on Windows, as in LyreBird | §3's runtime row is agreed; §5.1; §16's row gives the verified reasons; §19.1 is shown as approved |
| 2. Sales channels | **All of them:** Google Play, Kobo, Spotify, Apple Books (through a partner) and direct sales, and Audible with your own narration. Every delivery profile matters, and the own-voice path is a priority, not a late extra | §1 qualifies each route and makes your narration a priority; §3; §4.2's "Who narrates?" and Record step; §9.10's profiles and distributor gate; §11's full path; M2 builds every profile and M3 is your voice |
| 3. Serially voices | **Start fresh.** No import of the 25 voices and no read of ChapterStream's database. Parity is tested with a new reference clip | Rule 1; §3; §4.4's empty Booth; §7's golden set; §8's "Starting fresh"; §16's brief §3 row; M1 imports nothing |
| 4. Library location | **`C:\Users\david\Music\VoxPop`** | §3; §4.4's first-run checklist; §5.3 |
| 5. Cloud accounts | **Still open:** your ElevenLabs plan tier, whether to reuse the existing Google Cloud TTS key, and per-project budget caps | Rule 7 and §19.5: needed before the first real paid call, and every paid service is mocked until then (6.2) |
| 6. LyreBird and the GPU lease | **Patch approved.** Both apps share the lease. You see the diff before it is applied, and you commit it | Rule 1 (the one change to another app); §6 Rule 4, described honestly; lease v1's published contract; an M0 item whose scope follows §19.12 |
| 7. ChapterStream | **Wire in later too.** No ChapterStream changes now, but VoxPop's engine API is designed for a future outside client | Rule 1; §1's "Not in v1"; §5.1's versioned API; §7's manifests and `ParamSpec`s; §16; "Later" in §15 |
| 8. GPU probes | **Ask first.** Build against fake workers; ask for a GPU window when the probes and the Chatterbox smoke test are ready | Rule 12's real-GPU tier; §7; M0's two windows (§19.11); §19.8 and §15 say what each request includes |
| 9. Non-commercial Lab scorers | **Allowed, lab-only:** SQUIM-MOS, NISQA and SpeechJudge, in a clearly flagged lab-only mode, never in production QC. (Claude recommended permissive-only; you chose this) | §3; §5.1; §9.6 and §10 (production QC uses permissive models only); §13.2 (descriptive only); §17's licence row; M5's scorer environment |

### 6.2 Still open

The eight parts raised 17 questions once duplicates were merged. PLAN.md v0.3 lists them in §19, numbered 10–24, with the cloud accounts staying item 5 and the Booth and Lab threshold under it; this section uses the same numbers and order. Each has a default, and VoxPop builds to it until you answer. The recommended option comes first unless a question says otherwise.

**Needed in M0**

**§19.10 Milestone order: your narration (M3) before the remaining engines and Lab v1 (M4)?**
- *Why:* you made your narration a priority (§19.2), and it is the only route to Audible. M0's engine spikes test every engine on the 5090 early, so integrating them later hides no risk. But model testing is also a primary job, and Lab v1 now arrives fourth instead of second.
- *Options:* (a) as planned: first book out (M2), your voice (M3), then every engine and Lab v1 (M4); (b) engines and Lab v1 before your voice, so model testing comes sooner; (c) your voice straight after M1, before the first book, with its ACX packaging waiting for M2.
- *Default:* (a).

**§19.11 M0's GPU windows: may M0 add a second window for the engine spikes?**
- *Why:* you asked to be asked before any GPU work (§19.8), expecting one window for the probes and the Chatterbox smoke test. The plan adds a second window to test Chatterbox V3, Qwen3-TTS, VoxCPM2 and ZONOS3 on the 5090, so a failure shows up in M0 rather than M4. The weights are already on disk, so it costs only GPU time: a few hours, and ZONOS3 may need more.
- *Options:* (a) two windows in M0: parity, the NQ probe and baselines first, then the spikes; (b) parity and the NQ probe in M0, and the spikes at the start of M4; (c) everything in one longer window.
- *Default:* (a).

**§19.12 The LyreBird patch: should it also unload LyreBird's idle model before handing over the lease?**
- *Why:* sharing the lease stops the two apps generating at the same moment. But LyreBird keeps a model loaded for 10 minutes in balanced mode, or indefinitely in performance mode, and VoxPop starting a CUDA context beside a loaded model is the unproven case here. With sharing alone, VoxPop will often wait for LyreBird, or proceed unproven. Your approval covered sharing the lease, not changing when LyreBird unloads.
- *Options:* (a) share the lease only, as approved, and VoxPop's guard treats LyreBird's loaded model like any other app's (§19.13); (b) the patch also unloads LyreBird's idle model before it hands the lease to a waiting VoxPop. That is safer, but LyreBird then reloads on its next use (62–112 s measured for its models).
- *Default:* (a). The §19 editor had proposed (b) as the default; the integrated plan keeps to what you approved. Either way, you see the diff before anything is applied.

**§19.13 When another app's models are loaded on the card, what should VoxPop do before starting its own GPU host?**
- *Why:* Tier 1's safety evidence is for one GPU process alive at a time, so starting beside a resident idle process is unproven. ChapterStream stays untouched, and its Chatterbox pool can idle all day at about 5 GB per instance, so always waiting could block VoxPop for hours.
- *Options:* (a) wait and say who is on the card, with a one-click "proceed while <app> is loaded (unproven)", remembered per app and recorded in every incident note; (b) always wait until the card is clear; (c) always proceed, with a warning.
- *Default:* (a), as §6 Rule 4 now describes.

**§19.14 Several models at once: loaded together, generating one at a time?**
- *Why:* on 2026-12-04 you agreed that several models can stay loaded when there's room, and VoxPop allows it per pair of engines once a residency probe passes (§6 Rule 2). Two processes generating at the same moment is what crashed both on 28 Nov, so loaded engines take turns. This asks you to confirm that.
- *Options:* (a) confirm: concurrent generation comes only after its own probe and your explicit switch; (b) also run a concurrency probe now.
- *Default:* (a).

**§19.15 Chatterbox parity: English model only, dropping Multilingual V2?**
- *Why:* you asked for "Chatterbox v2 as in Serially". Under chatterbox-tts 0.1.7, the Multilingual V2 checkpoint's two-token repetition stop truncates real speech, and ChapterStream moved its one V2 voice back to English for that reason. Serially narrates with the English model, and V3 has its own engine for other languages. V2's weights are already downloaded, so keeping it would cost only interface complexity.
- *Options:* (a) parity is English `t3_cfg` only; V2 is dropped, and multilingual work goes to V3; (b) keep V2 on the parity engine, labelled experimental, Lab only and not for narration.
- *Default:* (a).

**§19.16 Do you sign off what VoxPop doesn't carry over from ChapterStream and Serially?**
- *Why:* you asked for "all of that" from ChapterStream and Serially. The port ledger accounts for every audited module, and §16 lists the only items not ported as they were: Read Aloud; Azure TTS; ChapterStream's Kokoro path; ElevenLabs' Projects API and stock-voice list; Serially's breath gate and static EQ, which become optional filters, off by default; and the code the audits mark Skip.
- *Options:* (a) sign off as listed; (b) name what you want back, for example Read Aloud as a pre-render read-through, or the breath gate on by default.
- *Default:* (a).

**§19.17 Will you ask PublishDrive, in writing, whether it accepts audiobooks narrated by self-hosted TTS models?**
- *Why:* Apple Books, Storytel and libraries take audio only through a distributor, and none has yet confirmed it takes audio from self-hosted models. PublishDrive publishes AI-narration rules for those stores, and its help page accepts AI-narrated audiobooks. VoxPop can't contact it for you.
- *Options:* (a) yes, PublishDrive first; (b) also ask Author's Republic; (c) leave those three channels out for AI-voiced books for now.
- *Default:* (a). Those three profiles wait for its answer, and every other profile goes ahead.

**Needed in M1**

**§19.18 NQ calibration targets: at least 95% recall and at most 20% false flags?**
- *Why:* M1c calibrates NQ against your labels on about 300 segments. It passes when the defects NQ is built to catch (derailments, truncations, missing or extra words, invented audio) meet targets set before labelling, so the bar can't move afterwards. Heteronym and prosody misses are reported, not gated, because Whisper can't hear them.
- *Options:* (a) at least 95% recall and at most 20% false flags; (b) stricter recall, for example 98%, accepting more false flags to review; (c) your own numbers, set before labelling.
- *Default:* (a).

**§19.19 Should a chapter need a full proof-listen before you can approve it?**
- *Why:* Whisper checks words, not performance: misplaced stress, the wrong character voice and bad joins all pass NQ. The Audible Studios method the plan cites uses full listens, and no retailer listens end to end. A QC listen takes about 1.2× the runtime, roughly 12 hours for a 10-hour book.
- *Options:* (a) required (§9.7): a full play-through (at least 98% heard, at up to 1.25×), or an explicit waiver printed on the QA report as "not proof-listened"; (b) optional, with listening coverage shown per chapter; (c) required only for books going to retail.
- *Default:* (a).

**§19.20 Default narrator engine for new projects: Chatterbox parity until you change it?**
- *Why:* v0.2 never named a default, though M1 is built on parity. Parity is Serially's engine and the proven baseline; the new engines are unproven on this card until their spikes and pilots. Nothing changes the default automatically, and the benchmark informs your choice.
- *Options:* (a) Chatterbox parity, changed only by you, typically after the benchmark; (b) no default: choose the engine in each new project.
- *Default:* (a).

**Needed in M2**

**§19.5 Cloud accounts:** your ElevenLabs plan tier (44.1 kHz PCM needs Pro), whether to reuse the existing Google Cloud TTS key, and the budget caps per project.
- *Why:* every paid call counts against a budget (rule 7), so this is needed before the first real paid call of any kind: ElevenLabs, Google, Claude or GPT. The first work that could use one is M2's script prep, then M4b's cloud engines.
- *Options:* (a) answer now; (b) keep every paid service mocked until the work first needs a real call.
- *Default:* (b). Everything stays mocked, and no real paid call is made, until you answer.

**§19.5, continued: paid runs in the Booth and Lab. May single lines skip the confirmation below a threshold you set?**
- *Why:* rule 7 wants an estimate before every paid run. A confirmation for every Booth line breaks the perform-and-listen loop, and Booth and Lab runs belong to no project budget.
- *Options:* (a) show the estimate on the button, and confirm only above your threshold (suggested $1) or for chapter- and book-scale runs, with a monthly studio budget for the Booth and Lab; (b) confirm every paid run; (c) no cloud voices in the Booth.
- *Default:* every paid run asks until you set a threshold. Recommended: (a).

**§19.21 Channel scope: does "all of them" include Storytel, library platforms, and INaudio for books you narrate?**
- *Why:* your answer named Google Play, Kobo, Spotify, Apple Books, direct sales and Audible. v0.2 also listed Storytel and library platforms, which need a distributor. INaudio takes no AI-voiced VoxPop book, but it is the main wide route for human narration. Each channel is a delivery profile to build and test.
- *Options:* (a) include Storytel, libraries, and an INaudio profile for books you narrate; (b) Storytel and libraries, but not INaudio; (c) only the channels you named.
- *Default:* (a).

**Needed later**

**§19.22 Which loudness should podcast masters use by default?** (M7)
- *Why:* v0.2 used Apple's podcast spec, −16 LUFS ±1 with true peak ≤ −1 dBTP. Serially masters podcasts at −14 LUFS / −1.5 dBTP, its streaming/YouTube target. v0.3 offers both as presets per destination (§12), so only the default is open.
- *Options:* (a) Apple −16 LUFS as the default, with "Streaming/YouTube (Serially parity)" at −14 as a preset; (b) Serially's −14 as the default; (c) choose per show, with no global default.
- *Default:* (a).

**§19.23 Should VoxPop also handle line lists, as LyreBird does?** (M7)
- *Why:* `STATUS.md` describes VoxPop as a "LyreBird for TTS". LyreBird's core workflow is a CSV/TSV or pasted list of lines, rendered as a batch of takes, with the best one starred and saved as a named file per line. VoxPop imports only manuscripts and scripts, so it has nothing like this for game lines, prompts or e-learning.
- *Options:* (a) a "Line list" project kind in M7; (b) add it early, alongside M1's first chapter, since it is cheap; (c) not in v1.
- *Default:* (a).

**§19.24 A file-only hand-off to ChapterStream?** (after v1) VoxPop would export a package you import into ChapterStream by hand: the chapter MP3 at its 44.1 kHz/192 kbps spec, anchors aligned to its display text, and the text hash.
- *Why:* the brief wanted ChapterStream's reader timing maps preserved. They are, because ChapterStream is untouched. A hand-off would let VoxPop-made books play in that reader, but it is new scope that neither your asks nor the brief require, and item 7 already plans engine access later.
- *Options:* (a) not built; item 7's engine access is the planned route; (b) yes, after v1; (c) yes, in v1, alongside delivery.
- *Default:* (a).

## 7. Accounting

### 7.1 Every finding, and what happened to it

All 119 findings were accounted for by their primary editors; none was left unaccounted. Counted once per finding, by what its primary editor did:

| Primary part | Findings | Applied | Partly applied | Deferred to `SPEC.md` | Not applied |
|---|---|---|---|---|---|
| 3.1 §1–§4 | 15 | 11 | 0 | 4 | 0 |
| 3.2 §5–§6 | 24 | 17 | 5 | 2 | 0 |
| 3.3 §7–§8 | 9 | 3 | 5 | 1 | 0 |
| 3.4 §9 | 23 | 21 | 1 | 0 | 1 |
| 3.5 §10–§12 | 7 | 7 | 0 | 0 | 0 |
| 3.6 §13 | 18 | 14 | 4 | 0 | 0 |
| 3.7 §14, §16–§19 | 6 | 4 | 2 | 0 | 0 |
| 3.8 §15 | 17 | 16 | 1 | 0 | 0 |
| **Total** | **119** | **93** | **18** | **7** | **1** |

- *Applied:* v0.3 does what the finding asks, as the verifier corrected it.
- *Partly applied:* some of it is in v0.3; the rest was decided against, overtaken by your decisions, or done in another section (7.2).
- *Deferred to `SPEC.md`:* the plan states the requirement, and section 5 holds the detail.
- The editors also kept 118 records of a finding owned elsewhere touching their section: 22 applied, 86 partly applied (their section's part only), 2 deferred to `SPEC.md` and 8 not applied there. With the primary records, that makes 237.

### 7.2 What was left out, and why

**Not applied (1).**
- traceability:F11 (line lists). Not audiobook production, so §9 is unchanged. It is §19.23 instead, defaulting to a "Line list" project kind in M7.

**Deferred to `SPEC.md` (7).** The plan states each requirement; section 5.1 has the detail.
- m0-build:F04, the parity clone procedure (item 8).
- m0-build:F05, environments, locks and caches (item 9).
- m0-build:F07, worker protocol v1 (item 11).
- m0-build:F08, fake workers (item 12).
- m0-build:F09, test tiers (item 13).
- m0-build:F10, schema v1 (item 14).
- m0-build:F15, ports, identity and licences (item 16).

**Partly applied (18): the parts not in v0.3.**
- fact-check:F03: the co-hosting probe in the cu130 clone isn't run, because co-hosting is dropped from v1 (G2). The memory part is applied as the verifier corrected it.
- fact-check:F10: the total of about 100 GB is unverified, so §5 doesn't cite it and §17 gives it only as an estimate. The fact-check's 577 GB free wasn't reproduced.
- fact-check:F15: the raw 2026-12-04 outputs can't be rebuilt, so M0 re-runs the checks into a dated note.
- gpu-architecture:F02: the patch doesn't make LyreBird unload before handing over; §19.12 asks, defaulting to sharing the lease only.
- m0-build:F12: §6 has the guard's design; scheduling it in M0 is §15's, and is done there.
- traceability:F03: overtaken by D3. The parameter mapping survives as a `SPEC.md` appendix.
- traceability:F10: no Serially-compatible splitter option (P9). The badge, default-engine and pilot parts are applied.
- fact-check:F08: Chirp 3 HD's determinism waits for the kit's paid probe, which needs your approval.
- fact-check:F14: §7's part is applied here, and §17's by its own editor.
- ux-simplicity:F08: the Booth's one-button Clean up is §11's, and is applied there.
- audiobook-pro:F03: per-profile head lengths are not adopted (P1).
- traceability:F14: the backlog order wasn't re-checked against the UK board, which needs a fresh read of the board.
- fact-check:F09: DNSMOS is not added as a CPU option, because its models carry no licence of their own; §19.9's point is overtaken by D9.
- lab-rigor:F02: the badge rewording is §7's, and is applied there.
- lab-rigor:F15: part (c) is §7's and §17's, and is applied there.
- traceability:F02: the full ledger lives in `SPEC.md`, not in a plan appendix (K4).
- traceability:F05: the file-only hand-off isn't built unless you ask (§19.24). The sync bar is in M1 and `SPEC.md`.
- sequencing-scope:F02: the per-engine NQ placement field isn't adopted (G1).

**Secondary parts not applied in a section (8), each handled elsewhere.**
- traceability:F03 in §1–§4: overtaken by D3.
- sequencing-scope:F01 and sequencing-scope:F15 in §7–§8: they belong to §15, and are applied there.
- traceability:F11 and sequencing-scope:F13 in §10–§12: line lists are §19.23, and your time is in §15.
- fact-check:F09 in §19: overtaken by D9.
- m0-build:F14 in §19: the probe's timing belongs to §6 and §15, and is applied there.
- ux-simplicity:F06 in §19: New-project eligibility belongs to §4 and §9, and is applied there.

**Findings no editor accounted for:** none.

### 7.3 Loose ends

While this note was written, the integration pass (`docs/PLAN.md` as saved at 17:44 on 2026-12-08) settled the inconsistencies found between the section drafts:
- the header now says draft v0.3, 2026-12-08;
- §1 no longer says that non-generative clean-up keeps a book "Audible-eligible"; §11 and M3 say it "keeps to VoxPop's clean-up rule" (fact-check:F12);
- §4.3 and §9.7 now share one set of Review keys: Enter accepts a flagged line with a reason, and X marks an issue at the playhead with a category (A2, A3);
- §19 numbers every open question (10–24), and §7's V2 question points to §19.15;
- §19.12 defaults to sharing the lease only, as you approved, where the §19 editor had proposed unloading LyreBird.

Still to do:
- Parakeet-TDT-0.6B-v2 and the enhancement models aren't in `setup/models.lock.json` yet. They must be pinned and verified before M2 and M3 use them.
- `STATUS.md`'s decisions table still calls the own-voice path "M4", from v0.2's numbering; v0.3 makes it M3.
- The "LyreBird scope" entry in Claude's memory index gives LyreBird's path as `c:\repos\LyreBird`, which doesn't exist; LyreBird is at `c:\repos\MusicPrompter` (m0-build:F13). Whoever maintains the memory should correct it.
