> **Interim version, kept for reference.** The first synthesis of the 2026-12-08 review, written at 12:58 just before a usage limit stopped that run. The v0.3 section editors worked from it. `2026-12-08-plan-review.md` supersedes it: that note records what PLAN.md v0.3 actually did with each finding, and where the two differ, it and PLAN.md win.

<!-- Review note: independent review of PLAN.md draft v0.2 -->

> Review note, 2026-12-08, produced by the `voxpop-plan-review-v2` workflow (run `wf_62a8c7a1-f7c`; Claude Code subagents). Eight reviewers read the plan through different lenses. An adversarial verifier re-checked every blocker and major finding, and an editor merged the results into this note. It replaces the 2026-12-04 review run (`wf_0a816b80-62c`), which was cut off before any reviewer finished and left no results. Line references are to `docs/PLAN.md` draft v0.2 unless stated otherwise. They are point-in-time: re-check them before relying on them.

# Review of PLAN.md draft v0.2 (2026-12-08)

## 0. About this review

**What was reviewed.** `docs/PLAN.md` draft v0.2 (2026-12-04), all 1,120 lines. The reviewers checked it against:
- the owner's asks and standing preferences;
- the source brief (*ChapterStream — Local narration upgrade, implementation brief*, 29 Nov 2026);
- the nine research notes in `docs/research/2026-12-04-*.md`, including their fact-check tables;
- read-only: LyreBird's code (`c:\repos\MusicPrompter` at `b9f631f`), ChapterStream's code and Chatterbox environment, and vendor references (ffmpeg, CTranslate2, mini-sglang, the Claude API reference).

Nothing was edited apart from this note. Nothing touched the GPU, and no paid call was made.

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

**How findings were verified.**
- Reviewers rated each finding blocker, major or minor: 119 findings in all.
- The verifier re-checked all 95 blockers and majors against the plan, the notes and, where needed, the code. Each got a verdict: *confirmed*, *partly* (with a corrected severity, a corrected fix, or both) or *refuted*.
- Result: 6 confirmed, 89 partly, 0 refuted. All 9 blockers came down to major, and 45 majors came down to minor.
- The 24 minor findings were not verified. They are marked *unverified* below.

**How this note was edited.**
- Refuted claims are dropped. No finding was refuted outright, but many were refuted in part. Appendix A lists those parts.
- Where the verifier gave a corrected severity or fix, that is what appears here.
- Duplicates across lenses are merged into one item (R01–R84). Each item keeps all its source ids, written `lens:Fnn`.
- Where lenses conflicted, the editor decided, using the ground rules (§2) and the owner's priorities: QC accuracy over speed; sleek and as simple as possible; standalone, with no runtime ties to ChapterStream or LyreBird. Section 2.0 lists those calls.
- After merging: 84 items, 41 major and 43 minor. No blocker survived verification.

**Owner decisions since v0.2.** On 2026-12-08 the owner answered §19 items 1–4 and 6–9 (`docs/STATUS.md:60-71`). This note applies those answers, and says where one overtakes a finding.
- **D1** WSL2 approved.
- **D2** All channels, plus Audible with your own narration. Every delivery profile matters, and the own-voice path is a priority.
- **D3** Start fresh: the 25 Serially voices are not imported. Chatterbox parity is tested with a new reference clip.
- **D4** Library at `C:\Users\david\Music\VoxPop`.
- **D6** Patch LyreBird to share the lease, showing you the diff first; you commit.
- **D7** Wire VoxPop's engines into ChapterStream later. VoxPop's engine API should allow a future external client.
- **D8** Ask first: build on fake workers, then ask for a GPU window.
- **D9** Non-commercial Lab scorers allowed, lab-only.
- **D5** (cloud accounts) is still open. It is needed before the first real cloud call.

## 1. Headline

The ten changes that matter most, most important first.

1. **Never hard-kill a GPU host mid-call, and give incidents an end state.** The LyreBird code that v0.2 reuses SIGKILLs workers in five places: command timeouts, `stop()`, the cancel watchdog, PDEATHSIG and the start-up sweep. That breaks Rule 5, and on this machine a hard kill is what leaves CUDA needing a WSL restart. Timeouts become a "hung" state you resolve; quit waits for the current line; PDEATHSIG becomes a drain. Incidents get a per-item retry cap, a settle deadline and a "GPU wedged: a WSL restart is your action" state. (R17, R18)
2. **One NQ judge for every engine.** Whisper can't run inside ZONOS3's server or the cloud engines, and a CUDA 12 CTranslate2 inside the cu130 parity environment is untested. NQ moves to its own `nq` environment with one pinned configuration, so verdicts mean the same for every engine. CPU int8 is the provisional default, and accuracy decides. (R20)
3. **No chapter is approved unheard or delivered unproofed.** Proof-listening becomes a recorded gate with an explicit waiver, made quick by one-key verdicts. A chapter-proof pass on the mastered audio catches words lost after take-level NQ, and TTS pickups re-take only the flagged line. (R39, R40)
4. **Your own narration gets a real path to Audible, and moves up.** Record whole chapters, align them to the manuscript, run NQ on human speech, catch outtakes, edit regions, and protect the recording from fan noise and browser processing. D2 makes this a priority. (R53, R54; Q1)
5. **Corrected milestones.** M0 gains `SPEC.md`, engine spikes, the foreign-GPU guard and the LyreBird patch. M1 splits into three slices with a real calibration protocol. "First book out" delivers every profile you chose. Your voice comes before the remaining engines, the benchmark follows them, and M5–M7 get exit criteria. (Section 3)
6. **Lease and residency done properly.** Lease v1 synchronises before release, holds through teardown, acquires without blocking, survives forks and reads the holder from `/proc/locks`. A foreign-GPU guard sees resident memory and Windows-side apps. Both land in M0. §19.6's promise that the apps "can't crash each other" is corrected. (R19, R22, R23)
7. **Audiobook craft.** Research pronunciation before the full render, with Roman-numeral rules and a concordance. Lock each book's production recipe. Level-match segments and flag voice drift per segment. Add dialogue pause classes. Keep a constant bed under TTS speech and compute the noise floor directly. (R35, R38, R41–R43)
8. **A Lab that is easy to use and hard to fool.** A light shoot-out for everyday testing, and a pre-declared scorecard where decisions are made. Listening copies that can't reveal the engine by bandwidth. A pronunciation probe, model and casting tracks, join metrics, NQ validated per engine, reproducible records, and voices that move between engines. (R32, R60–R68)
9. **Secrets and paid calls.** Dev mode keeps the Host/Origin checks. Workers never inherit keys. The Google key goes in a header, and Claude credentials come from the `ant` profile. Server-side Claude fallbacks run only on non-batch calls, recorded and priced at the serving model. (R73, R74)
10. **Data safety and provenance.** Circled, approved and paid takes are mirrored to the Windows library. Restores are reconciled. The purge spares anything a master or the Lab references. C: free space is the real disk limit. Schema v1 carries full provenance from day one. (R11, R12)

## 2. Findings by plan section

Each item gives its severity, the issue, the evidence, the fix, and its sources with verdicts. "PLAN.md:NNN" means draft v0.2. Research notes are named without their `2026-12-04-` prefix. LyreBird paths are relative to `c:\repos\MusicPrompter`. Severities are the verifier's corrected ones.

### 2.0 How lens conflicts were decided

| # | Conflict | Decision | Why |
|---|---|---|---|
| C1 | A recorded proof-listening gate (audiobook-pro) vs keeping review fast (ux-simplicity) | Gate on by default, with an explicit waiver printed on the QA report. One-key verdicts keep it quick | Rules 2 and 3. It costs your time, so Q5 asks you to confirm |
| C2 | A research-grade Lab (lab-rigor) vs "test models easily" (ux-simplicity, owner ask 5) | Two levels: a light shoot-out for everyday listening, and the rigorous scorecard only where a decision changes production (default narrator, M5 recommendation) | Simple where you explore; QC accuracy where it counts |
| C3 | An NQ placement per engine (sequencing-scope) vs one judge (gpu-architecture, m0-build) | One judge for every engine | NQ-derived numbers must be comparable across engines (rule 3, §13.5 pilot) |
| C4 | PDEATHSIG as an allowed hard kill (m0-build) vs a SIGTERM drain (gpu-architecture) | SIGTERM drain | Rule 5. A hard kill mid-kernel is what needs a WSL restart, which VoxPop may not run (rule 9) |
| C5 | The Tier 2 probe in M0 (plan) vs later, per pair (m0-build, gpu-architecture, sequencing-scope) | Run it when the first real host pair exists, per pair, then switch on in monitored mode | M0 has no real pair to test; it also shortens the M0 GPU window (D8) |
| C6 | Engine spikes in M0 (sequencing-scope) vs a short M0 GPU window (D8) | Spikes in M0, in owner-approved windows, timeboxed. A failure doesn't block M0 | §15 claims to retire sm_120 risk first; Q2 asks you |
| C7 | Delivery before engines (sequencing-scope) and D2's own-voice priority vs model testing early (§1) | First book out, then your voice, then the remaining engines. The swap is offered | D2; M0's spikes retire the engine risk anyway; Q1 |
| C8 | Drop the Master step (ux-simplicity) vs add a Mix step (traceability, ux-simplicity) | Drop Master; add Mix for scripts and podcasts; keep Review in every rail | Simpler rail; rule 3 needs Review everywhere |
| C9 | Re-render the neighbours of a pickup (plan, Audible Studios) vs the flagged line only (ux-simplicity) | TTS re-takes only the flagged segment. The neighbour rule stays for your recorded pickups | TTS segments are independent calls; protects circled takes; `production-spec.md:150` says regenerate the sentence span |
| C10 | Lock the whole recipe (audiobook-pro) vs fixing pronunciations mid-book | Lock voice, engine, settings and master chain. Version the lexicon and normaliser, and propagate changes | Consistency without blocking fixes |
| C11 | A pronunciation decision for every proper noun (audiobook-pro) vs simplicity | Gate candidate terms only, with bulk confirm and "render anyway" with a note | QC where it matters, little friction |
| C12 | Wait whenever foreign memory is resident (gpu-architecture) vs an app usable while ChapterStream idles all day | Wait and say why, with a remembered one-click "proceed (unproven)" that incident notes record | Safety with honesty (rule 2); Q4 |
| C13 | Five rooms (plan) vs four plus a search (ux-simplicity) | Four rooms plus a global search | "As simple as possible"; the Library room was in no milestone |
| C14 | A status strip full of internals (plan) vs one chip (ux-simplicity) | One chip with a details popover. Internals appear only when they block work | Simple, and nothing hidden |
| C15 | Port all of Serially's show audio (traceability) vs v1 scope | Port show defaults, auto-cueing, the layered mix, stings and underscore. Leave out SOF-only parts; the cue sheet becomes an optional export | You asked for podcast audio; SOF is legacy |
| C16 | Schedule Read Aloud (traceability) vs drop it | Drop it from v1, recorded in the port ledger | It was TrashFire's, and TrashFire is untouched; simplicity |
| C17 | Plain casting choices (ux-simplicity) vs four professional modes (audiobook-pro) | Keep all four modes, shown with plain names and one-line descriptions | Credits and narration records need the distinction; plain words keep it simple |

### §1 What VoxPop is for

#### R01 · Minor · Qualify each AI sales route
- **Issue.** §1 and §19.2 list Apple, Storytel, libraries, Kobo and Spotify as routes for AI-voiced books, without §9.10's caveats. The notes confirm each store's labelling rules, not a route for audio from self-hosted models.
- **Evidence.**
  - PLAN.md:46-53, :1098-1099.
  - `distribution-policy.md`:
    - Apple, Storytel and libraries need a distributor;
    - INaudio is closed to VoxPop output (:158);
    - Author's Republic doesn't publish which channels take AI narration (:64);
    - Kobo Writing Life can't reach libraries (:56);
    - Kobo's rules were seen only through the search index (:165);
    - Spotify's UK eligibility is unconfirmed (:103);
    - ACX says Audible "is working to accept third-party TTS" (:19, :152).
  - PublishDrive's help page (source S32, read 2026-12-08) accepts AI-narrated audiobooks for Apple Books, Storytel, OverDrive, Kobo, Google Play and Spotify, with the tool and voice declared. It says nothing about self-hosted models.
- **Fix.** Keep the list, but qualify each route:
  - Google Play and direct sales: direct, confirmed.
  - Kobo: direct, and likely, though the evidence is only search-index text. Its label wording is unverified; two variants have been seen.
  - Spotify for Authors: direct, Spotify only. UK eligibility, and whether self-hosted models count as a provider, are unconfirmed.
  - Apple, Storytel and libraries: through a distributor. Name PublishDrive as the first candidate, and confirm in writing that it takes self-hosted output before building its profile.
  - Add ACX's stated intent to accept third-party TTS. No date has been given.
- **Sources.** fact-check:F02 (partly, major → minor); audiobook-pro:F11 (partly, major → minor).

### §2 Ground rules
No item sits here on its own. Rule changes appear where they apply:
- Rule 10 gains a capability test before a control is shown (R29).
- Rule 7's estimate before every paid run needs a Booth and Lab threshold. That is your call (R75, Q7).
- §6 Rule 6 is widened to match ground rule 2 (R52).
- A no-kill rule joins §6 Rule 5 and §18 (R17).

### §3 Defaults

#### R02 · Minor · "Several models at once": say it plainly, and make M0 and M5 agree
- **Issue.** §3 marks the rule that GPU work runs one at a time as "proposed", but §19 never asks you to confirm it. M0 runs the Tier 2 probe and says its results "set the §6 defaults", yet M5 says Tier 2 "is switched on here".
- **Evidence.** PLAN.md:112, :308-318, :918, :993; STATUS.md:28.
- **Fix.**
  - Ask for a one-line confirmation (Q11): several engines stay loaded when VRAM and RAM allow, but generate one at a time. Concurrent generation needs its own probe and an explicit switch.
  - Switch Tier 2 on per host pair once that pair's probe passes (R23), not in M5.
  - While Tier 1 is in force, show the expected engine-switch time before a swap (R07).
  - Drop the reuse note's idea of a shared "tts-core" environment. It contradicts the brief's isolated per-model environments, and the pins conflict: Qwen pins `transformers==4.57.3` against parity's 5.2.0, and ZONOS3 needs torch cu128 against parity's cu130.
- **Sources.** traceability:F04 (partly, major → minor).

#### R03 · Minor (unverified) · Name the production default
- **Issue.** The plan never names the default engine for new projects, though the brief says to keep existing defaults. The default splitter matches the brief's "sentence-level", but it isn't Serially's splitter. So parity can only hold at the model call.
- **Evidence.** PLAN.md:367, :395, :487-489, :987; brief p.3 §5; `chapterstream-narration-nq-audit.md:110-125`.
- **Fix.** Add to §3: "Default narrator engine for new projects: Chatterbox parity, changed only by you, after M5." State that parity means model-call parity (R28).
- **Sources.** traceability:F10 (unverified). Its badge point is in R07 and its parity point in R28.

### §4 The experience

#### R04 · Minor · Ask who narrates and where the book will sell, at New project
- **Issue.** Some choices decide where a book can be sold: AI narration, generative passes, evaluation-only or no-consent voices, and a clone of your own voice. Each is marked where you make it. But nothing ties these marks to where *this* book is meant to go. The publisher, copyright line, ISBN and cover are not collected anywhere before Deliver.
- **Evidence.** PLAN.md:148, :149, :366, :429, :434-435, :554, :593-604, :610, :710, :726, :964-965; `distribution-policy.md:52`; `lyrebird-reuse.md:294-303`.
- **Fix.**
  - New project asks "Who narrates? AI voice / You / Both" (R53) and "Where will you sell it?", defaulting to your D2 answer.
  - Show a one-line eligibility result in the Cast step and at the 15-minute checkpoint.
  - Warn wherever a choice changes eligibility:
    - in projects meant for sale, grey out evaluation-only and no-consent voices, with a "test render only" override;
    - in a human-narrated book for Audible, generative passes and TTS pickups show "would make this book AI-narrated: not Audible";
    - creating a clone of your own voice says that books voiced by it are AI narration (Authorized Voice Replica), so they can't go to Audible or INaudio.
  - Add a "Book details" card for the publisher, copyright line, ISBN (optional) and cover. Prefill it from the DOCX core properties or the EPUB OPF, and from the detected copyright page. It feeds the title record (R46).
  - Create the Opening and Closing credits chapters at setup, so they are performed, NQ-checked and reviewed with the book. Their narrator label follows the narration record and is regenerated when the cast changes.
  - Deliver keeps the final check.
- **Sources.** ux-simplicity:F06 (partly, major → minor); ux-simplicity:F11 (partly, major → minor).

#### R05 · Minor · A simpler rail: drop Master, keep Review everywhere, add Mix for scripts
- **Issue.** The rail puts Review before Master. That contradicts rule 11 and the plan's own Review room, which already plays mastered chapters. "Master" leaves you little to decide, and scripts and podcasts have no Mix step.
- **Evidence.** PLAN.md:101, :148, :503-505, :526-536, :742-746; `lyrebird-reuse.md:428, 445`.
- **Fix.**
  - Books: Script → Cast → Perform (or Record) → Review → Deliver.
  - Scripts and podcasts: Script → Cast → Perform → Review → Mix → Deliver. Review stays, because it is the NQ proof-listen (rule 3).
  - Re-assemble and re-master a chapter on the CPU lane after its render pass and after each review change, debounced, showing "master updating" meanwhile.
  - Pause lengths, the room-tone bed, the processing chain and optional bandwidth extension move to a "Sound" panel. It opens from Review and from project settings, and has ACX meters.
  - Approving a chapter freezes its master and runs master-level ACX checks. Pre-delivery QA on the encoded files stays in Deliver.
  - Dropping a file into Projects proposes the project kind.
- **Sources.** ux-simplicity:F04 (partly, major → minor; its main claim refuted); ux-simplicity:F13 (partly, major → minor; rail part); traceability:F01 (rail part; see R56).

#### R06 · Minor · First run and empty states
- **Issue.** There is no first-run design and no empty states. "Notify you" has no channel. The benchmark sources are named but none is bundled. After D3, the Booth starts with no voices at all.
- **Evidence.** PLAN.md:147, :347, :818-819, :890-896; `lyrebird-reuse.md:107, 109`; LyreBird `launcher/LyreBird.cs:4022-4024` (tray balloons); STATUS.md:64, :66-67.
- **Fix.** Add a short §4.4.
  - Empty states, one primary action per room, matched to the milestone:
    - Booth: "Upload a reference clip" in M1. "Record a voice" and "Add a Google key" appear once those features land.
    - Lab: "Run the starter shoot-out" on a bundled set of public-domain British passages.
  - First launch shows a one-page checklist, and every step can be skipped:
    - the library path, prefilled (D4);
    - engines found by checks that don't touch the GPU, each with "Install · size · time"; ZONOS3 warns about its first-start compile;
    - keys, with Claude in the same form (`ant auth login` stays an alternative);
    - a mic check, once the recorder lands.
  - A returning user sees a Continue card and an overnight summary: lines rendered, lines that need your ear, failures and GPU incidents. The same summary goes out as a tray balloon or Chrome notification, using LyreBird's existing mechanisms.
- **Sources.** ux-simplicity:F03 (partly, major → minor).

#### R07 · Minor · One calm status chip, announced waits, honest badges
- **Issue.**
  - The status strip spec lists internals.
  - The "experimental" badge lifts only on the M5 pilot, which covers only "the strongest two" engines. Most engines would keep it for good, including the parity baseline and the cloud engines.
  - The waits you will feel are not announced before they happen: a Tier 1 swap when a preview jumps the queue, a reload after the 10-minute idle unload, and ZONOS3's first-start compile.
- **Evidence.** PLAN.md:153-157, :174-175, :303, :328, :365-367, :378, :499, :987, :1014; `lyrebird-reuse.md:172`; `target-models-verification.md:59-60`.
- **Fix.**
  - One status chip in plain words. It keeps the mock-up's GPU memory and queue figures and has a details popover. Lease and foreign-activity details appear only when they block work.
  - Announce swaps, reloads and compiles on the button before they happen, e.g. "Perform · loads VoxCPM2, about 90 s, pauses the book render" (R24).
  - Licence classes read "Commercial use OK / Conditions apply / Testing only". Channel rights stay separate: a book voiced by an MIT-licensed model still can't go to Audible.
  - Replace the global badge with a per-engine "Not yet piloted" tag. It shows wherever an engine is chosen as a narrator. It clears when that engine passes a §13.5 pilot: two or more chapters through the pipeline, with first-pass yield and unresolved flags no worse than parity's. It never blocks delivery. Chatterbox parity starts without it, as the production baseline.
  - Residency becomes one toggle, "Keep models loaded between jobs", once a Tier 2 probe passes.
  - The model and effort for each LLM stage move to Settings → Advanced, with defaults.
- **Sources.** ux-simplicity:F12 (partly, major → minor); gpu-architecture:F06 (UI part); traceability:F04 (item 3); traceability:F10 (badge part, unverified); sequencing-scope:F06 (badge part).

#### R08 · Minor (unverified) · One vocabulary and four rooms
- **Issue.** Terms collide:
  - "Cast" is both a room and a rail step.
  - "Library" is both a room and the Windows folder.
  - "Pickup" means both a re-render and recording yourself.
  - "Review" is a rail step, an NQ band and a segment state.
  - Perform, Render and generate all name one action.

  The Library room repeats what the other rooms show, and no milestone schedules it.
- **Evidence.** PLAN.md:117, :127, :129, :147-151, :168-169, :223, :474-475, :533-537, :657; `lyrebird-reuse.md:480-481`.
- **Fix.**
  - Four rooms: Booth (home), Projects, Voices (renamed from Cast) and Lab. A global search (Ctrl+K) over lines, takes, voices and projects replaces the Library room (C13).
  - Add a short user glossary to §4:
    - line, take and circle;
    - fix: new take, edit or record;
    - perform when the AI speaks, record when you speak;
    - review only as the rail step.
  - The NQ bands become Pass / Listen / Retry.
  - Drop "slate" and "block" from the UI.
  - Show casting modes with plain names (R37, C17).
- **Sources.** ux-simplicity:F14 (unverified); sequencing-scope:F15 (Library room part, unverified).

