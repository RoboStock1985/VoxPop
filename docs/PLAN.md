# VoxPop — Product Plan

A standalone desktop voice studio for the local RTX 5090. Its two main jobs are making
**professional audiobooks** and **testing new TTS models**.
- **Audiobooks:** import a manuscript, cast a narrator and any character voices, and render with
  local models or cloud voices, or narrate it yourself. Whisper checks every line; failures are
  fixed or picked up. Chapters are mastered to retail spec, proof-listened and delivered.
- **Model testing:** put any model or voice through the same passages and compare them blind on
  measured accuracy, naturalness, speed and reliability.
- **Your own voice:** record or upload it, clean it up, and use it as narration, pickups or a
  cloned voice.

The look is sleek and quiet, like a real studio. You direct the session: cast, perform or record,
circle the best take, fix, review and deliver.

- Status: **draft v0.3, 2026-12-08.** It now reflects the verified review of v0.2
  (`docs/research/2026-12-08-plan-review.md`) and your decisions of 2026-12-08. §19 lists what is
  still open, each with a default. Building starts with M0 (§15).
- Technical contract: `SPEC.md`, written first in M0.
- Evidence, in `docs/research/`:
  - `2026-12-08-plan-review.md`: the verified review of draft v0.2;
  - `2026-12-04-*.md`: the ChapterStream/Serially audits (narration/NQ, Soundbooth/post),
    target-model verification, cloud TTS and enhancement, distribution policy, production spec,
    TTS evaluation, the open-model landscape and the LyreBird reuse map.
- Source brief: *ChapterStream — Local narration upgrade, implementation brief* (29 Nov 2026). It
  was written for ChapterStream; by your direction its model work is delivered in VoxPop instead.
  See §16.

---

## 1. What VoxPop is for

| Priority | Job | What "done" looks like |
|---|---|---|
| Primary | Professional audiobooks, voiced by AI or narrated by you | Manuscript in → retail-ready, NQ-checked chapter files and an M4B out, with every line accounted for and every second's provenance recorded |
| Primary | Testing new TTS models | Same passages through any engine or voice; blind, loudness-matched listening plus measured accuracy, naturalness, voice match, speed, VRAM and long-form reliability; results kept and comparable across versions |
| Secondary | Scripts, podcasts, multi-voice drama | Speaker-labelled scripts cast to voices, mixed with beds, effects and stings as Serially does, and mastered to the destination's loudness |
| Secondary | Your own voice, beyond books | Record or upload; improvement passes; use as a cloned voice, a reference clip or podcast audio |

**The rule that shapes delivery.** Audible/ACX accepts **human narration only**, and has done since
at least 2021; its only AI routes are Amazon's own. ACX says Audible "is working to accept
third-party TTS", but gives no date. Voices by INaudio (formerly Findaway) takes AI narration only
as *unmodified* packages from Google Play Books, ElevenLabs or Spoken Press, so no AI-voiced VoxPop
book qualifies.

You chose every channel (§19.2). An AI-voiced VoxPop book can go to:
- Google Play Books and direct sales: direct, confirmed;
- Kobo: direct and likely, though its rules were read only through a search index;
- Spotify for Authors: direct, for Spotify only. Whether UK authors can upload directly, and whether
  a self-hosted model counts as an accepted provider, are unconfirmed;
- Apple Books, Storytel and library platforms: only through a distributor, and none is yet confirmed
  to take audio from self-hosted models. PublishDrive is the first to ask, because it publishes
  rules for AI-narrated audiobooks on those stores. VoxPop builds a distributor's profile only once
  you have its confirmation in writing.

**Your narration is a priority, not a late extra.** A book for Audible must be narrated by you. You
record whole chapters against the manuscript. VoxPop aligns each recording to the text, checks every
word as NQ does for TTS, catches outtakes and re-reads through an edit list you approve, and keeps
clean-up non-generative (§11). Books you narrate can also go wide through INaudio. Storytel,
libraries and INaudio weren't among the channels you named, so §19.21 asks you to confirm them.
§9.10 has each store's rules and their source dates.

**Not in v1:**
- Writing content. Claude/GPT help *prepare* text for speech; they never write the book.
- Uploading to retailers. VoxPop builds the delivery package and you upload it.
- Video.
- Music or SFX generation. LyreBird does that, and VoxPop imports its files.
- Accounts, hosting, multiple users.
- ChapterStream integration. ChapterStream may use VoxPop's engines later (rule 1).

## 2. Ground rules

1. **Standalone.** VoxPop copies what it needs from ChapterStream/Serially and LyreBird and never
   imports, calls, starts or stops them.
   - ChapterStream stays untouched. VoxPop doesn't read its database or its voices; you start fresh.
   - ChapterStream may later call VoxPop's engines, so VoxPop's engine API is versioned and
     documented for an outside client. Nothing in ChapterStream changes now.
   - The one change to another app is LyreBird's GPU-lease patch (§6). You see the diff first, and
     you commit it.
2. **Nothing silent.**
   - No silent fallback to CPU, to a paid API or to another model.
   - No silently skipped check, and a check that didn't run is never shown as passed.
   - Every failure carries a human-readable reason.
3. **QC accuracy over speed.** This is your standing priority. NQ thresholds are never weakened to
   let a model pass.
4. **The manuscript is sacred.** Respellings, normalisations, direction and model markup live in a
   separate *performance layer*. NQ compares against the expected spoken text, never against
   tags.
5. **Lossless until delivery.**
   - Takes and masters are FLAC.
   - Every deliverable is encoded once, from the master. ChapterStream re-encodes MP3 three times
     on the way to a chapter; VoxPop doesn't.
   - Deliverables are measured *after* encoding.
6. **Provenance for every second of audio.**
   - Each segment records who or what voiced it (engine, model revision, voice, or your
     recording) and which processing passes ran (generative or not).
   - Each take also records how it was made: environment lock, device, precision, seed and
     settings. This starts with the first take, because it can't be added afterwards.
   - Titles get a *narration record* that drives credits, AI labels and export rules.
7. **Paid calls only on purpose.**
   - Applies to ElevenLabs, Google, Claude and GPT.
   - Every paid run shows its estimated cost first (on the button, for a single line) and counts
     against a budget: the project's, or a monthly studio budget for the Booth and Lab.
   - Chapter- and book-scale runs, and any run over a threshold you set, ask before they start.
     Until you set a threshold, every paid run asks.
   - Retries on paid engines are capped, and deterministic engines are never auto-retried.
   - During development, no real paid call is made without your approval. Your plan tiers, keys and
     budget caps are needed before the first one (§19.5).
8. **Official sources, pinned, reviewed.**
   - Models, code and packages come only from official sources, pinned to an exact commit or hash,
     never to a branch such as `main`. Each environment is built from a hash-checked lock.
   - Install scripts and any remote code are read before they run.
   - Weights are downloaded once into VoxPop's own cache and verified against their hashes (§3).
   - A quantised build is made by VoxPop from the official weights, with its method and output hash
     recorded. A community quantisation needs your explicit exception.
9. **Be a good GPU citizen** (§6). Never kill a process VoxPop didn't start, and never run
   `wsl --shutdown`.
10. **Honest capabilities.** Every engine declares what it supports. A control appears only after a
    capability test shows it has a measurable effect: a rate control must change the duration, for
    example. A control the model ignores is hidden or disabled, never faked.
11. **Preview == export.** What you hear is what the default delivery preset produces.
12. **Tests never load real models,** not even small CPU ones such as Silero VAD. They use fake
    workers, as LyreBird's do. Real-GPU checks (smoke tests, probes) are a separate tier that runs
    only in a window you give, under the real lease.

## 3. Defaults

| Topic | Default | Status |
|---|---|---|
| Product shape | Standalone app in its own repo, `c:\repos\VoxPop` | Agreed 2026-12-04 |
| Users | Single user, this machine only | Agreed 2026-12-04 |
| Primary uses | Audiobooks (voiced by AI or narrated by you) and model testing; scripts/podcasts secondary | Agreed 2026-12-04. Your own narration made a priority 2026-12-08 |
| Sales channels | Every channel in §1, plus Audible/ACX for books you narrate | Agreed 2026-12-08. Storytel, libraries and INaudio are yours to confirm (§19.21) |
| Engines | ZONOS3-Mini, VoxCPM2, Qwen3-TTS 1.7B, Chatterbox Multilingual V3, Chatterbox as in Serially, Google TTS, ElevenLabs | Agreed 2026-12-04 |
| Starting voices | None imported: no Serially voices, and no read of ChapterStream's database. Chatterbox parity is tested with a new reference clip | Agreed 2026-12-08 |
| Several models at once | Several engines stay loaded when VRAM and RAM allow, once a residency probe has passed for that pair; until then, one engine host at a time (§6 Rule 2). Loaded engines generate one at a time. Generating concurrently would need its own probe and your explicit switch | Agreed 2026-12-04. Generating one at a time is yours to confirm (§19.14) |
| Claude and GPT | Allowed where they help (§14) | Agreed 2026-12-04 |
| Cloud accounts | Your ElevenLabs plan tier, whether to reuse the existing Google Cloud TTS key, and per-project budget caps | **Open** (§19.5). Needed before the first real paid call |
| Lab scorers | Permissive tools everywhere. Non-commercial scorers (SQUIM-MOS, NISQA, SpeechJudge) run only in a clearly flagged lab-only mode, never in production QC (§13.2) | Agreed 2026-12-08 |
| Runtime | LyreBird's skeleton. On Windows: the C# tray launcher and the Chrome app window. In WSL2 Ubuntu: the engine and the per-engine GPU hosts | Agreed 2026-12-08 (WSL2 approved, as the brief requires) |
| Ports | Engine 8680, falling back through 8681–8685; engine-owned model servers 8686–8689; dev 8690; tests 8691–8694. Dev and test ports bind exactly, with no fallback. Never 8000, 3000/3001, 8010, 8188, 8642–8669 (LyreBird) or 8765–8799. All were free on 2026-12-04, and VoxPop checks again at every start | Proposed |
| App home (WSL ext4) | `~/.local/share/voxpop/{db,envs,python,models,cache,work,logs,tmp}`. The GPU lease is at one fixed path shared with LyreBird, `~/.local/state/gpu-lease/`; tests use their own | Proposed. `models/` and `logs/` in use since 2026-12-08 |
| Library (Windows) | `C:\Users\david\Music\VoxPop\{Projects,Voices,Recordings,Lab,Exports,Backups}` | Agreed 2026-12-08 |
| Launcher/profile | `%LOCALAPPDATA%\VoxPop\{logs,chrome-profile}`; Chrome, never Edge | Proposed |
| Model weights | VoxPop's own cache, `VOXPOP_MODELS` = `~/.local/share/voxpop/models`, in the standard Hugging Face layout. Each model is pinned to an exact commit in `setup/models.lock.json`, and offline loads resolve to that commit. Weights already on this machine were copied, not re-downloaded. Shared caches are only read; every tool cache (Hugging Face, torch, Triton, uv) points inside the app home | Done 2026-12-08: 59.8 GB in place and verified (`models/MANIFEST.json`) |
| Look | Sleek dark studio, not LyreBird's pixel art (§4) | Proposed |

## 4. The experience

This section describes the finished studio. §15 says which milestone brings each part, and every
screen follows these rules from its first version.

### 4.1 Feel
You're the director in a quiet studio. VoxPop uses the words of a real session, one word for each
thing:
- **Cast** a voice for each role.
- **Perform** a line (an AI voice speaks; the rest of this plan says *render*) or **Record** it (you
  speak). Each attempt is a **take**.
- **Circle** the best take.
- **Fix** a line that failed: a new take, an edit, or a **pickup** you record yourself.
- **Review** each chapter as it will ship, approve it, and **deliver**.

A *line* is what you hear and fix; inside VoxPop it's a *segment*. Your *manuscript* is never
rewritten for speech (rule 4); **Script** is the step that prepares it. NQ verdicts read **Pass**,
**Listen** or **Retry**, so "review" only ever means the step.

The app should feel calm, fast and in control, never like filling in forms.

**Visual language**
- Near-black graphite surfaces, crisp off-white type, and one warm accent, amber.
- A red **ON AIR** tally, lit only while a mic is live. Rendering shows in the status chip.
- A cool teal for playback; otherwise, green and red only for pass/fail.
- Big, honest waveforms and small VU meters. Generous spacing and subtle motion.
- Inter for UI type and JetBrains Mono for timecodes. Both are SIL OFL and vendored.
- The icon is a round pop filter in front of a microphone capsule. It and everything else are
  drawn in code, so you never supply art.

### 4.2 Rooms (four, plus settings and search)

| Room | What you do there |
|---|---|
| **Booth** (home) | Type or paste a line, pick a voice, press Perform. Takes stack up as waveform cards with NQ badges; play, compare, circle, export or send to the Lab. Hit Record to read it yourself; Clean up is one button that asks what the recording is for. Quick speed, pitch and filter controls. |
| **Projects** | Books and scripts. **New project** asks who narrates (an AI voice, you, or both) and takes the book details for credits and packaging (title, author, publisher, copyright line, ISBN, cover), prefilled from the file. A left rail walks through **Script → Cast → Perform → Review → Deliver**; scripts and podcasts add **Mix** after Review. |
| **Voices** | The voice library: engine presets, cloned voices, designed voices and cloud voices. Create a voice by recording a guided script, uploading clips or describing it. Each voice shows a preview line, tags, the engines it's available on, and its rights record (§8). |
| **Lab** | Model testing. The default is a quick shoot-out: the same passages through a few voices, blind and loudness-matched, with a time estimate before it starts. Full benchmark suites and history when a decision needs them (§13). Every result offers "Use this voice". |

**The rail**
- **Script:** import the manuscript, choose what's narrated, settle pronunciations, and clear one
  inbox of suggestions (§9.1–9.2).
- **Cast:** choose the voices and set each one's speed, pitch and tone. An engine that hasn't
  passed a long-form pilot (§13.5) is tagged "Not yet piloted"; the tag informs and never blocks
  delivery.
- **Perform:** render the book, behind the 15-minute checkpoint (§9.5). When you narrate, this step
  is **Record**: you read from a teleprompter, and VoxPop aligns your reading to the text and
  checks it (§11).
- **Review:** proof-listen, always to the mastered chapter: VoxPop re-masters it in the background
  after each render pass or fix. Text follows the audio and flagged lines are highlighted (§4.3).
  Pauses, room tone and the processing chain sit in a **Sound** panel; per-line effects sit in the
  Review editor (§12). Approving a chapter freezes its master and runs the ACX checks on it
  (§9.7–9.8).
- **Mix** (scripts and podcasts): lanes for voices, beds, effects and stings, with ducking on by
  default (§12).
- **Deliver:** see where the book may go, from its narration record, then check and build each
  package (§9.9–9.10).

Around the rooms:
- **Settings drawer:** engines (install and health; licence in plain words: "Commercial use OK",
  "Conditions apply" or "Testing only", §7), keys, budgets, paths and defaults. Under Advanced: GPU
  policy, a "Keep models loaded between jobs" switch once a residency probe has passed (§6), and
  each LLM stage's model and effort (§14).
- **Search** (Ctrl+K) finds any line, take, voice or project.
- **Status chip, always visible,** in plain words with the queue and GPU-memory figures, e.g.
  "Rendering ch 9 · 312/1,840 · about 2 h left" or "Waiting for the GPU: LyreBird is using it".
  Click it for VRAM per model, the lease, the NQ worker and spend. Lease and foreign-GPU details
  come forward only when they block work.

### 4.3 Simplicity rules
- One obvious primary action per screen.
- Defaults that work with no tuning. Engine settings sit behind an "Engine room" disclosure, and
  only controls the engine really honours appear.
- **Waits and costs show on the button, before you press it.** A model load or swap, a reload after
  the idle unload, or ZONOS3's first-start compile says how long it takes and what it pauses, e.g.
  "Perform · loads VoxCPM2, about 1–2 min, pauses the book render". A paid action shows its
  estimate, e.g. "Perform · about $0.02" (rule 7).
- Review is keyboard-first, and plays the chapter straight through by default:
  - Space: play/pause
  - J/K: next/previous flag
  - Enter: accept a flagged line, with a one-key reason
  - X: mark an issue at the playhead, with a category; it becomes a flag, like NQ's
  - R: new take of this line
  - E: edit, choosing where the fix applies: this line, this book, all books, or the manuscript
    (a new revision; §9.2)
  - C: circle a take; A: A/B between takes
  - P: record a pickup on the teleprompter
- Status is always visible and every long job can be cancelled, so nothing blocks silently.

