# VoxPop — Product Plan

A standalone desktop voice studio for the local RTX 5090. Its two main jobs are making
**professional audiobooks** and **testing new TTS models**.
- **Audiobooks:** import a manuscript, cast a narrator and any character voices, and render with
  local models or cloud voices. Whisper checks every line; failures are fixed or picked up. Then
  master to retail spec and deliver.
- **Model testing:** put any model or voice through the same passages and compare them blind on
  measured accuracy, naturalness, speed and reliability.
- **Your own voice:** record or upload it, clean it up, and use it as narration, pickups or a
  cloned voice.

The look is sleek and quiet, like a real studio. You direct performances: cast, take, circle,
pick up, master.

- Status: **draft v0.2, 2026-12-04**. Decisions waiting on you are in §19.
- Technical contract: `SPEC.md`, written in Milestone 0.
- Evidence: `docs/research/2026-12-04-*.md`:
  - ChapterStream/Serially audits (narration/NQ, Soundbooth/post);
  - target-model verification;
  - cloud TTS and enhancement;
  - distribution policy;
  - production spec;
  - TTS evaluation;
  - open-model landscape;
  - LyreBird reuse map.
- Source brief: *ChapterStream — Local narration upgrade, implementation brief* (29 Nov 2026). It
  was written for ChapterStream; by your direction its model work is delivered in VoxPop instead.
  See §16.

---

## 1. What VoxPop is for

| Priority | Job | What "done" looks like |
|---|---|---|
| Primary | Professional audiobooks | Manuscript in → retail-ready, NQ-checked chapter files and an M4B out, with every line accounted for and every second's provenance recorded |
| Primary | Testing new TTS models | Same passages through any engine or voice; blind, loudness-matched listening plus measured accuracy, naturalness, voice match, speed, VRAM and long-form reliability; results kept and comparable across versions |
| Secondary | Scripts, podcasts, multi-voice drama | Speaker-labelled scripts cast to voices, mixed with beds and effects, mastered for podcast loudness |
| Secondary | Your own voice | Record or upload; improvement passes; use as narration, pickups or a cloned voice |

**The rule that shapes delivery.** Audible/ACX accepts **human narration only**, and has done since
at least 2021; its only AI routes are Amazon's own. Voices by INaudio (formerly Findaway) takes AI
narration only as *unmodified* packages from Google Play Books, ElevenLabs or Spoken Press.

So an AI-voiced VoxPop book goes to:
- Google Play Books;
- Kobo;
- Spotify (for Authors; Spotify only);
- Apple Books, through a partner and labelled;
- Storytel, through a distributor;
- library platforms;
- direct sales.

A book for Audible must be narrated by you. VoxPop's recording, clean-up and pickup tools (§11)
are built for that path too. Details are in §9.10.

**Not in v1:**
- Writing content. Claude/GPT help *prepare* text for speech; they never write the book.
- Uploading to retailers. VoxPop builds the delivery package and you upload it.
- Video.
- Music or SFX generation. LyreBird does that, and VoxPop imports its files.
- Accounts, hosting, multiple users.

## 2. Ground rules

1. **Standalone.** VoxPop copies what it needs from ChapterStream/Serially and LyreBird and never
   imports, calls, starts or stops them. ChapterStream stays untouched. One-off imports of your
   existing voices are read-only and happen only when you click.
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
   - Titles get a *narration record* that drives credits, AI labels and export rules.
7. **Paid calls only on purpose.**
   - Applies to ElevenLabs, Google, Claude and GPT. Each run shows an estimated cost first and
     counts against a per-project budget.
   - Retries on paid engines are capped, and deterministic engines are never auto-retried.
   - During development, no real paid call is made without your approval.
8. **Official sources, pinned, reviewed.**
   - Models and code come only from official repos, pinned to a revision.
   - Install scripts and any remote code are read before they run.
   - Weights are downloaded once into a configurable cache.
9. **Be a good GPU citizen** (§6). Never kill a process VoxPop didn't start, and never run
   `wsl --shutdown`.
10. **Honest capabilities.** Every engine declares what it supports. A control the model ignores is
    hidden or disabled, never faked.
11. **Preview == export.** What you hear is what the default delivery preset produces.
12. **Tests never load real models.** They use the fake workers, as LyreBird's do.

## 3. Defaults

| Topic | Default | Status |
|---|---|---|
| Product shape | Standalone app in its own repo, `c:\repos\VoxPop` | Agreed 2026-12-04 |
| Users | Single user, this machine only | Agreed 2026-12-04 |
| Primary uses | Audiobooks and model testing; scripts/podcasts secondary | Agreed 2026-12-04 |
| Engines | ZONOS3-Mini, VoxCPM2, Qwen3-TTS 1.7B, Chatterbox Multilingual V3, Chatterbox as in Serially, Google TTS, ElevenLabs | Agreed 2026-12-04 |
| Several models at once | Yes, loaded together when VRAM and RAM allow. GPU *work* stays one action at a time until proven otherwise (§6) | Agreed 2026-12-04 (the work-serialising detail is proposed) |
| Claude and GPT | Allowed where they help (§14) | Agreed 2026-12-04 |
| Runtime | LyreBird's skeleton: C# tray launcher → WSL2 engine → per-engine GPU hosts → Chrome app window | Proposed. **The brief requires your approval to use WSL2** (§19) |
| Ports | Engine 8680, falling back through 8681–8685; engine-owned model servers 8686–8689; dev 8690; tests 8691–8694. Never 8000, 3000/3001, 8010, 8188, 8642–8669 (LyreBird) or 8765–8799. All were checked free on 2026-12-04 | Proposed |
| App home (WSL ext4) | `~/.local/share/voxpop/{db,envs,models,work,logs,tmp}`; GPU lease in `~/.local/state/gpu-lease/` | Proposed |
| Library (Windows) | `C:\Users\<you>\Music\VoxPop\{Projects,Voices,Recordings,Lab,Exports,Backups}` | Proposed (§19) |
| Launcher/profile | `%LOCALAPPDATA%\VoxPop\{logs,chrome-profile}`; Chrome, never Edge | Proposed |
| Model weights | VoxPop's own cache, `VOXPOP_MODELS` = `~/.local/share/voxpop/models`. Weights already on this machine (Chatterbox, faster-whisper) are copied once, never re-downloaded. Shared caches are read-only | Proposed |
| Look | Sleek dark studio, not LyreBird's pixel art (§4) | Proposed |

## 4. The experience

### 4.1 Feel
You're the director in a quiet studio. VoxPop uses the vocabulary of a real session:
- Cast a voice for each role.
- Slate a line and record **takes**.
- **Circle** the best take.
- Do **pickups** on the lines that failed.
- Lay **room tone**, **master** the chapter, and **deliver**.

The app should feel calm, fast and in control, never like filling in forms.

**Visual language**
- Near-black graphite surfaces, crisp off-white type, and one warm accent: an amber "tally light"
  that glows while recording or rendering.
- A cool teal for playback; green and red only for pass/fail.
- Big, honest waveforms and small VU meters. Generous spacing and subtle motion.
- Inter for UI type and JetBrains Mono for timecodes. Both are SIL OFL and vendored.
- The icon is a round pop filter in front of a microphone capsule. It and everything else are
  drawn in code, so you never supply art.

### 4.2 Rooms (five, plus a settings drawer)

| Room | What you do there |
|---|---|
| **Booth** (home) | Type or paste a line, pick a voice, press Perform. Takes stack up as waveform cards with NQ badges; play, compare, circle or export. Hit Record to read it yourself. Quick speed, pitch and filter controls. |
| **Projects** | Books and scripts. A left rail walks through **Manuscript → Cast → Render → Review → Master → Deliver**. Review is proof-listening: text follows the audio, flagged lines are highlighted, keyboard triage, one-key pickups. Deliver shows where this book may go, based on its narration record. |
| **Cast** | The voice library: engine presets, cloned voices, designed voices and cloud voices. Create a voice by recording (guided script), uploading or describing it. Every voice has a preview line, tags, an engine, and a rights and consent record. |
| **Lab** | Model testing. Shoot-outs on the same passages; blind, loudness-matched listening; ratings; measured metrics; benchmark suites and history. |
| **Library** | Everything rendered or recorded, searchable by text, voice, engine, project, score or rating. |