#### R09 · Minor (unverified) · Check the "sleek and simple" ask
- **Issue.** Ask 6 (sleek and simple, makes you feel like a sound designer) is designed in §4, but no milestone checks it. M1's Booth also lacks §4.2's quick controls, which arrive later.
- **Evidence.** PLAN.md:122-183, :147, :925, :963, :975, :995-997.
- **Fix.**
  - Add to M1's Done-when: using defaults only, you take a chapter from import to master in one sitting. Each screen has one primary action, every long job shows progress and can be cancelled, and keyboard triage works. You sign off a short walkthrough with screenshots of each room.
  - In §4.2, note which Booth controls arrive in which milestone.
- **Sources.** traceability:F12 (unverified).

### §5 Architecture

#### R10 · Major · Environments: layout, locks, caches and the parity clone
- **Issue.** The environment layout, lock format and cache policy are undefined. The LyreBird patterns the plan relies on deliver neither "pinned" nor "shared caches are read-only".
  - LyreBird defaults its sources to `main` and records the commit only afterwards.
  - It installs one backend with a resolving `pip install`.
  - Its workers get no cache variables.
  
  "Cloned from ChapterStream's working one" doesn't say how. The source environment breaks its own package pins (torch 2.6.0 and numpy<2 in the METADATA), so no lock file can describe it.
- **Evidence.**
  - PLAN.md:93-96, :119, :362, :374, :386, :401, :907-911.
  - LyreBird:
    - `setup/setup-backends.sh:9-10, 29, 32, 69-70, 72-79, 93`;
    - `setup/setup-env.sh:4-16, 24, 47-51`;
    - `engine/lyrebird_engine/config.py:358-364`;
    - `worker_client.py:325-343`;
    - `gpu_worker.py:50-54`.
  - ChapterStream `launch.sh:17` and `launch_pool.sh:41` (`KMP_DUPLICATE_LIB_OK=TRUE`).
  - chatterbox 0.1.7 METADATA; `tts.py:129, 168-178`; `mtl_tts.py:163, 202-219` (`from_pretrained` resolves `main`).
  - `chapterstream-narration-nq-audit.md:44-50`.
- **Fix** (`SPEC.md`, M0):
  - M0 environments:
    - `control`, torch-free;
    - `chatterbox-parity`, the clone;
    - `nq` (R20).
  - Python: one VoxPop-owned uv CPython per required minor version, pinned to a patch release (default 3.12.13) and copied into the app home.
  - Locks: `uv pip compile --generate-hashes` with `uv pip sync --require-hashes`, or the upstream `uv.lock` with `uv sync --frozen`/`--locked`. Sources at explicit commit SHAs, never a `main` default.
  - Set `UV_LINK_MODE=copy` and a VoxPop-private `UV_CACHE_DIR`, so nothing is hard-linked into a shared cache.
  - Caches:
    - `HF_HOME` = `VOXPOP_MODELS`, for setup and for workers;
    - per-worker torch, Triton, inductor, numba and XDG cache directories under the app home.
  - Worker-side modules import only the standard library, numpy and soundfile, and must work on the oldest Python minor version in use.
  - The parity clone follows LyreBird's `setup-env.sh`:
    - copy the CPython and make a fresh venv;
    - `cp -a` the site-packages and skip `bin/`;
    - run everything with `python -m`;
    - never install anything into the clone.

    Its lock is a sha256 manifest of site-packages, plus `pip freeze` and the known pin violations. Workers set `KMP_DUPLICATE_LIB_OK=TRUE`. Copy snapshot `5bb1f6ee…` into `VOXPOP_MODELS` and load it with `from_local`, so the revision pin is real.
- **Sources.** m0-build:F05 (partly, major); m0-build:F04 (partly, major → minor).

#### R11 · Major · Schema v1 carries full provenance from day one
- **Issue.** The only schema draft, in the reuse note, lacks columns the ground rules require. Its takes table has no model revision, environment hash, host or patch version, device, precision, passes or generative flag. It has no incidents table, and no "block" level although the plan's data model has one. Rule 6 provenance can't be back-filled once real takes exist. No milestone tests migrations, though your real data exists from M1.
- **Evidence.** PLAN.md:76-78, :84-92, :223, :348-351, :358, :450-451, :665-666; `lyrebird-reuse.md:292-363` (takes at :330-338; consent at :313), :370, :545.
- **Fix.**
  - From v1, takes carry `engine_key`, `model_rev`, `env_lock_sha`, the host or patch version, device, precision, seed, the resolved parameters, `passes_json`, a generative flag and the spoken text. A sha256 column is optional, for indexing.
  - v1 also has an incidents table, and settles the "block" level.
  - Paths are stored relative to named roots (`work:`, `library:`). Id prefixes follow the reuse note.
  - Schedule the later forward migrations: spend ledger, narration record, title record and Lab trials.
  - Set `synchronous=FULL` (R45).
  - From M1, a milestone exits only when the schema upgrade passes on the previous milestone's fixture database and on a copy of the latest backup. Refusing a newer schema comes with LyreBird's code.
- **Sources.** m0-build:F10 (partly, major); sequencing-scope:F09 (partly, major → minor; migration part).

#### R12 · Major · Keep circled, approved and paid takes safe
- **Issue.**
  - Every take lives only inside the WSL virtual disk, including circled, approved and paid ones, and only the database is backed up.
  - The purge doesn't spare takes that a master's manifest references.
  - The reuse note advised keeping takes on the Windows drive.
  - A restored backup can have rows without files, and files without rows.
  - "718 GB free in WSL" is space inside the virtual disk. That disk is a file on C:, which grows and doesn't shrink by itself.
  - Approved masters survive, because they live on Windows. The editable take layer, work in progress and paid takes don't.