```
┌ VoxPop ─ "The Long Quiet" ▸ Review ─────────── ● Rendering 312/1840 · GPU 14.2/32 GB ┐
│ Script  Cast  Perform  [Review]  Deliver                                     Sound ▾ │
├──────────────────────────────────────────────────────────────────────────────────────┤
│ Ch 7 · The Ferry          ▁▂▅▇▆▃▂▁▂▅▇▇▅▃▁▁▂▃▅▆▅▃▂▁  02:14 / 21:48    NQ ■■■■■■□■■■   │
│  "You'll miss the last boat," said Ada, not looking up.            ✓ 9.4  take 2 ◎   │
│  The ferryman shrugged, coiling rope with the patience of …        ⚠ 6.1  3 takes    │
│     heard: "…with the patients of…"   [R] new take  [E] edit  [X] mark  [C] circle   │
│  Night came in off the estuary like a slow tide of ink.            ✓ 9.8             │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

### 4.4 First run and empty states
- **First launch** opens a one-page checklist. Every step can be skipped, and reopened from
  Settings:
  - the library folder, prefilled with `C:\Users\david\Music\VoxPop`;
  - engines, found by checks that never touch the GPU (environment built, pinned weights present),
    each with "Install · size · time". ZONOS3 warns that its first start compiles for minutes;
  - keys, Claude's included, in one form (`ant auth login` in WSL stays an alternative, §14);
  - a mic check, once recording has landed.
- **An empty room** offers one action, matched to what's built so far:
  - Booth, with no voices yet: "Upload a reference clip". "Record a voice" and "Add a Google key"
    appear when those features land.
  - Projects: "Drop a manuscript or script". VoxPop proposes the project kind from the file.
  - Lab: "Run the starter shoot-out" on a small bundled set of public-domain British passages.
- **Coming back:** the Booth opens with a Continue card: the active project and its next step.
  After an overnight run it adds a summary: lines rendered, lines that need your ear, failures and
  GPU incidents. Incidents, a paused GPU lane and finished runs also raise a tray or Chrome
  notification, as LyreBird's do.

## 5. Architecture

### 5.1 Processes
The engine and GPU hosts run in WSL2 Ubuntu. The launcher and the Chrome app window run on
Windows, as in LyreBird. You approved WSL2 on 2026-12-08.

```
Desktop icon -> VoxPop.exe (C# tray, Job Object KILL_ON_JOB_CLOSE, stdin lifeline)
   -> wsl.exe -> engine/run-engine.sh -> python -m voxpop_engine   (FastAPI, 127.0.0.1:8680; never imports torch)
        -> GPU hosts, started on demand, one pinned environment each, all under the GPU lease (§6):
             chatterbox     Serially parity: chatterbox-tts 0.1.7 + ChapterStream's server patches (English t3_cfg; §7)
             chatterbox-v3  Chatterbox Multilingual V3 from a pinned GitHub commit (master ab55923, 2026-11-04)
             qwen3tts       Qwen3-TTS 12Hz 1.7B: Base | CustomVoice | VoiceDesign (one variant loaded by default)
             voxcpm2        VoxCPM2
             zonos3         supervises Zyphra's CUDA server on 127.0.0.1:8686 (fallback: its ggml-CUDA server; §6 Rule 7)
             lab            scorers (ECAPA, UTMOS, Audiobox Aesthetics, TTSDS2; non-commercial ones lab-only), run as separate stages
             enhance        MossFormer2 SE/SR, RoFormer (audio-separator), Demucs
        -> nq worker: the one NQ judge for every engine (faster-whisper, Parakeet, ECAPA); CPU by default, no CUDA (§6 Rule 2, §10)
        -> CPU helpers: ffmpeg 8, DeepFilterNet3 (Rust binary), Silero VAD
        -> cloud adapters (no GPU): ElevenLabs, Google Cloud TTS, Claude, GPT
   -> chrome.exe --app=http://127.0.0.1:8680/#k=<nonce>   (own profile)
```

- **The engine's HTTP API is versioned and documented,** so ChapterStream can use VoxPop's engines
  later (rule 1, §19.7). Its work would go through VoxPop's queue and GPU lease like any other.

### 5.2 What comes from LyreBird
VoxPop starts as a renamed copy of LyreBird's skeleton (`c:\repos\MusicPrompter` at `b9f631f`).
The reuse map is in `docs/research/2026-12-04-lyrebird-reuse.md`. A few of its claims are wrong or
out of date; `SPEC.md` lists the errata, and where the two differ, this plan wins.

**About 58% of the engine, 54% of its tests, 92% of the launcher and 36% of the UI carry over:**
- the tray launcher with its Job Object and stdin lifeline;
- launcher secret → nonce → cookie auth, keeping the Host/Origin checks in dev mode;
- the stale-process sweep matched on VoxPop's own paths;
- SQLite in WAL mode with forward migrations and daily backups;
- the event bus;
- the JSON-lines worker protocol with fake mode and OOM-vs-fatal codes. Its messages assume music
  (a duration and a prompt), so `SPEC.md` defines protocol v1 for TTS and ASR;
- `ParamSpec` schema-driven settings;
- ffmpeg/loudnorm export code and audio QC;
- "one environment per backend, never a resolving `pip install`";
- the test harness.

**Five LyreBird assumptions break at book scale, and each changes:**
1. **Data model.** Job → take becomes **project → chapter → block → segment → take**, with
   thousands of segments per book and recipes stored once, not copied onto every take. Schema v1
   records each take's full provenance (rule 6) from day one, because it can't be added later.
   `SPEC.md` lists the tables.
2. **Scheduler.** LyreBird runs one job at a time, the GPU waits while each take is saved, sizing
   is by requested duration, and the only retry is after a crash. VoxPop's scheduler is
   segment-level:
   - grouped by engine and voice;
   - persistent and resumable;
   - NQ-aware retries, with generating and checking as separate work items, so checks can run as
     a later pass (§6 Rule 2);
   - saving off the GPU's critical path.
3. **Events.** LyreBird rebuilds the whole queue on every queue event. VoxPop sends incremental,
   throttled events and the UI keeps per-chapter aggregates.
4. **GPU safety.** LyreBird's one-process rule only holds inside one app, and its supervision
   SIGKILLs workers: on a command timeout, on stop, from the cancel watchdog, through PDEATHSIG and
   in the start-up sweep. VoxPop adds a machine-wide lease and never kills a host inside a GPU
   section (§6 Rules 1 and 5).
5. **Storage and preview.** LyreBird writes a float32 WAV and a JSON sidecar per take. VoxPop
   stores FLAC takes and keeps recipes in the database, with a manifest per chapter. Loudness for
   previews is computed per chapter.

### 5.3 Storage
- **Working set on WSL ext4** (`~/.local/share/voxpop/work/`): segment takes as FLAC at the
  engine's native rate, NQ word rows and transcripts. Thousands of small files stay off `/mnt/c`,
  where small-file access is slow.
- **Takes that matter are mirrored to the library.** Circled, approved and paid takes are copied in
  the background to `Library\Projects\<book>\takes\`, so losing the WSL disk never loses them. The
  GPU never waits for the copy.
- **The library** is `C:\Users\david\Music\VoxPop` (decided 2026-12-08). It holds chapter masters
  (FLAC 44.1 kHz/24-bit mono), deliverables, recordings and exported voices. Each has a sidecar
  recipe: engine, model revision, voice, settings, seed, NQ, narration record and licence.
- **Model weights:** 59.8 GB in `~/.local/share/voxpop/models/hf/hub` on ext4, pinned and verified
  (§3).
- **Database:** `~/.local/share/voxpop/db/voxpop.db`. Every commit is flushed to disk, so a crash
  or a WSL restart can't undo a recorded take. It is backed up to `Library\Backups` daily (14
  copies kept), when a chapter is approved, and before each migration.
- **Reconciling:** at start-up and after a restore, VoxPop checks the database against the files.
  A missing file marks its take "audio missing", and an approved segment is never regenerated on
  its own. Unknown files are quarantined, never deleted.
- **Retention:** keep the circled take plus the last 2 rejected takes per segment. Older rejects
  are purged once a chapter is approved and an age floor has passed (§18). The purge never deletes
  a take that a render manifest references, or any Lab or pilot take, and it keeps each purged
  take's row and recipe. Masters are never purged automatically.
- **Size and space:** a 90k-word book is about 1,500–2,500 segments and a few GB of working takes.
  The WSL disk is a file on C: that grows and doesn't shrink by itself, so disk checks use C:'s
  free space (§5.4). Giving freed space back to C: is a step you run.

### 5.4 Measured machine baseline (2026-12-04)
M0 re-ran these read-only checks on 2026-12-10 and kept each command with its raw output in
`docs/research/2026-12-10-machine-baseline.md` (`SPEC.md` §17.2). Lines that have changed since
2026-12-04 give their own date.
- **OS:** Windows 11 Home 26300 (26H2; build 26300.10251 on 2026-12-23), with WSL2 Ubuntu 26.04
  LTS. It was build 26200 on 2026-12-04 and 2026-12-10.
- **GPU:** RTX 5090, 32,607 MiB, driver 617.68 (GPU window 1's baseline on 2026-12-16, and still
  on 2026-12-23); it was 610.62 on 2026-12-04 and 2026-12-10.
- **CPU and memory:** Intel Core Ultra 7 265KF (20 cores); 32 GB RAM, of which WSL sees 27 GB.
- **CUDA toolkits in WSL:** 12.8 and 13.3 at `/usr/local` (nvcc 12.8.93 and nvcc 13.3.33), and
  `/usr/local/cuda` points at 13.3 (checked 2026-12-23). ZONOS3 did need a system change. On
  2026-12-10 `cuda-12.8` held the 12.x runtime libraries and tools but no `nvcc`, so on 2026-12-15
  you installed `cuda-nvcc-12-8`, `cuda-cudart-dev-12-8`, `cmake`, `cargo`, `gcc-14` and `g++-14`.
  nvcc 12.8 can't compile with the system's g++ 15.2 and glibc 2.43 as they are, so ZONOS3's CUDA
  server compiles through a VoxPop-owned view of 12.8 (one header patched) with `g++-14`, and its
  ggml-CUDA server is built with 13.3 (`SPEC.md` §17.5).
- **Software:** ffmpeg 8.0.1 in WSL.
- **Disk:** about 468 GB free of 2,047 GB on C: (2026-12-22); it was 516.5 GB (481.1 GiB) on
  2026-12-10. GB here means 10⁹ bytes. The WSL disk is a virtual disk file on C: (`ext4.vhdx`), so
  the free space inside it isn't extra space: C:'s free space limits both.
- **Model weights (2026-12-08):** all in VoxPop's own cache and verified (§5.3). Chatterbox's
  English and Multilingual V2 files and both faster-whisper models were copied from the caches
  already here, not downloaded again. The Orpheus GGUFs are still in WSL.
- **Windows GPU logs:** no display-driver reset (TDR, event 4101) since June 2026. The only GPU
  live-kernel dump on disk is `WATCHDOG-20260618-2004.dmp`, from 18 June. The `LiveKernelEvent`
  entries every ~4 hours are Windows re-sending that old report, as the 2026-12-10 baseline
  confirms. The GPU faults on record are `nvlddmkm` events: a burst of 71 on 2026-07-01 (mostly Id
  153), a burst of 512 on 2026-07-11 (mostly Id 13) and one Id 153 on 2026-09-25, with none since
  (the System log, read 2026-12-23).
- **Not yet recorded:** the driver's CUDA system-memory fallback setting (§6 Rule 3). Only NVAPI's
  driver settings could read it, through a third-party tool VoxPop doesn't add, so it waits for
  your reading of NVIDIA Control Panel ("CUDA - Sysmem Fallback Policy"), which
  `machine-baseline --sysmem-fallback` records (`SPEC.md` §17.2).

## 6. GPU and memory policy

**Evidence on this machine**
- **28 Nov 2026 (LyreBird):** starting a second CUDA process while another was generating crashed
  both ("CUDA error: unknown error") with about 18 GB free. A single process has also failed once,
  right after a load.
- **ChapterStream:** it runs Whisper (Windows) alongside Chatterbox (WSL), records the same error,
  and failed again at 31.8/32 GB. Its two-instance Chatterbox pool does generate concurrently in
  daily use, so concurrency is risky, not impossible.
- **The cause is unknown.** The November crashes left no trace in Windows' logs (§5.4), so they
  weren't Windows driver resets (TDR). The error has also come with a single process and with VRAM
  nearly full. VoxPop captures evidence on both the Linux and the Windows side.
- **A hard kill can wedge the card.** Here, GPU memory held by a hard-killed or crashed process has
  needed a WSL restart to free it, and VoxPop never runs one (rule 9).
- **Other apps keep models loaded while idle.** LyreBird keeps its model for 10 minutes, or
  indefinitely in performance mode. Each ChapterStream pool instance holds about 5 GB at rest, and
  its Windows Whisper stays loaded for 180 s after use.
- **Inside WSL, `nvidia-smi` can't list processes or report utilisation.** Device-wide memory
  still works. The Windows `nvidia-smi.exe` can be queried through WSL interop.
- **You've approved several models loaded at once when there's room.**

**Rule 1: one GPU-heavy action at a time, machine-wide.**
- *GPU-heavy* means: creating a CUDA context, loading or warming a model, generating, GPU
  transcription or enhancement, `empty_cache`, or tearing a context down.
- **Inside VoxPop,** a `GpuArbiter` dispatches at most one GPU-heavy command at a time, in
  priority order.
- **Across apps,** an exclusive `flock` on `~/.local/state/gpu-lease/nvidia0.lock` (on ext4, never
  `/mnt/c`) is held around each GPU-heavy section. `SPEC.md` defines it as lease v1, and LyreBird's
  patch follows the same contract:
  - A section ends when the GPU has finished its work, not when the call returns.
  - It also covers a host's start, stop, unload and crash. After a stop or crash it stays held
    until the host has exited and VRAM has settled.
  - A wait shows who holds the lease and can be cancelled. Generate timeouts start once the lease
    is acquired.
  - The apps take turns at segment boundaries: a holder that sees another app waiting pauses
    briefly before taking the lease again.
  - It covers one WSL distro and one Linux user. Tests use their own lease directory.
- **Idle workers hold no CUDA context.**
  - `PYTORCH_NVML_BASED_CUDA_CHECK=1` is set.
  - A self-check in each engine environment asserts `torch.cuda.is_initialized()` stays false
    until the first leased command.
  - Libraries that start CUDA on import are imported only inside `load`.

**Rule 2: residency tiers.**
- **Tier 1, the default (the safest setup seen here).**
  - One GPU process alive on the card at a time. It can hold several models that share an
    environment.
  - **Switches are announced.** Work on another engine stops one host and loads another, which can
    pause a book for minutes. The button says so first, offering Now, After this chapter or Queue.
    Reloads after an idle unload and ZONOS3's first compile are announced too. A host stays loaded
    for a minimum time unless you force a switch.
- **NQ placement is one setting for every engine,** because one judge in its own `nq` worker serves
  them all (§10), and the §13.5 pilot compares engines on its verdicts.
  - Provisionally it's CPU int8 with no CUDA device visible, so it runs beside any TTS host. If GPU
    fp16 proves materially more accurate, every engine moves to a GPU `nq` host. Speed can also
    justify the move, but never at a cost in accuracy. Under Tier 1 that host runs in chapter-level
    passes: TTS, then NQ, then retries.
  - **M0's probe** compares CPU int8 with GPU fp16 on throughput, WER on a labelled human-read set,
    and agreement on fixed renders, against a decision rule written into `SPEC.md` first. Verdict
    calibration stays in M1.
- **Tier 2, opt-in after a probe passes.**
  - Several host processes resident at once (the narrator's engine, a character's engine, the NQ
    host), with execution still serialised by Rule 1. This is the "several models at once" you
    approved. It saves the 1–2 minute reload when a chapter alternates engines.
  - **The probe** (`tools/gpu_residency_probe.py`) runs only with your go-ahead and nothing else on
    the card, for each real pair of host environments: first when two exist, then for each new
    host type. It tests:
    - (a) two resident processes strictly alternating short generations under the lease;
    - (b) one process creating its context and loading while the other sits resident and idle;
    - (c) one process tearing down while the other stays resident;
    - (d) a soak run of 3 hours or more.
  - **A pass** is zero incidents over at least 3 runs and about a book's worth of alternations
    (about 3,000, built up across sessions). Even that only shows, at 95% confidence, that failures
    are rarer than about 1 in 1,000 alternations. A pass is evidence, not proof.
  - **Switch-on is per pair and monitored.** A pair is enabled as soon as it passes, and drops back
    to Tier 1 at its first incident, which is recorded. Settings then shows one toggle: "Keep
    models loaded between jobs".
- **Concurrent generation is not planned.** Two processes computing at the same moment is what
  crashed. If you ever want it, it needs its own probe and an explicit switch (§19.14).

**Rule 3: budgets.**
- **VRAM per host** is measured inside each worker: `max_memory_reserved`, plus a measured
  per-context overhead, plus `mem_get_info` deltas taken alone for CTranslate2/ONNX. ZONOS3's
  server can't be measured from inside, so it gets a device-wide budget (Rule 7).
- **Admission checks the whole card.** Free VRAM is read device-wide in WSL before each load or
  generation, so other apps' use counts. **WSL RAM** comes from `/proc/meminfo` (27 GB).
- **RAM is budgeted at the loading peak,** because weights pass through RAM on their way to the
  GPU. Each host's loading peak is measured apart from its steady use.
- **Headroom:** at least 3 GB VRAM and 4 GB RAM always spare. The least recently used idle model
  unloads first.
- **If RAM still runs out,** the kernel should kill a helper, not a GPU host. Expendable helpers
  (CPU NQ, scorers, ffmpeg, DeepFilterNet3, compile jobs) mark themselves as first to go.
- **Idle:** after 10 minutes a model unloads and its process exits.
- **Silent spill.** The Windows driver may let CUDA spill into system memory instead of failing
  (unverified under WSL). A real-time factor far above its learned median is flagged as a possible
  spill.

**Rule 4: other apps.**
- **LyreBird** shares the lease through a small patch (approved 2026-12-08; rule 1). Sharing the
  lease makes the apps take turns. It doesn't make starting beside LyreBird's loaded model safe, so
  the guard below still applies. Whether the patch should also unload LyreBird's idle model first
  is open (§19.12).
- **ChapterStream** stays untouched, so it can't take part.
- **The foreign-GPU guard** runs before VoxPop creates a context, and before it takes the lease
  after another app has held it. It looks for loaded models, not just activity:
  - Windows `nvidia-smi.exe` memory and utilisation via interop, sampled for a few seconds and
    compared with an idle baseline measured in M0;
  - a read-only scan of WSL and Windows processes for configured names (LyreBird, ChapterStream's
    Chatterbox pool and Whisper, the Qwen LLM, ComfyUI).
- **If another app is on the card,** VoxPop says which app and how much memory it holds, and
  waits. You can choose "proceed while <app> is loaded (unproven)". That choice is remembered per
  app and recorded in every incident note (§19.13). This lowers the risk but can't remove it.
- The guard is in place before VoxPop's first real render.

**Rule 5: incidents.**
- Any fatal CUDA error counts as a **device incident**:
  1. Stop admitting GPU work.
  2. Stop every VoxPop GPU host, because the evidence is that all contexts die.
  3. Wait for VRAM to settle, up to a deadline. Then restart, and render a short canary line that
     must give finite, non-empty audio before the queue resumes.
  4. Requeue in-flight segments as an infrastructure retry. This doesn't count against NQ
     retries, but each segment gets at most 2. A segment in flight at two incidents is quarantined
     as a suspected crash trigger, and the queue carries on without it.
- **Breakers.** A burst of incidents (three in 10 minutes), or a slower repeat while you're away,
  pauses the GPU lane and notifies you. Restarts back off. `SPEC.md` sets the numbers.
- **GPU wedged.** If VRAM hasn't settled by the deadline, or a host is stuck in the driver and
  won't exit, VoxPop pauses the GPU lane and says a WSL restart is needed. The restart is your
  action (rule 9). The notice lists what it would also stop: LyreBird, ChapterStream's pool and
  other WSL services. Afterwards VoxPop comes back paused.
- **Never kill inside a GPU section,** because a hard kill is what wedges the card.
  - A timeout never kills. The host is marked "hung", GPU work stops, the lease stays held and its
    stack traces are saved. You choose "Keep waiting" or "Stop it (may need a WSL restart, which
    you run)".
  - Cancel takes effect at a segment boundary (§9.5). An engine with a per-step hook may stop
    sooner, without being killed.
  - If the engine quits or dies, its hosts drain: finish or abort at the next step, synchronise,
    release the lease, exit. Quit shows "Finishing the current line…" for up to that call's
    expected time, then treats the host as hung. Only a Windows logoff or shutdown cuts it short.
  - The start-up sweep never kills a process that holds the lease. The only automatic kills are of
    lease-free orphans from an earlier run, and each is logged.
- **Sleep.** Before Windows sleeps, admission stops at a segment boundary. After resume, a canary
  must pass in a fresh host before work continues.
- **Each incident note captures:**
  - the kernel log (dxg lines), streamed from start-up so a long render can't push them out;
  - Windows System and Application events around the time;
  - the last 60 minutes of card, memory and lease readings, kept as a rolling record;
  - who held the lease and what was running, marked "memory pressure" if the card was nearly full.
- **Out of memory** is not an incident: free memory, unload idle models, retry once.

**Rule 6: honesty.**
- No silent fallback of device, precision or model, for any model: TTS, ASR, scorers or
  enhancement (rule 2). CPU NQ is a measured, recorded choice shown in VoxPop's status, not a
  fallback.
- Every load and segment logs device, load time, generation time, RTF, peak VRAM, RAM and errors.
  Every lease logs its wait, hold, holder and purpose, and a long wait raises a notice.
- Incidents, pauses and a wedged GPU also raise a Windows notification from the tray.
- At start-up VoxPop records the driver, WSL kernel and torch/CUDA versions. If any has changed, it
  asks you to re-run the smoke tests, with your go-ahead.
- Incidents are counted per engine, as a reliability measure for the Lab.

**Rule 7: ZONOS3's server.** ZONOS3 runs in Zyphra's own server process, not a VoxPop worker, so
the rules above are applied from outside it. The same goes for its ggml-CUDA fallback.
- **Lease.** Held from launch until the server is ready, and around every request that can touch
  the GPU, health checks included unless they're shown never to generate. If the supervisor dies
  or a request times out, the lease stays held until every server process has exited and VRAM has
  settled.
- **Processes.** The server runs in its own process group and is stopped as a group. The sweep
  knows it by its environment path in VoxPop's app home, and never kills a listener VoxPop didn't
  start.
- **Memory.** Its budget is the device-wide delta, measured once with the server running alone.
  `--memory-ratio` is a share of the memory free when the server starts, not a fixed size, so
  VoxPop sets it from that budget at each launch. If the budget doesn't fit, the server doesn't
  start, and VoxPop says why.
- **Start-up compile** runs once, at setup, with your go-ahead and a cap on parallel compile jobs.
- **One request at a time.** Responses stream, so a stall shows as silence. A server error (HTTP
  5xx) or a dropped connection counts as a possible device incident.

## 7. Voice engines

Every engine runs in its own pinned environment and has:
- an install script, start/stop, and a health check that does no GPU work;
- a GPU smoke test: real CUDA execution, finite and non-empty audio;
- a capability manifest, including the results of the kit's probes (Notes);
- a recorded model revision and a licence class: *production* (shown as "Commercial use OK"),
  *conditional* ("Conditions apply") or *evaluation-only* ("Testing only"). The class covers the
  model's licence only. Where a book may be sold is a separate check (§8, §9.10);
- a **"Not yet piloted"** tag wherever it's chosen as a book's narrator, until it passes a pilot
  run (§13.5). The tag informs and never blocks delivery. Chatterbox parity, the baseline, starts
  without it.

**Default narrator engine** for new projects: Chatterbox parity, the engine Serially uses today.
Nothing changes it automatically; the benchmark (§13) informs your choice (§19.20).

**Weights** for every local engine are pinned and verified in VoxPop's own cache (§3), and workers
load them offline at the pinned commit. Smoke tests and probes touch the GPU only in windows you
approve (§19.8); everything else is built and tested against fake workers.

Evidence: `docs/research/2026-12-04-target-models-verification.md`,
`2026-12-04-cloud-tts-and-enhancement.md` and `2026-12-04-tts-evaluation.md`.

| Engine | Source (pinned) | Licence class | Native | Clone | Design | Direction | Seed | Per-call limit | Main risk on this machine |
|---|---|---|---|---|---|---|---|---|---|
| **Chatterbox (Serially parity)** | chatterbox-tts 0.1.7, English `t3_cfg` only, with ChapterStream's server patches and settings (Notes). Its environment is a frozen copy of ChapterStream's (torch 2.12.1+cu130) | Production. MIT; Perth watermark on every output | 24 kHz | first 6–10 s of the reference | — | exaggeration; cfg_weight (pace, accent) | no argument; torch seed set just before generation | ~40 s (1,000 tokens), so 350-char pieces | Upstream retired Aug 2026; the package's own pins (torch 2.6.0) fail on sm_120, so the environment is frozen |
| **Chatterbox Multilingual V3** | GitHub master, pinned at `ab55923` (2026-11-04), with `t3_model="v3"`: it loads `t3_mtl23ls_v3` with `ve.pt`, `s3gen.pt` and the tokenizer files. Separate environment, as the brief asks | Production. MIT; watermark | 24 kHz | 6–10 s | — | as above | torch seed | ~40 s | Not on PyPI; needs the torch-first / `--no-deps` fix (upstream PR #565). V3's Nordic regressions don't affect English |
| **Qwen3-TTS 1.7B** | `Qwen/Qwen3-TTS-12Hz-1.7B-{Base,CustomVoice,VoiceDesign}` + `Tokenizer-12Hz`; `qwen-tts` 0.1.1; `transformers==4.57.3` | Production. Apache-2.0 | 24 kHz | Base: 3 s + an *accurate* transcript (cloning degrades sharply if it's wrong) | VoiceDesign (text) | CustomVoice/VoiceDesign instructions | no argument; torch seed, best effort | ~164 s | Stock inference slow on a 5090. Speeds up over long cloned text unless `non_streaming_mode=True`. Single long prompts degrade (the 0.6B model's worst-of-10-seed WER: 5.4% under 500 words, 35.2% at 1,500 or more; the 1.7B wasn't measured), so VoxPop segments it and the Lab measures the 1.7B |
| **VoxCPM2** | `openbmb/VoxCPM2`; `voxcpm` 2.0.3; Python 3.12 | Production. Apache-2.0 | 48 kHz | 5–30 s, transcript optional | `(description)Text` | style text in controllable clone | yes | chunk long text | Degrades on long single prompts (worst case 35% WER, mean 18%, at 1,300 words or more); design and style can need 1–3 tries |
| **ZONOS3-Mini** | `Zyphra/ZONOS3-Mini` (code MIT) via Zyphra's CUDA server, run under the GPU lease with its own lifecycle (§6); fallback the ggml-CUDA server | Production for clones and embeddings. Apache-2.0 weights. Preset voices are evaluation-only until their consent question (upstream #9) is answered. espeak-ng (GPL) runs only in its own process | 44.1 kHz | ≤60 s clip, or a saved 192-d embedding | sliders and steering (age, gender, accent, texture) | emotion and style steering per word span; speaking rate | yes | ~10 min | CUDA server only tested on H100. On sm_120 it would pick "Hopper-only" kernels (override `FLA_TILELANG=0 ZONOS3_USE_TRAINING_SONIC_EXPERTS=0`). FA3 attention is unverified, and the LACI guard needs it. First start JIT-compiles for minutes |
| **ElevenLabs** | API: `eleven_v4` (long-form default), `eleven_multilingual_v2` (Serially's choice, "most stable long-form"), `eleven_flash_v2_5` (drafts) | Production (paid: list price $0.08/1k chars for v4. About $4.40 per finished hour is an estimate; budgets use your plan's real rate, §19.5) | PCM 44.1/48 kHz (44.1 PCM needs the Pro tier) | Instant/Professional | text-to-voice design | audio tags (v4) | `seed` | 100k chars (v4) | Cost; request stitching (`previous/next_request_ids`) is needed for long-form continuity. Its own LPF route to INaudio doesn't apply to VoxPop-edited audio |
| **Google Cloud TTS** | Chirp 3 HD (30 en-GB voices); Neural2/Studio/WaveNet (SSML) | Production (paid: Chirp 3 HD $30/1M chars, 1M free per month) | native rate, LINEAR16 | Instant Custom Voice (paid) | — | Chirp markup pauses; SSML on legacy families; custom IPA | none; deterministic in ChapterStream's use, to be confirmed by the probe | 5,000 bytes | Never auto-retried while it counts as deterministic. About 500-character pieces sound natural |
| **Google Gemini-TTS** | `gemini-2.5-flash-tts`, `gemini-2.5-pro-tts` (GA; en-GB is Preview); 30 shared voices, accent set by the prompt | Production (paid per token: roughly $0.90 (Flash) or $1.80 (Pro) per hour of audio, an estimate) | 24 kHz | — | style prompt | style prompt and tags (`[whispering]`, `[short pause]`) | none documented | 4,000 bytes of text + 4,000 of prompt; ~655 s of audio | Treated as non-deterministic (prompt-driven, no seed), so retries are paid and capped like ElevenLabs' (§9.5). en-GB is still Preview |

**Notes**
- **Chatterbox parity is model-call parity.** "Chatterbox v2 as in Serially" is today's
  ChapterStream server: chatterbox-tts 0.1.7 on a hand-fixed torch 2.12.1+cu130 environment.
  VoxPop's text prep, splitter and post-processing differ from Serially's (§9), so parity means
  the same model call, not the same finished audio. VoxPop copies:
  - the environment, re-homed as LyreBird's `setup-env.sh` does, and never rebuilt or installed
    into;
  - the server patches: a cap on runaway token generation; unused attention output switched off;
    the `cfg_weight=0` crash guard; a per-voice conditioning cache; the watermarker on CUDA;
  - the server settings that change the output: TF32, its sampler defaults, and seeding just
    before generation.

  It doesn't copy the server's peak normalisation: VoxPop keeps raw output and sets levels itself
  (§9.8). Narration on the parity engine uses English `t3_cfg` only. Multilingual V2's two-token
  repetition stop truncates real speech under 0.1.7, and ChapterStream moved its one V2 voice back
  to English for that reason. You named "Chatterbox v2 (as in Serially)", so V2 stays available on
  the parity engine as an experimental, Lab-only voice that never narrates. Multilingual narration
  goes to V3 (§19.15). `SPEC.md` lists the exact set.
- **Checking parity.** In M0, a golden set rendered from a new reference clip becomes the
  regression baseline. Later runs must match it on duration, WER and speaker similarity within
  tolerances, never by audio hash, because GPU output isn't bit-exact. Optionally, render a few
  lines in Serially yourself from the same clip, text, seed and settings, and compare them by ABX
  (§13.3). The frozen parity engine is also the Lab's fixed anchor (§13).
- **Qwen3-TTS:** only one variant is loaded at a time by default, as the brief asks. The voice's
  source picks it (§8): Base for clones and locked designs, VoiceDesign only while designing, and
  CustomVoice for its preset speakers.
- **ZONOS3's persistent speaker embeddings** are the strongest narrator-consistency feature of the
  set, and voices store them.
- **Cloud engines can't be pinned.** Their models change server-side, so every cloud take records
  the model ID, voice ID, date and request IDs. A canary re-run (§13) checks for drift, but only
  after a cost estimate and your approval (rule 7). The first real call waits for your account
  answers (§19.5).
- **Adding an engine is a kit:**
  - a worker adapter (load / synthesize / capabilities) and a `ParamSpec` schema;
  - `setup-engine.sh <name>`, a pinned environment lock and a `setup/models.lock.json` entry;
  - a smoke test, the probes below, and a licence record.

  Engines that ship as servers (ZONOS3 now; vLLM-Omni or SGLang-Omni models later) share one
  supervised-server template that runs under the GPU lease (§6), so a new one needs a config, a
  `ParamSpec` and a lock file, not new code. Manifests and `ParamSpec`s are part of the versioned
  engine API, so a later external client (ChapterStream, §19.7) sees the same honest controls.
  Target: a new open model in the Lab within a day.
- **The kit's probes** check what the Lab and the retry rules assume (§9.4, §9.5, §13.4):
  - *Determinism:* the same text and seed, rendered twice in one process and once each in two
    fresh ones. The engine is classed as deterministic, seed-reproducible, seeded but not
    reproducible, or seed-ignored, and retries and seed lists follow the class.
  - *Safe call length:* the longest piece at which skipped and invented words stay at the
    short-text rate. It sets the engine's §9.4 limit, provisionally until the long-form pilot
    confirms it.
  - *Served engines* also report wall-clock time per request and the device-wide VRAM delta
    measured alone, with pre-allocated memory flagged.

  On a paid engine a probe is a paid call, so it shows the cost and waits for your approval.
  `SPEC.md` defines the procedures and the per-take seed schedule.

## 8. Voices

- **A voice is who it sounds like,** not one engine's settings. It has a source, a rights record
  and optional per-engine tweaks. Sources:
  - a clone: reference clips, each with a Whisper-checked transcript, or a saved ZONOS3
    embedding (ZONOS3 only);
  - a design, from a text description or sliders, locked to a reference (below);
  - an engine preset;
  - a cloud voice: an ElevenLabs voice ID or a Google voice name.
- **Clones and locked designs move between engines.** VoxPop derives each cloning engine's
  reference from the voice's clips, to that engine's rules (§7). Presets and cloud voices stay with
  their engine.
  - The voice card shows which engines the voice is ready on.
  - Chatterbox parity and V3 count as separate engines; their parameters map explicitly, as the
    brief asks.
  - Per-engine tweaks and NQ calibration (pitch p95, duration band) are kept per voice and engine.
  - **Hear on other engines** is optional and shows a load-time estimate first. It covers local
    engines; cloud engines join only when you ask, after a cost estimate.
  - Cloud clones (ElevenLabs, Google Instant Custom Voice) are made only on request, because they
    send your voice to a paid service.
  - Moving a book's narrator to another engine marks its segments stale and repeats the 15-minute
    checkpoint (§9.5).
  - In the Lab, a candidate is a voice on an engine.
- **One "New voice" flow:**
  1. Record the guided script, or upload clips.
  2. The clip gate checks the *raw* clips and asks in plain words for any re-records ("2 clips too
     noisy: re-record?"). Clean-up never rescues a failing clip, because cloning engines copy
     artefacts.
  3. Clone-reference clean-up (§11) is one before/after toggle; the full chain sits behind
     "Adjust".
  4. Transcripts come from the known script, or from Whisper for uploads. Whisper checks both, and
     you confirm.
  5. Rights, preview, save.
- **Ported from Soundbooth:**
  - the 10-phrase guided recording script, with British accent anchors (BATH/TRAP, STRUT/FOOT,
    non-rhotic endings, numbers, registers);
  - the clip quality gate: length, peak, SNR, click and silence trims;
  - the composite reference: primary first, then by SNR; 0.25 s gaps; 30 s cap;
  - per-engine settings, pitch calibration, optional LLM tags, and duplicate.
- **Fixes while porting:**
  - Settle on one set of defaults (ChapterStream has three that disagree).
  - Never `value or default`, which turned a stored 0 into 0.35.
  - Record clips losslessly; ChapterStream captured WebM.
- **Design, then lock.** Designed voices vary call to call. VoxPop renders a reference from the
  design once, then narrates by *cloning that reference*, so chapter 30 sounds like chapter 1.
- **Narrator drift** is checked on every segment: its speaker similarity to the voice's reference,
  and to the chapter's running median, is an NQ Listen trigger (§10). Drift across a whole chapter
  stays a Lab metric (§13.2).
- **Rights record per voice.** It holds the source and its retail label:
  - *your own voice*, the default for clips: an "Authorized Voice Replica". A one-tick
    declaration counts as recorded consent;
  - a *licensed person*: also an "Authorized Voice Replica", with consent evidence (whose voice,
    signed consent, scope). These fields appear only for someone else's voice;
  - *engine preset* or *designed*: an "AI Voice";
  - *cloud*.

  It also records the commercial-use flag, any watermark, and what store labels need: the voice's
  presentation (male, female or unspecified) and whether it's based on a real person (§9.10).
  - A clone without recorded consent is marked, and can't be used in a delivery profile.
  - In a book meant for sale, evaluation-only and no-consent voices are greyed out with the
    reason. "Test render only" still works.
  - Cloning your own voice says plainly that books it voices are AI narration, so not Audible or
    INaudio. For Audible, you narrate the book yourself (§11).
- **Starting fresh.** No Serially voices are imported (decided 2026-12-08). The first voices come
  from clips you upload or record, engine presets and cloud voices.

## 9. Audiobook production

### 9.1 Manuscript
- **Import:**
  - TXT, MD, DOCX, DOC, RTF, ODT and PDF via ChapterStream's deterministic `document_text` and
    `book_import/parse` (ported);
  - EPUB (new).
- **Book details.** A *title record* holds what the credits, tags, file names and store forms need,
  such as the publisher, ISBN and © and ℗ lines. It's prefilled from the file's metadata and the
  copyright page, and you confirm it at New project. `SPEC.md` defines its fields.
- **Chapter detection and front/back matter.** Each item can be set to *narrate* or *skip*.
  - Front matter, by convention: skip the title page, contents and copyright page; read the
    dedication, epigraphs and author's note.
  - Back matter, by default: read the acknowledgements and about-the-author; skip, with a warning,
    the index, "also by" lists, excerpts, calls to action and URLs. Footnotes are read after their
    paragraph or skipped, per book.
  - Every section header is read aloud. The opening and closing credits are chapters from the
    start, so they're performed and checked with the book (§9.9).
  - Skipping beyond these conventions raises an "abridged" warning.
- **Versioning:** the manuscript is versioned. A text edit creates a revision and marks only the
  affected segments stale. Audio records the hash of the text it was made from.

### 9.2 Performance layer (text → what is spoken)
- **Spoken-form normalisation,** ported from `preprocess_text` with the audit's fixes (§18):
  - numbers, dates, clock times, £/currency, abbreviations, acronyms;
  - Roman numerals, handled before acronyms so that "Henry VIII" isn't spelt out;
  - semicolons become full stops;
  - `---` markers are never spoken;
  - doubled terminators are removed;
  - curly quotes are really normalised.
- **Lexicon:**
  - per book and global, including British forms for engines that drift American (schedule,
    lieutenant, "zed");
  - ordinary-English respellings;
  - optional IPA for engines that take it (Google custom pronunciations);
  - per-engine overrides;
  - applied by deterministic regex that matches keys containing punctuation;
  - word preview in a carrier sentence;
  - a Claude/GPT scan that *suggests* entries for names and foreign words for you to accept.
- **Heteronyms** (read/lead/wound/tear/bow/row/minute/bass): an LLM pass, on by default, writing
  only to the performance layer.
- **Pronunciation gate.** NQ can't catch a name read as spelt, because Whisper still writes the
  right spelling. So before the full render, each candidate term (the scan's suggestions, unknown
  capitalised words, Roman numerals, uncertain heteronyms) needs a lexicon entry, or "default
  confirmed" after a preview in the voices that speak it. Bulk confirm is allowed, and so is
  "render anyway", which is noted on the QA report.
- **Direction:** engine-neutral, per-line emotion and style notes, rendered only for engines that
  honour them (Qwen instructions, VoxCPM2 style text, ZONOS3 steering, ElevenLabs v4 tags). A
  character's profile (§9.3) sets the default, and a per-line note overrides it.
- **Adaptations** for the audio edition, such as "see the map on page 12": replace, insert or skip
  a span, with a reason and an "author-approved" status. NQ checks against the adapted text, and
  the QC summary lists every adaptation. Maps and tables can go in an optional companion PDF.
- **One place to prepare it.** In the Script step (§4.2), one "Prepare script" button runs
  normalisation and the LLM passes you tick, after one combined cost estimate. Their proposals land
  in one Suggestions inbox, shown in context, to accept in bulk or one by one.
- **Every edit says where it applies:** this line, this book (its lexicon), all books (the global
  lexicon), or the manuscript (a new revision). Names and repeated words default to a lexicon
  scope, and the editor shows how many segments will go stale.

### 9.3 Casting and dialogue
- **Modes,** shown with plain names:
  - **One narrator** (solo; the default);
  - **Two narrators, by chapter or viewpoint** (dual);
  - **Narration and dialogue split** (duet): the viewpoint character's narrator reads the
    narration, and each character's narrator reads that character's dialogue;
  - **Full cast:** a voice per character.

  A book is cast per section narrator, then per character.
- **Character profiles** in one-narrator mode, applied from the attribution. A profile uses only
  controls the engine honours, stays close to the narrator's voice, and sets the character's
  default direction and pitch baseline for NQ.
- **Attribution:** deterministic first (`dialogue_attribution.py` and its tests, ported). Claude or
  GPT attributes the leftovers, and you review in a speaker-colour view. Character voices persist
  per project.
- **Audition:** each main character is heard on their own lines, and approved with the 15-minute
  checkpoint (§9.5).
- **Lessons applied:**
  - never put two speakers in one engine call, because register bleeds between them;
  - strip labels and leading names before synthesis.
  (ChapterStream's chapter multi-voice is broken today; VoxPop builds on its working podcast path.)

### 9.4 Segmentation
- **Default:** sentence-packed segments up to each engine's safe length: Chatterbox 350
  characters, Google about 500, and the others from the kit's safe-length probe (§7), provisional
  until a long-form run confirms them.
  - A sentence is split only when over the limit, and then at clause punctuation.
  - Paragraph, scene and chapter boundaries are always respected.
  - A quote and its speech tag stay together when they fit. A segment breaks at a quote only for a
    change of voice, or for an engine the Lab shows quotes destabilise.
  - This matches the brief's "keep sentence-level segmentation initially". It isn't Serially's
    splitter, which lets paragraphs share a piece, so parity is tested per model call (§7).
- **Opt-in long context per engine** (paragraph / natural units): ZONOS3 (up to about 10 minutes
  per call), VoxCPM2 with chunking, ElevenLabs v4 with request stitching.
  - Bounded length.
  - Timing is aligned back to the original text from Whisper word times, or ElevenLabs' character
    alignment.
  - The default never changes globally.

### 9.5 Render queue
- **Persistent and resumable.** A restart comes back paused. No circled or approved work is lost.
  Local items may be rendered again, but paid items are never re-sent without your OK:
  - every paid send counts against the budget, the retry cap and the spend meter as it goes out;
  - after a crash, paid items that were in flight wait in "check before re-sending", and VoxPop
    looks in ElevenLabs' history first;
  - a take of text that changed while it rendered is kept as stale.
- **Grouped** by engine and voice. Booth and Lab previews jump the queue. One that needs another
  engine host first says what the switch costs, and offers Now, After this chapter or Queue (§6).
- **Controls:** pause, resume, cancel at a segment boundary, and ETA from learned speed, shown
  beside the proof-listening time (about 1.2× runtime per pass).
- **Backpressure:** the queue admits work only as fast as the GPU lease and the NQ stage can take
  it.
- **The 15-minute checkpoint.** Before a whole book is rendered, VoxPop renders, masters and asks
  you to approve the first 15 minutes, mirroring ACX's rights-holder checkpoint. It also plays the
  pronunciation sheet and the character auditions, and says where the book may be sold (§9.10).
  Voice, pace and lexicon problems are caught before hours of rendering.
- **Production lock.** Approving the checkpoint locks the book's recipe: voices and their
  references, engine, model revision, environment, settings and mastering chain. Rendering outside
  it needs "break lock" with a note, which goes on the narration record and the QA report. The
  lexicon and normaliser are versioned instead, so a fix re-renders every affected segment under
  the lock. A canary paragraph rendered at lock time is rendered again before each later pickup
  session; if the voice has drifted, VoxPop offers to re-render the scene rather than patch it.
- **Retries per segment.** Variation goes in this order:
  1. a new seed (the same seed repeats the same failure);
  2. a small change to sampling, never to a setting that shapes the voice (cfg_weight,
     exaggeration, rate);
  3. a split at clause punctuation.

  Takes from steps 2 and 3 always go to Review. A different voice or engine is *offered*, never
  switched automatically.
- **Limits** (each engine's determinism class comes from the kit's probe, §7):
  - local engines: 3 attempts;
  - ElevenLabs and Gemini-TTS: 1 by default, shown in the cost estimate;
  - Google Chirp 3 HD and the legacy families: 0. They're treated as deterministic, so a flagged
    line goes back to you for a text or markup fix. A family the probe finds isn't deterministic
    gets ElevenLabs' limit.

### 9.6 Narration Quality (NQ) gate
Every take goes through NQ (§10). Failing segments are retried within the limits, and the **best**
attempt is circled. A segment that still fails is flagged for Review and never ships silently.
- NQ also sends a take to Review when its voice drifts from the voice's baseline (speaker
  similarity, pitch; §10), even if every word is right.
- Your own recordings get NQ too, in a human-narration profile with no automatic retries (§10
  item 11).

### 9.7 Review and pickups (proof-listening)
VoxPop follows the Audible Studios two-pass method, with Whisper as the first proof-listener.
Review plays the mastered chapter (§9.8).
- **Edit pass:** noises, breaths, plosives, pacing, joins, and consistency between sessions.
- **QC pass:** word accuracy, pronunciation, consistent names and accents. A **concordance** plays
  every occurrence of a name or term back to back.
- **QC sheet:** the flag list itself, exportable as chapter, mm:ss and a text snippet.
- **Chapter player:**
  - plays straight through by default, with flags highlighted, and logs what you actually heard;
  - text follows the audio, word by word, from anchors;
  - NQ, voice-match, level and pace strips, a "flagged only" filter and the "why?" panel (heard
    vs expected, scores, gaps, pitch);
  - A/B between takes;
  - keyboard triage (§4.3) with one-key verdicts. Lines you hear with no flag need no key. Enter
    accepts a flagged line and needs one reason, which doubles as an NQ calibration label. X marks
    an issue at the playhead, with a category, and it becomes a flag like NQ's.
- **Pickups:**
  - A TTS fix re-takes only the flagged segment. "Re-take with neighbours" is an option, and a
    neighbour that changes is marked "listen again".
  - Crossfade at sentence boundaries. Pauses are filled consistently (§9.8).
  - Patch via an edit list, then re-run QC on the patched audio. A fix stays open until you've
    heard it in context.
  - Or **record it yourself** in a teleprompter overlay, with the sentence before and after (the
    Audible Studios rule for human pickups) and the same processing chain (§11).
- **Your own narration** is reviewed the same way: NQ checks it against the manuscript (§10 item
  11), and its outtakes and region edits are handled in this step (§11).
- **Approval:** a chapter can be approved only with no unresolved flags. It also needs a full QC
  listen (for your own narration, a full Edit pass too), or an explicit waiver printed on the QA
  report as "not proof-listened". You can accept a flagged line with a reason. `SPEC.md` sets what
  counts as a full listen, and §19.19 asks you to confirm this gate.

### 9.8 Assembly and mastering
- **Always mastered.** After a chapter's render pass, and after each change in Review, VoxPop
  re-masters it on the CPU lane, so Review plays the master ("master updating" meanwhile). The
  settings sit in the Sound panel (§4.2). Approving a chapter freezes its master, which must pass
  chapter proof and the level targets below.
- **Pauses.** Starting heuristics, tuned by ear in the Lab. "Punctuation marks are clues, not
  orders", so not every comma gets a fixed pause.
  - comma/clause: 0.15–0.35 s, only where the phrasing needs it;
  - sentence: 0.5–0.8 s;
  - dialogue turn (a quoted paragraph after a quoted paragraph): 0.35–0.7 s;
  - between narration and dialogue paragraphs: 0.6–1.0 s;
  - narrative paragraph: 0.9–1.4 s;
  - a change of voice inside a sentence: 0.08–0.25 s;
  - scene break: 2–3 s;
  - after a chapter heading: 1.2–2 s.

  Only sentence, paragraph, dialogue-turn and scene gaps outside their range are clamped, measured
  from the audio's own silences. Comma and clause gaps are never lengthened, and gaps inside a
  segment are edited only once a Lab A/B shows it helps.
- **Level match.** Before assembly, each segment's speech is gain-matched to its voice's level for
  the book, allowing for lines directed as whispered or shouted. A segment that needs a large
  correction is flagged.
- **Room tone and the bed.**
  - Head about 1 s and tail 2–3 s; never more than 5 s, which ACX checks automatically.
  - *TTS narration:* one constant bed under the whole chapter, speech included (your room tone or
    a synthetic bed), well below −60 dB. Never digital silence, which sounds gated against an
    engine's own noise; ACX says audio should never drop to absolute zero.
  - At casting, a voice whose own noise is too loud for the bed is flagged. The bed is never
    raised to hide it.
  - *Your narration:* gaps are filled with the same session's room tone (§11), processed through
    the same chain. *Mixed TTS and your pickups:* matched beds.
  - The background never switches on and off, which failed ACX QA as gating. Every splice gets
    10 ms fades.
- **From ChapterStream:** dead-air and noise-burst excision with its hard-learned thresholds; the
  seam pass; a spoken chapter heading in the narrator's voice.
- **Pace check:** a chapter whose articulation rate is more than about 6% off the book's median is
  flagged; 140–175 wpm is advice only. Pace is set per voice or project, never per chapter.
  Runtime is estimated at ACX's ~9,300 words per finished hour (an estimate only).
- **Mastering** (ChapterStream's ACX chain, reordered so that the bed isn't raised with the
  speech; output rate pinned):
  1. assemble the level-matched segments; high-pass at 80 Hz;
  2. static gain to about −20 dB RMS, with gentle compression only if the loudness range needs it;
  3. lay the bed;
  4. true-peak limiter at −3.5 dBFS (MP3 overshoot).

  A missed target changes the speech gain, and the bed is laid again. Loudnorm doesn't do the
  levelling, because it targets LUFS, not ACX's RMS. Denoise never runs on assembled TTS.
- **Targets:**
  - RMS about −20 dB, with whole-file *and* speech-only RMS both within −22 to −19 dB (inside
    ACX's −23 to −18);
  - peak −3.5 dBFS on the master; the decoded deliverable passes at ACX's −3 dB;
  - noise floor below −60 dB: the RMS of the quietest 0.5 s between the first and last word,
    computed from the decoded samples. A floor that can't be measured is "not measurable", never a
    pass;
  - chapters within 1 dB RMS of each other;
  - LUFS reported too.
- **Chapter proof.** Excisions, seams, fills and mastering all change audio after its take passed
  NQ, and an excision once deleted "eight". So the NQ judge (Whisper large-v3) transcribes each
  master and aligns it to the chapter's expected text.
  - A missing, repeated or out-of-order segment, or a word lost at a splice, blocks delivery.
  - Other differences are flagged in Review at their timecode.
  - The match rate starts at 97% or more, and is calibrated in M1.
  - A proof that didn't run shows "not run", never "passed".
  - The delivered timing map and sync files come from this alignment.
- **Pre-delivery QA** checks what ACX Audio Lab checks, *on the decoded deliverable*:
  - RMS, peak, noise floor;
  - bit rate and CBR, sample rate;
  - channels consistent, no duplicate files;
  - head and tail: each 1–5 s (for Spotify, a head over 1 s is a warning only);
  - length ≤ 119 min and size within the channel's cap (§9.9).

  It also checks that the files are what was meant: the right list in the right order, each file
  true to its master, no long silence mid-file, no click at an edge, and the cover. The result is
  a pass/fail report per file, and a QC summary per delivery (§9.9).
- **Optional for 24 kHz engines:** a bandwidth-extension pass (MossFormer2 SR / LavaSR). It's A/B
  tested in the Lab first and recorded as a *generative* pass in the narration record. Every
  segment it touches goes through NQ again (§11).

### 9.9 Packaging
Masters are **FLAC 44.1 kHz/24-bit mono per chapter**. Each channel's package is encoded once from
them, using that channel's *delivery profile*: format, file names, what fills the head and tail
(the bed, or silence where a channel asks for it), size cap and labels.

| Deliverable | Spec | Serves |
|---|---|---|
| Chapter MP3 set | 192 kbps CBR, 44.1 kHz, mono; one chapter per file (≤119 min); opening and closing credits as separate files (≤2 min each); retail sample 1–5 min (early narration, no credits/music/explicit content/spoilers; Spotify name `ISBN_sample.mp3`); ID3v2 tags | ACX and INaudio (your own narration only), Author's Republic, Spotify, Kobo (MP3 only, ≤200 MB per file), BookFunnel, Google Play |
| Apple single track | One track if the book is under 23 h; M4A (AAC) or FLAC; chapter metadata (start time HH:MM:SS.sss + title ≤255 bytes), with the credits as chapters of their own; preview start set to chapter 1's first narration; delivered through an Apple preferred partner | Apple Books |
| Google Play package | `ISBN_XofY` files or one zip (LPF optional); lossless as 16-bit FLAC | Google Play Books |
| **M4B** | AAC-LC 44.1 kHz mono 64–96 kbps (128k stereo for drama), faststart. Both QuickTime and Nero chapters written and verified. Tags: `©nam`/`©alb` title, `©ART`/`aART` author, `©wrt` + `©nrt` narrator, `desc`, `cprt`, `stik=2`, `covr` | Direct sales and your own listening |
| Cover master | 3000×3000 RGB | Every channel |
| Text–audio sync | WebVTT/SRT per chapter, and EPUB 3 Media Overlays (SMIL `par` per sentence, durations), from the chapter proof's alignment | Read-along editions, transcripts |

- **From the title record** (§9.1): the spoken credits, all tags, file names, Kobo's table of
  contents, Apple's chapter list and an upload sheet per channel. Chapter titles match their
  spoken headers.
- **Long chapters.** A chapter over a channel's length or size cap is split at the scene or
  paragraph break nearest its middle, and the second file opens with a spoken "Chapter X,
  continued". Caps are set per profile, because ACX's 170 MB comes from 2013–2017 posts and its
  units are unclear.
- **Retail sample.** Deliver proposes 3–5 minutes of early narration, snapped to paragraphs, with
  an advisory LLM screen for explicit content and spoilers. It gets the file QA, and you approve it.
- **QC summary,** one per delivery: per-file results, proof and listening coverage, every accepted
  flag and waiver with its note, the spread of level, voice match and pace across the book, the
  narration record and AI share, and the date of each policy used. Each file's offset from its
  master is kept, so a store's "file N at mm:ss" note maps back to its line.

**Credits generated for you:**
- **Opening:** "[Publisher] presents [Title], written by [Author], narrated by [Narrators]."
- **Closing:** "This has been [Title]… Copyright… production copyright… The End."
- Every narrator is named. For AI narration, the same label that goes in the metadata is spoken,
  e.g. "narrated by Amir (AI Voice)". Labels come from the narration record, so a cast change
  regenerates the credits.

### 9.10 Distribution rules (snapshot 2026-12-04; verify before publishing)

| Channel | AI-narrated VoxPop book? | What VoxPop generates |
|---|---|---|
| Audible / ACX | **No.** Human narration only; AI routes are Amazon's own (KDP Virtual Voice, Voice Replica beta, Audible's publisher programme). Audible says it "is working to accept third-party TTS", with no date | Export **blocked** for titles with AI narration, TTS pickups or generative voice passes. Allowed for your own narration with non-generative clean-up, a priority path (§11) |
| Voices by INaudio | **No.** It takes AI narration only as an untouched LPF from Google Play Books, ElevenLabs or Spoken Press; clones of your own voice count too | Export **blocked** for AI or clone narration. A profile for your own narration |
| Google Play Books | Yes; narrator type "Synthesized voice" (male, female, unspecified or based on a real actor) | Narrator-type field; package |
| Kobo | Likely, but seen only through the search index. Narrator "Synthesised voice" (male, female or unspecified; two wordings seen, neither verified), plus a disclosure in the description | Narrator label and description line |
| Spotify for Authors | Yes, for Spotify only. Tick "digital voice narration"; the disclosure is added. Unconfirmed: whether self-hosted models count as an accepted provider, and whether UK-based authors can upload directly | Checkbox note and description line |
| Apple Books | Yes, through a preferred partner; state AI narration in the title or narrator field and the description | Narrator field and description line |
| Storytel (via distributor) | Yes, labelled "(AI voice)" or "(Authorized voice replica)" | Label |
| Libraries (OverDrive etc.) | Self-identify AI content | Flag |
| Direct (M4B, BookFunnel MP3) | Yes. No platform rules, but the EU AI Act's Article 50 has applied since 2 Aug 2026 and may cover it, so label anyway | The APA wording by default ("Narrated by: Amir (AI Voice)") in the credits, tags and description; removing it needs a logged override |

- **Distributors.** Apple, Storytel and libraries need one. PublishDrive is the first candidate:
  its help page (read 2026-12-08) accepts AI-narrated audiobooks for those stores. That it takes
  audio from self-hosted models is confirmed in writing before its profile is built. VoxPop can't
  ask for you (§19.17).
- **The narration record** for each title holds:
  - for each contributor, the narration type: *human* / *human with non-generative clean-up* /
    *AI voice* (model and voice) / *authorised voice replica* (whose voice, consent, scope), and
    its share of the running time;
  - which passes were generative, and what share of the running time they cover.

  From it VoxPop generates each store's label: ONIX list 19 codes 05–08 with role E07 (code 08, a
  replica, also carries the person's real name); Google's narrator type; Kobo's wording;
  Storytel's label; Spotify's checkbox; Apple's narrator field and description. Each voice's
  presentation and "based on a real person" fields (§8) feed the Google, Kobo and ONIX subtypes.
- **Eligibility from the start.** New project asks where you'll sell the book, defaulting to every
  channel you chose. The Cast step and the 15-minute checkpoint show the result in one line (for
  example, "AI narration: not Audible or INaudio"). A choice that would change it says so there
  and then: voices that can't be sold are greyed out, and a clone of your own voice is labelled AI
  narration (§8); in a book you narrate for Audible, generative passes and TTS pickups are locked
  (§11). Deliver keeps the final check.
- **Generative vs clean-up.** Denoise, EQ, de-ess and levelling are ordinary production. Voice
  conversion, re-synthesis ("rescue" models) and bandwidth extension *generate* signal, so VoxPop
  counts them as generative. It applies the APA/APG naming guidance: label whenever a synthetic
  voice replaces a human for all or part of the book. This classification is VoxPop's
  conservative reading; no store defines it.
- **Warnings:** KDP Select plus Virtual Voice locks a book's audio to Amazon during each 90-day
  term. Policies change, so each store's wording is stored, editable, with its source and date,
  and every rule shows its source date in the Deliver step.

## 10. NQ in detail (ported, then upgraded)

NQ checks every take, from an engine or from your microphone (item 11). It is production QC, so it
uses permissively licensed models only; the lab-only scorers (§13.2) never feed a verdict.

**Ported from ChapterStream**
- `narration_quality.py`: alignment with `_match_key` normalisation (numbers, ordinals, titles,
  units, about 200 British→American spellings), the 14 false-positive passes and the 1–10 score
  with severity weights.
- The pitch check: pYIN with a per-voice p95, applied as a penalty and never a floor.
- The derailment gate: no words heard, gap over 2.0 s, 3 or more inserted words, overlap below
  0.5, length ratios.
- Dead-air and noise-burst excision with timestamp re-mapping.
- Anchors every 4 words.
- Whisper settings that work: `large-v3`, `word_timestamps=True`, `condition_on_previous_text=False`,
  `vad_filter=True`.

**One judge for every engine.** Engines are compared on NQ's numbers, so a verdict must mean the
same whichever engine made the take.
- NQ runs in its own `nq` environment and worker; faster-whisper is never installed in an engine's
  environment. ZONOS3's server and the cloud engines can't host it, and CUDA 12 libraries beside
  the parity environment's CUDA 13 are unproven.
- The runtime is faster-whisper on CTranslate2 4.9.2, pinned exactly (4.9.1 added the Blackwell
  targets). ChapterStream runs 4.8.0 on Windows, so verdicts are re-calibrated rather than assumed
  equal.
- CPU or GPU is one global setting, never chosen per engine: CPU int8 for now, and accuracy
  decides (§6 Rule 2). On the CPU, NQ never creates a CUDA context.
- Every verdict records its judge: model, compute type, build and device. Thresholds are calibrated
  per judge, and a new judge marks earlier results as not comparable.
- Weights: `large-v3`, pinned in `setup/models.lock.json`, and `large-v3-turbo`, a faster candidate
  that becomes the judge only if it proves as accurate.

**Upgrades**
1. **A gate, not just a score.** ChapterStream only scores, and chapters ship the *last* attempt
   even when it's worse.
   - **Retry:** derailed, or score below 6. These are ChapterStream's own thresholds (its derail
     gate and its `auto_retry_low_score` minimum).
   - **Listen:** scores of 6–8, uncertain results, and pitch or voice-consistency flags (item 10)
     go to Review to be heard, not auto-retried.
   - **Pass:** everything else. A pass means NQ found nothing; the chapter is still proof-listened
     (§9.7).
   - **Calibration:** thresholds are set per judge against your labelled listening verdicts in M1
     (§15 gives the protocol), and never lowered just to let a model pass.
2. **Best-take selection.** Takes are ranked by not derailed, then confirmed word errors, then
   consistency (voice similarity, pitch, plausible duration), then score. A worse later attempt
   never replaces a better one.
3. **Every attempt is recorded.** Transcript, word rows, scores, failure reason, seed, settings and
   judge are kept, along with which take was circled and why.
4. **Uncertain vs confirmed.**
   - A mismatch is *uncertain* when the word has low ASR probability, is a proper noun or lexicon
     word, or Whisper may have "repaired" a mispronunciation.
   - Uncertain mismatches get a second opinion:
     - **Parakeet-TDT-0.6B-v2** (CC BY 4.0) re-transcribes, as one batch per chapter in the `nq`
       environment (CPU by default), so a mismatch never forces a GPU host switch;
     - names and numbers are checked for an exact match;
     - CER is computed;
     - optionally, Claude/GPT adjudicates expected vs heard.
   - Only confirmed defects trigger retries.
   - **Gate v1.** Until the second opinion is built, verdicts come from Whisper alone, and every
     uncertain mismatch goes to Review: never retried, never shown as passed. Until a voice's pitch
     is calibrated, the pitch check centres on its pitch history, then the clip's median, as
     ChapterStream does.
   - **What NQ can't hear.** It compares spellings, so a heteronym, a US/UK variant or a name read
     as spelt passes. The pronunciation work in §9.2 and your listening (§9.7) catch those.
5. **Audio integrity checks:**
   - decodes cleanly;
   - duration within the voice's characters-per-second band (z-scored per engine);
   - silence ratio;
   - clipping (runs at −0.1 dBFS or above);
   - NaN/inf samples and DC offset;
   - **invented audio** (VAD speech with no aligned word, or speech after the last word);
   - **truncated ending** (last words missing, or the last word ending within about 50 ms of the
     file end);
   - sample-rate mismatch.
6. **Lab metrics alongside the 1–10 score:** WER and CER (jiwer with Whisper's English
   normaliser); first-pass yield; effective RTF including regenerations. NQ's parts are shown
   beside the score: confirmed word errors per 1,000 words, and gap counts.
   - **NQ is validated per engine** before its numbers are compared across engines. It is
     calibrated on Chatterbox, and its penalties also catch style (accent, expressive reading,
     deliberate pauses). Your verdicts on every NQ fail plus a random sample of passes give its
     precision and recall on each engine. Yield and effective RTF are reported only where NQ is
     validated.
   - A per-voice change to the low-confidence penalty needs that sample to show recall on real
     defects is unchanged. It is recorded on the voice and needs your approval (rule 3).
7. **Bugs fixed while porting:**
   - the book's own lexicon feeds alignment leniency (ChapterStream passes a fixed list);
   - `prefix_context` is passed so names opening a segment keep their leniency;
   - no leading-space joins in transcripts;
   - word rows are validated before they're written;
   - **no silent fallback.** ChapterStream swaps to the CPU `medium` model after a CUDA error, and
     returns nothing when a transcription fails, which once caused false "nothing heard"
     derailments. Both go. An ASR failure is "NQ not run", never shown as passed. An empty
     transcript where VAD finds speech is uncertain, and is derailed only if the second opinion
     hears nothing too.
8. **Deterministic engines** go to Review instead of retry, because a retry repeats the same audio
   at the same price. An engine counts as deterministic only when its measured capability manifest
   says so (§7).
9. **Tests.** ChapterStream has no tests for NQ, chunking or anchors. VoxPop writes them from day
   one, with fixtures built from real transcripts. The first come from the M0 NQ probe and parity
   smoke test: transcripts, word rows, audio hashes and your verdicts.
10. **Voice consistency per segment.** ECAPA speaker similarity (to the voice's reference and to
    the chapter's running median) and median-pitch offset (from the voice's or character's
    baseline) become Listen triggers, calibrated like the rest, so a drifted voice with every word
    right no longer passes unheard. Pace reuses item 5's duration band.
11. **Your narration.** NQ checks your recordings too (§11); ChapterStream clears the score on
    human takes.
    - A recorded chapter is aligned to the manuscript and split into segment takes.
    - It is judged with a human-narration profile, calibrated on your speech. Word-accuracy rules
      are unchanged. Checks tuned for TTS (invented audio, the duration band, gaps) are calibrated
      for human speech, with longer pauses allowed at scene breaks. TTS thresholds never loosen.
    - Nothing is retried automatically. Flags go to Review and the teleprompter's pickup list.
    - Re-reads and outtakes are detected, and the last clean read is kept, through an edit list you
      approve.

## 11. Your voice: recording and improvement (Booth)

Your own narration is the only route to Audible, and you've made it a priority, not a late extra.
One recorder serves whole chapters, pickups, podcasts and the guided recording for a new voice
(§8).

- **Capture:**
  - uncompressed PCM via an AudioWorklet (48 kHz, 24-bit), not MediaRecorder WebM;
  - **raw input:** Chrome turns on echo cancellation, noise suppression and auto-gain by default,
    which add gain pumping and suppression artefacts, so VoxPop turns them off and shows "Raw
    input" beside the meter;
  - input picker, level meter with clip light, countdown;
  - **room tone:** at least 30 s at the start of every session, captured once the measured noise
    floor has settled. One 10 s capture is too short to loop unheard, and rooms change from day to
    day;
  - the red ON AIR tally, lit only while the mic is live (§4.1).
- **Quiet room** (on by default). Arming the mic pauses GPU work and heavy CPU work (CPU NQ,
  mastering, enhancement) at the next segment boundary; disarming resumes it. Nothing is stopped
  mid-call, and VoxPop shows how long until the room is quiet. Fans under load can get into takes
  and room tone, then vanish when the render stops: the on/off background ACX rejects (§9.8).
- **Record a chapter** (books you narrate):
  - the manuscript scrolls as a teleprompter, with the current sentence highlighted;
  - you record continuously, with punch-and-roll: one key goes back to the start of the last
    sentence, plays at least 5 s of what you've kept, then records;
  - VoxPop aligns the recording to the manuscript and splits it into segment takes, and NQ checks
    your reading (§10 item 11). Flags go to Review, and the fix is to re-record.
- **Pickups:** the flagged span scrolls on the teleprompter with the sentence before and after
  (§9.7), and you record with punch-and-roll. A pickup gets the same chain as the take it patches,
  is level-matched to that session, and is filled with that session's room tone.
- **Upload:** WAV, FLAC, MP3, M4A or OGG, followed by analysis (RMS, peak, noise floor, clipping,
  SNR, effective bandwidth) and the clip gate.
- **One chain per recording setup.** Measurement picks the clean-up chain and its settings once per
  recording setup per book, and every take and pickup from that setup inherits them. ACX wants a
  consistent sound throughout, so changing the chain means reprocessing the book, or a logged
  exception.
- **Editing** your recordings: a non-destructive edit list, used in Review, that re-maps
  timestamps.
  - Delete a region, or replace it with room tone.
  - Reduce a breath rather than cut it.
  - De-click and de-plosive a region by hand. No maintained open neural de-clicker was found, and
    mouth noise is one of ACX's rejection reasons.
  - Adjust a crossfade.
- **Improvement passes.** Each pass is non-destructive and toggleable, with wet/dry and A/B.
  Processing is 48 kHz mono float and the raw take is always kept. Each pass is marked *clean-up*
  or *generative* for the narration record, and each model has a licence class, as engines do
  (§7). GPU passes run under the lease and say what a host switch costs before they start (§6).
  1. Analyse (`astats` / `ebur128`).
  2. High-pass at 80 Hz. Always set `f`: ffmpeg's default is 3000 Hz.
  3. `adeclip` / gentle `adeclick` where measured.
  4. Bleed removal (Demucs or a RoFormer vocal model), only with music or FX under the voice.
  5. Denoise.
     - Default: the DeepFilterNet3 Rust binary on CPU, with attenuation limited to about
       12–20 dB so natural room tone survives. It needs no GPU.
     - For heavy noise: MossFormer2 SE 48k.
  6. De-reverb with a less-aggressive RoFormer model, only for roomy takes.
  7. *Generative:* bandwidth extension (MossFormer2 SR / LavaSR), only for band-limited sources.
  8. *Generative, rescue only:* Sidon or UniPASE for damaged takes. They re-synthesise speech.
  9. De-ess.
  10. Level: two-pass loudnorm to the preset's target. A book's chapters are levelled at mastering
      instead (§9.8).

  Generative passes can change words, so their output is always checked against its text again:
  NQ runs again on every segment they touch. Demucs and the RoFormer models stay evaluation-only
  until their weights' licences are cleared.
- **Clean up** is one button that asks what the recording is for. The per-pass chain sits behind
  "Adjust".
  - *Audiobook (ACX):* clean-up passes only, from DSP and permissively licensed models
    (DeepFilterNet3; MossFormer2 SE for heavy noise). It keeps to VoxPop's clean-up rule (§9.10).
    No store defines AI clean-up, and ACX's QA also rejects over-processing.
  - *Clone reference:* clean, dry, 10–30 s, peak about −3 dB.
  - *Podcast.*
- **Books you narrate for Audible:** generative passes, TTS pickups and re-renders are locked, with
  the reason: "would make this book AI-narrated: not Audible". Clean-up stays adjustable, starting
  from the Audiobook (ACX) preset.
- **Later, only if they prove useful:** a session log, a reference read each session, character
  reference clips and a fluff-marker key. Automatic EQ matching of pickups waits for an A/B that
  shows it's needed.

## 12. Post: speed, pitch, filters, mixing

- **Where post settings live.** Speed, pitch and a tone filter are per-voice settings in Cast, so a
  book's narrator and characters keep them, and the pace check's flag (§9.8) links to the
  narrator's speed. One-off effects (telephone, radio, megaphone, underwater, cave) are per-line or
  per-character settings in the Review editor, grouped and collapsed. The Booth keeps quick
  controls for single lines.
- **Speed:** time-stretch with `atempo`, which keeps pitch. Native rate controls are preferred
  where the engine has one, e.g. Google `speaking_rate`.
- **Pitch:** `asetrate`/`atempo`. rubberband warbled in ChapterStream's tests and isn't used.
- **The 24 voice filters, ported:**
  - deep, bright, husky, warm, smoky, telephone, megaphone, underwater and others;
  - the hard-coded 24 kHz becomes a parameter;
  - gain is reduced before EQ boosts, echo delays stay at 28 ms or more, and there's no `vibrato`
    (it crashes libmp3lame);
  - Serially's per-piece breath gate and static 8 kHz de-ess EQ come over as per-voice options,
    off by default; the gate in particular would break the constant background ACX wants (§9.8).
- **Mixing** (scripts and podcasts), in the project's Mix step:
  - lanes for voices, beds, SFX and stings, with faders and meters;
  - beds, SFX and stings from local folders, including LyreBird's exports;
  - sidechain **ducking**, on by default (ChapterStream has none); fades;
  - files joined with the ffmpeg concat filter only, because byte-joined or `-c copy` MP3s break
    seeking;
  - chapter markers in the podcast master.
- **Podcast loudness** is a preset per destination (the default is yours to confirm, §19.22):
  - *Apple podcast*, the default: −16 LUFS ±1, true peak ≤ −1 dBTP (Apple's spec);
  - *Streaming/YouTube (Serially parity)*: −14 LUFS, true peak ≤ −1.5 dBTP, Serially's podcast
    target.
- **Scripts:**
  - ChapterStream's speaker-label format (`NAME:`, `(delivery note)`, `[CONFESSIONAL — NAME]`,
    `---` dividers, `[SCENE:]`/`[BEAT:]` stripped);
  - multi-voice casting;
  - ElevenLabs text-to-dialogue for multi-speaker cloud renders.

### 12.1 Show and podcast audio (port)
You asked for Serially's podcast audio, so its show production comes over, without the parts
written only for SOF. A show is a project and an episode is a chapter, so episodes get NQ and
Review like a book.
- **Show defaults,** reused across episodes: narrator, cast, default speed and filter, stings and
  segment padding.
- **Auto-cueing** (optional). The ported scene classifier runs as a Claude/GPT stage (§14). It
  places beds, ambience and SFX, and you review its cue list before mixing. Its trigger-phrase
  locating and word realignment come with it. The SFX ban list applies on every path; in
  ChapterStream, the multi-chunk path skips it.
- **The layered mix:** a music bed with mood hold and crossfades, up to three ambience layers, and
  SFX placed by Serially's rules at Serially's levels, plus the new ducking.
- **Episode assembly:** intro and outro stings with their fades, per-segment SFX before and after
  with trim ranges, segment padding, and a looped underscore with timed fades. You set the segment
  order; SOF's fixed order isn't ported.
- **Assets** are matched in Serially's order: exact name first, then fuzzy. Its MusicGen and
  AudioGen fallbacks become "import from LyreBird", with no runtime call.
- **Not ported:** the SOF room-tone pass, since §9.8 covers room tone. The cue sheet, made for
  Serially's video Director, becomes an optional export.

## 13. Lab: testing models

Evidence: `docs/research/2026-12-04-tts-evaluation.md`. The headline: automatic naturalness scores
are only good for triage, and long-form text is where models break, so whole chapters, several
seeds and your ears decide.

The Lab has two speeds. Shoot-outs are quick, for everyday listening. The screen, benchmark, pilot
and scorecard are thorough, and run only where a result could change production. `SPEC.md` fixes
the Lab's formats, statistics and thresholds.

### 13.1 Pipeline
Every Lab run has the same stages, in sequence, which suits the GPU rules:
1. **Manifest:** everything needed to reproduce the run (§13.7).
2. **Generate,** one model loaded.
3. **Unload.**
4. **Score,** in one shared lab environment. A scorer gets its own only where its pins conflict.
5. **Make listening copies** (§13.3).
6. **Review** in the app.
7. **Report:** mean, worst-of-N and failure rate per category; dated, in the library's Lab folder.

Before it starts, a run shows its estimated GPU time (model loads included), your listening time
and any spend. Paid engines run only within a budget you've approved (rule 7).

How much runs depends on the level:

| Level | When | What runs |
|---|---|---|
| **Shoot-out** (the Lab default; Lab v1) | Any time, from the Lab or **Send to Lab** on a Booth take | Voices on engines (§8) reading one passage set; one seed each, chosen in advance; pre-normalised text; cloning candidates share one reference clip. WER, voice match (ECAPA), speed and VRAM; other scorers on request. Blind CMOS A/B |
| **Screen** | Before a model enters the benchmark | The engine kit's probes (§7); hard-failure metrics and the pronunciation probe (§13.3) on about 12 short items; a few paragraph-scale blind pairs against the champion. It stops early only on hard failures or pronunciation, never on preference |
| **Benchmark** | Overnight, for models that pass the screen | The full suite (§13.4), every scorer, and More tests (§13.3) |
| **Pilot** | Any engine, any time | Whole chapters through the project pipeline (§13.5) |

Every shoot-out result offers **Use this voice**. It sets a project's narrator and shows the
engine's pilot status, and the 15-minute checkpoint (§9.5) still applies. The default for new
projects changes only through the scorecard (§13.7).

### 13.2 Metrics: the permissive default stack

| Area | Tool | Notes |
|---|---|---|
| Intelligibility | Whisper large-v3 with Whisper's EnglishTextNormalizer + jiwer (WER, CER, alignment ops), cross-checked by Parakeet-TDT-0.6B-v2 | WER barely tracks quality among modern systems, and Whisper's accuracy varies with accent, so WER is shown beside the human British reading's WER. Numbers, dates and money are checked against each item's accepted spoken readings, because Whisper's normaliser has no shillings or pence and turns "pounds" into £ even for weight. A transcript records spelling, not pronunciation: that's the probe's job (§13.3) |
| Voice match | SpeechBrain ECAPA similarity (default) and windowed similarity (wSIM: 8 s windows, 4 s step) for drift, with WeSpeaker as a second opinion | The ceiling is the similarity between two of your own takes; a clone scoring above it is suspicious. Voices with no reference clip (presets, unlocked designs) are compared with their own first minute |
| Naturalness (triage only) | UTMOS (SpeechMOS) and Audiobox Aesthetics (its CE and CU axes) per sentence; TTSDS2 per system, against a fixed British reference set | Triage means regression alarms within one engine, and pointers to clips worth hearing: never a gate or a ranking column. Never compare across predictors; expressive narration can read as "degradation" |
| Prosody and pauses | PENN/pYIN pitch (median, spread, 5–95% range); WPM, articulation rate; pause lengths from Silero VAD silences, matched to punctuation by Parakeet word times | Baseline: a human British reading of the same text. Pause figures count only once the matching is validated against hand-marked boundaries |
| Long-form drift | wSIM minimum, 5th percentile and slope across the chapter; loudness, pace, pitch and spectral-centroid drift | |
| Joins | At each join between rendered pieces: the step in pitch, rate and loudness, and voice similarity across it | The main long-form risk of segmented rendering (§9.4). Thresholds come from the human reading, cut at the same places |
| Artefacts | Skips (deleted content words), repeats, invented audio, truncation, clipping, clicks (heuristic), stalls/rushing (duration z-score) | |
| Speed and memory | Warm-up first; `torch.cuda.synchronize()` timing; median and p90 RTF; `max_memory_reserved`; `mem_get_info` deltas, taken alone on the card, for CTranslate2/ONNX and engine-owned servers; first-pass yield; effective RTF | Memory a server pre-allocates is flagged, not compared as need |

- TTSDS2 counts as permissive only once every model it downloads has been licence-checked. Until
  then it runs lab-only.
- SQUIM-MOS, NISQA and SpeechJudge-GRM are non-commercial. You allowed them on 2026-12-08 in a
  flagged **lab-only** mode (§19.9), never in production QC. Their scores are descriptive only: on
  audiobook speech the evidence gives them no edge over the permissive predictors.

### 13.3 Listening (one expert listener)
- **Listening copies** are loudness-matched, in one format, identically padded and served under
  opaque IDs, with sides and order randomised and logged. Nothing the browser receives reveals the
  engine or its native rate. There are two modes:
  - **Matched,** for naturalness, prosody and pronunciation: cut to the lowest shared bandwidth,
    over one constant noise bed, so a 24 kHz engine can't give itself away;
  - **As delivered,** for final decisions: the default mastering chain and delivery encode, with
    bandwidth extension wherever the production preset would use it.
- **Sessions:** one pair of headphones at a fixed volume; 20–30 minutes each.
- **Blind A/B with CMOS,** the default protocol:
  - a −3…+3 score plus a forced choice, with optional quick tags for the brief's six dimensions:
    naturalness, expression, pronunciation, pacing, voice consistency and joins;
  - about 10% of pairs repeated swapped, plus some pairs of one model on two seeds, to measure your
    consistency and noise floor. Repeats that disagree count as ties; a session with too many is
    left out of the ranking;
  - joins are judged on excerpts that span several of them.
- **Pronunciation probe.** You hear each target word (§13.4), cued with §9.2's word preview, and
  pick blind which of two readings it was: the expected British one or the likeliest wrong one,
  shown in random order. It takes about 3 s a word.
  - It runs as written (what the model knows) and respelled (whether it follows the lexicon, which
    production relies on).
  - The "Comma Gets a Cure" words are rechecked at the start, middle and end of the long-form
    chapter, to catch accent drift.
- **More tests,** on request:
  - **ABX:** "can I hear any difference?" A non-significant result means "inconclusive", never
    "no difference".
  - **MUSHRA:** the full method, with both anchors and both screening rules, only where a true
    reference exists: clean-up passes on your recordings, bandwidth extension, codecs and
    precision. TTS models are compared with CMOS instead.
  - **MOS with anchors,** at paragraph scale as well as sentence scale. Sentence scores don't carry
    over to paragraphs.
- **Ranking:** Bradley–Terry with a bootstrap over passages, ranked by the lower bound; model track
  only (§13.4), anchored across sessions (§13.7). Closely ranked pairs are compared more often.
- **Listening packs** can be exported: loudness-matched FLAC plus a blind key.

### 13.4 Benchmark suites and fairness
- **Categories (British-English fiction):**
  - dialogue with attribution;
  - emotional transitions;
  - names and foreign words (Cholmondeley, Marylebone, Magdalen, Menzies, Llanelli…);
  - numbers, dates and currency (£3 4s 6d, 4/12/1887 day-first, 9.30 p.m., Henry VIII, 12st 6lb);
  - heavy punctuation;
  - quiet introspection;
  - long paragraphs;
  - chapter headings;
  - heteronyms and British pronunciation;
  - accent coverage ("Comma Gets a Cure", kept with its copyright notice);
  - a full-chapter stress test (4,000–8,000 words).
- **Items carry their answers.** Pronunciation items list their target words, with the expected
  British reading, accepted variants and the likeliest wrong reading. Number, date and currency
  items store their accepted spoken readings ("three pounds four and six").
- **Sources:** authors who died in 1955 or earlier (UK public domain) plus your own passages. 20%
  of the items are held back (§13.7).
- **Two tracks,** so a taste in voices can't pass for a model ranking:
  - **Model track:** every cloning engine clones the same reference, 10–15 s with a checked
    transcript and never the benchmark text. Only this track feeds the model ranking.
  - **Casting track:** preset, designed and cloud-preset voices, compared as voices. It never
    enters the model ranking.

**Conditions**

| Condition | Who | What it means |
|---|---|---|
| Controlled | Every model | Byte-identical pre-normalised text; a global lexicon snapshot; the same reference; common sentence-packed pieces; no direction |
| Production | Finalists | Each engine's best reference (§8) and measured safe length (§7); the same engine-neutral direction notes, rendered by each adapter; per-engine lexicon entries |
| As written | The short items that test text handling: numbers, names, heteronyms, headings | The text before normalisation, to test each model's own reading |
| Long context | Engines with a long-context mode (§9.4) | The long-form test in that mode as well as in pieces |

- **Fairness:**
  - 3 seeds per item and 10 for the long-form test. The 10 feed only the automatic metrics, on
    pre-normalised text, for models that passed the screen;
  - seed lists follow each engine's determinism class (§7), and worst-of-N is compared only at
    equal N;
  - the take listened to is chosen in advance, and raw output is resampled once;
  - every engine, parity included, gets the same small tuning budget on a dev set kept apart from
    the suite and the holdout; then its settings are frozen.

### 13.5 Long-form pilot
Any engine can take the pilot at any time, cloud engines included: whole chapters through the
normal project pipeline.
- **NQ is validated for the engine first** (§10 item 6). NQ is calibrated on one engine, so it can
  mistake an accent or a deliberate pause for an error, or miss a mispronunciation Whisper
  "repairs".
- **Primary outputs,** from one chapter you proof-listen in full: the defects NQ missed per
  finished hour, by type, and your QC minutes per finished hour.
- **Also measured:**
  - NQ first-pass yield, retry rate and final failure rate, only where NQ is validated, with NQ's
    parts (confirmed word errors per 1,000 words, gap counts) beside the score;
  - effective RTF and total production time including NQ;
  - narrator drift and joins (§13.2).
- **Passing:** over at least two chapters, unresolved flags and the defects NQ missed are no worse
  than the parity baseline's. Passing clears the engine's "Not yet piloted" tag (§7).
- Lab and pilot takes are never purged (§5.3), because re-scoring needs them.

This gives a 90,000-word estimate, labelled as an estimate. The default narrator engine never
changes on speed alone.

### 13.6 Backlog of models to try
These come from `docs/research/2026-12-04-tts-landscape.md`. Licence is the first filter: the class
must allow the channels you sell through (§1). Nothing is installed without your say-so, and the
caveats below go into each engine's licence record when it's added.

Artificial Analysis's Provider Voice board can be filtered to UK accents, so the preset-voice
candidates (Kokoro, Phonon, Breeze) are shortlisted with it. Its cloned-voice board has no accent
split, so cloned British narration is tested here.

| # | Model | Licence class | Why |
|---|---|---|---|
| 1 | Ming-3.0-tts (0.5B, then tiny) | Production (MIT) | Best open result on the only public cloned-voice arena with UK voices; cloning, design, instructions; needs a cu128 rebuild |
| 2 | Fish Audio Drama 3 | Conditional: under US$500k revenue; "Built with Fish Audio" attribution; no training on outputs | Best-rated open model overall, built for long-form drama; too big for 32 GB as shipped (below) |
| 3 | MOSS-TTS v1.5 / TTSD v1.0 | Production (Apache-2.0) | Pause markers, IPA, long-form, 60-minute multi-voice; already cu128 |
| 4 | IndexTTS-2.5 / 2 | Evaluation-only for retail until a legal read (outputs are Derivative Works, with notice and disclaimer duties) | Separate emotion and speed control; IndexTTS-2's audio quality (SQUIM-PESQ) flagged by SwanBench, 2.5 untested |
| 5 | Higgs TTS 3 | Evaluation-only for retail until a legal read (its grant covers only channels you own or control, undefined) | Good intelligibility; weak cloned-voice arena score |
| 6 | Kokoro-82M | Production (Apache-2.0) | 8 British presets; instant drafts on CPU |
| 7 | Phonon 31M | Production (Apache-2.0) | 13 en-GB presets; CPU; beats Kokoro on AA |
| 8 | Step-Audio-EditX | Check weights licence | A post-pass to re-emote flagged lines |
| 9 | Breeze TTS 2 | Evaluation-only | A high-quality reference point for the Lab |
| 10 | Maya1 | Production (Apache-2.0) | Voice design from descriptions, including British accents |

**Drama 3** ships as 41.5 GB with FP8 experts. It's tested only from the official weights: with the
experts offloaded to the CPU, if a RAM probe shows they fit (§6), or as VoxPop's own quantisation
of the official revision, recorded as its own system (§13.7). Community quantisations break rule 8
and need your explicit exception.

Also on disk: the Orpheus GGUFs (low priority). Also possible: Chatterbox Turbo/Nano.

### 13.7 Decisions and records
**The scorecard.** A Lab result changes production only through a scorecard written before the
run: the benchmark's recommendation, and any change you make to the default engine for new
projects. The champion is the current default (at first, Chatterbox parity).
- **Hard gates:** the licence class allows the intended channels; the long-form catastrophic-failure
  rate, pronunciation-probe accuracy and the defects NQ missed per finished hour (§13.5) are no
  worse than the champion's, within margins set in advance.
- **One primary endpoint:** blind paragraph-scale CMOS against the champion, with a margin set in
  advance.
- **The call** comes from the interval of the per-passage paired difference: a winner only if it
  excludes zero, "no worse" only if it lies within the margin. Overlapping intervals are not a
  test. Trial counts are set in advance.
- Everything else is descriptive, and labelled so.

**Comparable over time**
- **Anchors** in every session, a few trials each: the human British reading, the frozen parity
  baseline and the champion. One Bradley–Terry fit covers all history, with parity fixed at 0.
- **Champion against challenger:** a new model meets the champion and the anchors, not every model.
- **Canary set:** about 10 items with fixed seeds, re-run at low priority under the GPU lease after
  any change to an engine, environment, normaliser, splitter, NQ or scorer, and compared with its
  last run. A scorer change re-scores the archive rather than mixing versions.
- **Cloud results** are dated snapshots, because cloud models can't be pinned. A cloud canary is
  offered with its cost and runs only if you approve (rule 7).
- **The holdout** is a reversal check for promotion decisions only: the winner must not lose on it.
  Uses are logged, it's refreshed after a set number, and nothing is tuned on it.

**Records.** Every result records its system (model, revision, quantisation, precision, inference
stack, environment lock, settings, seeds), inputs (suite item revision, normaliser, splitter and
lexicon versions, reference clip), scorer versions and every listening trial, so rankings can be
refitted over history. `SPEC.md` defines them. Tests of the Lab use fake engines and scorers only
(rule 12).

## 14. Claude and GPT

**Router and models**
- A small router: provider registry, per-stage model and effort, and a usage and cost log. Official
  SDKs only: `anthropic` for Claude, `openai` for GPT. The per-stage choices are advanced settings;
  the defaults need no tuning.
- **Claude defaults:**
  - model Claude Opus 5.5 (`claude-opus-5-5`), with effort set explicitly per stage;
  - prompt caching for book context;
  - the Batches API (half price) for whole-book passes;
  - server-side refusal fallbacks (a beta) on interactive calls only, because the Batches API
    rejects them.
- **A fallback is never silent** (ground rule 2). It re-runs a refused request on another model,
  which can cost more, and later calls can stay on that model for about an hour. So:
  - every call records the model that served it, and the stage output says "served by <model>";
  - estimates and the spend meter price each call at that model's rate;
  - a refused batch item is marked "refused (reason)", and you can re-run it as a single call,
    priced and shown.
- **GPT:** selectable per stage.

**Stages.** Each is optional, reviewable and diffable, and none edits the manuscript:
- front/back-matter detection;
- speaker attribution for lines the rules can't settle, and casting suggestions (character → voice
  description → designed voice);
- pronunciation scan (names and foreign words → suggested respellings);
- heteronym disambiguation, and normalisation of ambiguous numbers and abbreviations;
- performance direction for engines that honour it;
- NQ adjudication of *uncertain* mismatches;
- voice tags;
- auto-cueing for shows: placing beds, ambience and SFX as a cue list you review (§12.1).

The text-prep stages you tick run together after one combined cost estimate, and their suggestions
arrive in one Suggestions inbox (§9.2). Adjudication shows in the "why?" panel, and tags on the
voice card.

**ChapterStream lessons applied**
- The LLM never applies the dictionary; that's a regex.
- LLM passes are checked for insertions. A prep pass once added 5–55 ellipses per chapter.
- Outputs are validated to cover all their input. A `max_tokens` cut once silently dropped 12% of a
  chunk.
- One run per chapter at a time.
- These checks are tested offline, on recorded responses. Tests never make a paid call.

**Credentials**
- **Keys** for Claude, GPT, ElevenLabs and Google are entered in Settings. They live only in a 0600
  file in the WSL app home: never in the database, backups, events or logs, and never sent back to
  the UI.
- **Claude** can use `ant auth login` *inside WSL* (Claude Console sign-in) instead of a key; setup
  installs `ant`. A key exported in `~/.bashrc` or `~/.profile` isn't used: the engine starts from a
  non-login shell, so it never arrives.
  - If Claude Code ever warns that its own `/login` is expiring or has ended, run `/login` first.
    Otherwise Claude Code can switch to that Console sign-in without asking, and bill the
    conversation to the Console organisation.
- **Keys stay contained:**
  - GPU workers and model servers get an allowlisted environment, with no keys or tokens;
  - log records and error messages are redacted, and no key ever goes in a URL;
  - dev mode keeps the Host/Origin checks, and runs on mocks, never real keys.
- `SPEC.md` defines the details and the threat model. A 0600 file doesn't stop your own Windows
  programs reading it through `\\wsl$`.

## 15. Milestones

Each milestone ends with something you can use. The order:
- **Risk first.** M0 builds the GPU safety layer on fake workers. Then, in windows you give, it
  tests the parity clone, where NQ should run, and every new engine on the 5090. The weights are
  already downloaded and verified (§3), so this costs only GPU time.
- **Audiobooks next:** a proof-listened chapter in M1, every delivery profile in M2, and your own
  narration for Audible in M3, which you made a priority (§19.2).
- **Then model testing:** every engine and Lab v1 in M4; the benchmark, pilot and handover in M5.
- **Then the rest:** casting and multi-voice in M6; scripts and podcasts, the secondary job, in M7.

§19.10 asks you to confirm this order.

**For every milestone:**
- Build and test on fake workers first (rule 12).
- Real-GPU steps (smoke tests, probes, acceptance runs) run only while the card is idle, checked
  first, with nothing else using the GPU. Claude may run them without asking (§19.8). If the GPU
  wedges, everything stops and waits for you to restart WSL.
- No real paid call before §19.5 is answered, and then only with your approval (rule 7).
- An exit also needs `SPEC.md` and `STATUS.md` updated, the schema upgrade passing on the previous
  milestone's test database and on a copy of the latest backup, and its port-ledger rows closed
  (§16).
- Your time is given as estimates. You schedule windows and listening sessions; building carries
  on with fakes meanwhile.

**M0 — Foundations, contract and risk spikes**
Mostly copied from LyreBird, and built now on fake workers. Its GPU steps wait for your windows.
- **`SPEC.md` v1 first,** reviewed by you, so the contracts below are fixed before any code.
- **Skeleton** (§5.2), renamed: the launcher and desktop icon, auth, events, migrations, the worker
  protocol, the end-to-end test harness and `install.ps1`. Dev mode keeps the Host/Origin checks,
  and keys never reach workers, logs or errors (§14).
- **Schema v1:** each take's full provenance (rule 6), an incidents table, and voices stored as a
  source, a rights record and per-engine records (§8).
- **Engine API v1,** versioned and documented, so an outside client can be added later (§19.7).
- **Fake TTS and ASR workers** with fault injection, and three test tiers: fakes; each
  environment's self-check; real GPU, only in your window.
- **Studio shell:** colours, the two vendored fonts, the code-drawn icon and splash, basic
  controls, the status chip and the Settings drawer, on a gallery page you sign off. Heavier parts
  (waveforms, take cards, meters) come with the M1 screens that use them.
- **Environments,** each from a hash-checked lock: the torch-free control environment; the parity
  environment (`chatterbox`, §5.1), re-homed from ChapterStream's and never installed into (§7);
  and `nq`.
- **GPU safety before any real render** (§6): lease v1 with the no-kill rules, the arbiter, the
  foreign-GPU guard, incident handling, and the evidence trail (kernel log, rolling record, lease
  log, tray notices).
- **The LyreBird lease patch:** you see the diff first, and you commit it. Its scope follows
  §19.12.
- **Machine baseline:** §5.4's read-only checks re-run, with the raw output saved as a dated
  research note.
- **GPU window 1, parity and NQ:**
  - the card's idle baseline, for the guard;
  - the parity smoke test, its kit probes and capability tests (§7, rule 10), and a golden set
    rendered from a new reference clip;
  - the NQ probe: CPU int8 against GPU fp16, judged by a rule written into `SPEC.md` first;
  - each host's RAM at its loading peak and at rest.

  Its transcripts, word rows, audio hashes and your verdicts become the first NQ test fixtures
  (§10 item 9).
- **GPU window 2, engine spikes** (§19.11): Chatterbox V3, Qwen3-TTS 1.7B Base, VoxCPM2 and
  ZONOS3, one at a time under the lease. Each environment is built beforehand from pinned sources,
  with install scripts read first (rule 8). Each spike records whether CUDA works, start-up and
  load time, speed on one fixed passage, peak VRAM and RAM. ZONOS3 tries Zyphra's CUDA server, then
  the ggml-CUDA server, each timeboxed to about a day. A failure becomes that engine's documented
  blocker and doesn't hold up M0.
- **Done when:**
  - on fakes, the desktop icon starts VoxPop, and a line runs end to end: fake TTS, fake NQ, a FLAC
    take with its provenance, shown and played in the UI;
  - the fault tests pass on fakes: another app holds the lease; a CUDA incident; VRAM never
    settles; a line crashes its host twice; a host hangs and is never killed; the engine is killed
    mid-write; CPU NQ never creates a CUDA context. No test can reach the real lease, a real model
    or a paid API;
  - each environment matches its lock and passes its self-check without creating a CUDA context;
  - in the windows, the parity smoke test passes and the golden set is recorded; NQ's placement is
    set from the probe; and every target engine has a spike verdict (works, works with overrides,
    or blocked), with the evidence in `docs/research/`.
- **Your time (estimates):** `SPEC.md` review 1–2 h; the gallery and the LyreBird diff, under an
  hour; a new reference clip; two GPU windows of a few hours each (ZONOS3 may need a third).
- M1 starts once the fake slice runs. Its first real render waits for window 1.

**M1 — First chapter on Chatterbox parity**
Three slices, each usable when it exits. Screens follow §4 from their first version, and the
first-run checklist, empty states, Continue card and notifications offer only what's built (§4.4).
- **M1a — Booth.**
  - Perform a line on Chatterbox parity; takes with NQ badges; circle; export. NQ is gate v1:
    Whisper alone, with every uncertain mismatch sent to Review (§10 item 4).
  - A first voice: upload clips, the clip gate on the raw clips, Whisper-checked transcripts and
    one-tick "your own voice" rights (§8). Nothing is imported from Serially (§19.3).
  - Waits shown on the button, and the Engine room with only tested controls.
  - *Done when* you use it for real lines, and no take ever shows "passed" without a check.
- **M1b — One chapter end to end.**
  - Projects and the rail (§4.2), with Deliver limited to chapter files until M2. Import (every
    ported format, plus EPUB), chapters set to narrate or skip, spoken-form normalisation with the
    Roman-numeral rules, the lexicon, manuscript revisions and segmentation (§9.1–9.4). Ctrl+K
    search (§4.2).
  - The render queue (§9.5): persistent and resumable, with generating and checking as separate
    work items, retries within the limits, and the 15-minute checkpoint.
  - Always mastered: assembly with pauses and the constant bed, mastered on the CPU lane in §9.8's
    order, with the Sound panel. Segment level matching joins in M2.
  - Chapter proof, pre-delivery QA on the decoded MP3, and the timing map (§9.8). The chapter
    alignment built here also serves the sync files (M2) and your recorded chapters (M3).
  - Storage safety (§5.3): takes that matter mirrored to the library, backups, start-up reconcile,
    and the retention purge with its exemptions.
  - *Done when,* on fakes in the test suite and then on Chatterbox, a real chapter goes from
    manuscript to a master that passes chapter proof and pre-delivery QA, with 95% of its anchors
    within 0.5 s of the proof alignment. A restart mid-chapter resumes, cancel and retry work, and
    nothing bypassed shows as passed.
- **M1c — Review.**
  - The Review step (§9.7): straight-through play that logs what you heard, text following the
    audio, flags with the "why?" panel, keyboard triage (§4.3), A/B and the QC sheet. A fix
    re-takes the flagged line only, and every edit says where it applies.
  - Approval needs no unresolved flags, plus a full QC listen or a waiver printed as "not
    proof-listened". It freezes the master and runs the ACX checks.
  - **NQ calibration,** the protocol §10 refers to. You label about 300 segments, including planted
    derails, truncations and hard names. NQ's recall and false flags are reported per type of
    defect. It passes when the defects NQ is built to catch (derailment, truncation, missing or
    extra words, invented audio) meet targets you confirm before labelling (§19.18); heteronym and
    prosody misses are reported, not gated. The run also sets the chapter proof's match-rate floor,
    and if GPU fp16 proves more accurate, NQ moves to a GPU host for every engine (§6). Thresholds
    change only with this data behind them (rule 3).
  - *Done when* calibration meets your targets, and a chapter is proof-listened, fixed and
    approved.
- **M1 is done when,** using defaults only and without opening the Engine room, you take a chapter
  from import to an approved master in one sitting. Each screen has one primary action, every long
  job shows progress and can be cancelled, and keyboard triage works. You sign off a short
  walkthrough with screenshots of each room.
- **Your time (estimates):** 2–3 h labelling the calibration set; about 1.2× the runtime for each
  chapter you proof-listen; the walkthrough.

**M2 — First book out, every delivery profile**
- **Gates:**
  - the Apple, Storytel and library profiles wait for a distributor's written confirmation that it
    takes audio from self-hosted models. PublishDrive is first, and you can ask it now (§9.10,
    §19.17);
  - Storytel, libraries and INaudio for your narration are included unless you say otherwise
    (§19.21);
  - real Claude and GPT calls wait for §19.5.
- **Book details:** the title record, confirmed at New project; the credits as chapters from the
  start; front and back matter, footnotes, adaptations and the "abridged" warning (§9.1–9.2).
- **Pronunciation:** the gate before the full render, and the concordance (§9.2, §9.7).
- **Consistency across a book:**
  - the production lock and its canary (§9.5);
  - segment level matching, dialogue pause classes and the pace check (§9.8);
  - per-segment voice-consistency triggers, used in best-take ranking (§10 items 2 and 10), and
    Parakeet's second opinion, batched per chapter (§10 item 4). Both run in the `nq` worker, and
    Parakeet's weights are pinned and verified first;
  - each voice's speed, pitch and tone in Cast (§12), so pace is set per voice and locked with the
    book. The Booth gets its quick controls.
- **Script prep with Claude or GPT:** one "Prepare script" runs front/back-matter detection, the
  pronunciation scan and the heteronym pass after one combined estimate (§9.2, §14). It brings the
  paid-call layer: keys in one Settings form, estimates and approval, per-project budgets with a
  hard stop, the spend meter, and the router with its usage and cost log. Until §19.5 is answered
  it runs on mocks, and the pronunciation gate works from its own lists.
- **Deliver (§9.9–9.10):**
  - where the book may go, chosen at New project and shown in Cast and at the checkpoint;
  - the narration record, and each store's label wording, dated and editable;
  - a profile for every chosen channel: the chapter MP3 set, the Apple single track, the Google
    package, the M4B, the cover, and the sync files (WebVTT/SRT, EPUB 3 Media Overlays);
  - long-chapter splits, the retail-sample proposal, checks on every encoded file, and the QC
    summary;
  - ACX and INaudio refuse AI narration, with profiles ready for your own.
- **Done when:**
  - a short test book, with front and back matter and hard names, is delivered in every chosen
    profile not waiting on a distributor;
  - every chapter passes chapter proof, pre-delivery QA and the approval gate;
  - each label and credit matches the narration record, and the ACX and INaudio profiles refuse
    the book;
  - the M4B's chapters are verified with `ffprobe` and a parser for both chapter formats (on an
    Apple device only if you have one);
  - the LLM stages pass their coverage and insertion checks offline (§14), with no unapproved paid
    call.
- **Your time (estimates):** the 15-minute checkpoint and pronunciation choices; about 1.2× the
  runtime to proof-listen the test book; writing to PublishDrive.

**M3 — Your voice, to Audible**
- **The recorder (§11):** uncompressed capture with raw input, the ON AIR tally for a live mic
  only, Quiet room, at least 30 s of room tone per session, uploads with analysis, and the mic check
  in the first-run checklist.
- **Record a chapter:** the teleprompter and punch-and-roll; alignment to the manuscript, split
  into segment takes; NQ's human-narration profile, calibrated on your speech; re-reads and
  outtakes caught through an edit list you approve; and region edits (§10 item 11, §11).
- **Pickups** on the teleprompter, with the chain of the take they patch, level-matched and filled
  with that session's room tone. Review's pickup key arrives here.
- **Clean up (§11):** one chain per recording setup per book; the improvement passes with wet/dry
  and A/B, including the `enhance` host under the lease; generative passes marked, with NQ re-run
  on what they touch; the presets; and the Audible lock in books you narrate for Audible. The
  Demucs and RoFormer weight licences are cleared, or those models stay evaluation-only.
- **Your voice as a clone:** the New voice flow gains guided recording and the clone-reference
  toggle. Your clone is labelled an Authorized Voice Replica, so its books are AI narration, not
  Audible or INaudio (§8).
- **Done when:**
  - a recorded test chapter with planted misreads and one re-read sentence has every misread
    flagged and the outtake removed;
  - after your full Edit and QC passes, it passes chapter proof and pre-delivery QA with clean-up
    passes only, keeping to VoxPop's clean-up rule (§9.10), and the ACX profile packages it with
    credits you recorded;
  - the clone-reference preset gives a reference Chatterbox accepts.
- **Your time (estimates):** recording the test chapter and the credits; labelling your takes to
  calibrate the profile; an Edit pass of about 3× the runtime and a QC pass of about 1.2×; a GPU
  window for the `enhance` host's smoke test.

**M4 — Every engine and Lab v1**
- **M4a — Local engines and Lab v1.**
  - Chatterbox V3, Qwen3-TTS 1.7B (Base, CustomVoice and VoiceDesign), VoxCPM2 and ZONOS3.
    ZONOS3's server follows §6 Rule 7 through the supervised-server template (§7), and its compile
    runs once at setup with your go-ahead. An engine still blocked after its timebox stays a
    documented blocker, and the others carry on.
  - Each gets the kit (§7): install, start and stop; a health check with no GPU work; the smoke
    test; the determinism and safe-length probes; capability tests, so only controls with a
    measurable effect appear (rule 10); its licence class; direction and a long-context mode where
    it has them (§9.2, §9.4); and `docs/engines/<name>.md`.
  - Voices across engines (§8): references derived per engine, "Hear on other engines", ZONOS3
    embeddings, and design-then-lock for designed voices.
  - Engine switches are announced on the button. The Tier 2 probe runs for each real pair of host
    environments, and a pair that passes is switched on and monitored; Settings then shows "Keep
    models loaded between jobs" (§6 Rule 2).
  - **Lab v1** (§13.1): the shoot-out in both listening modes, with WER and CER, voice match, speed
    and VRAM, and NQ yield where NQ is validated; "Use this voice", "Send to Lab" and the starter
    shoot-out.
- **M4b — Cloud engines.** Built on mocks; real calls wait for §19.5.
  - ElevenLabs, Google Chirp 3 HD and Gemini-TTS. Their probes are paid calls, so each shows its
    cost and waits for your approval.
  - The paid-call layer reaches the Booth and Lab: the estimate on the button, a monthly studio
    budget, your confirmation threshold, and Google's free allowance in the spend meter (rule 7).
- **Done when,** for each engine that isn't a documented blocker:
  - the smoke test passes; the engine appears with its tested controls, licence class and pinned
    revision; its environment rebuilds from its lock;
  - a preview renders (for VoiceDesign, a preview locked to a reference), and the kit's probe
    results are in its manifest;
  - a chapter completes through the pipeline with every segment passed, or flagged for Review with
    a reason, and no threshold changed. Its first-pass yield, retries, speed and peak VRAM are
    recorded; quality is judged in M5;
  - that chapter passes chapter proof, with 95% of its anchors within 0.5 s;
  - your verdicts on its NQ fails and a sample of its passes give NQ's precision and recall on
    that engine (§10 item 6);
  - cancel works, a restart mid-chapter resumes, and re-renders follow §9.5's limits;
  - the parity engine's regression passages keep their NQ verdicts, in a real-GPU run with your
    go-ahead. Google's are checked against recorded responses, or with one approved call;
  - cloud engines are tested on mocks until §19.5 is answered, then each renders a chapter within
    a budget you approve.

  Robustness tests (a bad reference, a missing worker, memory pressure) run on fakes. Lab v1 passes
  its blinding and reproducibility tests on fakes (§13.3, §13.7).
- **Your time (estimates):** a GPU window per engine; Tier 2 probes spread over several windows,
  including a 3-hour soak per pair; your verdicts on each engine's NQ fails and about 40 of its
  passes; spend approvals.

**M5 — Benchmark, pilot and handover**
- The scorers in one shared lab environment, split only where pins conflict. Non-commercial
  scorers run flagged lab-only, never in production QC (§13.2, §19.9).
- The screen, the frozen suite and its holdout, the pronunciation probe, the model and casting
  tracks, the four conditions, join metrics, anchors, the canary set, More tests (including the
  optional parity ear check against Serially, §7), and the scorecard written before the run (§13).
- The pilot: at least 3 chapters on each of two finalists, with NQ validated on both (§13.5).
- Bandwidth extension for 24 kHz engines, A/B tested before it's offered (§9.8).
- **Done when:**
  - the suite is frozen and versioned, and every system has run on its fixed seed lists;
  - the pilot is done, and the 90,000-word estimate is written, labelled as an estimate;
  - the recommendation comes from the scorecard; the default engine for new projects changes only
    if you choose;
  - a Tier 2 decision is recorded for each host pair;
  - each engine has passed a pilot or is still tagged "Not yet piloted" (§7);
  - the parity and Google engines still pass their regression set;
  - the handover report the brief asks for (§16) is written: each engine installed and tested,
    integrated but untested, or blocked; licences, ports, caches and rollback; configuration
    examples and sample audio; a short operator guide; unsupported features and unresolved NQ
    limits; and the files changed outside VoxPop (the LyreBird patch).
- **Your time (estimates):** 10–20 h of listening in 20–30-minute sessions; 1–2 h of reference
  readings; one chapter proof-listened in full per pilot engine; a GPU window for the scorers'
  smoke tests.

**M6 — Cast and multi-voice**
- The four narration modes, section narrators and character profiles; attribution, with Claude or
  GPT for the lines the rules can't settle, and your review; character auditions at the checkpoint
  (§9.3).
- The remaining LLM stages (direction, casting suggestions, NQ adjudication, voice tags), tested
  offline (§14).
- Consent evidence for someone else's voice, and the rest of the Soundbooth port: pitch
  calibration, tags and duplicate (§8).
- Per-line and per-character effects in the Review editor (§12). Credits and the narration record
  for several narrators (§9.9–9.10).
- **Done when:**
  - a chapter with at least two attributed characters on different voices passes chapter proof and
    pre-delivery QA, with no two speakers in one call;
  - a designed, locked voice stays within a similarity band you agree, across 3 chapters;
  - a book whose narrator and character voices come from two engines passes pre-delivery QA, and
    its credits and labels name every narrator;
  - the LLM stages pass their coverage and insertion checks offline, with no unapproved paid call.
- **Your time (estimates):** reviewing attribution and auditions; proof-listening the test
  chapters.

**M7 — Scripts, podcasts and drama** (secondary)
- The script format, multi-voice casting and ElevenLabs dialogue; the Mix step with ducking;
  loudness presets per destination (§19.22); chapter markers (§12).
- The show-audio port: show defaults, auto-cueing as an LLM stage with a cue list you review, the
  layered mix and episode assembly (§12.1).
- Line lists, as LyreBird does them (§19.23).
- **Done when:**
  - a real Serially episode script, exported once by you, is re-produced end to end;
  - cues are auto-placed and you review them; ducking and chapter markers work;
  - the master is within ±1 LU of its preset;
  - ElevenLabs dialogue works on mocks, plus one approved real call;
  - every podcast row of the port ledger is ported, or signed off as dropped.
- **Your time (estimates):** exporting one Serially script; reviewing its cue list; listening to
  the episode.

**Later**
- ChapterStream as a client of VoxPop's engines, through VoxPop's queue and lease (§19.7). Nothing
  in ChapterStream changes until then.
- The file-only hand-off to ChapterStream, only if you want it (§19.24).
- Speed work on slow engines (compile, CUDA graphs, vLLM-Omni), measured first (§17).
- Backlog models through the kit, with your say-so (§13.6), and §11's extras if they prove useful.

## 16. How the brief maps onto VoxPop

| Brief section | In VoxPop |
|---|---|
| §1 Objective: four models, working inference, end-to-end narration | §7; chapters end to end from M1, and every engine in M4 (§15). Chatterbox and Google are preserved as engines. Browser Read Aloud stays in TrashFire (below) |
| §1 Verify releases, no silent substitution | Done 2026-12-04: all four exist. Chatterbox "V3" is a real checkpoint that only GitHub master loads (pinned at `ab55923`), so no substitution is needed. On 2026-12-08 every model's weights were fetched and verified, each pinned to an exact Hugging Face commit (`setup/models.lock.json`) |
| §2 Audit first; record the baseline | Done: ChapterStream audits, machine baseline and GPU-log check (§5.4, `docs/research/`) |
| §2 WSL2 only if needed and approved | Approved 2026-12-08 (§19.1). Torch isn't the reason: Blackwell (cu128) wheels exist for Windows too. WSL2 is needed because ZONOS3's CUDA server and the Omni serving stacks are Linux-only; on Windows, Qwen3-TTS's stock package ran about 10× slower than real time and VoxCPM2's `optimize=True` breaks after a few generations; and one `flock` lease covers every GPU process only if they all run in WSL (§6). LyreBird already runs this way |
| §2 Don't replace system CUDA, drivers or existing environments | Nothing replaced; CUDA 12.8/13.3 already installed; new pinned environments only. Weights already on this machine were copied into VoxPop's own cache, not re-downloaded |
| §2 Official sources; avoid unreviewed remote code | Ground rule 8. Weights come from the official Hugging Face repos, checked file by file against the pinned commit |
| §3 Per-model records (source, revision, licence, size, env, start command, endpoint, format, features) | Engine manifest per worker plus `docs/engines/<name>.md`, written as each engine lands. Weight sources, revisions and licences are already in `setup/models.lock.json` |
| §3 Install separately from existing Chatterbox; map parameters; preserve voices | Separate `chatterbox-v3` environment; the parity engine keeps Serially behaviour, and `docs/engines/` records the parameter mapping. You chose to start fresh (§19.3), so Serially's voices stay in ChapterStream, untouched |
| §3 Commercial rights for weights and reference voices, checked separately | Licence classes (§7, §13.6); rights and consent per voice (§8) |
| §4 Persistent workers, one heavy model by default, timeouts, cancel, backpressure, idle unload, OOM recovery, logging, no CPU or paid fallback | §6, §9.5 |
| §5 Extend the existing provider abstraction | Replaced by VoxPop's engine/worker abstraction with capability flags (ChapterStream untouched). Its engine API is versioned and documented, so ChapterStream can use VoxPop's engines later (§19.7) |
| §5 Per-book provider settings, health status, preview; experimental providers hidden from customers | Project cast; engine status; Booth and Voices previews. An engine stays tagged "Not yet piloted" until it passes a pilot (§7, §13.5); there are no customers (single user) |
| §5 Preserve sentence/segment identifiers and reader timing maps | A text edit marks only the affected segments stale, so segments keep their identity (§9.1). Every chapter gets a timing map, which drives the chapter player (§9.7); WebVTT/SRT and EPUB 3 Media Overlays come from the same alignment (§9.9). ChapterStream's reader and its timing maps stay untouched |
| §5 Canonical format, no repeated lossy encoding, manuscript separate from markup | Ground rules 4–5; §9.2, §9.8–9.9 |
| §5 Sentence-level default, opt-in long context, accurate alignment | §9.4 |
| §6 NQ: existing thresholds kept, uncertain vs confirmed, bounded retries, attempt log, best take, never "passed" when bypassed, manual review | §10, §9.7 |
| §7 Benchmark, metrics, human listening, acceptance tests, pilot, 90k estimate | §13; M4 and M5 (§15) |
| §7 Existing providers and reader playback pass regression tests | The parity and Google engines keep regression tests that re-run whenever an engine is added. The chapter player's sync is measured against a full word alignment (§15). ChapterStream's own providers and reader are untouched |
| §8 Handover | M5's handover report and `docs/engines/` |

**Carrying over ChapterStream and Serially ("all of that")**
- `SPEC.md` keeps a port ledger: every module in the two audits' port-verdict tables, mapped to a
  VoxPop section and milestone, or dropped with a reason. Each milestone closes its rows when it
  exits.
- **Dropped or changed,** for your sign-off (§19.16):
  - **Browser Read Aloud:** TrashFire's, and TrashFire stays untouched. In VoxPop the Booth
    performs any line with real voices.
  - **Azure TTS:** it never had a key, and isn't in the agreed engine list.
  - **ChapterStream's Kokoro path:** never installed there. Kokoro-82M is a Lab candidate (§13.6).
  - **ElevenLabs' Projects API and stock-voice list:** they never ran, as no key was set. v4's long
    calls with request stitching cover whole chapters, and any ElevenLabs voice ID can be cast (§7,
    §8).
  - **Serially's per-piece breath gate and static 8 kHz de-ess EQ:** not in the default chain,
    which is ChapterStream's ACX chain (§9.8). A gate makes the background switch on and off,
    which fails ACX QA. Both become optional Post filters (§12).
  - **Soundbooth's Google free-allowance meter** becomes part of the spend meter.
  - **Code the audits mark Skip:** hosting and Supabase glue, LLM content and metadata generation,
    and Orpheus-era, show-specific, dead or unrelated code.

## 17. Risks and mitigations

| Risk | Mitigation |
|---|---|
| AI-narrated books can't go to Audible/ACX or through INaudio | Narration record, delivery profiles that block or warn, and your own-voice path for Audible titles, now a priority (§9.10, §11, §19.2) |
| WSL CUDA instability ("unknown error"), with no Windows-side trace. A wedged GPU needs a WSL restart, which only you may run | Machine-wide lease; one GPU-heavy action at a time; Tier 2 only after the probe; incident handling with `dmesg` capture; resumable queue; no kill inside a GPU section, so a hang waits for you (§6, §18) |
| Other apps keep idle models loaded on the card (LyreBird; ChapterStream's pool and its Whisper) | A foreign-GPU guard that sees resident memory as well as activity, and shows who holds the card (§6); the LyreBird lease patch (§19.6, §19.12) |
| ZONOS3 CUDA server fails on sm_120 | Documented overrides; ggml-CUDA fallback; each path timeboxed; a reported blocker that doesn't stop the other engines |
| Chatterbox retired upstream; package pins break sm_120 | Frozen, cloned environments; weights already on disk at pinned revisions; parity tests; it's the baseline, not the future |
| Long-form degradation. Single long calls degrade: over 10 seeds, Qwen3-TTS 0.6B's worst WER rose from 5.4% under 500 words to 35.2% at 1,500+, and VoxCPM2's reached 35.0% (mean 18.1%) at 1,300+; there's no figure for the 1.7B. Segments can jump in pitch, pace, loudness or timbre where they join. Speed creep; drift | Segment-level generation; worst-of-N testing on whole chapters; join and drift metrics (§13.2); `non_streaming_mode`. The Lab's own chapter tests supersede the published figures |
| Qwen3-TTS slow on a 5090 | Measure first; compile, CUDA-graph or vLLM-Omni optimisation as a later, measured step |
| RAM (WSL sees 27 GB), including the peak while a model loads | RAM budget in admission control, using each host's measured load peak; idle unload; Tier 1 by default |
| Faster-whisper on Blackwell; NQ verdicts that differ by engine | One NQ judge for every engine, in its own pinned environment (§6, §10); CTranslate2 with Blackwell targets; CPU int8 as the provisional default, and accuracy decides; verdicts re-calibrated against your listening |
| Licences and consent (ZONOS3 presets, Chatterbox demo voices, non-commercial scorers, SGMSE+, Demucs and RoFormer weights, espeak-ng GPL) | Licence classes; rights records; non-commercial scorers only in the flagged lab-only mode, never in production QC (§19.9); GPL code only in its own process |
| Automatic metrics mislead | Triage only: regression alarms and pointers to clips worth hearing, never a gate. Your listening decides, at paragraph and chapter scale |
| Paid API spend; leaked keys | Estimates, budgets, capped retries, no paid call without action; each call priced at the model that served it; keys only in a 0600 file, never in logs, errors or worker environments (§14) |
| Retailer policies change; some AI routes are unconfirmed (§1) | Source dates shown; re-checked before each delivery profile is trusted; a distributor confirms in writing that it takes self-hosted output before its profile is built |
| Scope | Milestones are independently useful; secondary scope (scripts, podcasts, drama) last |
| Disk: 59.8 GB of weights are on disk already, and the environments add more (roughly 100 GB in all, an estimate). The WSL virtual disk is a file on C:; it grows, but doesn't shrink by itself | C:'s free space is the real limit, so disk checks read C:; one cache; no duplicate downloads |

## 18. Lessons carried over (the short list)

The full, referenced lists are in the ChapterStream audit notes and the LyreBird reuse note (§5.2).
`SPEC.md`, written first in M0, turns them into rules.

**Chatterbox and text prep**
- Chatterbox pieces: at most 350 characters. A 289-character piece produced 15–20 s of dead air at
  a 650 cap. Dead air is its main failure.
- The retry and excision gap thresholds must be equal (2.0 s). Excision padding is 0.8 s.
  `silenceremove` destroyed a passage.
- Seeds change per retry. Settings use `is None` checks, never `or`.
- Text prep:
  - numbers → words, with ordinals left as digits for NQ;
  - "8:00 a.m." handled explicitly;
  - semicolons → full stops;
  - `---` never spoken;
  - doubled terminators removed;
  - curly quotes actually normalised.
- The dictionary is applied by regex, never by the LLM. Keys with punctuation need flexible
  matching. Ordinary-English respellings work best.

**Whisper and NQ**
- `condition_on_previous_text=False`, or Whisper invents phrases.
- Whisper's leading spaces broke the length check.
- Inserted runs catch "Thank you for watching".
- The chunk score is its worst piece.
- Severity-weighted penalties; dropped words ×1.5; a catastrophic-gap floor; pitch as a penalty
  against a per-voice p95.

**Audio processing**
- Two-pass loudnorm only, with the output rate always pinned.
- Trim before denoising.
- Don't denoise assembled TTS chapters.
- Target −3.5 dB peaks, because MP3 overshoots.
- Parse `astats` without anchoring to the line start.
- Join with the concat filter only. Measure MP3 durations by walking frames.

**Timing maps and storage**
- Anchors every 4 words. ChapterStream measured a p95 error of 0.48 s, against 0.88 s at every 10.
- Clear stale anchors.
- Re-map timestamps after splices.
- Writes to shared state are transactional.
- Prune with an age floor.
- Set status before queuing.

**Process control and GPU**
- Never hard-kill a GPU host mid-call. ChapterStream found that this is what leaves CUDA needing a
  WSL restart. LyreBird's supervision code kills in five places, so each changes when it's copied
  (§5.2, §6 Rule 5).
- A closed console window can orphan a GPU process holding gigabytes, so use Job Objects and the
  lifeline.
- Free VRAM is not a safety signal.

**Keys**
- ChapterStream's Google client puts its key in the URL, and httpx logs the full URL. Keys go in
  headers.
- LyreBird returns exception text to the UI, so error messages are redacted first.

## 19. Decisions for you

**Your answers of 2026-12-08.** The plan applies each one. Item 5 is still open.
1. **WSL2: approved.** The engine and GPU hosts run in WSL2 Ubuntu; the launcher and the Chrome
   app window run on Windows, as in LyreBird. §16 gives the reasons.
2. **Sales channels: all of them.** Google Play, Kobo, Spotify, Apple Books (through a partner),
   direct sales, and Audible with your own narration. Every delivery profile matters, and the
   own-voice path (recording, clean-up and pickups for an Audible book) is a priority, not a late
   extra. §1 says how firm each AI route is.
3. **Serially voices: start fresh.** No import of the 25 voices, and no read of ChapterStream's
   database. Chatterbox parity is tested with a new reference clip.
4. **Library location:** `C:\Users\david\Music\VoxPop`.
5. **Cloud accounts:** still open (below).
6. **LyreBird and the GPU lease: patch approved.** Late on 2026-12-08 you let Claude apply it
   directly; you commit it. Sharing the lease stops the two apps running GPU work at the same moment. It doesn't
   make it safe for VoxPop to start a model while LyreBird keeps one loaded (§6, item 12).
7. **ChapterStream: wire in later too.** No ChapterStream changes now. VoxPop's engine API is
   versioned and documented, so ChapterStream can become a client of VoxPop's engines later.
8. **GPU work: Claude may run it** (updated late on 2026-12-08; it was "ask first").
   - VoxPop is built against fake workers.
   - Claude runs the probes, the Chatterbox smoke test and the engine spikes itself, but only after
     checking the card is idle (no ChapterStream, LyreBird or ComfyUI GPU work).
   - VoxPop never restarts WSL itself (rule 9). A wedged GPU waits for you.
9. **Non-commercial Lab scorers: allowed, lab-only.** SQUIM-MOS, NISQA and SpeechJudge run only in
   a clearly flagged lab-only mode, never in production QC. (Claude recommended permissive tools
   only; you chose this.)

**Still open.** Each has a default, and VoxPop builds to it until you answer. On 2026-12-08, while
you were away, Claude adopted every default below except item 15 (see Claude's choice there). All
of them stay open for your review.

*Needed in M0*
- **10. Milestone order.** Should your narration (M3) come before the remaining engines and Lab v1
  (M4)? It's a priority and the only route to Audible, and M0's spikes test every engine early.
  But model testing is a primary job too, and Lab v1 now comes fourth. *Default:* as planned, with
  the first book (M2), then your voice (M3), then every engine and Lab v1 (M4). *Or:* engines and
  Lab v1 before your voice; or your voice straight after M1, with its ACX packaging waiting for M2.
- **11. M0's GPU windows.** You expected one window, for the probes and the parity smoke test
  (item 8). M0 adds a second for the engine spikes (Chatterbox V3, Qwen3-TTS, VoxCPM2, ZONOS3), so
  a failure shows up in M0, not M4. The weights are on disk, so it costs only GPU time: a few
  hours, and ZONOS3 may need more. *Default:* two windows, the first for parity, the NQ probe and
  baselines, the second for the spikes. *Or:* the spikes at the start of M4; or one longer window.
- **12. The LyreBird patch: unload before handing over?** LyreBird keeps its model loaded for 10
  minutes, or indefinitely in performance mode, and starting beside a loaded model is unproven
  here. Item 6 approved sharing the lease, not changing when LyreBird unloads. *Default:* share
  the lease only, as approved; VoxPop treats LyreBird's loaded model like any other app's (item
  13). *Or:* the patch also unloads LyreBird's idle model before it hands the lease to a waiting
  VoxPop. That's safer, but LyreBird then reloads on next use (62–112 s measured).
- **13. Another app's models on the card.** ChapterStream stays untouched, and its Chatterbox pool
  can idle all day at about 5 GB per instance, so always waiting could block VoxPop for hours.
  Starting beside it is unproven. *Default:* wait and say who is on the card, with a one-click
  "proceed while <app> is loaded (unproven)", remembered per app and recorded in every incident
  note (§6 Rule 4). *Or:* always wait until the card is clear; or always proceed, with a warning.
- **14. Loaded together, generating one at a time.** You agreed on 2026-12-04 that several models
  can stay loaded when there's room; VoxPop allows it per pair of engines once a residency probe
  passes (§6 Rule 2). Two processes generating at the same moment is what crashed both on 28 Nov,
  so loaded engines take turns. *Default:* confirm this; concurrent generation comes only after its
  own probe and your explicit switch. *Or:* also run a concurrency probe now.
- **15. Chatterbox parity: English only?** Serially narrates with the English model. Under
  chatterbox-tts 0.1.7, Multilingual V2 truncates real speech, and ChapterStream moved its one V2
  voice back to English for that reason (§7). *Default:* parity is English `t3_cfg` only; V2 is
  dropped, and multilingual work goes to V3. *Claude's choice (2026-12-08, for your review):*
  narration stays English `t3_cfg` only, but V2 is kept on the parity engine as an experimental,
  Lab-only voice, because you asked for "Chatterbox v2 (as in Serially)" and its weights are
  already on disk. *Or:* keep V2 on the parity engine, labelled
  experimental, Lab only and not for narration.
- **16. What VoxPop doesn't carry over.** You asked for "all of that" from ChapterStream and
  Serially. The port ledger accounts for every audited module, and §16 lists the only items not
  ported as they were. *Default:* sign off as listed. *Or:* name what you want back, such as Read
  Aloud as a pre-render read-through, or the breath gate on by default.
- **17. Ask PublishDrive.** Apple Books, Storytel and libraries take audio only through a
  distributor, and none has yet confirmed it takes audio from self-hosted models. PublishDrive
  publishes AI-narration rules for those stores, and VoxPop can't contact it for you. *Default:*
  you ask PublishDrive in writing now; those three profiles wait for its answer, and the others go
  ahead. *Or:* also ask Author's Republic; or leave those three channels out for AI-voiced books
  for now.

*Needed in M1*
- **18. NQ calibration targets.** M1c calibrates NQ on about 300 segments you label, against
  targets set before labelling so the bar can't move afterwards (§15). *Default:* at least 95%
  recall and at most 20% false flags, for the defects NQ is built to catch. *Or:* stricter recall
  (say 98%), with more false flags to review; or your own numbers.
- **19. Proof-listening before approval.** Whisper checks words, not performance: misplaced stress,
  the wrong character voice and bad joins all pass NQ. A QC listen takes about 1.2× runtime,
  roughly 12 hours for a 10-hour book. *Default:* required (§9.7): a full play-through (at least
  98% heard, at up to 1.25×), or an explicit waiver printed on the QA report as "not
  proof-listened". *Or:* optional, with listening coverage shown per chapter; or required only for
  books going to retail.
- **20. Default narrator engine.** *Default:* Chatterbox parity, Serially's engine and the proven
  baseline, changed only by you, typically after the benchmark (§7). *Or:* no default; you choose
  the engine in each new project.

*Needed in M2*
- **5. Cloud accounts.** Your ElevenLabs plan tier (44.1 kHz PCM needs Pro), whether to reuse the
  existing Google Cloud TTS key, and budget caps per project. Needed before the first real paid
  call: M2's script prep, or M4b's cloud engines. *Default:* every paid service (ElevenLabs,
  Google, Claude, GPT) stays mocked, and no real paid call is made, until you answer.
  - **Paid runs in the Booth and Lab.** A confirmation for every Booth line breaks the
    perform-and-listen loop, and Booth and Lab runs belong to no project budget. *Default:* every
    paid run asks until you set a threshold. *Recommended:* the estimate on the button, a
    confirmation only above your threshold (say $1) or for chapter- and book-scale runs, and a
    monthly studio budget for the Booth and Lab (rule 7). *Or:* confirm every paid run; or no
    cloud voices in the Booth.
- **21. Channel scope.** Does "all of them" include Storytel and library platforms (through a
  distributor), and INaudio for books you narrate? They weren't among the channels you named.
  INaudio takes no AI-voiced VoxPop book, but it's the main wide route for human narration. Each
  is a delivery profile to build and test. *Default:* include all three. *Or:* Storytel and
  libraries but not INaudio; or only the channels you named.

*Needed later*
- **22. Default podcast loudness** (M7). *Default:* Apple's −16 LUFS ±1, true peak ≤ −1 dBTP,
  with "Streaming/YouTube (Serially parity)" at −14 LUFS / −1.5 dBTP as a preset (§12). *Or:*
  Serially's −14 as the default; or choose per show.
- **23. Line lists** (M7). LyreBird's core workflow is a list of lines rendered as a batch of
  takes, with the best starred and saved as a named file per line. VoxPop has nothing like it for
  game lines, prompts or e-learning. *Default:* a "Line list" project kind in M7. *Or:* add it
  early, beside M1's first chapter (it's cheap); or not in v1.
- **24. A file-only hand-off to ChapterStream** (after v1). A package you import into ChapterStream
  by hand: the chapter MP3 at its 44.1 kHz/192 kbps spec, anchors aligned to its display text, and
  the text hash. Neither your asks nor the brief require it, and item 7 already plans engine
  access. *Default:* not built. *Or:* yes, after v1; or yes, in v1 alongside delivery.