- **Settings drawer:** engines (install and health status, licence class), keys, budgets, GPU
  policy, paths and defaults.
- **Status strip, always visible:**
  - GPU: VRAM per loaded model, who holds the lease, and any foreign activity on the card.
  - The render queue, the NQ worker and a spend meter.

### 4.3 Simplicity rules
- One obvious primary action per screen.
- Defaults that work with no tuning. Engine settings sit behind an "Engine room" disclosure, and
  only controls the engine really honours appear.
- Review is keyboard-first:
  - J/K: next/previous flagged line
  - Space: play
  - R: re-render
  - E: edit the performance text
  - C: circle take
  - P: record a pickup
  - 1–5: rate
- Status is always visible and every long job can be cancelled, so nothing blocks silently.

```
┌ VoxPop ─ Projects ▸ "The Long Quiet" ▸ Review ─────────────────────── ● GPU 14.2/32 GB ┐
│ Manuscript  Cast  Render  [Review]  Master  Deliver                     Queue 312/1840 │
├──────────────────────────────────────────────────────────────────────────────────────┤
│ Ch 7 · The Ferry          ▁▂▅▇▆▃▂▁▂▅▇▇▅▃▁▁▂▃▅▆▅▃▂▁  02:14 / 21:48    NQ ■■■■■■□■■■   │
│  "You'll miss the last boat," said Ada, not looking up.            ✓ 9.4  take 2 ◎   │
│  The ferryman shrugged, coiling rope with the patience of …        ⚠ 6.1  3 takes     │
│     heard: "…with the patients of…"   [R] re-render  [P] pickup  [E] edit  [C] circle │
│  Night came in off the estuary like a slow tide of ink.            ✓ 9.8              │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

## 5. Architecture

### 5.1 Processes

```
Desktop icon -> VoxPop.exe (C# tray, Job Object KILL_ON_JOB_CLOSE, stdin lifeline)
   -> wsl.exe -> engine/run-engine.sh -> python -m voxpop_engine   (FastAPI, 127.0.0.1:8680; never imports torch)
        -> GPU hosts, started on demand, one pinned environment each, all under the GPU lease (§6):
             chatterbox     Serially parity: chatterbox-tts 0.1.7 + ChapterStream's server patches (English, Multilingual V2)
             chatterbox-v3  Chatterbox Multilingual V3 from a pinned GitHub commit
             qwen3tts       Qwen3-TTS 12Hz 1.7B: Base | CustomVoice | VoiceDesign (one variant loaded by default)
             voxcpm2        VoxCPM2
             zonos3         supervises Zyphra's CUDA server on 127.0.0.1:8686 (fallback: its ggml-CUDA server)
             (each TTS host can also carry faster-whisper for NQ: Tier 1, §6)
             lab            scorers (ECAPA, UTMOS, Audiobox Aesthetics, TTSDS2, Parakeet), run as separate stages
             enhance        MossFormer2 SE/SR, RoFormer (audio-separator), Demucs
        -> CPU helpers: ffmpeg 8, DeepFilterNet3 (Rust binary), Silero VAD, optionally CPU Whisper
        -> cloud adapters (no GPU): ElevenLabs, Google Cloud TTS, Claude, GPT
   -> chrome.exe --app=http://127.0.0.1:8680/#k=<nonce>   (own profile)
```

### 5.2 What comes from LyreBird
VoxPop starts as a renamed copy of LyreBird's skeleton. The reuse map is in
`docs/research/2026-12-04-lyrebird-reuse.md`.

**About 58% of the engine, 54% of its tests, 92% of the launcher and 36% of the UI carry over:**
- the tray launcher with its Job Object and stdin lifeline;
- launcher secret → nonce → cookie auth;
- the stale-process sweep matched on VoxPop's own paths;
- SQLite in WAL mode with forward migrations and daily backups;
- the event bus;
- the JSON-lines worker protocol with fake mode, PDEATHSIG and OOM-vs-fatal codes;
- `ParamSpec` schema-driven settings;
- ffmpeg/loudnorm export code and audio QC;
- "one environment per backend, never a resolving `pip install`";
- the test harness.

**Five LyreBird assumptions break at book scale, and each changes:**
1. **Data model.** Job → take becomes **project → chapter → block → segment → take**, with
   thousands of segments per book and recipes stored once, not copied onto every take.
2. **Scheduler.** LyreBird runs one job at a time, the GPU waits while each take is saved, sizing
   is by requested duration, and the only retry is after a crash. VoxPop's scheduler is
   segment-level:
   - grouped by engine and voice;
   - persistent and resumable;
   - NQ-aware retries;
   - saving off the GPU's critical path.
3. **Events.** LyreBird rebuilds the whole queue on every queue event. VoxPop sends incremental,
   throttled events and the UI keeps per-chapter aggregates.
4. **GPU safety.** LyreBird's one-process rule only holds inside one app; VoxPop adds a
   machine-wide lease (§6).
5. **Storage and preview.** LyreBird writes a float32 WAV and a JSON sidecar per take. VoxPop
   stores FLAC takes and keeps recipes in the database, with a manifest per chapter. Loudness for
   previews is computed per chapter.

### 5.3 Storage
- **Working set on WSL ext4** (`~/.local/share/voxpop/work/`): segment takes as FLAC at the
  engine's native rate, NQ word rows and transcripts. Thousands of small files stay off `/mnt/c`.
- **On Windows in the library:** chapter masters (FLAC 44.1 kHz/24-bit mono), deliverables,
  recordings and exported voices. Each has a sidecar recipe: engine, model revision, voice,
  settings, seed, NQ, narration record and licence.
- **Database:** `~/.local/share/voxpop/db/voxpop.db`, backed up daily to `Library\Backups` with 14
  copies kept.
- **Retention:** keep the circled take plus the last 2 rejected takes per segment. Older rejects
  are purged once a chapter is approved. Masters are never purged automatically.
- **Size:** a 90k-word book is about 1,500–2,500 segments and a few GB of working takes. There is
  718 GB free in WSL.

### 5.4 Measured machine baseline (2026-12-04)
- **OS:** Windows 11 Home 26200, with WSL2 Ubuntu 26.04 LTS.
- **GPU:** RTX 5090, 32,607 MiB, driver 610.62.
- **CPU and memory:** Intel Core Ultra 7 265KF (20 cores); 32 GB RAM, of which WSL sees 27 GB.
- **CUDA toolkits in WSL:** 12.8 and 13.3 already at `/usr/local`, so ZONOS3 needs no system
  change.
- **Software:** ffmpeg 8.0.1 in WSL.
- **Disk free:** 718 GB on the WSL disk and 562 GB on C:.
- **Already on disk:**
  - Chatterbox weights in the WSL HF cache: English + Multilingual V2, snapshot `5bb1f6ee…`.
  - faster-whisper large-v3 and large-v3-turbo in the Windows HF cache.
  - Orpheus GGUFs in WSL.
- **Windows GPU logs:** no display-driver reset (TDR, event 4101) since June 2026. The only GPU
  live-kernel dump on disk is `WATCHDOG-20260618-2004.dmp`, from 18 June. The `LiveKernelEvent`
  entries every ~4 hours are Windows re-sending that old report.

## 6. GPU and memory policy

**Evidence on this machine**
- **28 Nov 2026 (LyreBird):** starting a second CUDA process while another was generating crashed
  both ("CUDA error: unknown error") with about 18 GB free. A single process has also failed once,
  right after a load.
- **ChapterStream:** it runs Whisper (Windows) alongside Chatterbox (WSL), records the same error,
  and failed again at 31.8/32 GB. Its two-instance Chatterbox pool does generate concurrently in
  daily use, so concurrency is risky, not impossible.
- **The November crashes left no trace in Windows' logs** (§5.4), so they weren't Windows driver
  resets. The fault is inside WSL's GPU paravirtualisation, which means VoxPop must capture
  evidence on the Linux side.
- **Inside WSL, `nvidia-smi` can't list processes or report utilisation.** Device-wide memory
  still works. The Windows `nvidia-smi.exe` can be queried through WSL interop.
- **You've approved several models loaded at once when there's room.**

**Rule 1: one GPU-heavy action at a time, machine-wide.**
- *GPU-heavy* means: creating a CUDA context, loading or warming a model, generating, GPU
  transcription or enhancement, `empty_cache`, or tearing a context down.
- **Inside VoxPop,** a `GpuArbiter` dispatches at most one GPU-heavy command at a time, in
  priority order.
- **Across apps,** the worker process itself holds an exclusive `flock` on
  `~/.local/state/gpu-lease/nvidia0.lock` around each GPU-heavy section.
  - The lock file lives on ext4, never `/mnt/c`, and isn't inherited by child processes.
  - A JSON note beside it records who holds it, why and since when.
  - The kernel releases the lock only when the holder has really gone, which is correct even for a
    process stuck in the driver.
- **Idle workers hold no CUDA context.**
  - `PYTORCH_NVML_BASED_CUDA_CHECK=1` is set.
  - A test asserts `torch.cuda.is_initialized()` stays false until the first leased command.
  - Libraries that start CUDA on import are imported only inside `load`.

**Rule 2: residency tiers.**
- **Tier 1, the default (what's proven safe here).**
  - One GPU host process alive at a time. It can hold several models that share an environment.
  - NQ never needs a second GPU process. Either Whisper runs in the same process as the TTS model
    (faster-whisper with CTranslate2 ≥ 4.9.1, which adds Blackwell targets, installed in each
    engine's environment), or it runs on the CPU (large-v3 int8 on the 20 cores, no CUDA).
  - Milestone 0 measures both; accuracy decides.
- **Tier 2, opt-in after a probe passes.**
  - Several host processes resident at once (the narrator's engine, a character's engine, the NQ
    host), with execution still serialised by Rule 1.
  - This is the "several models at once" you approved. It saves the 1–2 minute reload when a
    chapter alternates engines.
  - **The probe** (`tools/gpu_residency_probe.py`) runs only with your go-ahead and nothing else on
    the card. It tests:
    - (a) two resident processes strictly alternating short generations under the lease, 500
      times;
    - (b) one process creating its context and loading while the other sits resident and idle.
  - Tier 2 is enabled only if both pass cleanly on repeated runs.
- **Concurrent generation is not planned.** Two processes computing at the same moment is what
  crashed. If you ever want it, it needs its own probe and an explicit switch.

**Rule 3: budgets.**
- **VRAM per process** is measured inside each worker: `max_memory_reserved`, plus a measured
  per-context overhead, plus `mem_get_info` deltas taken alone for CTranslate2/ONNX.
- **Device total** comes from `nvidia-smi`, and **WSL RAM** from `/proc/meminfo` (27 GB).
- **Headroom:** at least 3 GB VRAM and 4 GB RAM always spare. The least recently used idle model
  unloads first.
- **Idle:** after 10 minutes a model unloads and its process exits.
- **ZONOS3's server** gets a reduced `--memory-ratio` (default 0.5 = 16 GB) and handles one
  request at a time.

**Rule 4: other apps.**
- **LyreBird** can share the lease with a small patch. That's your call.
- **ChapterStream** stays untouched, so it can't take part. Before VoxPop takes the lease after a
  quiet spell, it looks for foreign GPU activity:
  - Windows `nvidia-smi` utilisation and memory, via interop;
  - a read-only scan for configured process names (Chatterbox pool, Qwen LLM, ComfyUI).

  If the card is busy, VoxPop waits and says why. This lowers the risk but can't remove it.

**Rule 5: incidents.**
- Any fatal CUDA error counts as a **device incident**:
  1. Stop admitting GPU work.
  2. Stop every VoxPop GPU host, because the evidence is that all contexts die.
  3. Wait for VRAM to settle, then restart.
  4. Requeue in-flight segments as an infrastructure retry. This doesn't count against NQ retries.
- Three incidents in 10 minutes pause the GPU lane and notify you.
- Each incident note captures:
  - WSL `dmesg` (dxg lines);
  - Windows System and Application events around the time;
  - who held the lease and what was running.
- **Out of memory** is not an incident: free memory, unload idle models, retry once.
- A request is never hard-killed mid-generation. Per-engine timeouts are generous and logged.

**Rule 6: honesty.**
- No silent CPU fallback for TTS. CPU Whisper, if chosen, is a measured design choice shown in the
  status strip, not a fallback.
- Every load and segment logs device, load time, generation time, RTF, peak VRAM, RAM and errors.

## 7. Voice engines

Every engine runs in its own pinned environment and has:
- an install script, start/stop and a health check;
- a GPU smoke test: real CUDA execution, finite and non-empty audio;
- a capability manifest, a recorded model revision and a licence class
  (*production / conditional / evaluation-only*);
- the badge **"experimental"** until it passes the Milestone 5 pilot.

Evidence: `docs/research/2026-12-04-target-models-verification.md` and
`2026-12-04-cloud-tts-and-enhancement.md`.

| Engine | Source (pinned) | Licence class | Native | Clone | Design | Direction | Seed | Per-call limit | Main risk on this machine |
|---|---|---|---|---|---|---|---|---|---|
| **Chatterbox (Serially parity)** | chatterbox-tts 0.1.7: English `t3_cfg` + Multilingual V2 `t3_mtl23ls_v2`, with ChapterStream's server patches. Environment cloned from ChapterStream's working one (torch 2.12.1+cu130, `--no-deps`) | Production. MIT; Perth watermark on every output | 24 kHz | first 6–10 s of the reference | — | exaggeration; cfg_weight (pace, accent) | via torch | ~40 s (1,000 tokens), so 350-char pieces | Upstream retired Aug 2026; the package's own pins (torch 2.6.0) fail on sm_120, so the environment is frozen |
| **Chatterbox Multilingual V3** | GitHub master at a pinned commit (`t3_model="v3"`); separate environment, as the brief asks | Production. MIT; watermark | 24 kHz | 6–10 s | — | as above | via torch | ~40 s | Not on PyPI; needs the torch-first / `--no-deps` fix (upstream PR #565). V3's Nordic regressions don't affect English |
| **Qwen3-TTS 1.7B** | `Qwen/Qwen3-TTS-12Hz-1.7B-{Base,CustomVoice,VoiceDesign}` + `Tokenizer-12Hz`; `qwen-tts` 0.1.1; `transformers==4.57.3` | Production. Apache-2.0 | 24 kHz | Base: 3 s + an *accurate* transcript (cloning degrades sharply if it's wrong) | VoiceDesign (text) | CustomVoice/VoiceDesign instructions | best effort | ~164 s | Stock inference slow on a 5090. Speeds up over long cloned text unless `non_streaming_mode=True`. Long-form WER degrades badly (0.6B: 5.4% → 35.2% beyond 1,500 words), so segment it |
| **VoxCPM2** | `openbmb/VoxCPM2`; `voxcpm` 2.0.3; Python 3.12 | Production. Apache-2.0 | 48 kHz | 5–30 s, transcript optional | `(description)Text` | style text in controllable clone | yes | chunk long text | Degrades on long inputs; design and style can need 1–3 tries |
| **ZONOS3-Mini** | `Zyphra/ZONOS3-Mini` (code MIT) via Zyphra's CUDA server; fallback the ggml-CUDA server | Production for clones and embeddings. Apache-2.0 weights. Preset voices are evaluation-only until their consent question (upstream #9) is answered. espeak-ng (GPL) runs only in its own process | 44.1 kHz | ≤60 s clip, or a saved 192-d embedding | sliders and steering (age, gender, accent, texture) | emotion and style steering per word span; speaking rate | yes | ~10 min | CUDA server only tested on H100. On sm_120 it would pick "Hopper-only" kernels (override `FLA_TILELANG=0 ZONOS3_USE_TRAINING_SONIC_EXPERTS=0`). FA3 attention is unverified, and the LACI guard needs it. First start JIT-compiles for minutes |
| **ElevenLabs** | API: `eleven_v4` (long-form default), `eleven_multilingual_v2` (Serially parity, "most stable long-form"), `eleven_flash_v2_5` (drafts) | Production (paid: v4 $0.08/1k chars ≈ $4.40 per finished hour) | PCM 44.1/48 kHz (44.1 PCM needs the Pro tier) | Instant/Professional | text-to-voice design | audio tags (v4) | `seed` | 100k chars (v4) | Cost; request stitching (`previous/next_request_ids`) is needed for long-form continuity. Its own LPF route to INaudio doesn't apply to VoxPop-edited audio |
| **Google Cloud TTS** | Chirp 3 HD (30 en-GB voices); Gemini-TTS (en-GB Preview); Neural2/Studio/WaveNet (SSML) | Production (paid: Chirp 3 HD $30/1M chars, 1M free per month) | native rate, LINEAR16 | Instant Custom Voice (paid) | Gemini style prompt | Chirp markup pauses; SSML on legacy families; custom IPA | deterministic | 5,000 bytes | Deterministic, so never auto-retried. About 500-character pieces sound natural |

**Notes**
- **"Chatterbox v2 as in Serially"** is today's ChapterStream setup:
  - chatterbox-tts 0.1.7 with the English model, plus the Multilingual **V2** checkpoint loaded on
    first use;
  - a hand-fixed environment on torch 2.12.1+cu130.

  VoxPop clones that environment and ports the server patches:
  - a cap on runaway token generation;
  - unused attention output switched off;
  - the `cfg_weight=0` crash guard;
  - a per-voice conditioning cache;
  - the watermarker on CUDA.

  It is the *parity baseline*: same text, voice and seed should sound like Serially.
- **Qwen3-TTS:** only one variant is loaded at a time by default, as the brief asks. "Design then
  lock" (§8) uses VoiceDesign once, then Base for consistent narration.
- **ZONOS3's persistent speaker embeddings** are the strongest narrator-consistency feature of the
  set, and voices store them.
- **Adding an engine is a kit.** It needs a worker adapter (load / synthesize / capabilities), a
  `ParamSpec` schema, `setup-engine.sh <name>`, a pinned lock file, a smoke test and a licence
  record. Target: a new open model in the Lab within a day.
- **Browser "Read Aloud"** was a TrashFire feature, not ChapterStream's. It's an optional free
  read-through of the text before rendering (Chrome `speechSynthesis`, pieces of at most 180
  characters).

## 8. Cast: voices

- **A voice** is an engine, a source and settings. Sources:
  - an engine preset;
  - a clone, from reference clips (with a transcript where the engine needs one, checked by
    Whisper) or a ZONOS3 embedding;
  - a design, from a text description or sliders;
  - a cloud voice: an ElevenLabs voice ID or a Google voice name.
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
- **Narrator drift** is tracked per chapter as windowed speaker similarity to the reference (§13).
- **Rights record per voice.** It holds the source and its label type for retail metadata:
  - *your own*, or a *licensed person*: an "Authorized Voice Replica" when cloned, with consent
    evidence (whose voice, signed consent, scope);
  - *engine preset* or *designed*: an "AI Voice";
  - *cloud*.

  It also records the commercial-use flag and any watermark. A clone without recorded consent is
  marked, and can't be used in a delivery profile.
- **Importing your Serially voices.** The 25 composite reference WAVs in
  `ChapterStream\tools\chatterbox_server\voices\` are named by Supabase IDs; their names and
  settings live in Supabase. How to bring them over is a question for you (§19).

## 9. Audiobook production

### 9.1 Manuscript
- **Import:**
  - TXT, MD, DOCX, DOC, RTF, ODT and PDF via ChapterStream's deterministic `document_text` and
    `book_import/parse` (ported);
  - EPUB (new).
- **Chapter detection and front/back matter.** Convention: skip the title page, contents and
  copyright page; read the dedication, epigraphs and author's note. Every section header is read
  aloud. Each item can be set to *narrate* or *skip*.
- **Versioning:** the manuscript is versioned. A text edit creates a revision and marks only the
  affected segments stale. Audio records the hash of the text it was made from.

### 9.2 Performance layer (text → what is spoken)
- **Spoken-form normalisation,** ported from `preprocess_text` with the audit's fixes (§18):
  - numbers, dates, clock times, £/currency, abbreviations, acronyms;
  - semicolons become full stops;
  - `---` markers are never spoken;
  - doubled terminators are removed;
  - curly quotes are really normalised.
- **Lexicon:**
  - per book and global;
  - ordinary-English respellings;
  - optional IPA for engines that take it (Google custom pronunciations);
  - per-engine overrides;
  - applied by deterministic regex that matches keys containing punctuation;
  - word preview in a carrier sentence;
  - a Claude/GPT scan that *suggests* entries for names and foreign words for you to accept.
- **Heteronyms** (read/lead/wound/tear/bow/row/minute/bass): an optional LLM pass writing only to
  the performance layer.
- **Direction:** per-line emotion and style notes, rendered only for engines that honour them
  (Qwen instructions, VoxCPM2 style text, ZONOS3 steering, ElevenLabs v4 tags).

### 9.3 Casting and dialogue
- **Modes:** single narrator (the default); narrator plus character voices for dialogue (duet,
  dual or full cast).
- **Attribution:** deterministic first (`dialogue_attribution.py` and its tests, ported). Claude or
  GPT attributes the leftovers, and you review in a speaker-colour view. Character voices persist
  per project.
- **Lessons applied:**
  - never put two speakers in one engine call, because register bleeds between them;
  - strip labels and leading names before synthesis.
  (ChapterStream's chapter multi-voice is broken today; VoxPop builds on its working podcast path.)

### 9.4 Segmentation
- **Default:** sentence-packed segments up to each engine's safe length (Chatterbox 350
  characters, Google about 500, Qwen and VoxCPM2 bounded per measurement). A sentence is split
  only when over the limit, and then at clause punctuation. Quote, paragraph, scene and chapter
  boundaries are always respected. This matches the brief's "keep sentence-level segmentation
  initially".
- **Opt-in long context per engine** (paragraph / natural units): ZONOS3 (up to about 10 minutes
  per call), VoxCPM2 with chunking, ElevenLabs v4 with request stitching.
  - Bounded length.
  - Timing is aligned back to the original text from Whisper word times, or ElevenLabs' character
    alignment.
  - The default never changes globally.

### 9.5 Render queue
- **Persistent and resumable.** A restart comes back paused, with nothing lost or duplicated.
- **Grouped** by engine and voice; Lab previews jump the queue.
- **Controls:** pause, resume, cancel at a segment boundary, and ETA from learned speed.
- **Backpressure:** the queue admits work only as fast as the GPU lease and the NQ stage can take
  it.
- **The 15-minute checkpoint.** Before a whole book is rendered, VoxPop renders, masters and asks
  you to approve the first 15 minutes, mirroring ACX's rights-holder checkpoint. Voice, pace and
  lexicon problems are caught before hours of rendering.
- **Retries per segment.** Variation goes in this order:
  1. a new seed (the same seed repeats the same failure);
  2. a small change to a setting;
  3. a split at clause punctuation.

  A different voice or engine is *offered*, never switched automatically.
- **Limits:**
  - local engines: 3 attempts;
  - ElevenLabs: 1 by default, shown in the cost estimate;
  - Google: 0. It's deterministic, so a flagged line goes back to you for a text or markup fix.

### 9.6 Narration Quality (NQ) gate
Every take goes through NQ (§10). Failing segments are retried within the limits, and the **best**
attempt is circled. A segment that still fails is flagged for review and never ships silently.

### 9.7 Review and pickups (proof-listening)
VoxPop follows the Audible Studios two-pass method, with Whisper as the first proof-listener.
- **Edit pass:** noises, breaths, pacing, joins.
- **QC pass:** word accuracy, pronunciation, consistent names and accents.
- **QC sheet:** each issue is noted as chapter, mm:ss and a text snippet.
- **Chapter player:**
  - text follows the audio, word by word, from anchors;
  - an NQ heat strip, a "flagged only" filter and the "why?" panel (heard vs expected, scores,
    gaps, pitch);
  - A/B between takes;
  - keyboard triage (§4.3).
- **Pickups:**
  - Re-render the whole **sentence span** around the error, including the sentence before and
    after, so the patch is seamless.
  - Crossfade at sentence boundaries. Pauses are filled consistently (§9.8).
  - Patch via an edit list, then re-run QC on the patched audio.
  - Or **record it yourself** in the Booth (teleprompter, same processing chain).
- **Approval:** a chapter can be approved only with no unresolved flags. You can explicitly accept
  a flagged line with a note.

### 9.8 Assembly and mastering
- **Pauses.** Starting heuristics, tuned by ear in the Lab. "Punctuation marks are clues, not
  orders", so not every comma gets a fixed pause.
  - comma/clause: 0.15–0.35 s, only where the phrasing needs it;
  - sentence: 0.5–0.8 s;
  - paragraph: 0.9–1.4 s;
  - scene break: 2–3 s;
  - after a chapter heading: 1.2–2 s.
- **Room tone and pause fill.**
  - Head 1.0–1.5 s and tail 2–3 s; never more than 5 s, which ACX checks automatically.
  - *Human narration:* fill with real room tone from your recordings.
  - *TTS narration:* fill with one consistent bed across the whole book (digital silence, or a
    constant very-low noise bed).
  - *Mixed TTS and human pickups:* matched beds.
  - The background never switches on and off, which failed ACX QA as gating. Every splice gets
    10 ms fades.
- **From ChapterStream:**
  - dead-air and noise-burst excision with its hard-learned thresholds;
  - the seam pass;
  - a spoken chapter heading in the narrator's voice.
- **Pace check:** words per minute per chapter, with chapters outside about 140–175 wpm flagged
  (heuristic). Runtime is estimated at ACX's ~9,300 words per finished hour (an estimate only).
- **Mastering chain** (ChapterStream's ACX chain, with the output rate pinned explicitly):
  1. high-pass at 80 Hz;
  2. adaptive denoise, only where measured (never on assembled TTS chapters);
  3. gentle compression;
  4. two-pass loudnorm;
  5. limiter at −3.5 dBFS (MP3 overshoot).
- **Targets:**
  - RMS about −20 dB, with whole-file *and* speech-only RMS both within −22 to −19 dB (inside
    ACX's −23 to −18);
  - sample peak ≤ −3.5 dBFS;
  - noise floor below −60 dB, measured as the RMS of the quietest 500 ms, as ACX Check does;
  - chapters within 1 dB RMS of each other;
  - LUFS reported too.
- **Pre-delivery QA** checks what ACX Audio Lab checks, *on the decoded deliverable*:
  - RMS, peak, noise floor;
  - bit rate and CBR, sample rate;
  - channels consistent, no duplicate files;
  - head/tail spacing;
  - length ≤ 119 min and size within limits.

  The result is a pass/fail report per file.
- **Optional for 24 kHz engines:** a bandwidth-extension pass (MossFormer2 SR / LavaSR). It's A/B
  tested in the Lab first, and recorded as a *generative* pass in the narration record.

### 9.9 Packaging
Masters are **FLAC 44.1 kHz/24-bit mono per chapter**. Every deliverable comes from them, encoded
once.

| Deliverable | Spec | Serves |
|---|---|---|
| Chapter MP3 set | 192 kbps CBR, 44.1 kHz, mono; one chapter per file (≤119 min); opening and closing credits as separate files (≤2 min each); retail sample 1–5 min (early narration, no credits/music/explicit content/spoilers; Spotify name `ISBN_sample.mp3`) | ACX (human narration only), Author's Republic, Spotify, Kobo (MP3 only, ≤200 MB per file), BookFunnel, Google Play |
| Apple single track | One track if the book is under 23 h; M4A (AAC) or FLAC; chapter metadata (start time HH:MM:SS.sss + title ≤255 bytes); delivered through an Apple preferred partner | Apple Books |
| Google Play package | `ISBN_XofY` files or one zip (LPF optional); lossless preferred | Google Play Books |
| **M4B** | AAC-LC 44.1 kHz mono 64–96 kbps (128k stereo for drama), faststart. Both QuickTime and Nero chapters written and verified. Tags: `©nam`/`©alb` title, `©ART`/`aART` author, `©wrt` + `©nrt` narrator, `desc`, `cprt`, `stik=2`, `covr` | Direct sales and your own listening |
| Cover master | 3000×3000 RGB | Every channel |
| Text–audio sync | WebVTT/SRT per chapter, and EPUB 3 Media Overlays (SMIL `par` per sentence, durations), from the same alignment | Read-along editions, transcripts |

**Credits generated for you:**
- **Opening:** "[Publisher] presents [Title], written by [Author], narrated by [Narrator]."
- **Closing:** "This has been [Title]… Copyright… The End."
- For AI narration, the same label that goes in the metadata is spoken, e.g. "narrated by Amir
  (AI Voice)".

### 9.10 Distribution rules (snapshot 2026-12-04; verify before publishing)

| Channel | AI-narrated VoxPop book? | What VoxPop generates |
|---|---|---|
| Audible / ACX | **No.** Human narration only; AI routes are Amazon's own (KDP Virtual Voice, Voice Replica beta, Audible's publisher programme) | Export **blocked** for titles with AI narration or generative voice passes. Allowed for your own narration with non-generative clean-up |
| Voices by INaudio | **No.** It takes AI narration only as an untouched LPF from Google Play Books, ElevenLabs or Spoken Press; clones of your own voice count too | Warning only |
| Google Play Books | Yes; narrator type "Synthesized voice" | Narrator-type field; package |
| Kobo | Yes; narrator "Synthesized Voice", plus a disclosure in the description | Narrator label and description line |
| Spotify for Authors | Yes, for Spotify only. Tick "digital voice narration"; the disclosure is added. Whether self-hosted models count as an accepted provider is unconfirmed | Checkbox note and description line |
| Apple Books | Yes, through a preferred partner; state AI narration in the title or narrator field and the description | Narrator field and description line |
| Storytel (via distributor) | Yes, labelled "(AI voice)" | Label |
| Libraries (OverDrive etc.) | Self-identify AI content | Flag |
| Direct (M4B, BookFunnel MP3) | Yes | Your own disclosure wording |

- **The narration record** for each title holds:
  - the narration type: *human* / *human with non-generative clean-up* / *AI voice* (model and
    voice) / *authorised voice replica* (whose voice, consent, scope);
  - which passes were generative, and what share of the running time they cover.

  From it VoxPop generates each store's label: ONIX list 19 codes 05–08 with role E07; Google's
  narrator type; Kobo's wording; Storytel's "(AI voice)"; Spotify's checkbox; Apple's narrator
  field and description.
- **Generative vs clean-up.** Denoise, EQ, de-ess and levelling are ordinary production. Voice
  conversion, re-synthesis ("rescue" models) and bandwidth extension *generate* signal, so VoxPop
  counts them as generative. It applies the APA/APG naming guidance: label whenever a synthetic
  voice replaces a human for all or part of the book. This classification is VoxPop's
  conservative reading; no store defines it.
- **Warnings:** KDP Select plus Virtual Voice locks a book's audio to Amazon during each 90-day
  term. Policies change, so every rule shows its source date in the Deliver step.

## 10. NQ in detail (ported, then upgraded)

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
- The runtime is faster-whisper with **CTranslate2 ≥ 4.9.1** (Blackwell targets). ChapterStream
  runs 4.8.0 on Windows, so verdicts are re-calibrated rather than assumed equal.

**Upgrades**
1. **A gate, not just a score.** ChapterStream only scores, and chapters ship the *last* attempt
   even when it's worse.
   - **Retry:** derailed, or score below 6. These are ChapterStream's own thresholds (its derail
     gate and its `auto_retry_low_score` minimum).
   - **Review:** scores of 6–8, uncertain results and pitch flags are listened to, not
     auto-retried.
   - **Pass:** everything else.
   - **Calibration:** all thresholds are checked in Milestone 1 against your listening verdicts,
     and never lowered just to let a model pass.
2. **Best-take selection.** Takes are ranked by not derailed, then score, then severe errors, then
   pitch, then whether the duration is plausible. A worse later attempt never replaces a better
   one.
3. **Every attempt is recorded.** Transcript, word rows, scores, failure reason, seed and settings
   are kept, along with which take was circled and why.
4. **Uncertain vs confirmed.**
   - A mismatch is *uncertain* when the word has low ASR probability, is a proper noun or lexicon
     word, or Whisper may have "repaired" a mispronunciation.
   - Uncertain mismatches get a second opinion:
     - **Parakeet-TDT-0.6B-v2** (CC BY 4.0) re-transcribes;
     - names and numbers are checked for an exact match;
     - CER is computed;
     - optionally, Claude/GPT adjudicates expected vs heard.
   - Only confirmed defects trigger retries.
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
   normaliser); first-pass yield; effective RTF including regenerations.
7. **Bugs fixed while porting:**
   - the book's own lexicon feeds alignment leniency (ChapterStream passes a fixed list);
   - `prefix_context` is passed so names opening a segment keep their leniency;
   - no leading-space joins in transcripts;
   - word rows are validated before they're written.
8. **Deterministic engines** (Google) go to review instead of retry.
9. **Tests.** ChapterStream has no tests for NQ, chunking or anchors. VoxPop writes them from day
   one, with fixtures built from real transcripts.

## 11. Your voice: recording and improvement (Booth)

- **Capture:**
  - uncompressed PCM via an AudioWorklet (48 kHz, 24-bit), not MediaRecorder WebM;
  - input picker, level meter with clip light, countdown;
  - a 10 s **room-tone** capture;
  - an "ON AIR" tally.
- **Teleprompter pickups:** the flagged span scrolls; you record; the take drops into the segment
  with the same processing (punch-in).
- **Upload:** WAV, FLAC, MP3, M4A or OGG, followed by analysis (RMS, peak, noise floor, clipping,
  SNR, effective bandwidth) and the clip gate.
- **Improvement passes.** Each pass is non-destructive and toggleable, with wet/dry and A/B. A pass
  runs only when measurement says it's needed. Processing is 48 kHz mono float and the raw take is
  always kept. Each pass is marked *clean-up* or *generative* for the narration record.
  1. Analyse (`astats` / `ebur128`).
  2. High-pass at 80 Hz. Always set `f`: ffmpeg's default is 3000 Hz.
  3. `adeclip` / gentle `adeclick` where measured.
  4. Bleed removal (Demucs or a RoFormer vocal model), only with music or FX under the voice.
  5. Denoise.
     - Default: the DeepFilterNet3 Rust binary on CPU, with attenuation limited to about
       12–20 dB so natural room tone survives. It needs no GPU, so it runs alongside rendering.
     - For heavy noise: MossFormer2 SE 48k.
  6. De-reverb with a less-aggressive RoFormer model, only for roomy takes.
  7. *Generative:* bandwidth extension (MossFormer2 SR / LavaSR), only for band-limited sources.
  8. *Generative, rescue only:* Sidon or UniPASE for damaged takes. They re-synthesise speech and
     can change words, so every output gets an automatic ASR word-diff against the script.
  9. De-ess.
  10. Level: two-pass loudnorm, then the ACX check.
- **Presets:**
  - *ACX narration*: clean-up passes only, so the title stays Audible-eligible;
  - *Clone reference*: clean, dry, 10–30 s, peak about −3 dB;
  - *Podcast*.
- **Where recordings go:** whole chapters (the path to Audible), pickups, or reference clips for
  cloning.

## 12. Post: speed, pitch, filters, mixing

- **Speed:** time-stretch with `atempo`, which keeps pitch. Native rate controls are preferred
  where the engine has one, e.g. Google `speaking_rate`.
- **Pitch:** `asetrate`/`atempo`. rubberband warbled in ChapterStream's tests and isn't used.
- **The 24 voice filters, ported:**
  - deep, bright, husky, warm, smoky, telephone, megaphone, underwater and others;
  - the hard-coded 24 kHz becomes a parameter;
  - gain is reduced before EQ boosts, echo delays stay at 28 ms or more, and there's no `vibrato`
    (it crashes libmp3lame).
- **Mixing** (scripts and podcasts):
  - beds and SFX from files, including LyreBird's library;
  - sidechain **ducking** (ChapterStream has none); fades;
  - podcast masters at −16 LUFS ±1 with true peak ≤ −1 dBFS (Apple's spec);
  - files joined with the ffmpeg concat filter only, because byte-joined or `-c copy` MP3s break
    seeking.
- **Scripts:**
  - ChapterStream's speaker-label format (`NAME:`, `(delivery note)`, `[CONFESSIONAL — NAME]`,
    `---` dividers, `[SCENE:]`/`[BEAT:]` stripped);
  - multi-voice casting;
  - ElevenLabs text-to-dialogue for multi-speaker cloud renders.

## 13. Lab: testing models

Evidence: `docs/research/2026-12-04-tts-evaluation.md`. The headline: automatic naturalness scores
are only good for triage, and long-form text is where models break, so whole chapters, several
seeds and your ears decide.

### 13.1 Pipeline
Every comparison follows the same steps:
1. **Manifest:** text, model and revision, precision, settings, seed list, and the reference clip
   with a verified transcript.
2. **Generate,** one model loaded.
3. **Unload.**
4. **Score,** each scorer in its own environment.
5. **Make listening copies:** loudness-matched, with blind IDs.
6. **Review** in the app.
7. **Report:** mean, worst-of-N and failure rate per category.

The stages run in sequence, which suits the GPU rules.

### 13.2 Metrics: the permissive default stack

| Area | Tool | Notes |
|---|---|---|
| Intelligibility | Whisper large-v3 with Whisper's EnglishTextNormalizer + jiwer (WER, CER, alignment ops), cross-checked by Parakeet-TDT-0.6B-v2 | Exact-match checks on names and numbers, because WER barely tracks quality among modern systems |
| Voice match | SpeechBrain ECAPA similarity (default) and windowed similarity (wSIM: 8 s windows, 4 s step) for drift, with WeSpeaker as a second opinion | The ceiling is the similarity between two of your own takes; a clone scoring above it is suspicious |
| Naturalness (triage only) | UTMOS (SpeechMOS) and Audiobox Aesthetics per sentence (mean and 5th percentile); TTSDS2 per system | Never compare across predictors; expressive narration can read as "degradation" |
| Prosody and pauses | PENN/pYIN pitch (median, spread, 5–95% range); WPM, articulation rate; Silero VAD plus aligned gaps by punctuation type | Baseline: a human British reading of the same text |
| Long-form drift | wSIM minimum, 5th percentile and slope across the chapter; loudness, pace, pitch and spectral-centroid drift | |
| Artefacts | Skips (deleted content words), repeats, invented audio, truncation, clipping, clicks (heuristic), stalls/rushing (duration z-score) | |
| Speed and memory | Warm-up first; `torch.cuda.synchronize()` timing; median and p90 RTF; `max_memory_reserved`; `mem_get_info` deltas for CTranslate2/ONNX; first-pass yield; effective RTF | |

Non-commercial evaluators (SQUIM-MOS, NISQA, SpeechJudge-GRM, the MMS_FA aligner) run only in a
flagged **lab-only** mode, and only if you agree (§19). Production QC uses permissive tools only.

### 13.3 Listening (one expert listener)
- **Loudness-matched** to −20 LUFS ±0.5 LU (true peak ≤ −3 dBTP), with identical silence padding,
  one pair of headphones at a fixed volume, and sessions of 20–30 minutes.
- **Blind A/B with CMOS:**
  - same text; random sides and order; names hidden;
  - a −3…+3 score plus a forced choice;
  - about 10% of pairs repeated swapped, to check your consistency.
- **ABX:** "can I hear any difference?", with 16 trials and 12 or more correct for p < 0.05.
- **MUSHRA-lite:**
  - the reference is your own reading (or LibriVox);
  - a hidden reference and a 3.5 kHz low-pass anchor; at most 12 clips;
  - a session is discarded if the hidden reference is scored below 90 too often.
- **MOS with anchors,** at paragraph scale as well as sentence scale. Sentence scores don't carry
  over to paragraphs.
- **Ranking:** Bradley–Terry with a bootstrap over passages, ranked by the lower bound, and closely
  ranked pairs compared more often.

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
  - accent coverage ("Comma Gets a Cure");
  - a full-chapter stress test (4,000–8,000 words).
- **Sources:** pre-1956 authors (UK public domain) plus your own passages. 20% are held back for
  final comparisons.
- **Fairness:**
  - byte-identical text, run both as written and pre-normalised;
  - the same 10–15 s reference with a checked transcript, never the benchmark text;
  - fixed seed lists (3 per item, 10 for the long-form test), reporting the mean, the worst and the
    failure rate;
  - the take listened to is chosen in advance;
  - one text splitter;
  - raw output resampled once;
  - versions, precision and attention backend logged;
  - paired statistics, with overlapping confidence intervals treated as ties.

### 13.5 Long-form pilot
For the strongest candidates, run whole chapters through the normal project pipeline and measure:
- NQ first-pass yield, retry rate and final failure rate;
- effective RTF and total production time including NQ;
- narrator drift.

This gives a 90,000-word estimate, labelled as an estimate. The production default never changes
on speed alone.

### 13.6 Backlog of models to try
These come from `docs/research/2026-12-04-tts-landscape.md`. Licence is the first filter. No public
UK-specific ranking exists, so British performance is tested here. Nothing is installed without
your say-so.

| # | Model | Licence class | Why |
|---|---|---|---|
| 1 | Ming-3.0-tts (0.5B, then tiny) | Production (MIT) | Best open result on the only public cloned-voice arena with UK voices; cloning, design, instructions; needs a cu128 rebuild |
| 2 | Fish Audio Drama 3 | Conditional (free under US$500k revenue) | Best-rated open model overall, built for long-form drama; 41.5 GB, so it needs a quantised build or offload on 32 GB |
| 3 | MOSS-TTS v1.5 / TTSD v1.0 | Production (Apache-2.0) | Pause markers, IPA, long-form, 60-minute multi-voice; already cu128 |
| 4 | IndexTTS-2.5 / 2 | Conditional (bilibili terms) | Separate emotion and speed control; fidelity flagged by SwanBench |
| 5 | Higgs TTS 3 | Conditional (Creator Use Grant: own channels, attribution) | Good intelligibility; weak cloned-voice arena score |
| 6 | Kokoro-82M | Production (Apache-2.0) | 8 British presets; instant drafts on CPU |
| 7 | Phonon 31M | Production (Apache-2.0) | 13 en-GB presets; CPU; beats Kokoro on AA |
| 8 | Step-Audio-EditX | Check weights licence | A post-pass to re-emote flagged lines |
| 9 | Breeze TTS 2 | Evaluation only | A high-quality reference point for the Lab |
| 10 | Maya1 | Production (Apache-2.0) | Voice design from descriptions, including British accents |

Also on disk: the Orpheus GGUFs (low priority). Also possible: Chatterbox Turbo/Nano.

## 14. Claude and GPT

**Router and models**
- A small router: provider registry, per-stage model choice, and a usage and cost log. Official
  SDKs only: `anthropic` for Claude, `openai` for GPT.
- **Claude defaults:**
  - model Claude Opus 5.5 (`claude-opus-5-5`), with effort set explicitly per stage;
  - server-side refusal fallbacks enabled;
  - prompt caching for book context;
  - the Batches API (half price) for whole-book passes.
- **GPT:** selectable per stage.

**Stages.** Each is optional, reviewable and diffable, and none edits the manuscript:
- front/back-matter detection;
- speaker attribution for lines the rules can't settle, and casting suggestions (character → voice
  description → designed voice);
- pronunciation scan (names and foreign words → suggested respellings);
- heteronym disambiguation, and normalisation of ambiguous numbers and abbreviations;
- performance direction for engines that honour it;
- NQ adjudication of *uncertain* mismatches;
- voice tags.

**ChapterStream lessons applied**
- The LLM never applies the dictionary; that's a regex.
- LLM passes are checked for insertions. A prep pass once added 5–55 ellipses per chapter.
- Outputs are validated to cover all their input. A `max_tokens` cut once silently dropped 12% of a
  chunk.
- One run per chapter at a time.

**Credentials**
- **Claude:** run `ant auth login` *inside WSL* (Claude Console sign-in), or set
  `ANTHROPIC_API_KEY`.
  - If Claude Code ever warns that its own `/login` is expiring or has ended, run `/login` first.
    Otherwise Claude Code can switch to that Console sign-in without asking, and bill the
    conversation to the Console organisation.
- **GPT, ElevenLabs, Google:** API keys entered in Settings. They are stored in a 0600 file in the
  WSL app home and never logged or sent back to the UI.

## 15. Milestones

Each milestone is usable on its own. The order delivers both primary jobs early (M1 audiobooks,
M2 model testing) and burns down the riskiest unknowns (GPU behaviour, new engines on sm_120)
first.

**M0 — Foundations and proofs**
- **Repo:** created from LyreBird's skeleton: renamed, music parts removed, studio UI shell,
  launcher, auth, schema v1, events, worker protocol, and fake TTS and NQ workers.
- **Environments:** `setup/setup-engine.sh` builds pinned per-engine environments, never modifying
  existing ones (`~/audiogen-env`, ChapterStream's `chatterbox-env`, the Serially conda env).
- **Chatterbox parity environment:** cloned from ChapterStream's working one, with the ported
  server patches.
- **NQ:** faster-whisper on CTranslate2 ≥ 4.9.1, with large-v3 copied from the Windows cache.
- **GPU lease and arbiter;** the incident handler with `dmesg` capture.
- **Probes** (your go-ahead, nothing else on the card):
  - Whisper co-hosted in the TTS process vs CPU int8: throughput and verdict agreement;
  - RAM per worker;
  - the Tier 2 residency probe.

  Results are written to `docs/research/` and set the §6 defaults.
- **Done when:**
  - the desktop icon starts VoxPop and fake renders run end to end;
  - the parity smoke test renders through Chatterbox (CUDA confirmed, finite non-empty audio);
  - the probe results are recorded.

**M1 — The first audiobook chapter, end to end (Chatterbox parity)**
- **Booth:** perform a line, takes, circle, export.
- **Basic Cast:** import your Serially voices; upload a reference with the clip gate.
- **Manuscript and text:** import (with EPUB); spoken-form normalisation; lexicon.
- **Rendering:** segmentation, then the persistent render queue with the 15-minute checkpoint.
- **NQ:** the full port and its upgrades, the "why?" panel, and unit tests.
- **Review and pickups:** re-render or edit the span.
- **Finishing:** assembly with pauses and room-tone fill, mastering, pre-delivery QA, and a chapter
  MP3 and FLAC master.
- **Done when:**
  - a real chapter goes manuscript → mastered file, and the file passes pre-delivery QA;
  - a restart mid-chapter resumes cleanly;
  - cancel and retry work;
  - a timing map is produced;
  - nothing bypassed is shown as passed;
  - NQ calibration against your listening is recorded.

**M2 — Every engine, and Lab v1**
- **Local engines:** Qwen3-TTS 1.7B (three variants), VoxCPM2 and Chatterbox Multilingual V3.
- **ZONOS3-Mini:** CUDA server with the sm_120 overrides. If that fails, the ggml-CUDA server. If
  both fail, a documented blocker with evidence, and work carries on with the rest.
- **Cloud engines:** ElevenLabs and Google, behind cost confirmation. Tests use mocks; the first
  real paid call needs your approval.
- **Per engine:** install/start/stop scripts, health check, smoke test, capability flags, licence
  class, pinned revision, and `docs/engines/<name>.md`.
- **Lab v1:** shoot-outs, blind loudness-matched A/B, and the §13.2 metrics.
- **Done when** each available engine:
  - starts on the 5090 and appears in the UI;
  - renders a preview;
  - completes a chapter through the M1 pipeline and passes NQ;
  - supports cancel and retry.

  Invalid references, an unavailable worker and memory pressure are each tested.

**M3 — Casting, voices and delivery**
- **Cast:** the full Soundbooth port (guided recording, pitch calibration, tags); design-then-lock;
  rights and consent records.
- **Dialogue:** multi-voice dialogue with attribution and review.
- **LLM stages:** lexicon scan, heteronyms, direction, adjudication.
- **Post:** filters, speed and pitch.
- **Packaging (§9.9):** chapter MP3 set, Apple single track, Google package, M4B, credits, retail
  sample, cover, WebVTT/SRT and EPUB 3 Media Overlays.
- **Distribution:** the narration record and its labels, and the delivery profiles with their
  blocks and warnings (§9.10).
- **Done when:**
  - every chapter file from two engines passes pre-delivery QA;
  - the M4B shows chapters in Apple Books and a Nero-reading player;
  - each label matches the narration record;
  - the ACX profile refuses an AI-narrated title.

**M4 — Your voice**
- **Recording:** PCM recording, room tone, teleprompter pickups.
- **Uploads:** analysis and the clip gate.
- **Improvement chain:** wet/dry and A/B, the generative/clean-up marking, the ASR guard on rescue
  models, and presets.
- **Done when:**
  - a recorded test chapter passes pre-delivery QA with clean-up passes only, and stays
    Audible-eligible;
  - the clone-reference preset gives a reference the cloning engines accept.

**M5 — Benchmark, pilot and recommendation**
- **Benchmark:** the full suite across Chatterbox (parity), the four new engines and the cloud
  voices: metrics plus blind listening.
- **Pilot:** multiple chapters on the strongest two.
- **Outputs:**
  - the 90k-word estimate;
  - a recommendation based on measured quality and reliability;
  - the handover report the brief requires (§16): installed and tested / integrated but untested /
    blocked; licences; ports; caches; rollback.
- **Tier 2 residency** is switched on here if its probe passed.

**M6 — Scripts, podcasts and drama** (secondary)
- The script format, multi-voice casting and ElevenLabs dialogue.
- Beds and SFX with ducking, podcast mastering and chapter markers.

## 16. How the brief maps onto VoxPop

| Brief section | In VoxPop |
|---|---|
| §1 Objective: four models, working inference, end-to-end narration | §7; M2 (engines), M1–M2 (chapters end to end). Chatterbox and Google are preserved as engines. Browser Read Aloud was TrashFire-only and is an optional extra |
| §1 Verify releases, no silent substitution | Done 2026-12-04: all four exist. Chatterbox "V3" is a GitHub-only checkpoint, so no substitution is needed |
| §2 Audit first; record the baseline | Done: ChapterStream audits, machine baseline and GPU-log check (§5.4, `docs/research/`) |
| §2 WSL2 only if needed and approved | Needed: all four are Linux-first, and the Blackwell torch builds and ZONOS3's CUDA server are Linux-only. **Awaiting your approval** (§19) |
| §2 Don't replace system CUDA, drivers or existing environments | Nothing replaced; CUDA 12.8/13.3 already installed; new pinned environments only |
| §2 Official sources; avoid unreviewed remote code | Ground rule 8 |
| §3 Per-model records (source, revision, licence, size, env, start command, endpoint, format, features) | Engine manifest per worker plus `docs/engines/<name>.md` (M2) |
| §3 Install separately from existing Chatterbox; map parameters; preserve voices | Separate `chatterbox-v3` environment; the parity engine keeps Serially behaviour; voice import (§8) |
| §3 Commercial rights for weights and reference voices, checked separately | Licence classes (§7, §13.6); rights and consent per voice (§8) |
| §4 Persistent workers, one heavy model by default, timeouts, cancel, backpressure, idle unload, OOM recovery, logging, no CPU or paid fallback | §6, §9.5 |
| §5 Extend the existing provider abstraction | Replaced by VoxPop's engine/worker abstraction with capability flags (ChapterStream untouched) |
| §5 Per-book provider settings, health status, preview; experimental providers hidden from customers | Project cast; engine status; Booth/Cast preview; "experimental" badge (single user) |
| §5 Canonical format, no repeated lossy encoding, manuscript separate from markup | Ground rules 4–5; §9.2, §9.8–9.9 |
| §5 Sentence-level default, opt-in long context, accurate alignment | §9.4 |
| §6 NQ: existing thresholds kept, uncertain vs confirmed, bounded retries, attempt log, best take, never "passed" when bypassed, manual review | §10, §9.7 |
| §7 Benchmark, metrics, human listening, acceptance tests, pilot, 90k estimate | §13; M2 and M5 |
| §8 Handover | M5 report and `docs/engines/` |

**Open question:** do you also want these models wired into ChapterStream later, or is VoxPop now
where local narration lives? (§19)

## 17. Risks and mitigations

| Risk | Mitigation |
|---|---|
| AI-narrated books can't go to Audible/ACX or through INaudio | Narration record, delivery profiles that block or warn, and your own-voice path for Audible titles (§9.10, §11) |
| WSL CUDA instability ("unknown error"), with no Windows-side trace | Machine-wide lease; one GPU-heavy action at a time; Tier 2 only after the probe; incident handling with `dmesg` capture; resumable queue; never hard-kill in flight |
| ZONOS3 CUDA server fails on sm_120 | Documented overrides; ggml-CUDA fallback; a reported blocker that doesn't stop the other engines |
| Chatterbox retired upstream; package pins break sm_120 | Frozen, cloned environments; parity tests; it's the baseline, not the future |
| Long-form degradation (Qwen WER 5% → 35% on long inputs; VoxCPM2 too; speed creep; drift) | Segment-level generation; worst-of-N testing on whole chapters; drift metrics; `non_streaming_mode` |
| Qwen3-TTS slow on a 5090 | Measure first; compile, CUDA-graph or vLLM-Omni optimisation as a later, measured step |
| RAM (WSL sees 27 GB) | RAM budget in admission control; idle unload; Tier 1 by default |
| Faster-whisper on Blackwell | CTranslate2 ≥ 4.9.1; re-calibrate verdicts; CPU int8 as a measured alternative |
| Licences and consent (ZONOS3 presets, Chatterbox demo voices, NC evaluators, SGMSE+ and Demucs weights, espeak-ng GPL) | Licence classes; rights records; lab-only mode for NC tools; GPL code only in its own process |
| Automatic metrics mislead | Triage only; your listening decides; paragraph and chapter scale |
| Paid API spend | Estimates, budgets, capped retries, no paid call without action |
| Retailer policies change | Source dates shown; re-checked before each delivery profile is trusted |
| Scope | Milestones are independently useful; secondary scope (M6) last |
| Disk: about 35 GB of new weights | 718 GB free; one cache; no duplicate downloads |

## 18. Lessons carried over (the short list)

The full, referenced lists are in the ChapterStream audit notes and the LyreBird reuse note (§4).
The Milestone 0 SPEC turns them into rules.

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
- Anchors every 4 words.
- Clear stale anchors.
- Re-map timestamps after splices.
- Writes to shared state are transactional.
- Prune with an age floor.
- Set status before queuing.

**Process control and GPU**
- Never hard-kill a GPU request in flight.
- A closed console window can orphan a GPU process holding gigabytes, so use Job Objects and the
  lifeline.
- Free VRAM is not a safety signal.

## 19. Decisions for you

1. **WSL2.** The brief requires approval. All four new models are Linux-first, and LyreBird
   already runs this way. OK to build VoxPop on WSL2?
2. **Where you'll sell.** AI-voiced books can't go to Audible/ACX or through INaudio; they can go
   to Google Play, Kobo, Spotify, Apple (via a partner), Storytel, libraries and direct sales.
   Which channels matter to you? That sets the default delivery profiles, and whether
   own-voice narration for Audible matters early.
3. **Your Serially voices.** Choose one:
   - (a) copy the 25 reference WAVs and name them in VoxPop;
   - (b) also read their names and settings once from ChapterStream's database, read-only, with its
     existing credentials;
   - (c) start fresh.
4. **Library location.** `C:\Users\<you>\Music\VoxPop` (like LyreBird), or another drive?
5. **Cloud accounts.**
   - Your ElevenLabs plan tier (44.1 kHz PCM needs Pro).
   - Whether to use the existing Google Cloud TTS key.
   - Budget caps per project.
6. **LyreBird and the GPU lease.** OK to patch LyreBird so both apps share the lease and can't
   crash each other?
7. **ChapterStream.** Should these models also be wired into ChapterStream later, or does VoxPop
   replace that plan?
8. **GPU probes.** Milestone 0 needs about an hour with nothing else on the card, plus the Tier 2
   residency probe. Tell me when.
9. **Non-commercial evaluators.** May the Lab use SQUIM-MOS, NISQA and SpeechJudge in a flagged
   lab-only mode, or should it stick to permissively licensed tools?