- **Evidence.** PLAN.md:241-251, :260, :1041; `lyrebird-reuse.md:449-453, 538, 547, 625`. The virtual disk is `ext4.vhdx` on C:, which had 577 GB free on 2026-12-08 (fact-check's read-only check). `.wslconfig` has no sparse setting.
- **Fix.**
  - Mirror circled, approved and paid takes in the background to `Library\Projects\<book>\takes\`, as FLAC keyed by take id. The GPU never waits for it.
  - Back up the database when a chapter is approved and before each migration, as well as daily.
  - Reconcile the database against the files at start-up and after a restore:
    - a missing file marks its take "audio missing";
    - unknown files are quarantined, never deleted;
    - approved segments are never regenerated automatically.
  - The purge keeps any take that a render manifest references, and all Lab and pilot takes, which are the benchmark archive. It keeps an age floor, and keeps the take row and recipe when it deletes the audio.
  - Disk checks use C:'s free space, which limits both WSL and the library. Note that the virtual disk doesn't shrink, and offer a space-reclaim step that you run yourself.
  - Re-estimate the footprint. One reviewer puts it at about 100 GB of weights plus about eight torch/CUDA environments, not 35 GB (unverified). Download only the ZONOS3 files its server needs.
- **Sources.** gpu-architecture:F10 (partly, major); lab-rigor:F08 (purge part); fact-check:F10 (unverified); m0-build:F13 (take-storage part).

#### R13 · Minor · Worker protocol, fake workers and test tiers are SPEC decisions
- **Issue.**
  - LyreBird's worker protocol assumes music: answers are matched by queue position, `generate` requires a duration and a prompt, parameters can only be float, int or text, and every model shares one seed range.
  - Its fault tokens sit in the prompt. VoxPop normalises that text, and NQ compares against it.
  - Test tiers and isolation are undefined. The lease path sits outside the throwaway test home, so tests would contend with real renders.
  - The reuse note already anticipates most of protocol v1. These are details for `SPEC.md`, not design gaps.
- **Evidence.**
  - LyreBird:
    - `worker_client.py:90-92, 214-218, 329, 369-372, 545-609`;
    - `gpu_worker.py:75, 92, 464-508, 545-579`;
    - `config.py:163`;
    - `lifecycle.py:38-39`;
    - `SPEC.md:845`;
    - `py.sh:7`;
    - the e2e `harness.ts:5-13`.
  - PLAN.md:102, :116, :241, :298, :921, :1092.
  - `lyrebird-reuse.md:63-65, 199-214, 489, 502-505, 537, 582`.
- **Fix.** `SPEC.md` decides these (section 4, items 7–9):
  - protocol v1, with a `req_id` on every command and event;
  - a `fault` request field, honoured only by hosts started with `--fake`;
  - a fake TTS that writes a sidecar of what it "said", and a fake ASR that reads it;
  - fake VAD and pitch, driven by the sidecar. Loading Silero in tests breaks rule 12 unless you approve it;
  - test tiers T0, T1 and T2;
  - in tests, a lease path derived from the configured home. Fake mode refuses the real path.

  M0's Done-when lists the fault tests (section 3).
- **Sources.** m0-build:F07, m0-build:F08 and m0-build:F09 (each partly, major → minor); gpu-architecture:F13 (partly, major → minor).

#### R14 · Minor · Correct the LyreBird reuse note
- **Issue.** Followed as written, some reuse-note claims would lead the M0 build to break plan rules:
  - G5 "kill after 10 s… Verbatim" (R17);
  - "non-inheritable (Python's default)" (R19);
  - "pinned shallow clone" and "`--no-deps` discipline": LyreBird defaults its sources to `main` and has one resolving install (R10);
  - "torch from the cu128 index" for every environment: the parity environment is cu130;
  - gpu.py "also query utilization.gpu": WSL's `nvidia-smi` can't report utilisation. The plan already uses `nvidia-smi.exe` instead.
- **Evidence.**
  - `lyrebird-reuse.md:55, 86-87, 257, 532, 579-580`.
  - LyreBird `setup-backends.sh:29, 32, 69-70, 79, 93`; `gpu.py:20, 89-94`; `config.py:28`.
  - PLAN.md:281-282, :353.
- **Fix.**
  - Add an errata block (an appendix to `SPEC.md`, or the reuse note itself, when either is next edited).
  - Cite LyreBird as `c:\repos\MusicPrompter@b9f631f`. `c:\repos\LyreBird` doesn't exist. The stale paths are in the memory index entry "LyreBird scope" and in LyreBird's own `README.md:77,79`, `SPEC.md:837-838`, `py.sh:4` and `run-engine.sh:3`. They are not in the reuse note. Whoever maintains the memory index should fix that entry.
- **Sources.** m0-build:F13 (partly, major → minor).

#### R15 · Minor (unverified) · Copy hygiene: ports, identity strings and licences
- **Issue.**
  - LyreBird's port fallback walks from the dev port 8690 into the test ports 8691–8695.
  - The engine sees only WSL-side port conflicts.
  - Identity strings drive process matching: the sweep, the launcher's kill pattern, `wsl-procs.sh`, mutex names and the health id.
  - LyreBird is "UNLICENSED" and has no LICENSE file, yet the plan calls its fonts "vendored".
- **Evidence.** LyreBird:
  - `__main__.py:44, 168-174`;
  - `LyreBird.cs:62-63, 1539, 1565, 1714-1719`;
  - `lifecycle.py:38-39, 46`;
  - `storage.ts:9-10`;
  - `package.json`.

  PLAN.md:115, :139.
- **Fix.**
  - Ports:
    - reserve the ports as a set of ranges;
    - dev and test ports bind exactly, with no fallback;
    - the launcher checks that the port is free on Windows' 127.0.0.1 too, and passes a list of candidates;
    - `/api/health` returns a token that is new at each launch.
  - Identity:
    - a rename checklist;
    - a test that fails on `lyrebird|LB_|musicprompter` outside the docs;
    - a sweep test proving a LyreBird process is never matched.
  - Licences:
    - pin the fonts (`@fontsource-variable/inter` and `@fontsource/jetbrains-mono`, or vendored woff2 files with OFL.txt) and drop the pixel fonts;
    - generate THIRD_PARTY_NOTICES from the npm and uv locks;
    - choose VoxPop's own (private) licence.
- **Sources.** m0-build:F15 (unverified).

#### R16 · Minor · Machine baseline and the crash evidence
- **Issue.** "The fault is inside WSL's GPU paravirtualisation" goes beyond the evidence. The missing TDR event only rules out a Windows driver reset. The raw outputs behind §5.4 aren't saved anywhere, and the driver's sysmem-fallback setting isn't recorded.
- **Evidence.** PLAN.md:254-267, :278-280; `lyrebird-reuse.md:231, 286, 599`; `chapterstream-narration-nq-audit.md:386-388`; STATUS.md:12.
- **Fix.**
  - Reword: "Cause unknown. It was not a Windows TDR (no event 4101), and it has happened with one process and with VRAM nearly full."
  - Save the raw outputs as a dated research note and cite it from §5.4: the event-log query, port scan, `nvidia-smi`, `df`, and the CUDA and ffmpeg versions.
  - Record the driver's CUDA sysmem-fallback policy (R26).
- **Sources.** fact-check:F15 (unverified); gpu-architecture:F09 (sysmem part).

### §6 GPU and memory policy

#### R17 · Major · No hard kill inside a GPU section
- **Issue.** Rule 5 says a request is never hard-killed mid-generation (PLAN.md:353, repeated at :1029 and :1089). Yet the LyreBird supervision that v0.2 carries over kills workers in five places, and the reuse note keeps them "verbatim". Stock Chatterbox can't acknowledge a cancel inside a call, so the 10 s cancel watchdog would kill it. A call that never returns has no end state.
- **Evidence.**
  - LyreBird kill paths:
    - `worker_client.py:446-466`: any command timeout leads to SIGKILL;
    - `worker_client.py:276-292`: `stop()` kills 10 s after "shutdown";
    - `scheduler.py:58, 1050-1059`: the cancel watchdog;
    - `gpu_worker.py:1373-1387`: PDEATHSIG is SIGKILL;
    - `lifecycle.py:16-17, 41`: the sweep sends SIGTERM, then SIGKILL after 5 s;
    - the launcher's quit chain, `LyreBird.cs:1532-1559, 1621-1636, 2489-2566`.
  - PLAN.md:213, :216 (the sweep and PDEATHSIG are carried over) and :500 (cancel at a segment boundary). `lyrebird-reuse.md:63, 65, 189, 532` ("Verbatim").
  - chatterbox 0.1.7: `tts.py:208-217, 249` takes no cancel argument and runs up to 1,000 tokens, about 40 s. `t3.py:361-366` calls a per-token hook, and ChapterStream's `server.py:227-273` already installs a watcher on it.
  - `chapterstream-narration-nq-audit.md:391-394`: a hard kill leaves CUDA needing a WSL restart.
- **Fix.** Add a "no kill inside a GPU section" rule to §6 Rule 5 and §18, and specify it in `SPEC.md` (section 4, item 1):
  1. A timeout never kills.
     - The host is marked "hung", GPU admission stops and the lease stays held.
     - The engine dumps the host's stacks (`faulthandler` on SIGUSR1) and saves the evidence.
     - A notice shows the elapsed time and two choices: "Keep waiting", or "Stop it (may need a WSL restart, which you run)".
  2. Cancel takes effect at a segment boundary, as §9.5 says. The 10 s watchdog applies only outside GPU sections. An engine with a per-step hook may honour a cancel mid-call without being killed. For Chatterbox, install the hook at `T3HuggingfaceBackend.__init__`, as ChapterStream does.
  3. PDEATHSIG becomes SIGTERM, handled as a drain: finish, or abort at the next step; synchronise; release the lease; exit.
  4. Quit waits for an in-flight call, shown as "Finishing the current line…", for no longer than that call is expected to take. Only a Windows logoff or shutdown cuts it short.
  5. The sweep never SIGKILLs a lease holder, nor an engine whose descendant holds the lease (checked in `/proc/locks`). It sends SIGTERM, waits for the drain and reports. Orphans from a previous run that hold no lease may still be killed, and each kill is logged.
  6. Generate timeouts start when the lease is acquired.

  Each case gets an M0 fault test on fake workers.
- **Sources.** gpu-architecture:F03 (partly, blocker → major); m0-build:F01 (partly, blocker → major). Conflict C4 decided the PDEATHSIG point.

#### R18 · Major · Incidents need caps, a deadline and an end state
- **Issue.** Rule 5 requeues in-flight segments after every incident, with no cap. A "poison" line that triggers a fault can therefore halt a book, or loop all night. The only breaker is three incidents in 10 minutes, which a slow fault never trips. "Wait for VRAM to settle" has no deadline. On this machine, memory held by a crashed process has needed a WSL restart, which VoxPop may not run. Sleep and resume are not covered.
- **Evidence.**
  - PLAN.md:97-98, :341-347.
  - `lyrebird-reuse.md`: up to 2 attempts (:175), not carried over; loads take 62–112 s (:172); :256.
  - `chapterstream-narration-nq-audit.md:224` ("fails partway through a batch") and :391-394. ChapterStream's `CLAUDE.md:269`.
  - `C:\Users\david\.wslconfig`: `wsl --shutdown` "is also what releases GPU memory held by a crashed process"; `vmIdleTimeout=-1`.
- **Fix.**
  - Cap infrastructure retries at 2 per item. An item that is in flight at its second incident is quarantined ("suspected crash trigger: <engine>, <excerpt>"), and the queue carries on.
  - Pause the GPU lane after 2 incidents in 60 minutes while unattended, or after any incident soon after a restart. Back off between restarts.
  - After any restart, render a canary line and check that the audio is finite and non-empty before resuming.
  - Give the settle wait a deadline of about 120 s. Past it, or while the lease holder is still alive, enter a "GPU wedged" state:
    - the lane is paused and the evidence attached;
    - a notice says a WSL restart is needed, and that it is your action;
    - it lists what a restart would also stop: LyreBird, ChapterStream's Chatterbox pool and other WSL services.

    After the restart, VoxPop resumes paused.
  - Before a suspend, stop admitting work at a segment boundary. After resume, a canary must pass in a fresh host.
  - Add fake-worker tests: VRAM never settles; a poison-pill segment.
- **Sources.** gpu-architecture:F07 (confirmed, major); fact-check:F05 (confirmed, major).

#### R19 · Major · Lease v1: close the overlap windows
- **Issue.** The flock design has gaps. Some let two processes touch the GPU at once; others let the lease outlive the process using it.
  - CUDA is asynchronous, so a section can unlock while work is still queued.
  - Teardown is declared GPU-heavy, but the flock is released as the dying process closes its files, in no fixed order with the driver's teardown.
  - A blocking `flock` can't see a cancel or a shutdown.
  - "Not inherited by child processes" holds only across `exec`. A fork shares the lock.
  - The JSON note can go stale while the status strip still shows it.
  - The lease only covers one WSL distro and one user.
  - The path is fixed, so tests would contend with real renders.
- **Evidence.** PLAN.md:116, :155-157, :285-299, :1112-1113. `lyrebird-reuse.md:212-214` ("generate timeouts start at acquired" was not carried over), :256-258, and :520 (`os._exit` after CUDA errors). LyreBird `gpu_worker.py:1158-1190` runs one command at a time on the main thread.
- **Fix** (`SPEC.md` section 4, item 6):
  - **Release.** Every leased section ends with `torch.cuda.synchronize()` before it unlocks. For CTranslate2 and ONNX, the results must be back in host memory.
  - **Ownership.**
    - The engine opens one lease file description per host and passes it to that host.
    - The engine holds the lease through every host start, planned stop, idle unload, Tier 1 switch and crash, until it has reaped the host and VRAM has settled.
    - A host never tries to take the lease while the engine holds it for that host's shutdown; that would deadlock.
  - **Acquiring.**
    - Poll with `LOCK_NB` on its own thread, about every 100 ms with backoff.
    - Emit waiting, acquired, released and holder events.
    - A cancel or a shutdown aborts the wait.
  - **Forks.** Open the lock file with `O_CLOEXEC`, close it in `os.register_at_fork(after_in_child=…)`, and use the spawn start method in hosts.
  - **Holder.** Read the holder from `/proc/locks`, matched by inode. The JSON note gets a v1 schema (`v, app, pid, pid_start_ticks, host, purpose, since`). It is only advisory, and is shown only when its pid and start time match.
  - **Fairness.** After releasing the lease, yield briefly if a foreign waiter is noted, so the apps really take turns at segment boundaries. Log the longest hold for each section.
  - **Scope.** Document that the lease covers one distro and one user. At start-up, check that LyreBird resolves the same inode.
  - **Path.** The production path is fixed and shared with LyreBird. `VOXPOP_GPU_LEASE_DIR` is a dev and test override only, and fake mode refuses the real path.
  - **LyreBird.** Publish the same v1 contract for the LyreBird patch (D6).
- **Sources.** gpu-architecture:F05 (confirmed, major); m0-build:F06 (partly, major).

#### R20 · Major · One NQ judge for every engine
- **Issue.** Tier 1 says Whisper runs either inside each engine's process ("installed in each engine's environment") or on the CPU. The first option fails three ways:
  - ZONOS3's GPU work runs inside Zyphra's separate, uv-locked server. Co-hosting would mean a second CUDA process, or editing a locked environment.
  - The parity environment is frozen on torch cu130, but CTranslate2 4.9.1's Blackwell support is in its CUDA 12 builds. Mixing the two in one process is untested.
  - Cloud engines have no local process to co-host in.

  If placement is chosen per engine, each engine gets a different NQ judge. That would confound the §13.5 pilot and the M5 recommendation, which compare NQ yield across engines.

  Separately, the M0 probe can't measure "verdict agreement". The scorer is ported in M1, and labelled verdicts exist only after M1's calibration.
- **Evidence.**
  - PLAN.md:197-198, :303-307, :374, :386, :649-650, :831-835, :914, :929, :939, :1035.
  - `target-models-verification.md:49-52, 58-61, 73-74`.
  - `tts-evaluation.md:187`. CTranslate2's changelog for 4.9.1 (2026-11-22): "Add Blackwell targets to the CUDA 12 release builds". PyPI lists only a CUDA 12 build, and 4.9.2 is now current.
  - `chapterstream-narration-nq-audit.md:44-46`.
  - `lyrebird-reuse.md:209, 215-222`.
- **Fix.**
  - **One judge.**
    - Every engine is judged by Whisper large-v3 with a fixed compute type and device class, `ctranslate2==4.9.2` pinned, and fixed beam, VAD and word-timestamp settings.
    - It runs in a dedicated `nq` environment and worker. faster-whisper is never installed in an engine environment.
  - **Second opinion.** Parakeet also lives in the `nq` environment, or beside it if the pins conflict. It runs once per chapter as a batch, on the CPU by default, so a mismatch never forces a host switch.
  - **Placement.**
    - One global setting, never chosen per engine.
    - Provisional default: CPU int8, with `CUDA_VISIBLE_DEVICES=''`.
    - Accuracy decides (rule 3). If M1's labelled set shows GPU fp16 is materially more accurate, every engine moves to a dedicated GPU `nq` host. Under Tier 1 that host runs in chapter-level passes: TTS, then NQ, then retries.
    - Throughput can move NQ onto the GPU, but never onto a less accurate configuration.
  - **Records.**
    - Every verdict records its judge: model, compute type, CTranslate2 and cuDNN build, and device.
    - Thresholds are calibrated per judge.
    - Changing the judge marks earlier comparisons as not comparable.
  - **Co-hosting** is dropped from v1. It can return later as a measured optimisation, but only where the identical judge build fits.
  - **The M0 probe.**
    - It compares CPU int8 with GPU fp16 on three things: throughput against Chatterbox's generation rate; WER and CER on a labelled human-read set; and transcript and word-timing agreement on fixed renders, including known-bad takes.
    - The decision rule goes into `SPEC.md` before the run.
    - Verdict calibration stays in M1.
    - The probe saves its transcripts and word rows as NQ test fixtures.
  - **Scheduler.** From M1, generate and check are separate work items, so chapter-level passes need no redesign.
  - **Plan text.** Update §5.1 (:198), §6 Rule 2 (:304-307), §10 (:649-650), §15 M0 (:914) and §17 (:1035).
- **Sources.** gpu-architecture:F01 (partly, blocker → major); m0-build:F02 (partly, blocker → major); sequencing-scope:F02 (partly, major; its per-engine placement field gives way to the single setting, conflict C3); fact-check:F03 (partly, major; co-hosting part).

#### R21 · Major · ZONOS3: a server lifecycle and a real memory budget
- **Issue.** ZONOS3 runs as a supervisor around Zyphra's Mini-SGLang HTTP server, but the lease, stop, sweep and VRAM rules assume a single worker process.
  - If the supervisor crashes, or an HTTP request times out, the lease is released while the server is still computing.
  - An orphaned server keeps port 8686 and its VRAM. ChapterStream's AudioGen held 5.8 GB until it was killed by hand.
  - Start-up is GPU-heavy, with minutes of JIT compilation.
  - Rule 3 measures memory inside the worker, so it can't see inside Zyphra's server.
  - "Default 0.5 = 16 GB" misdescribes `--memory-ratio`. Mini-SGLang treats it as a share of the memory free when the server starts, minus the model's own memory. The 16 GB figure also leaves out about 9 GB of weights.
- **Evidence.**
  - PLAN.md:115, :197, :290-291, :323-324, :329-330, :378.
  - `target-models-verification.md:31-32, 49-52, 58-61, 70-74`.
  - mini-sglang `python/minisgl/server/args.py`, and `engine.py` `_determine_num_pages`: `available_memory = int(memory_ratio * old_free_memory) - model_memory` (read 2026-12-08).
  - LyreBird `lifecycle.py:9-12`.
  - `chapterstream-narration-nq-audit.md:380, 393-394`.
- **Fix.** Specify this before M4. The M0 spike uses only the process-group and memory rules.
  - **Lease.** The engine, the supervisor and the server share the lease's open file description, and the supervisor locks it for each request. If the supervisor dies, or a request times out, the lease stays held until two things are true: every server process has exited (or the server reports no running request), and VRAM has settled.
  - **Start-up.** Hold the lease from spawn until the server is ready. Warm the JIT cache once, at setup, with your go-ahead. Cap the compile jobs (`MAX_JOBS`) and keep the cache under the app home.
  - **Processes.**
    - Start the server in its own process group and record its descendants.
    - To stop it, send SIGTERM to the group, wait for every descendant to exit, then wait for VRAM to settle.
    - The sweep matches the `zonos3` environment path inside VoxPop's app home. A listener on 8686 only confirms the match, and VoxPop never kills a listener it didn't start.
  - **Health checks.** Use an endpoint verified not to run a generation (SGLang-style `/health` can run one). Otherwise the check takes the lease.
  - **Memory.**
    - Measure ZONOS3's budget once: the device-wide memory delta with the server running alone, covering weights, KV cache and workspace.
    - At each launch, set `--memory-ratio` to about the budget divided by the free memory measured just before launch. Describe the flag as "a share of free memory at start".
    - If the budget doesn't fit, refuse to start and say why. Don't demand an empty card.
  - **Concurrency.** Set the server's concurrency to 1 if it supports that; otherwise VoxPop is its only client.
  - **Liveness.** Stream responses. No audio for N seconds means a stall. An HTTP 5xx or a dropped connection counts as a possible device incident.
  - **Fallback.** The same rules apply to the ggml-CUDA fallback server. ZONOS3's NQ runs in the `nq` worker (R20).
- **Sources.** gpu-architecture:F04 (partly, major); fact-check:F03 (partly, major; memory part).

#### R22 · Major · A foreign-GPU guard that sees residency, built in M0
- **Issue.** The lease makes apps take turns. But Tier 1's safety claim is about *residency*: only one GPU process alive at a time.
  - **Other apps keep idle models loaded.**
    - LyreBird keeps its model for 10 minutes, or indefinitely in performance mode.
    - Each ChapterStream pool instance holds about 4.9 GB at rest.
    - ChapterStream's Windows Whisper stays loaded for 180 s after each use.
  - **Consequence.** When VoxPop starts a host, it is often probe case (b), which v0.2 calls unproven. §19.6's "can't crash each other" overclaims.
  - **Rule 4's guard falls short.**
    - It only checks whether the card is busy.
    - Its process list leaves out LyreBird.
    - From `/proc` it can't see Windows-side GPU users, such as ComfyUI and ChapterStream's Whisper.
  - **Schedule.** No milestone builds the guard, yet unattended renders start in M1.
- **Evidence.**
  - PLAN.md:275-277, :302-303, :316-318, :332-339, :912, :1112-1113.
  - LyreBird `config.py:343-345`, `scheduler.py:600-611` and `gpu.py:20`.
  - `chapterstream-narration-nq-audit.md:18-19, 211-212, 380-382`.
  - `lyrebird-reuse.md:281-282`.
  - STATUS.md:65.
- **Fix.**
  - Build the guard in M0, before any real render.
  - Before each context creation, and before taking the lease after a foreign holder, sample Windows `nvidia-smi.exe` through interop for about 5 s.
  - Treat the card as shared if either is true:
    - `memory.used` exceeds the M0 idle baseline plus VoxPop's own usage by more than about 1.5–2 GB;
    - a configured process is running. Scan WSL `/proc` and Windows command lines (through the existing PowerShell interop), and add LyreBird to the names.
  - If the card is shared, show who is on it and how much memory they hold, and wait. Offer a one-click "proceed while <app> is resident (unproven)". Remember the choice per app, and record it in incident notes (Q4).
  - Reword §19.6: the patch makes the apps take turns. It prevents the known crash only if LyreBird also unloads before releasing the lease while VoxPop is waiting (Q3), or once Tier 2 has passed its probe.
  - Schedule the approved LyreBird patch in M0, with the diff shown to you first (D6).
- **Sources.** gpu-architecture:F02 (partly, blocker → major); m0-build:F12 (partly, major); sequencing-scope:F12 (partly, major; guard and patch part).

#### R23 · Major · Tier 2 probe: honest bounds, real pairs, monitored switch-on
- **Issue.**
  - **Statistics.** After 500 clean alternations, the 95% upper bound on the failure rate is still about 0.6% per alternation (the "rule of three": 3/500). Tier 2 keeps an NQ host resident, so a book of 1,500–2,500 segments means thousands of alternations.
  - **Missing cases.**
    - Tearing one process down while another stays resident, as in an idle unload.
    - The real environment pairs: the cu130 parity environment beside the cu128 ones, and ZONOS3's server with its pre-allocated memory.
    - A soak run of several hours.
  - **Pass criterion.** "Repeated runs" is undefined.
  - **Timing.** In M0 only the parity environment exists, so the probe can't test a real pair. M0 runs it to "set the §6 defaults", yet M5 is where Tier 2 is switched on.
- **Evidence.** PLAN.md:250, :308-318, :328, :374, :916, :918, :993, :1116-1117; `lyrebird-reuse.md:264-271`; `chapterstream-narration-nq-audit.md:224`.
- **Fix.**
  - State the statistical bound plainly in §6.
  - Add the missing cases: a teardown beside a resident process; every environment pair that would be enabled; a soak run of 3 hours or more.
  - Define a pass: zero incidents across at least 3 runs, totalling about one book's worth of alternations (about 3,000), which can build up across sessions.
  - Enable Tier 2 one environment pair at a time, in a monitored mode. At the first incident it reverts to Tier 1 and records the incident.
  - Run the probe when the first real pair exists (M4), and again for each new host type. Switch a pair on as soon as its probe passes, rather than waiting for M5. M0 keeps only the Tier 1 measurements.
  - Give an honest time estimate when asking for the GPU window.
- **Sources.** gpu-architecture:F14 (partly, major); sequencing-scope:F12 (partly, major; probe part); m0-build:F14 (unverified; moves the probe out of M0); traceability:F04 (partly, major → minor; the M0/M5 mismatch).

#### R24 · Minor · Arbitration: show what a switch costs
- **Issue.** Under Tier 1, a Lab or Booth action on another engine forces a stop, a 62–112 s load, and then a reload. "Lab previews jump the queue" takes no account of that cost.
- **Evidence.** PLAN.md:303, :311-312, :499; `lyrebird-reuse.md:172, 535`.
- **Fix.**
  - A request that needs another host shows "Switching to <engine> pauses the book for about N min", with three choices: Now, After this chapter, or Queue.
  - A host stays loaded for a minimum time, unless you force a switch.
  - A command still waiting on a foreign lease can be withdrawn and re-sent in priority order.
  - Show a wait estimate. Cap opt-in long-context calls while interactive work is waiting.
  - Log lease wait and hold times. Raise a notice when something has waited more than N minutes. Don't add a ticket-and-yield protocol.
- **Sources.** gpu-architecture:F06 (partly, major → minor).

#### R25 · Minor · RAM: budget the loading peak
- **Issue.** Admission uses steady-state memory figures. But loading a model passes 5–9 GB of weights through host RAM, and ZONOS3's first start runs a JIT compile. If the 27 GB VM runs out, the OOM killer SIGKILLs the largest process, which is usually a GPU host.
- **Evidence.** PLAN.md:256, :322-328, :915, :1034; `target-models-verification.md:31-32, 59-60, 82-83, 122-125`.
- **Fix.**
  - In M0 and M4, record each host's peak RAM while loading (`VmHWM`) and its steady RAM. Admission reserves the loading peak plus 4 GB.
  - Expendable helpers raise their own `oom_score_adj` (+500 to +800): CPU NQ, Lab scorers, ffmpeg, DeepFilterNet3 and JIT builds. GPU hosts stay at 0, so the kernel kills a helper first.
  - ZONOS3's JIT compile runs once, at setup, with `MAX_JOBS` capped at about 4.
  - Prefer loading through mmap or low-memory paths where a library offers them.
  - Optional: show Windows available memory in the status popover, and pause admission below about 2 GB.
- **Sources.** gpu-architecture:F08 (partly, major → minor).

#### R26 · Minor · VRAM: memory pressure and silent spill
- **Issue.** Admission already predicts memory use (Rule 3 and the reuse note's budget, lesson G7). Two points are new:
  - The driver's system-memory fallback could turn over-allocation into a silent slowdown. Whether it applies to WSL CUDA is unverified.
  - Incident notes don't record memory pressure.
- **Evidence.** PLAN.md:254-256, :323-327, :352; `chapterstream-narration-nq-audit.md:222-223, 386-388`; `tts-evaluation.md:281` (c8).
- **Fix.**
  - The free-VRAM check is device-wide and counts other apps' usage. Read it from WSL `nvidia-smi` or NVML, not by running `nvidia-smi.exe` for every segment.
  - Tag a CUDA error that happens above about 90% of device memory as "memory pressure".
  - Record the driver's sysmem-fallback setting in §5.4. In M0, check whether it affects WSL CUDA, without deliberately causing a spill.
  - Flag "possible VRAM spill" when the real-time factor is more than about twice the learned median.
- **Sources.** gpu-architecture:F09 (partly, major → minor).

#### R27 · Minor · Observability for faults on the WSL side
- **Issue.**
  - Incident evidence is collected only after the fault.
  - Nothing records the GPU's state, or who held the lease, beforehand.
  - A hung host leaves no stack trace.
  - Lease waits aren't logged.
  - Overnight incidents show only inside the app.
  - Driver and WSL updates go unnoticed.
- **Evidence.** PLAN.md:155-157, :278-280, :347-351, :358; `lyrebird-reuse.md:286-288, 522`. This WSL kernel has `kernel.dmesg_restrict=0` (the verifier's read-only check), so the engine can read the kernel log today.
- **Fix** (in M0):
  - Check that the engine can read the kernel log. If it can't, every incident note says "kernel log unavailable". Stream `/dev/kmsg` from start-up, so dxg lines survive when the buffer wraps.
  - Keep the existing GPU poll as a rolling 60-minute buffer, attached to every incident. It holds:
    - from Windows `nvidia-smi.exe`: memory, utilisation, temperature, power, clocks and throttle reasons;
    - from WSL: available memory and swap;
    - the lease holder and anyone waiting.
  - Register `faulthandler` on SIGUSR1 in every host.
  - Log each lease's wait time, hold time, holder and purpose.
  - The tray sends a Windows notification for incidents, pauses and a wedged GPU.
  - Record the driver, WSL kernel and torch/CUDA versions at start-up. If any has changed, show a notice to re-run the smoke tests, with your go-ahead.
  - Count incidents per engine, as a Lab reliability metric.
- **Sources.** gpu-architecture:F12 (partly, major → minor).

### §7 Voice engines

#### R28 · Major · Define the parity engine precisely
- **Issue.** "Same text, voice and seed should sound like Serially" can't be checked as written:
  - VoxPop may never call ChapterStream (rule 1).
  - Serially's audio is post-processed.
  - After D3, no Serially voices are imported.
  - The listed patches leave out server behaviour that changes the output:
    - TF32 is switched on;
    - the sampler defaults are `min_p` 0.08 and `top_p` 0.92, not the library's 0.05 and 1.0;
    - `torch.manual_seed` is called immediately before `generate`.
  - The server also peak-normalises every output. VoxPop must not copy that.
  - Multilingual V2 truncates real speech under stock 0.1.7's two-token repetition rule, with or without the patch. ChapterStream switched that voice back to English for this reason.
  - M0 checks only "CUDA confirmed, finite non-empty audio". No milestone accepts parity, yet §17 cites "parity tests".
- **Evidence.**
  - PLAN.md:193, :374, :388-395, :921, :1031.
  - ChapterStream `tools/chatterbox_server/server.py:56-63, 203-216, 351-362, 372-390, 436-441`.
  - chatterbox 0.1.7: `tts.py:212-213`; `alignment_stream_analyzer.py:158-162, 174`.
  - STATUS.md:67.
- **Fix.**
  - In `SPEC.md`, define parity as matching ChapterStream's server exactly:
    - the English `t3_cfg` model and chatterbox-tts 0.1.7;
    - the five ported patches;
    - TF32 on;
    - `min_p` 0.08 and `top_p` 0.92;
    - `torch.manual_seed` immediately before `generate`;
    - raw output, with no peak normalisation.
  - Remove Multilingual V2 from the parity engine, or label it experimental and not for narration.
  - In M0, record a golden regression set on the new reference clip (D3). Compare later runs by duration, WER and speaker similarity within tolerances, not by audio hash, because GPU output isn't bit-exact.
  - Optional ear check: render a few lines in Serially yourself, from the same clip, text, seed and settings. Then run a 16-trial ABX test; fewer than 12 correct means you can't tell them apart.
  - Reword §7:395 and §17:1031 to "model-call parity, verified by the golden set".
- **Sources.** m0-build:F03 (partly, major); sequencing-scope:F03 (parity-check part); traceability:F10 (parity part, unverified).

#### R29 · Major · Engine kit: determinism, safe length, a server template and capability tests
- **Issue.** The kit's smoke test only checks that CUDA ran and that the audio is finite and non-empty. The Lab and the retry rules assume three things that are never measured:
  - **Seeds.** Qwen3-TTS has no seed argument. Google is deterministic, so its 3 or 10 "seeds" are identical renders. GPU runs aren't bit-exact.
  - **Safe call length.** §9.4 bounds Qwen and VoxCPM2 "per measurement", but gives no procedure.
  - **Controls.** The brief says to expose a control "only after testing". The plan declares capability flags but never tests them.

  The kit has no reusable pattern for engines that ship as servers; only ZONOS3 has one. Qwen Base needs an accurate reference transcript, and no milestone captures one.
- **Evidence.** PLAN.md:99-100, :364-367, :374-380, :400-402, :485-487, :507, :823, :947; `target-models-verification.md:51, 106, 137, 145`; `tts-landscape.md:26, 29, 40`; `lyrebird-reuse.md:538`; brief p.2 §3.
- **Fix.**
  - **Determinism probe.**
    - Render the same text and seed twice in one process, then once each in two fresh processes.
    - Classify the engine: deterministic; seed-reproducible (same transcript, duration within tolerance); seeded but not reproducible; or seed-ignored.
    - Store the class in the capability manifest. §9.5's retries and §13.4's seed lists follow it.
    - A deterministic engine renders each item once, and worst-of-N is compared only at a common N.
    - Google's probe is a small paid call, so it shows the cost and needs your approval.
  - **Seed schedule.** Each take's seed = hash(base seed, item or segment id, attempt), recorded with the take.
  - **Safe-length probe.**
    - Render the long-paragraph items at 200, 350, 500, 1,000 and 2,000 characters, with 3 seeds each.
    - The safe length is the longest at which skips and hallucinations stay at the short-text rate.
    - It stays provisional until the long-form run confirms it.
  - **Server template.**
    - Generalise ZONOS3's supervised server: an OpenAI-compatible or Omni endpoint, started and stopped under the lease. A new served model then needs a config, a `ParamSpec` and a lock file, not new code.
    - Record wall-clock time per request, and the device-level VRAM delta measured with nothing else on the card. Flag memory the server pre-allocates.
  - **Capability tests (rule 10).** A control appears only after a test shows it has a measurable effect: rate changes duration, pitch changes median F0, and style passes your A/B. Check whether ZONOS3 accepts phonemes from users. If it does, map them through the lexicon's per-engine overrides; if not, mark them unsupported.
  - **Reference transcripts.** Capture them, checked by Whisper, for every engine that needs one, in M4 at the latest.
- **Sources.** lab-rigor:F10 (partly, major); traceability:F06 (rule 10 part); sequencing-scope:F04 (transcript part).

#### R30 · Minor (unverified) · Cloud rows: split Google by family, and label estimates
- **Issue.** Every Google family is marked "deterministic", so none is ever retried. But Gemini-TTS is prompt-driven, has no documented seed, and developer-forum reports show varying output. The 5,000-byte limit applies to the other families; Gemini-TTS takes 4,000 bytes of text plus 4,000 of prompt, and its output is capped at about 655 s. "≈ $4.40 per finished hour" is the note's own estimate, and ChapterStream meters ElevenLabs at $300 per million characters, not the $80 list price.
- **Evidence.** PLAN.md:379-380, :515, :693; `cloud-tts-and-enhancement.md:28, 35, 41`; `chapterstream-narration-nq-audit.md:36-37, 507-508`.
- **Fix.**
  - Split the Google row by family.
  - Treat Gemini-TTS as non-deterministic, with capped paid retries.
  - Mark Chirp 3 HD deterministic only after a check that renders the same request twice (a paid call, with your approval).
  - Label the ElevenLabs cost per hour as an estimate, and drive budgets from your actual plan rate (D5).
- **Sources.** fact-check:F08 (unverified).

#### R31 · Minor (unverified) · Long-form WER figures need their qualifiers
- **Issue.** "5.4% → 35.2%" is the 0.6B model's worst result over 10 seeds on single prompts, scored by Parakeet. It is not a typical result for the 1.7B model the plan uses. §17 shortens it to "Qwen WER 5% → 35%" and gives no figures for VoxCPM2.
- **Evidence.** PLAN.md:376, :1032; `tts-evaluation.md:27-31, 275` (c2).
- **Fix.**
  - §7: "0.6B worst-of-10-seed WER 5.4% (under 500 words) → 35.2% (1,500 words or more), single prompts; the 1.7B model was not measured."
  - §17: add VoxCPM2's worst case, 35.0% (mean 18.1%) at 1,300 words or more.
  - Note that the Lab's own long-form test of the 1.7B supersedes both.
- **Sources.** fact-check:F14 (unverified); lab-rigor:F15 (Qwen part, unverified).

### §8 Cast: voices

#### R32 · Major · A voice is who it sounds like, and moves between engines
- **Issue.** "A voice is an engine, a source and settings" ties a voice's identity to one engine. Each engine has its own reference rules. So hearing your narrator on several engines, or moving a book to the engine the Lab picked, means building the voice again by hand for each engine. The brief asks to "map compatible parameters explicitly". This is a schema decision for M0.
- **Evidence.** PLAN.md:149, :374-378, :396-397, :409, :420, :822; `lyrebird-reuse.md:172, 310, 357-358`; brief p.2 §3.
- **Fix.**
  - **What a voice is.** "Who it sounds like": a source, a rights record and optional per-engine tweaks. The source is one of:
    - your clips with their transcript;
    - a locked design;
    - an engine preset;
    - a cloud voice ID.
  - **Portability.** Clones and locked designs can move; VoxPop derives each engine's input from them:
    - Chatterbox: the composite, primary clip first;
    - Qwen Base: the best 5–10 s clip plus its known text;
    - VoxCPM2: 10–30 s;
    - ZONOS3: up to 60 s, or the saved embedding.

    Presets and cloud voices stay tied to their engine.
  - **Engine choices.** The source picks Qwen's variant. Chatterbox parity and V3 appear as two separate "Available on" engines, with their parameters mapped explicitly.
  - **Per voice and engine.** Tweaks and NQ calibration (the pitch p95 and the duration band) are stored per voice and engine.
  - **Changing engine.** Moving a book's narrator to another engine marks its segments stale and re-runs the 15-minute checkpoint.
  - **"Hear on all engines".** Covers the installed local engines, after showing a load-time estimate. Cloud engines join only when you ask, after a cost estimate. Cloud clones (ElevenLabs, Google Custom Voice) are made only on request, because they send your voice to a paid service.
  - **Lab.** A Lab candidate becomes a voice on an engine.
- **Sources.** ux-simplicity:F02 (partly, major).

#### R33 · Minor · One new-voice flow, with no consent paperwork for your own voice
- **Issue.**
  - Clone-reference clean-up is offered in the Booth, but not inside Cast's guided flow.
  - The rights record groups "your own" voice with "signed consent" evidence. A clone without recorded consent can't be used for delivery, so your own clone would be blocked until you file consent for yourself.
  - The rights record lacks the voice attributes that Google's and Kobo's narrator types need.
- **Evidence.** PLAN.md:149, :415-420, :428-435, :697-730; `chapterstream-soundbooth-post-audit.md:32-34`; `lyrebird-reuse.md:172, 313`; `distribution-policy.md:55, 168`; `production-spec.md:195`.
- **Fix.**
  - One "New voice" flow:
    1. Record the guided script, or upload clips.
    2. Run the clip gate on the raw clips, offering a re-record in plain words. Denoising first would let noisy clips through, and cloning engines copy artefacts.
    3. Offer clone-reference clean-up as one before/after toggle, with the full chain behind "Adjust".
    4. Fill in the transcript from the known script.
    5. Rights.
    6. Preview.
    7. Save.
  - Rights default to "Your own voice", with a one-tick self-declaration that counts as recorded consent. The reuse schema already has a `self` value. Consent-evidence fields appear only for someone else's voice.
  - "Hear on other engines" is optional, with a time estimate.
  - In the Booth, "Clean up" is one button, and its presets become a question: "What's this recording for?"
  - Add two fields to each voice's rights record: its presentation (male, female or unspecified), and whether it is based on a real person (who, and a consent reference). Map them to Google's, Kobo's and ONIX outputs (R47).
- **Sources.** ux-simplicity:F08 (partly, major → minor); audiobook-pro:F15 (attributes part, unverified).

#### R34 · Minor (overtaken by D3) · Importing the Serially voices
- **Issue.** §19.3's three import options would have lost the original clips, the Google voice profiles and the pitch percentiles. D3 (start fresh) makes this moot.
- **Evidence.** PLAN.md:436-438, :926, :1010, :1102-1106; STATUS.md:67.
- **Fix.**
  - Remove §8's "Importing your Serially voices", M1's import and §19.3.
  - In §16, the brief's "preserve existing voices and settings" is met by leaving ChapterStream untouched.
  - Record the parameter mapping in `docs/engines/`, in case you ever want an import:
    - parity: one-to-one, with `is None` checks;
    - V3: the same, plus `t3_model="v3"` and `language_id`;
    - Google: voice name, speaking rate and pitch.
- **Sources.** traceability:F03 (partly, major → minor; overtaken by D3); sequencing-scope:F03 (D3 entry-gate part).

### §9 Audiobook production

#### R35 · Major · Research pronunciation before the full render
- **Issue.** NQ compares transcripts with the expected text, so it can't hear pronunciation.
  - Suppose a name is read as spelt, and Whisper writes it with the correct spelling. That error never reaches the uncertain-mismatch path.
  - Heteronyms, and words said differently in the US and UK (schedule, lieutenant, aluminium, "zed"), have the same spelling either way.
  - The heteronym pass is optional, and the LLM scan only suggests entries.
  - The ported acronym expander spells out unknown runs of 2–4 capitals. "Henry VIII" becomes "V.I.I.I." and "Chapter XIV" becomes "X.I.V.", and NQ passes both because they match the expected text.
  - Nothing stops a full render while proper nouns are undecided.
  - No tool supports the QC pass's "consistent names and accents".
- **Evidence.**
  - PLAN.md:76-78, :460-469, :503-505, :524, :667-675.
  - ChapterStream `tts_script_prep.py:32-71` and `book_import/parse.py:58, 139`.
  - `chapterstream-narration-nq-audit.md:97-98, 252-254, 358`.
  - `tts-evaluation.md:88, 236`.
  - `distribution-policy.md:57`: Storytel requires correct pronunciation and accent.
- **Fix.**
  - **A pronunciation gate before the full render, on candidate terms only (C11).** Candidates are:
    - the LLM scan's suggestions;
    - capitalised words that aren't in a common-word or engine dictionary;
    - Roman numerals;
    - heteronym occurrences that the heteronym pass marks low-confidence. Make that pass on by default once LLM stages exist; until then, use every occurrence from a fixed heteronym list.
  - **Deciding a candidate.**
    - Each needs either a lexicon entry, or "default reading confirmed" after a word preview in the voices that actually speak it.
    - Bulk confirm is allowed.
    - So is "render anyway". It is recorded on the QA report, as accepted flags are (PLAN.md:539).
  - **Lexicon entries** carry a status (suggested, accepted or author-confirmed), a source and notes. An author query sheet (term, context, proposed reading, answer) is optional.
  - **A concordance in Review.** Play every occurrence of a term or name back to back, with 1 s either side, and mark each consistent or not. A concordance listen counts towards proof-listening coverage (R39).
  - **Text rules.** Roman-numeral rules for regnal names and chapter and part headings, run before acronym expansion. An en-GB variant lexicon for engines that drift American.
  - **The 15-minute checkpoint** includes the pronunciation sheet, in the voices concerned.
- **Sources.** audiobook-pro:F04 (partly, major).

#### R36 · Major · Edits say where they apply, in one Script step
- **Issue.**
  - "E: edit the performance text" doesn't say where the edit applies. A per-line edit reaches neither the lexicon nor the manuscript, so a name fixed by hand in one line can be mispronounced again in the next forty.
  - NQ may not catch those other occurrences: proper nouns and lexicon words get leniency, and Whisper may "repair" a mispronunciation.
  - The §14 stages are each "optional, reviewable and diffable", but they share no review screen and no combined cost estimate (rule 7).
- **Evidence.** PLAN.md:148, :167, :447-451, :460-471, :476-477, :668-669, :689, :872-880.
- **Fix.**
  - **The first rail step.** Call it Script; renaming "Manuscript" is optional. It gets three panels:
    - Chapters: narrate or skip, front and back matter included;
    - Pronunciations: the lexicon, each entry with "hear it" in a carrier sentence;
    - Suggestions: one inbox grouped by type (pronunciations, heteronyms, speakers, direction). Accept all, or one at a time, with each line shown in context.
  - **One "Prepare script" button.** It runs normalisation plus whichever LLM passes you tick, after a single combined cost estimate.
  - **The E editor in Review** offers four scopes:
    - this line only (the performance layer);
    - everywhere in this book (the book lexicon);
    - everywhere (the global lexicon);
    - fix the manuscript (a new revision).

    It defaults to a lexicon scope for proper nouns and repeated words. It shows how many segments go stale and will be performed again, using the existing stale-segment logic.
- **Sources.** ux-simplicity:F07 (partly, major).

#### R37 · Major · Narration modes: one narrator with character profiles, dual, duet and full cast
- **Issue.**
  - There is no professional single-narrator mode. Solo reads dialogue in the narrator's neutral voice, and the only alternative swaps in other voices.
  - "Dual" is wrongly defined as a kind of dialogue casting:
    - in dual narration, each chapter or point-of-view section has its own narrator;
    - in duet narration, the viewpoint character's narrator reads the narration, and each character's narrator reads that character's dialogue.
  - The data model casts dialogue per character only.
  - Credits and the narration record assume one narrator ("narrated by [Narrator]", "the narration type"). ACX wants every narrator named, and each AI voice needs its own label.
  - No structured audition of the main characters comes before the full render.
- **Evidence.** PLAN.md:147, :149, :470-478, :503-505, :601, :621, :878, :962; `production-spec.md:29`.
- **Fix.**
  - Offer four modes, with plain names and one-line descriptions (C17):
    - **One narrator** (solo). One voice, plus a performance profile per character, applied from the dialogue attribution. A profile:
      - uses only controls the engine honours: ZONOS3 steering, Qwen or VoxCPM2 style text, ElevenLabs tags, native pitch or rate offsets;
      - keeps a minimum speaker similarity to the narrator;
      - has its own pitch baseline for NQ;
      - supplies the character's default direction through the LLM direction stage. Per-line direction overrides it.
    - **Two narrators, by chapter or viewpoint** (dual).
    - **Narration and dialogue split** (duet). The viewpoint narrator reads the narration, and each character's narrator reads that character's dialogue.
    - **Full cast.** A voice per character.
  - The data model becomes book → section narrator → character voice or profile.
  - Before the full render, audition each main character on their typical lines, and approve them with the 15-minute checkpoint.
  - Credits and the narration record list every contributor ("narrated by A and B", "performed by a full cast"). Each AI voice gets its own label and its share of the runtime.
- **Sources.** audiobook-pro:F08 (partly, major).

#### R38 · Major · A production lock for each book
- **Issue.** Nothing locks a book's production recipe.
  - Retry step 2, "a small change to a setting", can change Chatterbox's `cfg_weight`, which the plan itself calls the pace and accent control. One retried sentence can change accent mid-paragraph.
  - Retry step 3 renders a clause on its own, so it ends with sentence-final intonation. Take ranking has no prosody term to catch that.
  - Provenance is recorded, not enforced, and cloud engines are identified by model name only.
  - So a pickup made months later can sound different from the chapter around it.
- **Evidence.** PLAN.md:84-87, :93-94, :374, :379-380, :450-451, :506-511, :662-664; `chapterstream-narration-nq-audit.md:432`.
- **Fix.**
  - **The lock.** Set it at the 15-minute checkpoint. It covers:
    - voice ids, and the reference-clip hash or embedding;
    - engine, model revision and environment-lock hash;
    - settings;
    - the mastering-chain version.

    Rendering outside the lock warns you, and needs "break lock" with a note. The note goes into the narration record and onto the QA report.
  - **Lexicon and normaliser.** These are versioned, not locked (C10). An edit marks every affected segment in the book stale, and queues the re-renders under the lock.
  - **Retries.** Vary only the seed, plus temperature or top-p within a narrow band. Never vary `cfg_weight`, exaggeration or rate. Takes from retry steps 2 and 3 always go to Review.
  - **Canary.** Render a canary paragraph when the lock is set. Before each later pickup session, render it again, and compare speaker similarity, spectrum and pace. If it has drifted, offer to re-render the whole scene. On paid engines this needs the usual cost confirmation (rule 7).
- **Sources.** audiobook-pro:F09 (partly, major).

#### R39 · Major · Proof-listening is a recorded gate, and TTS pickups re-take only the flagged line
- **Issue.**
  - **A chapter can be approved without anyone hearing it.**
    - Approval needs only "no unresolved flags", J/K jumps between flags, and segments that pass NQ are never sent to you.
    - Whisper checks words, not performance. These all pass: misplaced stress, a question read as a statement, the wrong character voice, a bad join.
    - No retailer listens end to end, so VoxPop's proof is the only one.
    - The plan says it follows the Audible Studios two-pass method and that "your ears decide", but nothing records whether a chapter was heard (ground rule 2).
  - **TTS pickups re-render the sentences either side.** That is Audible Studios' rule for re-recording a human narrator. VoxPop's segments are independent engine calls, so the rule only adds cost: three times the cost on ElevenLabs, and pure waste on deterministic Google. It can also replace takes you circled.
  - **No verdict key.** M1's calibration needs your verdicts, but Review has no key to give one, and "1–5: rate" has no stated use in Review.
- **Evidence.** PLAN.md:72, :148, :164-170, :515, :522-539, :659, :756-758, :939; `production-spec.md:140-146, 150`; `chapterstream-narration-nq-audit.md:290`; `lyrebird-reuse.md:107`.
- **Fix.**
  - **Play-through.** Review plays chapters straight through by default, with flags highlighted, and logs the ranges actually played.
  - **Approval** needs one of:
    - a full QC pass covering at least 98% of the chapter's runtime, at up to 1.25× speed (defaults, not fixed rules);
    - for your own narration, a full Edit pass and a full QC pass;
    - an explicit waiver, printed on the QA report as "not proof-listened".

    Q5 asks you to confirm the default.
  - **Marking issues.** A key (for example M) marks an issue at the playhead, with a category: pronunciation, performance, wrong voice, noise, join or pace. It becomes a row on the QC sheet and a pickup item, just like an NQ flag.
  - **Verdict keys.**
    - Enter approves an unflagged line.
    - On a flagged line, Enter needs one reason chip: Whisper misheard, mispronounced, pacing, noise or other. The chip is both the acceptance note and a calibration label.
    - X marks a line wrong.
    - 1–5 stays in the Lab.
  - **Pickups.**
    - A TTS pickup re-takes only the flagged segment. "Re-take with neighbours" is there as an explicit option.
    - The neighbour rule stays for pickups you record yourself (C9).
    - Neighbours that changed are marked "listen again".
    - A patch's marks stay open until the patched span has been replayed with at least 5 s either side.
  - **The QC sheet** is the flag list, exportable as chapter, mm:ss and a text snippet.
  - **Also:** add an A/B key, and record pickups in a teleprompter overlay inside Review. Show the proof time, about 1.2× runtime per pass, next to the render ETA. Update §4.3's key list.
- **Sources.** audiobook-pro:F01 (partly, blocker → major); ux-simplicity:F10 (partly, major).

#### R40 · Major · A chapter proof after mastering, and checks on what ships
- **Issue.**
  - **No word check after take-level NQ.** NQ runs on each take, but the audio is changed afterwards and Whisper never hears it again. The changes include excisions, the seam pass, pause and room-tone fill, mastering, and generative bandwidth extension. An excision once deleted the word "eight".
  - **Bandwidth extension is unguarded.** It is generative, but unlike the rescue models it gets no ASR check.
  - **Pre-delivery QA is only technical**, yet M1's Done-when relies on it. It also doesn't check the decoded files against what was intended: their order, durations and clicks.
  - **Missing outputs.** There is no book-level summary, and no way to trace a retailer's "file N at mm:ss" note back to segments.
  - **No sync bar.** The plan ports anchors every 4 words, but sets no accuracy target for them.
- **Evidence.** PLAN.md:522, :536, :541-586, :598, :646, :720-722, :933-937; `chapterstream-narration-nq-audit.md:174-181, 243-244, 476-477`; `chapterstream-soundbooth-post-audit.md:432-433`; `production-spec.md:126-137, 140-147, 168`.
- **Fix.**
  - **Chapter proof.** After mastering, run Whisper large-v3 with the NQ judge's settings on the FLAC master, aligned to the chapter's expected spoken text.
  - **What fails delivery.**
    - A missing, duplicated or out-of-order segment, or words lost at a splice, fails delivery.
    - Any other difference not covered by an accepted verdict is flagged for review at its timecode.
    - The match rate must be at least 97% to start with; calibrate the threshold in M1.
    - If the proof didn't run, it shows "not run", never "passed".
  - **Generative passes.** Re-run NQ on every segment touched by bandwidth extension or any other generative pass.
  - **Timing outputs.**
    - Build the delivered timing map, WebVTT/SRT and SMIL from this alignment.
    - Accept the timing map when the anchors have p95 ≤ 0.5 s against the full word alignment. ChapterStream measured 0.48 s.
    - Re-run the check as each engine completes its chapter.
  - **Deliverable against master.** Check each encoded file against its master: decoded duration within ±0.1 s, channels, and a comparison of the decoded audio with the master. Don't run ASR a second time.
  - **Cheap content checks** on the decoded files:
    - the file list and order match the narrated sections, plus credits and sample;
    - no silence longer than about 3.5 s mid-file, outside approved scene breaks;
    - an energy check at file edges for clicks;
    - cover checks.
  - **Book-level QC summary**, one per delivery: per-file results, accepted flags with their notes, the narration record and AI share, and the dates of the policies used. Also record each deliverable's offset from its master, so outside QA notes can be imported into the pickup queue.
  - **Done-when.** Add "passes chapter proof" to M1 and M2.
- **Sources.** traceability:F08 (partly, major); audiobook-pro:F05 (partly, major → minor); traceability:F05 (sync-bar part; partly, major → minor).

#### R41 · Major · Room-tone bed, mastering order and noise-floor measurement
- **Issue.**
  - **Digital silence under speech.** The plan offers digital silence as the bed under TTS narration. Every engine and cloned voice has some background noise during speech, so a background that drops to absolute zero between segments makes the on/off effect the plan itself forbids. ACX says audio should never drop to absolute zero.
  - **Unclear order.** The plan doesn't say whether the bed goes in before or after levelling. The ported chain levels the assembled chapter, so a bed laid first would be raised with it.
  - **Loudness targets.** Levelling uses LUFS loudnorm, but the targets are ungated RMS. The ported chain also uses LRA=7 with linear mode and never checks the second pass. ffmpeg falls back to dynamic mode when the source's loudness range exceeds the target.
  - **Noise floor.** The ported check reads astats' "Noise floor dB" and counts a missing value as a pass. With local ffmpeg 8.1.1, a −48 dB RMS noise bed after 1 s of digital silence reported "Noise floor dB: -inf". It would pass while 12 dB over ACX's limit.
- **Evidence.** PLAN.md:72, :549-575; `production-spec.md:124, 187, 191`; `chapterstream-soundbooth-post-audit.md:183-184, 195, 201-203, 388, 477`; ChapterStream `acx_audio.py:100-105, 135-138, 154, 225-228`; `lyrebird-reuse.md:425`; `cloud-tts-and-enhancement.md:106-108`.
- **Fix.**
  - **Beds.**
    - No digital-silence bed under TTS speech. Use digital silence only at the outer head or tail, where a channel asks for silence.
    - Fill gaps in your own narration with room tone from the same session, processed through the same chain.
  - **Order:**
    1. Per-segment level match (R42).
    2. Assemble with pauses.
    3. Static gain to −20 dB RMS, checking speech-only RMS too.
    4. Lay the bed at its absolute level.
    5. True-peak limiter at −3.5 dBFS.
    6. Encode, then decode and measure.
    
    If a level target is missed, change the speech gain and lay the bed again; don't apply gain to the mixed result.
  - **Voice floors.** At casting, measure each voice's background noise after the planned master gain. If it is above about −62 dBFS RMS, flag the voice: clean the reference or recast. Don't raise the bed. The bed stays at about −68 to −64 dBFS and never reaches −60.
  - **Measuring the noise floor.**
    - Compute it directly from the decoded samples: the lowest RMS over any 0.5 s window between the first and last aligned word, ignoring the head and tail.
    - Don't use astats for this. Its trough is an exponential average. ffmpeg also prints the label as "RMS through dB" (sic), so a parser looking for "RMS trough dB" silently finds nothing.
    - Any `-inf`, missing or unparsed value is "not measurable", never a pass.
    - Digital silence between the first and last speech is reported as a bed fault.
  - **LUFS** stays a reported figure, not a target.
- **Sources.** audiobook-pro:F02 (partly, major); fact-check:F13 (unverified).

#### R42 · Major · Level-match segments and flag voice drift per segment
- **Issue.**
  - **Levels jump between sentences.** ChapterStream's Chatterbox server peak-normalises every output, so each segment's speech level varies with its content, and engines differ. ChapterStream compensated with a −16 LUFS pass on every piece. The plan levels only whole chapters.
  - **Voice drift isn't caught per segment.** Per-segment speaker similarity is neither a review trigger nor a ranking term; drift is only "tracked per chapter". A take with every word right but a drifted voice passes, and can be circled.
- **Evidence.** PLAN.md:237, :427, :563-575, :642, :653-664, :678, :767, :789; ChapterStream `tools/chatterbox_server/server.py:380-382`; `chapterstream-soundbooth-post-audit.md:172, 473-474`; `tts-evaluation.md:146-148`; `production-spec.md:122-123`.
- **Fix.**
  - **Level matching.** Before assembly, gain-match each segment's speech level to its voice's target for the book, measuring voiced frames only.
    - Add a per-direction offset for lines directed as whispered, shouted and so on.
    - Tolerance ±1 LU; gain only, capped at ±6 dB. Flag anything beyond the cap.
    - Measure segments shorter than about 3 s together with their neighbours.
  - **Review triggers**, calibrated in M1:
    - ECAPA speaker similarity per segment, against the reference and against the chapter's running median;
    - median pitch offset from the voice's or character's baseline.
    
    For pace, reuse the existing duration z-score.
  - **Ranking.** Rank takes by: not derailed, then confirmed word errors, then consistency, then score.
  - **Display.** Show similarity, level and pace strips per chapter in Review, and the spread across the book in the QC summary.
- **Sources.** audiobook-pro:F06 (partly, major).

#### R43 · Major · Pause classes for dialogue: clamp gaps, don't normalise them
- **Issue.**
  - **Dialogue drags.** In fiction each change of speaker starts a paragraph, so every quick exchange gets the 0.9–1.4 s paragraph pause.
  - **Split sentences have no join rule.** In multi-voice modes, a quote–tag–quote sentence becomes three segments, with no rule for the joins between them.
  - **Sentence pauses can't be enforced.** Packing several sentences into one segment leaves most sentence pauses to the engine, and the ported passes only shorten gaps.
  - **Pace is absolute.** It is judged against a fixed 140–175 wpm, not the book's own pace.
- **Evidence.** PLAN.md:178, :485-488, :542-548, :557-562, :584-585; `chapterstream-soundbooth-post-audit.md:108-114`; `chapterstream-narration-nq-audit.md:118-119, 413-414`; `production-spec.md:112`.
- **Fix.**
  - **Pause classes.** Starting values, tuned by ear:

    | Gap | Pause |
    |---|---|
    | Dialogue turn (quoted paragraph after quoted paragraph) | 0.35–0.7 s |
    | Between narration and dialogue paragraphs | 0.6–1.0 s |
    | Narrative paragraph | 0.9–1.4 s |
    | Voice change inside one sentence (only where a multi-voice split occurs) | 0.08–0.25 s |
    | Scene break | 2–3 s |

  - **Clamp, don't normalise.**
    - Clamp only sentence, paragraph, dialogue-turn and scene gaps that fall outside their class range. Never lengthen comma or clause gaps.
    - Make each edit inside the longest silent stretch, keeping breaths with their phrase, using the bed and 10 ms fades.
    - Edit gaps inside a segment only after a Lab A/B shows it helps, as for bandwidth extension.
  - **Quotes in single-narrator mode.** State that a quote and its tag stay in one segment when they fit. Split at quotes only for a voice change, or for an engine the Lab shows is destabilised by quotes.
  - **Pace.**
    - Flag chapters whose articulation rate is more than 6% either side of the book's median.
    - Keep 140–175 wpm as advice only.
    - Correct pace per voice or per project with the engine's native rate, never per chapter.
- **Sources.** audiobook-pro:F07 (partly, major; its quote-splitting claim refuted).

#### R44 · Minor · Head, tail, peak and file-size rules
- **Issue.**
  - **Head too long for Spotify.** The 1.0–1.5 s head exceeds Spotify's recommended 0.5–1 s, yet the same MP3 set serves Spotify.
  - **No minimums.** QA's "head/tail spacing" enforces only ACX's 5 s maximum. The fact-checks ask for minimums too.
  - **Peak check would fail good files.** "Sample peak ≤ −3.5 dBFS" is a mastering target, but QA measures the decoded MP3, where about 0.1 dB of overshoot is normal. QA would fail files that pass ACX's −3 dB.
  - **Size and splitting.** "Size within limits" is undefined, and there is no rule for splitting a long chapter.
  - **Google bit depth.** The Google lossless package has no bit depth set, and Google specifies 16-bit.
- **Evidence.** PLAN.md:550, :570-583, :588, :593-595; `distribution-policy.md:72, 160, 172`; `production-spec.md:26, 33, 60, 63-64, 107, 186`; `chapterstream-soundbooth-post-audit.md:479`.
- **Fix.**
  - **Head and tail.** About 1.0 s of head (1.0–1.1 s) and 2–3 s of tail, from one master and one MP3 set.
  - **QA minimums and maximums.** Pre-delivery QA checks the decoded files: head at least 1.0 s, tail at least 1 s, both no more than 5 s. In the Spotify profile, a head over 1 s is only an advisory warning.
  - **Peak.** Keep −3.5 dBFS as the limiter ceiling. The decoded deliverable passes at a sample peak of −3.0 dBFS or below (ACX's limit), and QA reports the measured overshoot.
  - **File size.**
    - Store the size cap per profile. The 170 MB figure is old and its units are unknown.
    - Compute the CBR file size before encoding.
    - Split any chapter that would exceed the strictest active cap, at the scene or paragraph break nearest its midpoint. Open the second file with "Chapter X, continued".
    - Kobo's 2 GB package total is a warning, offering a lower bitrate.
  - **Google.** Encode the lossless package as 16-bit FLAC with TPDF dither.
  - **Later.** Add per-profile head padding only if measurement shows 1.0 s is unreliable.
- **Sources.** fact-check:F06 (partly, major → minor); audiobook-pro:F03 (partly, major → minor); traceability:F13 (unverified).

#### R45 · Minor · Render queue: paid calls and stale completions
- **Issue.** "Nothing lost or duplicated" can't hold as specified.
  - **Lost commits.** With `synchronous=NORMAL`, a VM crash or power cut can roll back transactions that had committed.
  - **Paid re-sends.** After a restart, running items go back to the queue. An item that was already billed is sent again, outside the retry cap and the budget.
  - **Stale completions.** The completion transaction doesn't check the text revision. A segment edited while it was generating can be marked done with a take of the old text.
- **Evidence.** PLAN.md:88-92, :450-451, :498, :512-515; `lyrebird-reuse.md:183, 187, 545`.
- **Fix.**
  - Use `synchronous=FULL` for the whole database. One extra fsync per commit costs little.
  - Count every paid send against the budget, the retry cap and the spend meter at the moment it goes out, including re-sends after a restart.
  - After a crash, paid items that were in flight go to "check before re-sending". Fetch the audio from ElevenLabs' history where it exists; otherwise ask you.
  - Make completion a compare-and-set on the attempt and on `text_rev`.
  - Reword §9.5: "No circled or approved work is lost. Local items may be regenerated. Paid items are never re-sent without your OK."
- **Sources.** gpu-architecture:F11 (partly, major → minor).

#### R46 · Minor · A title record drives credits, tags and file names
- **Issue.** The plan generates credits and tags from records, but those records are incomplete:
  - no audio-edition ISBN or store id, though the file names use one;
  - no production copyright (℗);
  - no ID3 tags on the chapter MP3s;
  - no "abridged" flag when text is skipped;
  - nowhere to keep series, subtitle, language or subjects.

  The publisher, copyright and ISBN aren't collected anywhere.
- **Evidence.** PLAN.md:87, :223, :449, :560, :593-604; `production-spec.md:61, 102, 106`; `distribution-policy.md:71`; `lyrebird-reuse.md:294-303`.
- **Fix.**
  - Add a title record to the schema, as a later migration used from M2. It holds:
    - title, subtitle, series and series number;
    - contributors with their roles, plus the voice labels from the narration record;
    - publisher or imprint;
    - audio-edition ISBN or store id;
    - language (en-GB);
    - © and ℗ holder and year;
    - release date;
    - a base description, plus the AI-disclosure lines each store needs;
    - BISAC or Thema subjects, and keywords;
    - an explicit-content flag;
    - an unabridged flag, computed: skipping anything beyond the usual front matter raises an "abridged" warning;
    - chapter titles, each equal to its spoken header and no longer than 255 UTF-8 bytes.
  - Generate from it:
    - the spoken credits and the M4B tags;
    - ID3v2 tags on every MP3: title, album, author, narrator, track n of N, copyright;
    - each channel's file names;
    - Kobo's table of contents and Apple's chapter list;
    - an upload sheet for each channel.
  - The Book details card (R04) fills it in.
- **Sources.** audiobook-pro:F12 (partly, major → minor); ux-simplicity:F11 (metadata part).

#### R47 · Minor · Distribution table: blocks, labels and dated wording
- **Issue.**
  - **INaudio.** AI titles get only a "warning", though VoxPop's AI output can never qualify. There is no profile for your own narration, for which INaudio is the main wide route.
  - **Kobo.** The plan states one label wording, but two variants exist and neither is verified.
  - **Direct sales.** Direct editions default to "your own disclosure wording", so an unlabelled direct edition is possible.
  - **Voice attributes.** The rights record lacks the voice details that Google's and Kobo's narrator types need.
  - **Voice replicas.** An Authorized Voice Replica needs ONIX code 08 with NameType 04 and the person's name.
- **Evidence.** PLAN.md:611, :613, :618, :620-627, :634; `distribution-policy.md:52, 55-56, 65, 158, 165, 168, 170`; `production-spec.md:74, 195`.
- **Fix.**
  - **INaudio.** Block AI and clone narration, as for ACX. Add a full INaudio profile for your own narration, if Q8 includes it.
  - **Label wording.** Store each store's label as an editable value with its source and date. Record both Kobo variants as unverified.
  - **Direct editions** default to the APA wording ("Narrated by: Amir (AI Voice)") in four places: the spoken credits, the M4B tags, the ID3 comments and the BookFunnel description. You can edit it; removing it needs a logged override. The EU AI Act's Article 50 has applied since 2 August 2026, and the distribution note advises labelling anyway.
  - **Voice attributes.** Map each voice's presentation and "based on a real person" fields (R33) to Google's, Kobo's and ONIX outputs.
  - **Voice replicas.** Authorized Voice Replica exports write ONIX code 08, with NameType 04 and the person's name.
- **Sources.** audiobook-pro:F11 (INaudio part); fact-check:F02 (label part); audiobook-pro:F15 (unverified).

#### R48 · Minor (unverified) · Back matter and print-only content
- **Issue.** Front matter follows convention, but back matter and print-only content have no rules. That covers:
  - acknowledgements and about-the-author;
  - "also by" lists and excerpts;
  - calls to action and URLs;
  - footnotes;
  - tables, maps, glossaries and indexes;
  - references to the page, such as "see the map on page 12".

  Changes made for the audio edition are untracked ad hoc edits.
- **Evidence.** PLAN.md:76-78, :167, :447-449; `production-spec.md:105`.
- **Fix.**
  - Back-matter defaults:
    - narrate: acknowledgements and about-the-author, at the author's choice;
    - skip, with a warning: the index, "also by" lists, excerpts, calls to action and URLs;
    - skip, or move to a companion PDF: glossaries and bibliographies;
    - footnotes: a per-book policy, either read at the end of the paragraph as "Note: …" or skipped.
  - Add an "adaptation" edit type to the performance layer: replace, insert or skip a span, with a reason and an "author-approved" status.
    - NQ compares against the adapted text.
    - Adaptations appear in the QC summary and feed the abridged flag (R46).
  - Add an optional companion-PDF slot to the delivery package.
- **Sources.** audiobook-pro:F13 (unverified).

#### R49 · Minor (unverified) · Retail sample and Apple's preview start
- **Issue.**
  - The retail sample has rules but no mechanism for making it.
  - For the Apple single track, "90 s" is where Apple's preview starts by default, not how long it lasts. With credits and front matter in one track, the preview starts in the front matter, or mid-sentence.
- **Evidence.** PLAN.md:593-594; `production-spec.md:30`; `distribution-policy.md:162`.
- **Fix.**
  - Add a Sample step:
    1. Propose 3–5 minutes from chapter 1's first narrated sentence, or from a scene you pick, snapped to paragraph boundaries.
    2. Add the profile's head and tail, with 0.5 s fades.
    3. Run an advisory LLM screen for explicit content and spoilers.
    4. Run the full file QA.
    5. Ask for your approval.
  - For Apple:
    - write chapter 1's narration start on the partner sheet, as the recommended preview start;
    - put the credits inside the track, as chapters called "Opening Credits" and "End Credits".
- **Sources.** audiobook-pro:F14 (unverified).

### §10 NQ in detail

#### R50 · Major · Calibration is a protocol with targets, not a record
- **Issue.** M1's exit "NQ calibration against your listening is recorded" can't fail. Calibration needs a labelled set and targets. One recall target across every kind of defect would be unreachable: Whisper-based NQ can't hear heteronym or prosody errors, and in M1 there is no second opinion yet.
- **Evidence.** PLAN.md:468-469, :660-661, :668-669, :939; `production-spec.md:145`.
- **Fix.**
  - You label about 300 segments as pass or flag, including known derailments, truncations and names. The labels come from Review's verdict keys (R39).
  - Report NQ's recall and false-flag rate for each kind of defect.
  - M1 exits when the defects NQ is built to catch (derailment, truncation, omission or insertion, invented audio) meet targets you confirm. Starting values are at least 95% recall and at most 20% false flags (Q11).
  - Heteronym and prosody misses are reported, not gated.
  - Thresholds change only when this data supports it, and are never loosened to let a model pass (rule 3).
- **Sources.** sequencing-scope:F05 (partly, major; calibration part).

#### R51 · Minor · NQ gate v1 for M1
- **Issue.** M1 promises "the full port and its upgrades", but parts of it arrive later:
  - the Parakeet second opinion, with Lab v1 in v0.2's M2;
  - LLM adjudication, in M3;
  - the per-voice pitch p95, which comes from pitch calibration, also in M3.
- **Evidence.** PLAN.md:199, :642, :657-658, :667-675, :929, :949, :959, :962; `chapterstream-narration-nq-audit.md:271-274`.
- **Fix.** Call M1's NQ "gate v1":
  - Verdicts come from Whisper only.
  - Uncertain mismatches go to Review. As §10 already says, they are never retried and never shown as passed.
  - Until calibration exists, the pitch check centres on ChapterStream's fallback: the voice's history, then the clip's median.
  - The Parakeet second opinion arrives with the `nq` environment's batched pass (R20).
  - LLM adjudication arrives with the LLM stages.
- **Sources.** sequencing-scope:F03 (partly, major → minor); gpu-architecture:F01 (Parakeet part).

#### R52 · Minor · Remove ChapterStream's silent Whisper fallback when porting
- **Issue.**
  - After a CUDA error, ChapterStream's `narration_quality.py` swaps Whisper for the CPU "medium" model in int8 for the rest of the process. It only prints a message.
  - Its outer handler then returns an empty result. That once produced false "(nothing heard)" derailments.
  - §10's list of bugs to fix while porting mentions neither.
  - §6 Rule 6 bans silent fallback only "for TTS", which is narrower than ground rule 2.
- **Evidence.** PLAN.md:71, :356-357, :639-650, :687-692; ChapterStream `narration_quality.py:1906-1928, 1937-1939`; `chapterstream-narration-nq-audit.md:206, 213, 347, 395-398`.
- **Fix.**
  - Add to §10 item 7: remove the fallback to the CPU "medium" model, and the path that swallows the error and returns an empty result. Configuration fixes NQ's device and model, and every verdict records them.
  - An ASR exception means "NQ not run", which is never shown as passed.
  - An empty transcript where VAD finds speech is "uncertain". The Parakeet second opinion runs, and the take counts as derailed only if both ASRs hear nothing.
  - Widen §6 Rule 6 to match ground rule 2: no silent fallback of device, precision or model, for any model (TTS, ASR, scorers or enhancement).
  - Start the CPU NQ worker with `CUDA_VISIBLE_DEVICES=''` and `device='cpu'`.
- **Sources.** gpu-architecture:F15 (partly, major → minor).

### §11 Your voice: recording and improvement

#### R53 · Major · A full path for your own narration
- **Issue.** §1 says a book for Audible must be narrated by you, and that §11's tools "are built for that path too". They aren't yet:
  - **Nothing checks your words.** No step aligns a recorded chapter to the manuscript or splits it into segments, so NQ never checks what you read. M4's Done-when checks only audio specs. ChapterStream clears the NQ score on human takes, so there is nothing to port.
  - **Nothing catches outtakes.** Repeated reads and outtakes go undetected, and ACX lists outtakes among its rejection causes.
  - **The flow assumes TTS.** The rail's "Render" step and the teleprompter, which handles pickups only, assume a TTS voice.
  - **The sound can vary between chapters.** Each take gets processing only "when measurement says it's needed", so chapters end up with different chains. Room tone is a single 10 s capture.
  - **No manual editing.** There are no manual edit tools, though the plan's own research says mouth clicks "stay manual edits", and mouth noise is an ACX rejection cause. The Edit pass leaves out plosives and consistency between sessions.

  D2 makes this path a priority.
- **Evidence.** PLAN.md:40, :55-56, :148, :518, :521-539, :702-710, :729-730, :974-982; `production-spec.md:123, 125-136, 140-147`; `chapterstream-soundbooth-post-audit.md:270`; ChapterStream `chapter_narration.py:944-952`; `cloud-tts-and-enhancement.md:91-92`; STATUS.md:68.
- **Fix.**
  - **Record mode.** New project asks "Who narrates?" (R04). If you narrate, Perform becomes Record:
    - the manuscript scrolls as a teleprompter, with the current sentence highlighted;
    - you record continuously with punch-and-roll: one key goes back to the start of the last sentence, plays at least 5 s of approved audio, then records;
    - each session starts by capturing at least 30 s of room tone.
  - **Checking your reading.**
    - Whisper aligns the recording to the manuscript and splits it into segment takes.
    - NQ runs in a "human narration" profile, calibrated for human speech. Word-accuracy rules stay the same, longer gaps are allowed at scene breaks, and nothing is retried automatically.
    - Flags go to Review. The fix is to re-record, with the sentences either side on the teleprompter.
    - Repeated reads are detected, and the last clean one is kept, through an edit list you approve.
  - **Consistent sound.**
    - One clean-up chain and settings per recording setup per book, inherited by every take and pickup. Changing it means reprocessing, or a logged exception.
    - Each pickup is level-matched to its session, and filled with that session's room tone, looped with crossfades.
  - **Editing.** A non-destructive region edit list in Review, which re-maps timestamps. It can:
    - delete a region, or replace it with room tone;
    - reduce breaths by 6–12 dB;
    - de-click and de-plosive by hand;
    - adjust a crossfade.

    The Edit pass covers plosives and consistency between sessions.
  - **Audible eligibility.** For a book going to Audible, generative passes are locked off. Non-generative clean-up stays adjustable, defaulting to the ACX narration preset, and Deliver offers the ACX profile.
  - **Plan text.** State in §10 and §11 that NQ runs on human recordings. M3's Done-when is in section 3.
  - **Optional extras:** a session log, a 30 s reference read, character reference clips and a fluff-marker key. Defer automatic EQ matching of pickups until an A/B shows it is needed.
- **Sources.** traceability:F07 (confirmed, major); ux-simplicity:F05 (partly, major); audiobook-pro:F10 (partly, major).

#### R54 · Major · Protect the recording
- **Issue.**
  - **Fan noise.** Rendering can carry on while you record. GPU and CPU fans under load can get into takes and into the room-tone capture, then vanish when the render stops. That is the on/off background ACX rejects.
  - **Browser processing.** Chrome's `getUserMedia` turns on echo cancellation, noise suppression and automatic gain by default, and an AudioWorklet still receives the processed signal. ChapterStream calls `getUserMedia({ audio: true })` in both its recorders, so a straight port would carry this over.
  - **The tally.** The amber tally light glows for rendering as well as recording, so it can't mean "mic live".
- **Evidence.** PLAN.md:135-136, :500, :551-556, :699-703, :716-717; ChapterStream `frontend/app/soundbooth/page.tsx:60` and `components/story/NarrationTab.tsx:235`; `production-spec.md:53`.
- **Fix.**
  - **"Quiet room"**, on by default.
    - Arming the mic pauses GPU work and heavy CPU work (CPU NQ, mastering, enhancement) at the next segment boundary. It never kills a request mid-flight.
    - It shows how long until the room is quiet.
    - Room tone is captured only once the measured noise floor has settled.
  - **Raw input.** Request the mic with `echoCancellation`, `noiseSuppression` and `autoGainControl` all set to false, and show "Raw input" beside the meter.
  - **Tally.** Reserve the tally, as a red ON AIR, for a live mic. Show rendering in the status chip.
- **Sources.** ux-simplicity:F09 (partly, major).

#### R55 · Minor (unverified) · Clean-up wording and separation-model licences
- **Issue.** "Clean-up passes only, so the title stays Audible-eligible" is stated as fact. But no store defines AI clean-up, and ACX's QA rejects over-processing. The chain also uses Demucs and UVR/RoFormer weights whose licences are unclear or unstated, and §17 lists only Demucs.
- **Evidence.** PLAN.md:631-632, :714-726, :980-981, :1036; `distribution-policy.md:43`; `production-spec.md:52, 203`; `cloud-tts-and-enhancement.md:67, 70-71`.
- **Fix.**
  - Reword to "keeps to VoxPop's clean-up rule". Add that no store defines AI clean-up, and that ACX's QA also rejects over-processing.
  - Class the Demucs and RoFormer weights as evaluation-only until their licences are cleared, and leave them out of the ACX preset by default. DSP plus DeepFilterNet3 (MIT/Apache) covers that preset.
- **Sources.** fact-check:F12 (unverified).

### §12 Post: speed, pitch, filters, mixing

#### R56 · Major · Port Serially's show and podcast audio
- **Issue.** You asked for "primarily the podcast audio areas … all of that that is available in CS and Serially". The plan ports file-based beds and SFX, new ducking, fades, a −16 LUFS master and the script format. Most of Serially's show production is missing, and the plan never says it was dropped:
  - show-level defaults reused across episodes;
  - automatic cue placement by the scene classifier, with trigger-phrase locating, word realignment and the SFX ban list;
  - the layered mix: a music bed with mood hold and crossfades, ambience layers, and SFX placement rules;
  - intro and outro stings, per-segment SFX with trim ranges, segment padding, and a looped underscore with timed fades.

  M6 has no Done-when, and the rail has no Mix step. The SFX ban list also has a live bug: ChapterStream's multi-chunk path never calls `_drop_banned_sfx`.
- **Evidence.** PLAN.md:39, :148, :742-752, :995-997; `chapterstream-soundbooth-post-audit.md:174, 220-263, 309-314, 321-322, 346-349, 390-409, 529-530`; ChapterStream `services/audio_scene_classifier.py:733-778` and `services/loudness.py:5, 13`; STATUS.md:24-25.
- **Fix.**
  - Add §12.1, "Show and podcast audio (port)". An episode is a chapter. It covers:
    - show defaults at project level, reused across episodes: narrator, cast, default speed and filter, stings and padding;
    - optional auto-cueing, using the ported scene classifier as a §14 stage. It produces a cue list you review, keeps trigger-phrase locating and word realignment, and applies the SFX ban list on every path;
    - the layered mix: a music bed with mood hold and crossfades, up to three ambience layers, Serially's SFX placement rules and levels, plus the new ducking;
    - intro and outro stings with their fades, per-segment SFX before and after with trim ranges, segment padding, and a looped underscore with timed fades;
    - a segment order you define, not SOF's.
  - Assets come from local folders, including LyreBird exports, matched in Serially's order (slug first, then fuzzy). State that the MusicGen and AudioGen fallbacks become "import from LyreBird", with no runtime call.
  - Make loudness a preset per destination, and ask you which is the default (Q6):
    - "Apple podcast": −16 LUFS / −1 dBTP;
    - "Streaming/YouTube (Serially parity)": −14 LUFS / −1.5 dBTP.
  - Add the Mix step to the rail for scripts and podcasts (R05).
  - Don't port the SOF room-tone pass; §9.8 covers room tone. Make the cue sheet an optional export.
  - M7's Done-when is in section 3.
- **Sources.** traceability:F01 (partly, blocker → major).

#### R57 · Minor · A port ledger to check "all of CS/Serially"
- **Issue.** Nothing lets anyone check ask 2 ("all of that"). Most drops are justified:
  - Azure never had a key;
  - Kokoro was never installed;
  - the stock ElevenLabs voices are covered by voice ids.

  A few are silent:
  - Serially's per-piece breath gate and its static 8 kHz de-esser EQ;
  - Soundbooth's "Generate a Chatterbox clip";
  - the per-tier Google free-allowance meter (amber at 80%, red at 100%).

  Read Aloud is called "an optional extra", but sits in no milestone.
- **Evidence.** PLAN.md:157, :380, :403-405, :852, :1003; `chapterstream-narration-nq-audit.md:37-41, 343-375`; `chapterstream-soundbooth-post-audit.md:62-63, 77, 95-98, 376-415`.
- **Fix.**
  - Add a compact "Port ledger" appendix with one row per module from both audits' port-verdict tables. Each row gives the source module, then either its VoxPop section and milestone, or "Dropped: reason". For example:
    - Azure: never had a key, and not in the agreed engine list;
    - the breath gate: conflicts with §9.8's no-gating rule, so it is offered only as an optional per-voice post pass.
  - List all the drops as one sign-off item in §19.
  - Port the Google free-allowance meter into the spend meter.
  - Read Aloud is dropped from v1 (C16, Q11). It was TrashFire's, and TrashFire is untouched.
  - Close the ledger's Soundbooth rows in M6's Done-when, and the rest in M7's.
- **Sources.** traceability:F02 (partly, major → minor); sequencing-scope:F15 (Read Aloud part, unverified).

#### R58 · Minor · Post settings per voice and per line
- **Issue.** Speed, pitch and the 24 filters exist only as quick controls in the Booth. A book therefore has nowhere to set the narrator's pace, a character's tone, or a one-off effect such as a telephone call in chapter 9. The pace flag links to no control.
- **Evidence.** PLAN.md:147, :561-562, :732-741; `chapterstream-soundbooth-post-audit.md:32-34, 46-49`.
- **Fix.** Reserve these in §4 now, and build them in M6:
  - speed, pitch and tone filter as per-voice settings in Cast, with the pace flag linking to the narrator's speed;
  - per-line and per-character effects in the Review editor, grouped and collapsed.
- **Sources.** ux-simplicity:F13 (partly, major → minor; post part).

#### R59 · Minor (unverified) · Line lists, as LyreBird does them
- **Issue.** Ask 1 is "does what LyreBird does". LyreBird's core workflow is:
  1. a CSV or TSV list of lines;
  2. a batch of takes;
  3. starring the best;
  4. one named file per line.

  VoxPop has nothing like this for game lines, prompts or e-learning, because import takes manuscripts only. LyreBird's prompt linter, which the reuse note proposes turning into a text linter, is also missing.
- **Evidence.** PLAN.md:147, :443-446, :748-752; `lyrebird-reuse.md:67, 69, 112, 124, 629`.
- **Fix.** If Q9 says yes, add a "Line list" project kind:
  - import CSV, TSV or pasted text, with columns for id or filename, speaker or voice, text and direction; extra columns are kept as notes;
  - one segment per row, through the same queue and NQ;
  - export one named file per line, plus a manifest;
  - port the linter's non-blocking hints: too long for the engine, unbalanced quotes, ALL CAPS, and unknown words offered to the lexicon.
- **Sources.** traceability:F11 (unverified).

### §13 Lab: testing models

#### R60 · Major · Two levels: a light shoot-out and a rigorous benchmark
- **Issue.**
  - §13.1 says "every comparison follows the same steps", with every scorer. It names no default recipe, protocol or time estimate for a shoot-out.
  - Read literally, a quick "how does X sound?" costs as much as a benchmark run. The full suite implies about 280 short renders, plus 8.6–17 h of long-form audio, per model.
  - M2's Lab v1 carries the whole §13.2 scorer stack, about eight tools with known pin conflicts, on top of four engines and two cloud providers.
  - Nothing turns a result into a decision.
  - "Triage" for the naturalness predictors is never defined.
  - The plan contradicts itself on scorer environments: one lab host in §5.1, one environment per scorer in §13.1.
- **Evidence.** PLAN.md:147, :150, :199, :756-769, :773-786, :805-829, :949, :985-986, :1037; `tts-evaluation.md:26, 81, 126, 180-186, 226-238, 274, 289-290`; `target-models-verification.md:111, 147-150`; `cloud-tts-and-enhancement.md:28`.
- **Fix.**
  - **Shoot-out** (the Lab default, from M4):
    - one passage set, one pre-chosen seed per candidate, the same reference clip, and pre-normalised text;
    - NQ/WER (using the `nq` judge) and ECAPA by default; other scorers on request;
    - blind, loudness-matched CMOS A/B, keeping the forced choice;
    - a time estimate, including model loads, before it starts;
    - "Send to Lab" on Booth takes.
  - **Benchmark** (M5, or overnight):
    - the frozen suite, the seed lists, both text conditions and the long-form test;
    - ABX, MUSHRA-lite and MOS under "More tests".
  - **A short screen before the benchmark:** the kit probes (R29), hard-failure metrics on about 12 short items, the pronunciation probe (R61), and a few paragraph-scale blind pairs against the champion.
    - Stop early only on the hard-failure or pronunciation gates, never on sentence-scale preference.
    - Run the 10-seed chapter only for models that pass, and only in the production text condition.
  - **Decisions.**
    - Every result offers "Use this voice". It sets a project's narrator and shows the engine's pilot status; the 15-minute checkpoint still applies.
    - Keep the previous winner as a standing control.
  - **Scorers.** Move the scorer environments (ECAPA/wSIM, UTMOS, Audiobox, TTSDS2) to M5, and choose between one lab host and one environment per scorer.
  - **Triage**, defined in §13.2:
    - predictors are regression alarms within an engine, and pointers to clips worth hearing; never a gate;
    - report only Audiobox's AE-CE and AE-CU axes;
    - give TTSDS2 a fixed, versioned British reference set;
    - licence-check every model TTSDS2 downloads, and move it to lab-only (D9) if any is non-commercial.
- **Sources.** sequencing-scope:F14 (partly, major; Lab part); ux-simplicity:F01 (partly, major → minor); lab-rigor:F02 (partly, major → minor); lab-rigor:F11 (partly, major → minor).

#### R61 · Major · Score pronunciation and accent directly
- **Issue.** §13.6 says British pronunciation and accent must be tested here. The only measure is exact-match checks on ASR transcripts, which record spelling, not pronunciation.
  - Heteronyms always pass.
  - For names said differently from their spelling, the error is inverted. A correct "Chumley" (Cholmondeley) may be flagged, while a reading of the spelling passes.
  - Accent drift has no metric.
  - Whisper's normaliser turns "St" into "saint" and "pounds" into "£", even for weight, and has no shillings or pence. The suite uses "£3 4s 6d" and "12st 6lb".
  - Whisper's accuracy varies by accent, so raw WER can penalise the more British-sounding engine.
- **Evidence.** PLAN.md:38, :667-675, :777, :809-816, :841-842; `tts-evaluation.md:79, 88, 283` (c10); `tts-landscape.md:77`.
- **Fix.**
  - **Probe items.** Add a pronunciation probe to the scorecard. Each item on names, heteronyms, British pronunciation or accent lists its target words, with the expected British reading and any accepted variants.
  - **How you judge.**
    - Each target is a blind choice between two readings: the expected one and the most likely wrong one (for example MAWD-lin or MAG-da-len), in random order.
    - The word is cued from word timestamps using the §9.2 word preview, about 3 s per judgement.
    - A yes/no question that shows the expected answer would invite bias.
  - **Both text conditions.** As written, the probe tests what the model knows. With the lexicon's respelling, it tests whether the model follows respellings, which production relies on.
  - **Reporting.** Each engine's accuracy, with a Wilson interval, paired with the champion on the same targets.
  - **Accent drift.** Score the lexical-set words in "Comma Gets a Cure" at the start, middle and end of the long-form chapter.
  - **Numbers.** Store accepted spoken readings for every number, date and currency item, and score them outside Whisper's normaliser.
  - **WER** is reported relative to the human British reading's WER on the same item.
- **Sources.** lab-rigor:F01 (partly, blocker → major); fact-check:F09 (normaliser part, unverified).

#### R62 · Major · Pre-declare the decision rule
- **Issue.** "Which model for audiobooks?" comes down to reading a large table.
  - **No real test.** "Overlapping confidence intervals treated as ties" is not a paired test. Two 95% intervals still overlap at differences up to 3.92 SE, though a difference is significant from 2.77 SE, so real differences are missed.
  - **No sample sizes.** 80% power needs about 47 forced choices for a 70/30 preference, and about 85 for 65/35.
  - **Too many comparisons.** There are dozens per pair of models.
  - **A weak holdout.** 20% of the suite is about 10 items, and a sign test on 10 items has about 15% power.

  M5's recommendation has no rule behind it.
- **Evidence.** PLAN.md:769-770, :794, :799, :802-803, :818-819, :829, :990; `tts-evaluation.md:260`.
- **Fix.**
  - Pre-declare a scorecard for each decision, such as "replace the narration champion":
    - **Hard gates:**
      - the licence allows the intended channels;
      - the long-form catastrophic rate is no worse than the champion's plus a set margin;
      - pronunciation-probe accuracy (R61) is no worse than the champion's minus a margin;
      - residual defects per finished hour (R66) are no worse than the champion's.
    - **One primary endpoint:** blind paragraph-scale CMOS against the champion. State a non-inferiority margin, or require superiority when switching for quality.
    - **The decision:**
      - Use the bootstrap 95% CI of the paired difference per passage.
      - Call a winner only when the CI excludes 0 (superiority), or call it equivalent when the CI lies within the margin (non-inferiority).
    - **Trial count:** either a fixed number set in advance, or a group-sequential design with pre-set checkpoints. A sequential test followed by a fixed-sample interval gives the wrong coverage.
    - Label everything else descriptive.
  - Add same-model, different-seed pairs alongside the existing swapped repeats. They measure your own noise floor. Set the minimum meaningful CMOS difference above it.
  - Use the holdout as a reversal check: the winner must not lose on it.
  - M5's recommendation is the scorecard's output.
- **Sources.** lab-rigor:F03 (partly, major).

#### R63 · Major · Listening copies must not reveal the engine
- **Issue.**
  - **Bandwidth gives engines away.** Native sample rates differ:
    - 24 kHz (Chatterbox and Qwen), so nothing above 12 kHz;
    - 44.1 kHz (ZONOS3 and ElevenLabs);
    - 48 kHz (VoxCPM2).

    On headphones, an expert hears the missing top band on sibilants within a few trials. Noise floors differ too. The evaluation note proposes cutting every clip to the lowest shared bandwidth, but §13.3 drops that.
  - **Raw copies, not what ships.** Listening copies are raw engine outputs.
  - **Leaky files.** Nothing requires one container, rate and bit depth, or file names and metadata free of the engine's identity.
- **Evidence.** PLAN.md:38, :101, :374-380, :584-585, :767, :789-790, :827; `tts-evaluation.md:215`.
- **Fix.**
  - Make listening copies in two named modes. Both use 48 kHz/24-bit in one container, loudness-matched and padded identically. Serve them under opaque ids, with order and sides randomised on the server and logged.
    - **Matched**, for naturalness, prosody and pronunciation rounds: low-pass every clip to the lowest shared bandwidth (about 11 kHz while 24 kHz engines are in the set), and add the same constant noise bed at the same level.
    - **As delivered**, for final decisions: the default mastering chain and delivery encode, plus bandwidth extension where the production preset would apply it.
  - Record the mode on every trial.
  - Add a blinding test, run with fake workers: nothing the browser receives (headers, URLs, padding, metadata) reveals the engine or its native rate.
- **Sources.** lab-rigor:F04 (confirmed, major).

#### R64 · Major · Fair tests: model and casting tracks, two conditions, and the brief's listening dimensions
- **Issue.**
  - **Mixed voices.** Preset-only and design-only voices can't use "the same 10–15 s reference": Google's Chirp 3 HD presets, Kokoro, Phonon, Maya1, Qwen CustomVoice and the ZONOS3 presets. A blind preference between them and clones mostly measures taste in voices. Mixing both kinds into one ranking confounds the model ranking.
  - **One setup for all.** "One text splitter" and a single 10–15 s clip ignore each engine's best operating point. Byte-identical text also strips the direction that four engines can honour.
  - **Long context.** The brief says "test both sentence-level and optional longer-context modes where supported". The plan doesn't. The evaluation note's "native long-form and chunked as separate conditions" was dropped.
  - **Listening dimensions.** Listening gives only overall scores, not the brief's six dimensions: naturalness, expression, pronunciation, pacing, voice consistency and joins.
- **Evidence.** PLAN.md:38, :464, :470-471, :490-495, :788-803, :821-826, :985-986, :1018; `tts-evaluation.md:249, 255`; `tts-landscape.md:30-31, 34`; brief p.4 §7.
- **Fix.**
  - **Two tracks.**
    - Model track: every cloning engine clones the same reference. Only this track feeds the model ranking.
    - Casting track: preset, designed and cloud-preset voices, compared as voices. It never enters the model ranking.
  - **The controlled condition, for every model:**
    - byte-identical pre-normalised text;
    - a snapshot of the global lexicon;
    - the same reference;
    - common sentence-packed boundaries;
    - no direction.
  - **The production condition, for finalists:**
    - each engine's best reference;
    - its measured safe length, or its native long context;
    - engine-neutral direction notes, rendered by each adapter;
    - per-engine lexicon entries.
  - **Long context.** Engines with a long-context mode (§9.4) are benchmarked in sentence-level and long-context modes as separate conditions, as the brief requires. Paid engines run only within an approved budget.
  - **"As written" text.** Limit it to the short categories that test normalisation: numbers, names and headings.
  - **Tuning.** Every engine, the parity baseline included, gets the same limited tuning budget on a small dev set. Its settings are frozen in the manifest before the run.
  - **Listening.**
    - Add quick tags or ratings for the brief's six dimensions, alongside the overall score.
    - Judge joins on multi-segment excerpts of at least 2 minutes that span seams.
    - Allow listening packs to be exported: loudness-matched FLAC plus a blind key.
- **Sources.** lab-rigor:F05 (partly, major); traceability:F06 (partly, major; §13.3–13.4 parts).

#### R65 · Major · Long-form: measure the joins
- **Issue.**
  - **Wrong target.** The long-form tests look for degradation within a single long call. VoxPop's segmented default mostly avoids that.
  - **The real risk is at the joins.** The default renders sentence-packed pieces as separate calls, so long-form trouble shows where pieces meet: steps in pitch, rate, loudness and timbre, and prosody restarting at every piece. §13.2 measures only slow drift.
  - **Too much to hear.** Ten seeds of a 4,000–8,000-word chapter, in two conditions, is 8.6–17 h of audio per model. One listener can't hear that.
- **Evidence.** PLAN.md:376, :485-489, :781, :817, :823, :825, :1032; `tts-evaluation.md:255, 275, 277`; `tts-landscape.md:31`.
- **Fix.**
  - **Join metrics**, for each pair of adjacent pieces:
    - the change in median pitch, in semitones;
    - the change in articulation rate;
    - the change in integrated loudness, in LU;
    - ECAPA speaker similarity across the join, only for pieces of at least about 3 s, or on windows that span the join.

    Report the 95th percentile, and the share above thresholds. Set the thresholds from the human British reading, force-aligned and cut at the same piece boundaries.
  - **Two conditions:** segmented (the default), and native long-form for engines that claim it.
  - **Seeds.** Use all 10 seeds for the automatic metrics only, and only in the production text condition.
  - **Listening.** Proof-listen the pre-chosen seed's chapter once per finalist. Run paragraph CMOS on passages that span three or more joins.
- **Sources.** lab-rigor:F06 (partly, major).

#### R66 · Major · Validate NQ per engine, and report what it misses
- **Issue.**
  - **Every pilot number is an NQ verdict.** That covers first-pass yield, retry rate, effective RTF and final failure rate. NQ is calibrated once, in M1, on Chatterbox.
  - **NQ penalises style as well as errors.** Low ASR confidence weighs ×3. Gaps over 0.6 s weigh ×2, though ChapterStream's own comment calls such a gap "likely an intentional dramatic beat".
  - **So the comparison is skewed.** A more British or more expressive engine can look worse. An engine whose mispronunciations Whisper "repairs" can look better.
  - **The pilot never measures what NQ misses.**
- **Evidence.** PLAN.md:660-661, :686-687, :832-835, :939, :953; ChapterStream `narration_quality.py:30, 40, 57-71, 2240-2248`; `chapterstream-narration-nq-audit.md:264-267`; `tts-evaluation.md:79, 88`; `production-spec.md:145`.
- **Fix.**
  - **Validate per engine.**
    - For each engine, give your verdicts on every NQ fail plus about 40 random passes, using Review's keys.
    - Report NQ's precision and recall per engine.
    - Report NQ-derived yield and RTF only where NQ is validated for that engine.
  - **Two primary pilot outputs:**
    - defects you found that NQ passed, per finished hour, by type (pronunciation, skip or insertion, artefact, prosody), from one fully proof-listened chapter per finalist;
    - your QC minutes per finished hour.
  - **Show NQ's parts** beside the overall score: confirmed word errors per 1,000 words, and gap counts.
  - **Per-voice calibration.** Calibrate the low-confidence penalty per voice only when the labelled sample shows recall on real defects is unchanged. Record it on the voice, and get your approval (rule 3).
  - **Pilot size.** The pilot covers at least 3 chapters × 2 engines.
- **Sources.** lab-rigor:F07 (partly, major).

#### R67 · Major · Lab records that can be reproduced and re-scored
- **Issue.**
  - **The manifest leaves things out:**
    - the inference stack (stock, compile, vLLM-Omni or SGLang);
    - quantisation;
    - the environment lock hash;
    - VoxPop's own normaliser, splitter and lexicon versions;
    - the scorer versions.
  - **Listening results can't be stored.** The only schema on file stores one rating per take, so a CMOS or forced-choice result can't be recorded. Bradley–Terry rankings can't be refitted over history.
  - **No Done-when.** M2's Lab v1 has none.
- **Evidence.** PLAN.md:38, :247-249, :762-763, :828, :832, :949; `lyrebird-reuse.md:357-360, 368`; `target-models-verification.md:110`; `tts-evaluation.md:254`.
- **Fix.**
  - **Four records**, specified in `SPEC.md`:
    1. **System id:** a hash of the adapter version, model repo and revision, weight-file SHA-256 (where there is no HF revision), quantisation, precision, inference stack and its version, attention backend, environment lock hash, torch/CUDA/driver versions, settings and seed schedule.
    2. **Input id:** the suite item's revision and text hash, normaliser and splitter versions, lexicon snapshot hash, and the reference clip's hash and transcript.
    3. **Scorer-stack version**, stored with every metric.
    4. **Trial-level listening records:** session, protocol, mode (R63), both take ids, sides and order, response, replays and time.
  - **Retention.** Lab and pilot takes are exempt from the purge (R12).
  - **Reports.** Write a dated report for each run, as JSON plus a readable summary, to the library's Lab folder.
  - **Reproducibility tests** use only the fake engine and fake scorers (rule 12). Any re-score check with real scorers is a one-off probe, judged within a stated tolerance, not "identical".
- **Sources.** lab-rigor:F08 (partly, major).

#### R68 · Major · Keep results comparable over time
- **Issue.**
  - **No fixed reference.** Bradley–Terry and CMOS results from different months share no anchor, and one listener's scale drifts.
  - **Upstream moves.** ZONOS3 has no tags or releases.
  - **Cloud ids can't be pinned.** Cloud model and voice ids change on the provider's side, so rule 8's pinning can't cover them.
  - **VoxPop's own changes leak in.** Changes to its normaliser, splitter, mastering or NQ silently change the champion's numbers.
  - **The holdout leaks.** Each reuse of the 20% holdout leaks it a little.
- **Evidence.** PLAN.md:38, :94, :374, :379-380, :802-803, :818-819, :1031; `target-models-verification.md:23`; `cloud-tts-and-enhancement.md:19`; `tts-landscape.md:88`.
- **Fix.**
  - **Anchors in every session**, a few trials each: the human British reading, the frozen parity baseline and the current champion. Fit Bradley–Terry over all history, with the parity baseline fixed at 0.
  - **Champion against challenger.** A new model is compared with the champion and the anchors, not with every model (R62).
  - **A local canary set** of about 10 items with fixed seeds:
    - re-run it automatically, at low priority under the lease, whenever an engine, environment, normaliser, splitter, NQ or scorer changes;
    - compare each run pairwise with the previous one, and alert on regression;
    - when a scorer changes, re-score the archive rather than mixing versions.
  - **Cloud results** are dated snapshots: model id, voice id, date and request ids. Cloud canary runs are offered with a cost estimate, and run only when you approve (rule 7).
  - **Holdout rules:**
    - use it only for promotion decisions, and log each use;
    - refresh it with new passages after a set number of uses;
    - never tune settings or lexicon entries on it.
- **Sources.** lab-rigor:F09 (partly, major).

#### R69 · Minor · Backlog licences and wording
- **Issue.** The backlog's licence classes drop caveats that matter for selling audiobooks.
  - **Higgs TTS 3.** Its grant covers only "channels You own or control", which it never defines, and its model card says production use needs a separate licence. Every AI route except direct sales goes through a third-party retailer.
  - **IndexTTS.** Its outputs count as Derivative Works. That brings duties to bind downstream recipients, keep notices and add a disclaimer.
  - **Drama 3.**
    - It requires "Built with Fish Audio" attribution, and forbids training speech models on its outputs.
    - Its weights ship as FP8, so a 32 GB card needs further quantisation or offloading of the experts.
    - The 77 quantised builds on HF are community builds, which rule 8 forbids.
    - Offloading puts about 12.5 GB or more of experts into a 27 GB VM that keeps 4 GB spare. That hasn't been measured.
  - **SwanBench.** Its fidelity score is IndexTTS-2's, not 2.5's.
  - **UK ranking.** "No public UK-specific ranking exists" contradicts the fact-check. Artificial Analysis's Provider Voice board has a UK filter; only its cloned-voice board has no accent split.
- **Evidence.** PLAN.md:46-53, :94, :256, :326, :365, :841-843, :847-851; `tts-landscape.md:29, 87, 92-94, 97, 106, 108`.
- **Fix.**
  - **Higgs TTS 3 and IndexTTS:** class both as "evaluation only for retail until a legal read", with the reason in each licence record. Higgs may be used for direct sales at most.
  - **Drama 3:**
    - record its attribution and no-training terms;
    - state that it can be tested only by offloading the official weights' experts to the CPU (if a RAM probe shows they fit), or by a quantisation made from the official revision, with the method and output hash recorded;
    - community quantisations need your explicit exception to rule 8;
    - only a quantised build gets its own system id (R67).
  - **SwanBench note:** "IndexTTS-2's audio quality (SQUIM-PESQ) flagged by SwanBench; 2.5 untested".
  - **UK line:** "Artificial Analysis's Provider Voice board can be filtered to UK accents, for preset voices. Cloned voices have no UK split, so cloned British narration is tested here." Use the UK board when ordering the preset-voice candidates (Kokoro, Phonon, Breeze).
  - **Licence records.** Carry these caveats into each engine's licence record when it is added.
- **Sources.** fact-check:F07 (partly, major → minor); lab-rigor:F12 (partly, major → minor); lab-rigor:F15 (UK and Higgs parts, unverified); fact-check:F11 (unverified); traceability:F14 (unverified).

#### R70 · Minor (unverified) · Listening-test details
- **Issue.**
  - **ABX.** At 16 trials it has about 45% power against a listener who hears a difference 70% of the time. So "fewer than 12 correct" can't mean "no audible difference".
  - **MUSHRA's reference.** With your reading as an open reference, MUSHRA measures closeness to one performance.
  - **MUSHRA-lite.** It leaves out the 7 kHz mid anchor and the second screening rule.
  - **Consistency.** The swapped-pair check has no threshold.
- **Evidence.** PLAN.md:794-799; `tts-evaluation.md:204, 278` (c5).
- **Fix.**
  - **ABX.** A non-significant result is "inconclusive". To claim no audible difference, run 40 trials: 26 or more correct rejects chance at p < 0.05, with about 80% power at a 70% hit rate.
  - **MUSHRA.** Use the full method, with both anchors and both screening rules, only where a true reference exists: enhancement passes, bandwidth extension, codecs and precision. For TTS models, use CMOS, or MUSHRA with the human reading only as a hidden anchor.
  - **Consistency.** Leave a session out of the ranking if its repeated pairs agree in direction less than about 75% of the time.
- **Sources.** lab-rigor:F13 (unverified).

#### R71 · Minor (unverified) · Pause metrics need reliable word boundaries
- **Issue.** Pause metrics by punctuation type depend on Whisper's word timings, which can be up to 0.83 s off. Comma pauses are only 0.15–0.35 s. §13.2 names no aligner, and the MMS_FA aligner is non-commercial.
- **Evidence.** PLAN.md:544, :780, :785; `chapterstream-narration-nq-audit.md:464`; `tts-evaluation.md:162`.
- **Fix.**
  - Measure pause lengths from VAD silence intervals. Use alignment only to decide which boundary each silence belongs to.
  - Name a permissively licensed aligner: Parakeet-TDT word timestamps, cross-checked against Whisper.
  - Validate it once on the human British reading, against about 50 hand-marked boundaries.
  - Report pause metrics only if the median boundary error is well under the shortest pause class, say under 50 ms.
- **Sources.** lab-rigor:F14 (unverified).

#### R72 · Minor (unverified) · Benchmark sources
- **Issue.**
  - "Pre-1956 authors (UK public domain)" is the wrong test. The UK test is authors who died in 1955 or earlier.
  - "Comma Gets a Cure" is free to use only with its copyright notice.
  - The evidence gives the non-commercial predictors no edge on audiobook speech. You allowed them lab-only (D9), so report them as descriptive only.
- **Evidence.** PLAN.md:785-786, :818; `tts-evaluation.md:224, 237, 240, 274, 287`.
- **Fix.**
  - Reword to "authors who died in 1955 or earlier".
  - Keep the "Comma Gets a Cure" copyright notice with the passage.
  - Record in §13.2 that the non-commercial evaluators are allowed lab-only (D9), and that their scores are descriptive.
- **Sources.** fact-check:F09 (unverified; its normaliser part is in R61).

### §14 Claude and GPT

#### R73 · Major · Server-side fallbacks: non-batch only, recorded and priced
- **Issue.**
  - **A silent switch.** "Server-side refusal fallbacks enabled" re-runs a declined request on another, pricier model: Opus 5 or 4.8, at $5/$25 per million tokens, against $4/$20 for Opus 5.5. The conversation can stay on that model for about an hour. As written, nothing records or shows the switch, which conflicts with ground rule 2.
  - **Beta.** The feature is in beta.
  - **Batches.** The Batches API rejects fallbacks. So two §14 defaults, fallbacks on and Batches for whole-book passes, can't apply to the same request: a literal build would get a 400 error on every batch.
  - The other §14 claims check out.
- **Evidence.** PLAN.md:70-71, :862-869; the Claude API reference, `shared/model-migration.md:1014-1023, 1441-1446, 2045-2049`, and its model table (checked 2026-12-08).
- **Fix.**
  - **Interactive calls.** Send `fallbacks: "default"` (beta) on interactive, non-batch stages only.
  - **Recording the switch.**
    - On every call, the router records `response.model` and any `fallback_message`, and shows "served by <model>" on the stage output.
    - The spend meter and estimates price each call at the serving model's rate.
    - A fallback counts as a declared substitution under ground rule 2.
  - **Batches.** Send batch requests without `fallbacks`. Mark a refused batch item "refused (category)". You can re-run it as a single non-batch request, priced and shown.
  - **`SPEC.md`.** Label the feature beta. Note that sticky routing can keep a book's conversation on the fallback model for about an hour.
- **Sources.** fact-check:F04 (partly, major).

#### R74 · Major · Secrets, and the dev-mode back door
- **Issue.** Copied as is, LyreBird's code and the planned key handling would leak secrets and weaken control of spending:
  - **Dev mode drops the browser checks.** `--dev-no-auth` also turns off the Host/Origin checks. A DNS-rebinding web page could then drive a dev engine on port 8690, which WSL forwards to Windows localhost.
  - **Workers inherit keys.** Each worker gets the engine's whole environment, so any exported key reaches third-party model code and ZONOS3's server.
  - **Errors and logs leak.** LyreBird returns exception text to the UI. ChapterStream's Google client puts the API key in the URL, and httpx logs the full URL in its request line under LyreBird's root INFO logger.
  - **Shell exports don't arrive.** The launcher starts the engine with a non-login, non-interactive `bash`, so an `ANTHROPIC_API_KEY` exported in `~/.bashrc` or `~/.profile` never reaches it. An environment key would also override the `ant` profile.
  - **D7 needs a token.** A future external client can't use cookie-only auth.
- **Evidence.** PLAN.md:212, :246-247, :890-896; LyreBird `auth.py:171`, `worker_client.py:325`, `app.py:130-135, 176-179`, `__main__.py:106` and `LyreBird.cs:10`; ChapterStream `google_tts.py:113-121`; the Claude API reference on `ant auth login` profiles.
- **Fix.**
  - **Dev mode** keeps the Host/Origin checks and refuses to load real keys; it uses mocks only.
  - **Worker environment.** An explicit allowlist: PATH, HOME, LANG, the cache variables, the worker settings and `VOXPOP_*`. No cloud keys and no HF tokens.
  - **Key storage.**
    - Keys live only in the 0600 file: never in settings, the database, backups, events or logs.
    - A redaction filter covers log records and error messages.
    - The Google key goes in the `X-Goog-Api-Key` header.
  - **Claude credentials** come from the `ant auth login` profile, or from the key file. Setup installs `ant` in WSL. Shell exports aren't used.
  - **Threat model.** Write it down: 0600 doesn't stop your own Windows processes reading the file through `\\wsl$`.
  - **Engine API.** Keep it versioned and documented, and don't let v1 auth rule out a separate token for a future external client (D7).
- **Sources.** m0-build:F11 (confirmed, major).

#### R75 · Minor · Schedule the paid-call layer
- **Issue.**
  - **Unscheduled parts.** Rule 7, §4.2 and §14 specify estimates, per-project budgets, a spend meter, capped retries, a 0600 key store, the router and a cost log. §15 schedules only "cost confirmation" and mocks for the cloud engines.
  - **No mocks for LLM stages.** None are stated, and front/back-matter detection is in no milestone.
  - **Booth and Lab.** Their runs belong to no project budget, and a confirmation for every Booth line breaks the perform-and-listen loop.
- **Evidence.** PLAN.md:88-92, :147, :153-157, :512-515, :862-870, :873, :889-896, :945-946, :962; `chapterstream-soundbooth-post-audit.md:77`.
- **Fix.**
  - **Build the layer once,** with the first paid service: Claude in M2 if you want LLM text prep, otherwise ElevenLabs and Google in M4. It includes:
    - a provider registry;
    - an estimate and approval for each run;
    - a budget ledger per project, with a hard stop;
    - the spend meter;
    - the §9.5 retry caps;
    - the 0600 key store, with a Settings screen;
    - record/replay fixtures for each provider;
    - a dev and test guard that refuses real paid calls without a one-shot approval from you.
  - **Claude and GPT.** Extend the layer with the router and usage log. Test the coverage and insertion checks offline, on recorded fixtures.
  - **Front/back-matter detection** goes in M6, with the other LLM stages.
  - **Booth and Lab.** The confirmation threshold and studio budget are your call (Q7).
- **Sources.** sequencing-scope:F11 (partly, major → minor); ux-simplicity:F15 (unverified).

### §15 Milestones

#### R76 · Major · Retire engine risk in M0 with timeboxed spikes
- **Issue.** §15 says the order burns down "new engines on sm_120" first, but no new engine touches the GPU before M2.
  - ZONOS3's CUDA server is unproven on sm_120.
  - Qwen3's and VoxCPM2's speed on Blackwell is uncertain.
  
  Finding a problem late costs schedule rather than rework, because each engine has its own environment. But it contradicts the plan's own claim.
- **Evidence.** PLAN.md:378, :900-902, :907-908, :913-916, :941-944, :1030; `target-models-verification.md:62-69, 107-110, 147-151, 215-219`; STATUS.md:66.
- **Fix.**
  - **Engine spikes in M0.** Add them to M0's GPU window, with your go-ahead. Run one at a time under the lease, and read the install scripts first (rule 8).
  - **For each of Chatterbox V3, Qwen3-TTS 1.7B Base, VoxCPM2 and ZONOS3:**
    - build the pinned environment with `setup-engine.sh`;
    - run the §7 smoke test;
    - record whether CUDA works, first-start and JIT time, load time, RTF on one fixed passage of about 200 words, peak VRAM and host RAM.
  - **ZONOS3.** Try Zyphra's CUDA server with `FLA_TILELANG=0 ZONOS3_USE_TRAINING_SONIC_EXPERTS=0`, then the ggml-CUDA server. Timebox each to about a day.
  - **Failures.** A failure becomes that engine's documented blocker, and doesn't hold up M0.
  - **Plan text.**
    - Add the spike verdicts to M0's Done-when.
    - Keep full integration in the engines milestone.
    - Reword §15's preamble.
- **Sources.** sequencing-scope:F01 (partly, blocker → major).

#### R77 · Major · Split M1 into slices with their own exits
- **Issue.** M1 bundles all of this behind one exit:
  - the Booth and Cast import;
  - seven document formats plus EPUB;
  - normalisation and the lexicon;
  - segmentation;
  - a new persistent scheduler, replacing LyreBird's 1,118 lines;
  - the NQ port with its upgrades and tests;
  - review and pickups;
  - assembly, mastering, QA and calibration.

  The ported ChapterStream modules alone come to about 8,900 lines of Python, and about 64% of the UI is new. Its calibration exit can't fail (R50).
- **Evidence.** PLAN.md:924-939; `chapterstream-narration-nq-audit.md:347-372`; `lyrebird-reuse.md:23, 65, 591`.
- **Fix.**
  - **Three slices**, each with its own exit (section 3):
    - M1a: the Booth;
    - M1b: one chapter end to end, accepted on fake workers first, then on Chatterbox;
    - M1c: the Review room and the calibration protocol.
  - **Import formats.** Keep all the ported formats in M1b. Deferring DOC, RTF, ODT and PDF would save almost nothing.
- **Sources.** sequencing-scope:F05 (partly, major).

#### R78 · Major · The benchmark follows the engines, and M5–M7 get exits
- **Issue.**
  - **M5.** It holds the brief's benchmark, the 90k-word estimate and the handover, but has no Done-when, and its pilot has no size. It also comes after milestones that add nothing to it.
  - **M6.** It has no exit criteria.
  - **Handover.** It leaves out items the brief asks for.
- **Evidence.** PLAN.md:984-997, :1018-1019; brief p.4 §7–8.
- **Fix.**
  - **Order.** Put the benchmark straight after the engines milestone, with the Done-when given in section 3.
  - **Handover additions** for M5:
    - configuration examples;
    - sample audio;
    - a short operator guide;
    - unsupported features per engine;
    - unresolved NQ limitations;
    - the files changed outside VoxPop (the LyreBird lease patch);
    - confirmation that the parity and Google engines still pass their regression set.
  - **Consistency.** Report it on swapped repeat pairs, and treat inconsistent pairs as ties. It is not an exit gate.
  - **M6 and M7 exits** (section 3). M7's comes from R56:
    - a real Serially episode script is re-produced end to end;
    - cues are auto-placed and you review them;
    - ducking and chapter markers work;
    - the master is within ±1 LU of its preset;
    - the port ledger's podcast rows are closed.
- **Sources.** sequencing-scope:F14 (partly, major; placement and Done-when parts); traceability:F06 (partly, major; handover part); traceability:F01 (M7 exit part).

#### R79 · Major · Exit criteria for the engines and casting work
- **Issue.**
  - **M2's NQ wording.** "Completes a chapter … and passes NQ" goes beyond the brief, which says "passes through applicable NQ gates". Read literally, it puts pressure on thresholds when a weaker model can't pass.
  - **M2's missing checks.** Its exits leave out a reproducible install, restart recovery and a regression check on earlier engines.
  - **Cloud chapters** depend on D5 and approved spend.
  - **v0.2's M3 exits test only packaging:**
    - nothing tests design-then-lock, consent, dialogue attribution or the LLM stages;
    - guided recording needs the recorder, which comes a milestone later;
    - "every chapter file from two engines" is ambiguous;
    - "the M4B shows chapters in Apple Books" can't be checked on this Windows machine.
- **Evidence.** PLAN.md:74-75, :254, :660-661, :945-956, :959-972, :975; brief p.4 §7.
- **Fix.**
  - **Engines milestone Done-when**, per engine (section 3):
    - chapters pass through the applicable NQ gates, failures are flagged, and no threshold changes;
    - the environment rebuilds from its lock;
    - a mid-chapter restart resumes;
    - the parity engine's regression passages keep their verdicts, in a real-GPU run with your go-ahead;
    - Google's are checked against recorded fixtures, or one approved call;
    - cloud chapters run only after D5 and an approved budget.
  - **Robustness tests** (invalid reference, unavailable worker, memory pressure) use fake workers (`#oom` and so on).
  - **Recorder first.** Move the AudioWorklet recorder ahead of guided recording.
  - **Casting exits (M6):**
    - a chapter with several characters, with no two speakers in one call;
    - a design-then-lock voice stays within an agreed wSIM band across 3 chapters;
    - the LLM stages pass coverage and insertion checks on recorded fixtures, with no unapproved paid call.
  - **Apple Books check.** Replace it with `ffprobe -show_chapters` plus a parser for both chapter formats. Check on an Apple device only if you have one.
  - **Kit target.** Keep "a new engine through the kit in a day" as a target, not an exit criterion.
- **Sources.** traceability:F06 (partly, major; M2 part); sequencing-scope:F04 (partly, major → minor); sequencing-scope:F07 (partly, major → minor).

#### R80 · Minor · Deliver earlier; the badge never blocks delivery
- **Issue.** "M1 audiobooks" overstates M1, which ends with a chapter MP3 and a FLAC master. Credits, the retail sample, the M4B and labels come in M3, after every engine. D2 now makes every delivery profile matter.
- **Evidence.** PLAN.md:37, :367, :593-596, :900-901, :931-932, :964-967; `lyrebird-reuse.md:62, 592`; STATUS.md:68.
- **Fix.**
  - Reword the preamble to "M1: mastered, QA-passed chapter files".
  - Make "First book out, every delivery profile" M2 (section 3).
  - State that the "Not yet piloted" tag never blocks delivery (R07).
- **Sources.** sequencing-scope:F06 (partly, major → minor).

#### R81 · Minor · Planning hygiene: SPEC first, entry gates and owner time
- **Issue.**
  - **`SPEC.md`.** It is "written in Milestone 0" but appears in neither M0's list nor its Done-when.
  - **NQ test fixtures.** No step captures real transcripts for the NQ tests.
  - **Visual system.** No milestone owns it. The reuse note's build order even calls M0's shell "unstyled".
  - **Open decisions.** They have no entry gates. Most are now answered; D5 remains.
  - **Your time.** You are the only approver, listener and committer, yet no milestone says how much of your time it needs.
  - **Unscheduled scope.** These planned items are in no milestone:
    - the Library room;
    - the Settings drawer, and the status display beyond the shell;
    - drift tracking in production;
    - the bandwidth-extension pass;
    - retention;
    - casting suggestions;
    - Read Aloud.
- **Evidence.** PLAN.md:17, :151-157, :248-249, :427, :584-585, :694-695, :874-875, :904-922, :1046, :1094-1119; STATUS.md:16-18, :60-71; `lyrebird-reuse.md:18, 83, 88, 121, 590`; `tts-evaluation.md:226-238`; `production-spec.md:145`.
- **Fix.**
  - **`SPEC.md` first.** v1, reviewed by you, is M0's first deliverable and an exit item. Update `SPEC.md` and `STATUS.md` at every milestone exit.
  - **Fixtures.** The M0 probes save transcripts, word rows, the audio hash and your verdict as NQ fixtures.
  - **UI shell.** Make M0's studio UI shell explicit (section 3). You sign it off on a gallery page, captured by an adapted `mock/shoot.ts`.
  - **Entry gates.** D5 before any real cloud call; the new questions where section 3 lists them.
  - **Owner time.** One line per milestone, labelled as estimates (section 3). You schedule listening sessions and GPU windows, and building carries on with fake workers meanwhile.
  - **Traceability.** One line per milestone placing the unscheduled items:
    - retention: M1;
    - the Settings drawer, with keys and budgets: with the paid-call layer;
    - production drift tracking and the bandwidth-extension pass: M5, because they need ECAPA and the enhance host;
    - casting suggestions: M6;
    - Read Aloud: dropped;
    - the Library room: replaced by search (R08).
- **Sources.** sequencing-scope:F08 (partly, major → minor); sequencing-scope:F09 (partly, major → minor); sequencing-scope:F10 (partly, major → minor); sequencing-scope:F13 (partly, major → minor); sequencing-scope:F15 (unverified).

### §16 How the brief maps onto VoxPop

#### R82 · Minor · Correct and complete the brief mapping
- **Issue.**
  - **WSL2 row.** It says "the Blackwell torch builds … are Linux-only". That is wrong: cu128 (sm_120) wheels exist for Windows too, and this machine already runs Windows-native torch 2.11.0+cu128 for ComfyUI. WSL2 is still the right choice, for other reasons, and you approved it (D1).
  - **Missing rows.** §16 has no rows for two brief requirements:
    - §5: "preserve sentence/segment identifiers and reader timing maps";
    - §7: "existing providers and reader playback must pass regression tests".
  - **§7 row.** It doesn't cover testing both modes.
- **Evidence.** PLAN.md:999-1019, :1006, :1096-1097; `tts-evaluation.md:279` (c6); `tts-landscape.md:105` (C19); `target-models-verification.md:61, 107-108, 147-150, 225`; brief p.3 §5 and p.4 §7.
- **Fix.**
  - Reword the WSL2 row: "Needed: all four are Linux-first. ZONOS3's CUDA server and the vLLM/SGLang-Omni stacks are Linux-only. On Windows, Qwen3-TTS's stock package ran about 10× slower than real time (#89; one user reported about 3× faster after moving to Linux), and VoxCPM2's `optimize=True` breaks (#258). Keeping every GPU process inside WSL lets one flock lease cover them all (§6), and LyreBird already runs this way. Blackwell (cu128) torch wheels exist for Windows too, so torch is not the reason. Approved 2026-12-08 (D1)."
  - Add the two missing rows. Point them to:
    - text revisions marking only the affected segments stale (:450-451);
    - the timing map (:937);
    - playback that follows the text word by word (:527);
    - WebVTT and SMIL from the same alignment (:598);
    - the anchor accuracy bar (R40).

    Note that ChapterStream's reader stays untouched.
  - Extend the brief §7 row with both modes (R64) and the regression check (R79).
  - Point the brief §3 row to the start-fresh decision (R34).
- **Sources.** traceability:F09 (partly, major → minor); fact-check:F01 (partly, major → minor); traceability:F05 (rows part); traceability:F06 (row part).

### §17 Risks and mitigations

#### R83 · Minor · Update the risk table
- **Issue.** The risk table quotes figures without their qualifiers, undercounts disk use, and lacks risks this review found.
- **Evidence.** PLAN.md:1024-1041.
- **Fix.**
  - **Long-form row:** use the qualified Qwen and VoxCPM2 figures (R31).
  - **Disk row:** C: is the real limit, and the virtual disk doesn't shrink. The footprint is about 100 GB, not 35 GB (R12).
  - **New risks:**
    - a wedged GPU that needs a WSL restart only you can run (R17, R18);
    - other apps' idle models resident on the card (R22);
    - NQ verdicts that can't be compared across engines unless one judge is used (R20);
    - your time as the critical path (R81).
- **Sources.** fact-check:F14 (unverified); fact-check:F10 (unverified); gpu-architecture:F03; gpu-architecture:F07; gpu-architecture:F02; sequencing-scope:F13.

### §19 Decisions for you

#### R84 · Minor · Fold in the 2026-12-08 answers and add the new questions
- **Issue.**
  - §19 still asks all nine questions, though eight are answered.
  - §3 still marks WSL2 and the library path "proposed".
  - §19.6 promises the apps "can't crash each other".
  - §19.7 asks only about wiring the models into ChapterStream, not about a file-only hand-off.
- **Evidence.** PLAN.md:114, :117, :1094-1119; STATUS.md:60-71.
- **Fix.**
  - Record the answers in §19 and §3:
    - D1: WSL2 approved;
    - D2: all channels, plus Audible with your own narration;
    - D3: start fresh;
    - D4: library at `C:\Users\david\Music\VoxPop`;
    - D6: patch LyreBird, showing the diff first;
    - D7: wire into ChapterStream later, keeping the engine API open to an external client;
    - D8: ask first before GPU work;
    - D9: non-commercial scorers lab-only.
  - Keep D5 open, gated before the first real cloud call.
  - Reword §19.6 as in R22.
  - Add the new questions Q1–Q11 (section 5).
- **Sources.** sequencing-scope:F08 (partly, major → minor; answers part); traceability:F09 (§19.1 part); gpu-architecture:F02 (§19.6 part); traceability:F04 (confirmation part); traceability:F05 (hand-off question part).

## 3. Corrected milestone list

The delivery-lead and M0 lenses justify a new order (R76–R81, R22, R23), and D2 makes your own narration a priority. Changes from v0.2:
- M0 gains `SPEC.md`, engine spikes, the residency-aware guard, the LyreBird patch and fault tests. The Tier 2 probe moves to the engines milestone, where real host pairs exist.
- v0.2's M1 splits into three slices, each with its own exit.
- Delivery comes straight after the first chapter: "first book out", with every profile you chose (D2).
- Your voice comes before the remaining engines. Q1 asks you to confirm; swapping M3 and M4 breaks no dependency.
- The benchmark follows the engines. M5, M6 and M7 get exit criteria.
- Every milestone ends by updating `SPEC.md` and `STATUS.md`, lists the plan items it closes, and states the owner time it needs (estimates).

| | Milestone | Entry gate |
|---|---|---|
| M0 | Foundations, contract and risk spikes | D1, D6, D8 (answered); Q2 |
| M1 | First chapter on Chatterbox parity (three slices) | None (D3 answered: no import) |
| M2 | First book out, every delivery profile | Q8 (channel scope). A distributor confirmed in writing before its profile is built |
| M3 | Your voice, to Audible | Q1 |
| M4 | Every engine, paid cloud and Lab v1 | D5 before any real cloud call |
| M5 | Benchmark, pilot, recommendation and handover | None |
| M6 | Cast and multi-voice | None |
| M7 | Scripts, podcasts and drama (secondary) | Q6 |
| Later | ChapterStream access to VoxPop's engines (D7); optional hand-off package (Q10); line lists if Q9 says so | None |

### M0 — Foundations, contract and risk spikes
**Build, with no GPU:**
- `SPEC.md` v1 first, reviewed by you (section 4).
- Skeleton from LyreBird: renamed (R15), auth with dev-mode Host/Origin checks (R74), schema v1 with provenance (R11), events, worker protocol v1 (R13).
- Studio UI shell: design tokens, Inter and JetBrains Mono, the code-drawn icon and splash, and a few primitives on a gallery page you sign off. Heavier components come with the M1 screens that use them (R81).
- Environments: `control`, `chatterbox-parity` and `nq` (R10, R20).
- GPU lease v1, the arbiter, the residency-aware foreign-GPU guard, and incident capture with the no-kill rules (R17–R19, R22, R27).
- The LyreBird lease patch: diff shown to you; you commit (D6).
- Fake TTS and ASR with sidecars; test tiers T0–T2 (R13).

**GPU windows, with your go-ahead (D8, Q2):**
- the parity smoke test, and a golden regression set on a new reference clip (R28);
- the NQ probe: CPU int8 against GPU fp16 for throughput, WER/CER on a labelled human-read set, and agreement, judged by a rule written into `SPEC.md` beforehand (R20);
- peak and steady RAM per host (R25);
- engine spikes, one at a time under the lease: Chatterbox V3, Qwen3-TTS 1.7B Base, VoxCPM2, and ZONOS3 on Zyphra's CUDA server, then on the ggml-CUDA server. Each ZONOS3 path is timeboxed to about a day. A failure becomes a documented blocker and doesn't hold up M0 (R76).

**Done when:**
- the desktop icon starts VoxPop, and the fake slice runs end to end: perform-line API → arbiter → fake TTS → fake NQ → FLAC take and DB row → event → playback in the UI;
- these fault tests pass on fakes:
  - an external process holds the lease: VoxPop waits, shows the holder and never overlaps it;
  - `#cuda`: all hosts stop, in-flight items are requeued with an infrastructure count, and the breaker trips;
  - the engine is killed mid-write: it restarts paused, with no duplicate take, no lost circled take, and `.part` files swept;
  - the CPU NQ worker never initialises CUDA;
  - a hung fake host is marked "hung" and never killed;
- the parity smoke test passes and the golden set is recorded;
- every target engine has a spike verdict: works, works with overrides, or blocked, with evidence;
- NQ placement is set from the probe, and `SPEC.md` and `STATUS.md` are updated.

**Owner time (estimate):** `SPEC.md` review 1–2 h; one or two GPU windows of a few hours.

### M1 — First chapter on Chatterbox parity
**M1a — Booth.** Perform, takes, NQ gate v1 (R51), circle, export. Basic Cast: upload a reference with the clip gate on the raw clips, a Whisper-checked transcript and one-tick "your own voice" rights (R33). Done when you use it for real lines, and no take ever shows "passed" without a check.

**M1b — One chapter end to end.** Import (all ported formats and EPUB), normalisation with Roman-numeral rules (R35), the lexicon, segmentation, the persistent scheduler with generate and check as separate work items, assembly with the bed and the corrected master order (R41), pre-delivery QA with head and tail minimums (R44), chapter proof (R40) and the timing map. Accepted on fake workers in the test suite first, then on Chatterbox.

**M1c — Review.** Continuous play-through with heard coverage, one-key verdicts, mark at playhead, pickups that re-take only the flagged segment, and the approval gate with its waiver (R39). The NQ calibration protocol (R50).

**Done when:**
- a real chapter goes from manuscript to a mastered, proof-listened, approved chapter;
- it passes pre-delivery QA and chapter proof, and its anchors have p95 ≤ 0.5 s;
- a restart mid-chapter resumes, cancel and retry work, and nothing bypassed shows as passed;
- calibration meets your confirmed targets for the defect categories NQ is built to catch;
- you sign off a short walkthrough of each screen (R09).

**Owner time (estimate):** 2–3 h labelling about 300 segments, plus about 1.2× runtime of proof-listening per chapter.

### M2 — First book out, every delivery profile
- Title record and credits chapters at project setup (R04, R46). The pronunciation gate and concordance (R35). The production lock and canary (R38). Segment level matching and the similarity trigger (R42). Dialogue pause classes (R43).
- Deliver: the chapter MP3 set, M4B with both chapter formats, Apple single track, Google package, cover and WebVTT/SRT. The narration record and labels for every channel you chose (D2, Q8). ACX and INaudio blocks for AI narration. The book-level QC summary (R40, R47).
- Optional Claude help with text prep: the paid-call layer (R75), the LLM pronunciation scan and the heteronym pass.
- **Done when:** a short test book is delivered in every chosen profile; each label matches the narration record; the ACX profile refuses an AI-narrated title; M4B chapters are verified with `ffprobe -show_chapters` plus a parser for the QuickTime `chap` track and the Nero `chpl` atom; the QC summary is produced.

### M3 — Your voice, to Audible
- The recorder: AudioWorklet PCM, raw input, "Quiet room", and the ON AIR tally reserved for a live mic (R54). Session room tone of at least 30 s. Record mode for whole chapters, with teleprompter and punch-and-roll (R53).
- Alignment to the manuscript, NQ calibrated for human speech, outtake and re-read detection through an edit list you approve, region edit tools, one clean-up chain per recording setup per book, and the ACX profile.
- The clone-reference preset. Your clone is labelled Authorized Voice Replica.
- **Done when:** a recorded test chapter with planted misreads and one re-read sentence has every misread flagged and the outtake removed; after a full human Edit and QC pass, it passes pre-delivery QA with clean-up passes only; the clone-reference preset gives a reference Chatterbox accepts.
- **Owner time (estimate):** recording one test chapter, plus about 1.2× its runtime of QC.

### M4 — Every engine, paid cloud and Lab v1
- Engines: Chatterbox V3; Qwen3-TTS 1.7B (Base, then VoiceDesign with design-then-lock); VoxCPM2; ZONOS3 with its server lifecycle (R21); ElevenLabs and Google (D5). Each gets the kit probes and capability tests (R29), `docs/engines/<name>.md`, and reference-transcript capture where the engine needs it.
- Voices that move between engines (R32). The paid-call layer extended to ElevenLabs and Google (R75).
- The Tier 2 probe per real host pair, switched on per pair in monitored mode (R23).
- Lab v1: the light shoot-out, both listening modes, NQ yield, RTF and VRAM, and "Use this voice" (R60, R63).
- **Done when, per engine:** the smoke test passes and the engine appears with capability flags and licence class; a preview renders; a chapter completes through the pipeline with every segment passed or flagged with a reason, recording first-pass yield, retries, RTF and peak VRAM; cancel works; re-render follows §9.5's limits; the environment rebuilds from its lock; the parity engine's regression passages keep their NQ verdicts (a real-GPU run, with your go-ahead). Cloud engines: mocked integration plus one approved short call until D5's budget is set (R79).

### M5 — Benchmark, pilot, recommendation and handover
- Scorer environments, settling one lab host against one environment per scorer. The frozen suite with 20% held out. The pronunciation probe. Model and casting tracks. Controlled and production conditions, with long-context modes as their own condition. Join metrics. Anchors and canaries. The pre-declared scorecard (R61–R68).
- The pilot: at least 3 chapters × 2 engines, NQ validated per engine, and residual defects and your QC minutes per finished hour (R66).
- **Done when:** the suite is frozen and versioned; every system runs on the fixed seed lists; the pilot is done; the 90k-word estimate is labelled as an estimate; the recommendation comes from the scorecard; the handover report includes the brief's missing items (R78); a Tier 2 decision is recorded per host pair; each engine is piloted or keeps "Not yet piloted"; the parity and Google engines still pass their regression set.
- **Owner time (estimate):** 10–20 h of listening in 20–30-minute sessions, plus 1–2 h of reference readings.

### M6 — Cast and multi-voice
- The full Soundbooth port (guided recording, pitch calibration, tags), design-then-lock, and consent evidence for other people's voices.
- Narration modes (R37), dialogue attribution and review, and the LLM stages for direction, attribution, casting suggestions and front/back-matter detection, tested on recorded fixtures (R75).
- Per-voice speed, pitch and filters; per-line effects (R58); EPUB 3 Media Overlays.
- **Done when:** a chapter with at least two attributed characters on different voices passes QA, with no two speakers in one call; a design-then-lock voice stays within an agreed wSIM band across 3 chapters; the LLM stages pass coverage and insertion checks on recorded fixtures, with no unapproved paid call.

### M7 — Scripts, podcasts and drama (secondary)
- The script format, the Serially show-audio port (R56), the Mix step, loudness presets (Q6), ElevenLabs dialogue and chapter markers.
- **Done when:** a real Serially episode script, exported once by you, is re-produced end to end; cues are auto-placed and you review them; ducking and chapter markers work; the master is within ±1 LU of its preset; every podcast row of the port ledger is ported or signed off as dropped (R57).

### Later
- ChapterStream access to VoxPop's engines (D7). `SPEC.md` v1 keeps the engine API versioned and documented, so an external client stays possible (section 4, item 12).
- The optional file-only hand-off package, if you want it (Q10).
- A line-list project kind, wherever Q9 puts it.

## 4. What SPEC.md must decide for Milestone 0

Mainly from the m0-build lens, with the GPU and test items from gpu-architecture. Each is a decision to write down before code depends on it.

1. **Cancel, timeouts and kills** (R17).
   - Cancel takes effect at a segment boundary. Chatterbox may also cancel inside a call through T3's per-token hook, installed at `T3HuggingfaceBackend.__init__` as ChapterStream does.
   - A timeout never kills. The host is marked "hung", the GPU lane pauses, and you choose Wait or Stop.
   - Generate timeouts start at "acquired".
   - Quit waits for an in-flight call, bounded by its expected time. The launcher's grace timers derive from that bound.
   - PDEATHSIG becomes SIGTERM, handled as a drain.
   - The sweep never SIGKILLs a lease holder.
   - The only automatic kills are of lease-free orphans from a previous run, and each is logged.
2. **The NQ judge** (R20). One configuration for every engine: large-v3, compute type, device class, `ctranslate2==4.9.2`, beam size, VAD and word-timestamp settings. A dedicated `nq` worker. The M0 probe's metrics, and its decision rule, are written down before the run.
3. **Parity** (R28). English `t3_cfg`, chatterbox-tts 0.1.7, the five ported patches, TF32 on, `min_p` 0.08 and `top_p` 0.92, `torch.manual_seed` immediately before `generate`, and raw output (no peak normalisation). Multilingual V2 is removed from the parity engine, or labelled experimental and not for narration. The golden set uses a new reference clip and compares by tolerance, not hash.
4. **The parity clone** (R10). LyreBird's `setup-env.sh` is the template. Its lock is a sha256 manifest plus `pip freeze` and the known pin violations. Workers set `KMP_DUPLICATE_LIB_OK=TRUE`. Snapshot `5bb1f6ee…` is copied into `VOXPOP_MODELS` and loaded with `from_local`.
5. **Environments, locks and caches** (R10).
   - The M0 environments, and one VoxPop-owned CPython per minor version.
   - The lock format, and source SHAs, never `main`.
   - `UV_LINK_MODE=copy` and a private uv cache.
   - `HF_HOME` and per-worker cache directories.
   - What worker-side code may import.
6. **Lease v1** (R19).
   - The path, with a dev/test override only.
   - A non-blocking acquire with events.
   - `O_CLOEXEC`, fork handling and the spawn start method.
   - Synchronise before unlock.
   - The engine holds the lease while a host starts, stops or tears down, and the host never takes it then.
   - The JSON note's v1 schema, the holder read from `/proc/locks`, and a maximum hold per section with a yield to waiters.
   - The contract the LyreBird patch follows.
7. **Worker protocol v1** (R13).
   - A `req_id` on every command and event, and the `ready` handshake.
   - The M0 commands: `load`, `unload`, `voice.prepare`, `tts.generate`, `asr.transcribe`, `cancel`, `ping`, `shutdown`, plus lease events.
   - Result telemetry and error codes (`voice_unknown`, `lease_timeout`, `hung`).
   - Hosts write float32 WAV, and the engine encodes FLAC, recording any gain or clipping.
   - `ParamSpec` gains bool and choice types and a per-engine seed range.
   - An ownership marker for external servers.
8. **Fake workers** (R13).
   - A `fault` request field honoured only in fake mode.
   - A deterministic, voiced fake TTS that writes a sidecar of what it "said".
   - A fake ASR that reads the sidecar, so the expected text never reaches it.
   - Fake VAD and pitch from the sidecar.
   - Fake incidents, a fake lease directory and a speed knob.
9. **Test tiers and isolation** (R13). T0 runs fakes in the control venv, with network and paid SDKs blocked. T1 is a per-environment import self-check with no CUDA context. T2 is an opt-in GPU tier gated on your go-ahead, the real lease and the guard. Home, lease, caches and ports are isolated.
10. **Schema v1** (R11, R12, R45).
    - The table list.
    - Provenance columns on takes, and an incidents table.
    - A decision on the "block" level.
    - Root-relative paths and id prefixes.
    - `synchronous=FULL`.
    - Which tables arrive in later migrations, and the migration exit test.
11. **Ports and identity** (R15). Reserved port ranges. Dev and test ports bind exactly, with no fallback. A Windows-side port check, and a per-launch health token. Renamed identifiers, and a test that no LyreBird identifier survives.
12. **Auth and the engine API** (R74; D7). Dev mode keeps the Host/Origin checks and loads no real keys. Session rules. The engine API is versioned and documented, and v1 auth doesn't rule out a separate token for a future external client.
13. **Keys** (R74).
    - Keys live only in a 0600 file.
    - The worker environment is an allowlist with no keys or HF tokens.
    - Logs and error messages are redacted.
    - The Google key goes in the `X-Goog-Api-Key` header.
    - Claude credentials come from the `ant auth login` profile in WSL or the key file.
    - The threat model is written down: `\\wsl$` is readable by your own Windows processes.
14. **Foreign-GPU guard** (R22).
    - Windows `nvidia-smi.exe` sampling through interop, against an M0 idle baseline.
    - Windows and WSL process scans, with LyreBird among the names.
    - The threshold.
    - The remembered "proceed while resident (unproven)" choice.
15. **Incidents and observability** (R18, R27).
    - Infrastructure retries capped at 2, then quarantine.
    - The slow-fault breaker, the settle deadline and the "wedged" state.
    - A canary after every restart, and suspend/resume handling.
    - A telemetry ring buffer, `/dev/kmsg`, `faulthandler`, lease logs and tray notifications.
16. **Storage** (R12). Mirroring circled, approved and paid takes to the library. Backups on approval and before migrations. Reconciling after a restore. Purge rules. Disk checks on C:.
17. **M0 scope.**
    - The exact fake slice, and whether it uses a skeleton of the M1 scheduler.
    - The list of M0 fault tests.
    - The probes in the GPU window.
    - The ZONOS3 spike rules: a process group, a sweep marker and a budget-derived `--memory-ratio`. Its full lifecycle is specified before M4.

## 5. New or changed decisions for you

§19 items 1–4 and 6–9 are answered (`STATUS.md:60-71`), and D5 is still open. These questions are new, or change an answer you gave. The recommended option comes first.

**Q1. Milestone order: your voice before the remaining engines?**
- *Why:* D2 makes the own-voice path a priority, and it is the only route to Audible. M0's engine spikes now retire the sm_120 risk early, so delaying full engine integration hides no risk. But model testing is also a primary job, and it moves back one milestone.
- *Options:* (a) your voice as M3, engines as M4; (b) engines first, as in v0.2; (c) your voice straight after M1, before "first book out".

**Q2. The M0 GPU windows: approve the new scope?**
- *Why:* D8 says ask first. The windows now add engine spikes for the four new local engines and drop the Tier 2 probe, which moves to M4 where real host pairs exist. Estimate: a few hours of quiet-card time, likely over two sessions. Builds run without the GPU, and ZONOS3's first-start compile can take minutes.
- *Options:* (a) approve as proposed; (b) parity and the NQ probe now, spikes in a second window later in M0; (c) keep spikes in the engines milestone and accept finding sm_120 problems later.

**Q3. The LyreBird patch: also unload before handing over the lease?**
- *Why:* sharing the lease stops the two apps generating at once. But LyreBird keeps models loaded for 10 minutes in balanced mode, or indefinitely in performance mode (`config.py:343-345`, `scheduler.py:600-611`). VoxPop starting a host beside a resident LyreBird is the unproven case. §19.6's "can't crash each other" overclaims.
- *Options:* (a) the patch also makes LyreBird unload before releasing the lease when VoxPop is waiting; (b) share the lease only, and VoxPop waits while LyreBird holds memory; (c) share the lease only, and VoxPop proceeds with a warning.

**Q4. When ChapterStream's models are resident on the card.**
- *Why:* ChapterStream stays untouched. Its pool idles at about 4.9 GB per instance, and its Windows Whisper stays loaded for 180 s after use. Waiting whenever foreign memory is resident would make VoxPop unusable, and proceeding is the unproven residency case.
- *Options:* (a) wait and say why, offering a one-click "proceed while ChapterStream is resident (unproven)", remembered per app and recorded in incident notes; (b) always wait; (c) always proceed, with a warning.

**Q5. Proof-listening before approval.**
- *Why:* Whisper checks words, not performance. The Audible Studios method the plan cites uses full listens. A QC listen at about 1.2× runtime is about 12 h for a 10 h book.
- *Options:* (a) required by default: a chapter is approved only after a full play-through (at least 98% of its runtime heard) or with an explicit waiver printed on the QA report; (b) optional, with coverage shown; (c) required only for books going to retail.

**Q6. Default loudness for podcasts.**
- *Why:* v0.2 uses Apple's −16 LUFS / −1 dBTP. Serially masters podcasts at −14 LUFS / −1.5 dBTP, its streaming/YouTube target.
- *Options:* (a) Apple −16 as the default, with Serially −14 as a preset; (b) Serially −14 as the default; (c) choose per show.

**Q7. Paid calls in the Booth and Lab (extends D5).**
- *Why:* ground rule 7 wants an estimate before each paid run. A confirmation for every Booth line breaks the perform-and-listen loop, and Booth and Lab runs belong to no project budget.
- *Options:* (a) show the estimate on the button, confirm only above a threshold you set (say $1) or for chapter- and book-scale runs, and give the Booth and Lab a monthly studio budget; (b) confirm every paid run; (c) no cloud voices in the Booth.

**Q8. Channel scope.**
- *Why:* D2 says "all of them" and lists Google Play, Kobo, Spotify, Apple, direct sales and Audible. Storytel and library platforms were also in v0.2's list. INaudio is the main wide route for your own narration. Each channel needs a profile, and Apple, Storytel and libraries need a distributor confirmed to take self-hosted TTS.
- *Options:* (a) include Storytel, libraries and INaudio for your own narration; (b) Storytel and libraries, but not INaudio; (c) only the channels D2 lists.

**Q9. Line lists, as LyreBird does them.**
- *Why:* LyreBird's core workflow is a CSV of lines, a batch of takes, and one named file per line. VoxPop has nothing like it for game lines, prompts or e-learning.
- *Options:* (a) add a "Line list" project kind in M7; (b) add it early, in M1 or M2 (it is cheap); (c) not in v1.

**Q10. A file-only hand-off to ChapterStream.**
- *Why:* D7 plans engine access for ChapterStream later. A lighter option is an export you import by hand: the chapter MP3 at ChapterStream's spec, anchors JSON aligned to its display text, and the text hash. There is no runtime tie.
- *Options:* (a) yes, after v1; (b) no, the engine API (D7) is enough.

**Q11. Five smaller defaults to confirm.**
- Several engines stay loaded when VRAM and RAM allow, but generate one at a time. Concurrent generation needs its own probe and an explicit switch (R02).
- Chatterbox parity stays the default narrator engine for new projects until you change it after M5 (R03).
- Four rooms (Booth, Projects, Voices, Lab) plus a global search, instead of a separate Library room (R08).
- Read Aloud is dropped from v1. It was TrashFire's, and TrashFire is untouched (R57).
- NQ calibration starts from these targets for you to confirm in M1: at least 95% recall and at most 20% false flags, for the defect categories NQ is built to catch (R50).
- *Options:* (a) confirm all five; (b) discuss the ones you name.

<!-- APPENDICES-CONTINUE -->
