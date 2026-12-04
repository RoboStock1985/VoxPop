<!-- Research note: LyreBird reuse map for VoxPop -->

> Research note, 2026-12-04, produced by the `voxpop-plan-research` workflow (Claude Code subagents) while VoxPop was being planned. This is a read-only code audit; file:line references are point-in-time.

# LyreBird → VoxPop: reuse map and the design changes long-form TTS needs

I read all of `c:\repos\MusicPrompter` (LyreBird, commit b9f631f, 142 tracked files) without changing anything, and ran nothing that touches the GPU or starts the app. Paths below are relative to that folder unless written in full. LOC means `wc -l`.

## 1. Summary

- **Size of what was read:**
  - engine package: 11,202 LOC in 19 modules;
  - engine tests: 8,752 LOC, 508 test functions;
  - UI source: 11,402 LOC;
  - UI tests, e2e and mock: 4,399 LOC;
  - launcher: 4,517 LOC;
  - setup: 988 LOC;
  - docs: SPEC 845 lines, PLAN 88 lines.
- **How much comes across (estimates):**
  - about 58% of the engine (~6,500 LOC);
  - about 54% of the engine tests (~4,700 LOC);
  - about 92% of the launcher;
  - about 36% of the UI source (~4,100 LOC: the API client core, the live/session/toast stores, the player, `lib/`, and the overlay and control logic).
- **What carries over:** the process and safety shell, which is almost free of music/SFX logic. That covers:
  - the launcher, `auth`, `__main__`, `lifecycle` and `interop`;
  - worker supervision and the worker protocol;
  - the database plumbing, the ffmpeg/loudnorm export code, audio QC and the event bus.
- **What gets replaced:** the music/SFX layer:
  - the MusicGen/AudioGen model registry and the job/take schema;
  - the scheduler, list parser, presets and prompt lint;
  - the pixel-art UI.
- **Five LyreBird assumptions break at book scale:**
  1. Data model: a flat job → take model that copies the whole recipe onto every take.
  2. Scheduler: one job at a time. The GPU waits while each take is saved, sizes are driven by a requested duration that TTS doesn't have, and the only retry is after a crash.
  3. Event cost: every queue event rebuilds the whole queue on the server, and the UI copies its whole job map on every event.
  4. GPU safety: the one-GPU-process rule only holds inside one app.
  5. Storage and preview: each take is stored as a float32 WAV with its own JSON sidecar, and previews are normalised one take at a time.
- **GPU proposal:**
  - **Default:** keep LyreBird's rule of one GPU process at a time, but let it hold several models that share a Python environment.
  - **New lease:** add an execution lease held by the worker process (an OS file lock, `flock`). It also covers creating the CUDA context and loading models, and other apps can share it.
  - **Several resident processes:** allow only after a GPU test that you run yourself passes.

## 2. Reuse map, module by module

Verdicts: **KEEP** (rename only) / **ADAPT** / **REPLACE** / **DROP**.

### 2.1 Engine (`engine/lyrebird_engine/` → `voxpop_engine/`)

| Module | LOC | Verdict | What changes | Tests that come along |
|---|---|---|---|---|
| `__init__.py` | 5 | KEEP | Rename. Docstring: only worker processes import torch. | — |
| `__main__.py` | 388 | KEEP | `LB_READY/LB_ERROR/LB_EXIT` → `VP_*`. New port block. Add LyreBird's 8642–8649 and its dev/test ports (8652, 8660, 8666–8667) to `RESERVED_PORTS` (line 44). | `test_main.py` (11 tests) |
| `auth.py` | 209 | KEEP | Cookie `vp_session`, header `X-VP-Launcher`. | `test_auth.py` (12), `ui/e2e/auth.e2e.ts` |
| `interop.py` | 123 | KEEP | None. | `test_interop.py` (9) |
| `gpu.py` | 135 | KEEP + small extension | Also query `utilization.gpu` (for the guard against other apps' GPU use, §3.4). `vram_check` gets a variant for several resident models. | `test_gpu.py` (12) |
| `lifecycle.py` | 455 | ADAPT (~90% kept) | Match several worker modules (`gpu_worker`, `nq_worker`) instead of one `WORKER_MODULE` (38–39, 169–191). Backup name `voxpop-YYYYMMDD.db`. Trash purge works on segment takes and leaves renders and exports alone, as now (337–349). | `test_lifecycle.py` (14) |
| `config.py` | 376 | ADAPT (~65%) | **Keep:**<br>• Windows/WSL path conversion (34–73)<br>• `Paths`/`default_paths` (80–147; `VOXPOP_*`, `<Music>\VoxPop`)<br>• `ParamSpec` (154–171)<br>• `BackendSpec`/`backend_*` (276–321)<br>• `WORKER_ENV` (358–364)<br>• `RuntimeOptions`<br>**Replace:**<br>• `ModelSpec`/`MODELS` (210–273: music/sfx kind, window and stride, duration range, `computed_s`) with a `VoiceModelSpec`: backend, task `tts/asr/enhance/vc`, native rate, languages, cloning inputs, max characters per call, parameter schema, licence, VRAM budget, initial seconds per character<br>• add a `ProviderSpec` for each cloud provider<br>• `DEFAULT_SETTINGS` (342–354)<br>**Drop:** audiocraft running on the engine's own interpreter (316–317). VoxPop's engine venv has no torch. | The install-home test in `test_models_multi.py` (159–186) |
| `events.py` | 229 | ADAPT (~85%) | Keep the bounded per-client buffers, "drop superseded events first" and cross-thread publish. Generalise the progress throttle (145–172) into keyed coalescing (`segments.delta` per chapter). "Superseded" becomes per (event, entity), not per event name (32). Add per-subscription topic filters (chapter ids). | `test_events.py` (12), plus new coalescing tests |
| `db.py` | 1,489 | ADAPT (plumbing ~45% kept, schema replaced) | **Keep:**<br>• connection, RLock, WAL, `BEGIN IMMEDIATE`, forward-only migrations (542–670)<br>• id, time and full-text-search helpers (91–149)<br>• validators (240–388)<br>• settings (674–764)<br>• `backup_to` (600–625)<br>• user presets (1384–1421)<br>• performance tracking (1425–1489), re-keyed to model and voice and measuring seconds per character<br>**Replace:** batches, jobs and takes (156–232, 768–1333) with the §3.5 schema.<br>**Bulk inserts:** one `executemany` transaction. Today `create_job` reads `MAX(position)` on every call (841). | From `test_db.py` (79), about 35 tests: ids, ISO times, `fts_query`, pragmas, migrations, settings, backup, search index after vacuum, concurrency, perf. Job/take/batch tests are rewritten. |
| `library.py` | 245 | ADAPT (~60%) | Keep `_place` (atomic, fsync, never overwrite; 226–245), `slugify`, `unique_path`, `store_file`. Replace the naming (117–162) with project → chapter folders. No per-take sidecar (214–224): one manifest per chapter/project. Takes stored as FLAC. | `test_library.py` (22): ~14 slug/unique/atomic-write tests |
| `audio.py` | 277 | KEEP + extend | Every function is reusable. Add speech QC: noise floor (RMS of the quietest windows), RMS in dBFS for ACX, head/tail trim points. Segment previews must use the chapter's gain, not per-take peak normalisation (206–224; §3.7). | `test_audio.py` (43) |
| `export.py` | 1,056 | ADAPT (~85%) | **Keep:** `FORMATS`, `resolve_spec`, the ffmpeg runner, two-pass loudnorm with all its fixes, `_reserve_target`, ffprobe verification, tags.<br>**Drop:** MIDI export (869–996, basic-pitch).<br>**Add:**<br>• an `acx` normalise mode (RMS target plus limiter)<br>• an ACX MP3 preset<br>• an M4B builder<br>• author/narrator/album/year/genre tags (`TAG_KEYS`, 140)<br>• an ffmpeg timeout that scales with duration (fixed 600 s at 403) | `test_export.py` (57) minus the MIDI tests; new ACX/M4B tests |
| `worker_client.py` | 750 | ADAPT (`WorkerClient` ~95% kept, `WorkerPool` replaced) | **Keep** `WorkerClient` (141–655): matching answers to commands in order, cancel bypass, crash → fatal `WorkerError`, stderr tail, timeouts.<br>**Change the generate timeout:**<br>• base it on the audio length expected from the character count (today on requested duration, 90–92)<br>• start the clock when the worker reports the lease acquired<br>**Replace** `WorkerPool` (658–750) with a host pool plus a GPU arbiter (§3.4). | ~25 of the 45 tests in `test_worker_fake.py`: start, cancel, crash/restart, stop/kill, bad requests, progress-callback errors |
| `gpu_worker.py` | 1,464 | ADAPT (~70% kept) | **Keep the protocol and process plumbing:**<br>• `read_lines` (1106–1137), `ProtocolWriter`<br>• `Worker` loop with its cancel thread (1158–1352)<br>• `_claim_stdout`, parent-death signal, `_parent_is_gone`, `_exit_now`<br>• `publish_outputs` (545–579)<br>• the torch plumbing in `RealBackend` (784–874), `validate_options`<br>**Drop:**<br>• audiocraft window/frame maths (158–265)<br>• fake music/SFX synthesis (583–683)<br>• audiocraft/MOSS/ACE load and generate (876–1099)<br>**Add:**<br>• TTS backends<br>• a voice-conditioning cache<br>• a fake speech backend whose length follows the text, with test tokens `#garble`, `#truncate`, `#repeat`<br>• the lease around CUDA-heavy commands | ~20 protocol, parent-death, stdout-purity and EOF tests from `test_worker_fake.py`; the stub-pipe pattern of `test_worker_backends.py` (10) reused for TTS backends |
| `scheduler.py` | 1,118 | REPLACE (port the policies) | New scheduler of per-segment work items with lanes (§3.2). **Policies to port:**<br>• pause/resume/stop-now (293–315)<br>• start paused after recovery (226–235)<br>• VRAM admission and the waiting state (522–571)<br>• idle-unload modes (581–631)<br>• failure policy (909–938)<br>• cancel watchdog (1045–1064)<br>• speed learning (995–1012)<br>• GPU poll loop (1068–1096)<br>• estimate (433–472)<br>• `take_view`/`export_view` (95–113) | `Harness`/`GpuFake`/`run_scenario` from `test_scheduler.py` (41–164) and about 15 of its 30 failure-policy scenarios, rewritten for segments |
| `app.py` | 1,214 | ADAPT (~55%) | **Keep:**<br>• error model and handlers (90–147), `InternalErrorMiddleware` (149–179)<br>• `_Body` with `extra=forbid` (185–187)<br>• `check_params` (331–356; schema-driven, works for any model)<br>• `PreviewCache`/`parse_range`/`range_response` (447–536) for segments<br>• `Engine`/`build_engine` (542–611), maintenance<br>• session, admin, settings, GPU, folder, SSE and static routes<br>**Replace:** the generate/job/queue/batch/prompt routes (761–977).<br>**Reshape:** the take routes (979–1142). The audio, peaks, export file, reveal and copy-file patterns stay.<br>**Long audio:** chapter-length audio is served from render files with Range requests, not from the 96 MB in-memory cache (70). | ~9 of the 22 tests in `test_api.py`: the `LiveEngine`/`SSE` harness (1–200), static UI and SPA fallback, UI-not-built, `parse_range`, admin endpoints, SSE keepalive, Windows actions |
| `listparse.py` | 891 | REPLACE (salvage ~150) | Becomes the manuscript/script importer: DOCX/EPUB/MD/TXT → chapters → paragraphs → sentence segments, speaker attribution, and a `SPEAKER: line \| voice=… \| pause=…` script grammar. Salvage `_key_values` (131–165), CSV/TSV header detection (841–858), extra columns kept as notes (789–837), `parse_duration` (264–282). | ~10 of 62 tests (headers, quoting, durations) |
| `presets.py` | 525 | DROP | Music palettes/moods/cues and SFX categories have no TTS meaning. Optionally keep the 90-line template engine (52–135) for natural-language voice-design prompts. | Template tests (~8 of 32) only if salvaged |
| `prompt_lint.py` | 253 | REPLACE | Becomes `text_lint`/normaliser: numbers, abbreviations, symbols, unknown words → pronunciation-dictionary suggestions, segments too long for the model, quote balance, ALL CAPS, language mismatch, model tags. Keep the non-blocking `{level, code, message}` hint shape (85–86). | New |

**Other engine files:**
- `presets/music.json` (587) and `sfx.json` (425): DROP.
- `run-engine.sh` (15), `py.sh` (7), `pytest.ini` (3): KEEP (`LYREBIRD_HOME` → `VOXPOP_HOME`).
- `lock.txt` (143): REPLACE. The control venv has no torch; each backend environment gets its own lock.
- `tests/conftest.py` (97): KEEP, adding fake TTS/NQ fixtures.

**Test files with almost no future:** `test_listparse.py` (661), `test_presets.py` (448), `test_prompt_lint.py` (279), and most of `test_models_multi.py` (192).

### 2.2 Launcher and setup

| File | LOC | Verdict | What changes |
|---|---|---|---|
| `launcher/LyreBird.cs` → `VoxPop.cs` | 4,359 | ADAPT (~92% is renaming) | **Keep:**<br>• `Program`/single instance (60–203), `AppPaths` (282–360), Log/Secrets/Json/NativeMethods<br>• `JobObject` (919–959), `EngineProcess` with the stdin lifeline (1038–1478)<br>• `WslTools` last-resort kill (1479–1582), `EngineApi`, `TcpRelay` (1799–2013)<br>• `Vram`/`HostMemory`/`Chrome` (2059–2286), `StopReport`/`EngineSession`<br>• `TrayApp` (3018–4062: window-closed detection, keep-awake), `SelfTest`<br>**Replace the pixel look:** `Palette` (2599–2620), `PixelFont` (2623–2681), `SplashForm` (2708–2904; "MUSIC + SFX ON YOUR GPU" at 2839) and `AskCloseForm` (2913–2986).<br>**Rename:** tray tooltip (show chapter progress), mutex names, port, `<Music>\VoxPop`. |
| `launcher/build.ps1` | 158 | KEEP | Rename. |
| `setup/install.ps1` | 396 | KEEP | Rename; check for `uv`. |
| `setup/setup-env.sh` | 97 | REPLACE (keep the patterns) | LyreBird copies ~5.6 GB of `~/audiogen-env` because audiocraft ran on the engine's interpreter. VoxPop builds a small torch-free control venv with uv from a lock file: fastapi, uvicorn, pydantic, numpy, soundfile, httpx, python-multipart, DOCX/EPUB readers. Keep: uv's standalone CPython copied into the app home, the `--no-deps` discipline, the smoke test and the lock file. |
| `setup/setup-backends.sh` | 102 | ADAPT | **The pattern needed** for chatterbox, chatterbox-multilingual, qwen3-tts, voxcpm, zonos, whisper and enhancement environments:<br>• pinned shallow clone with `SOURCE_COMMIT` recorded<br>• `uv venv` and torch from the cu128 index<br>• `check_torch` proving sm_120 support without creating a CUDA context (54–62)<br>• weights downloaded only at setup<br>Replace the moss/ace bodies. |
| `setup/make_icon.py` | 393 | ADAPT | Keep the standard-library PNG/ICO encoders and atomic write (289–363). Replace the pixel-art bird (37–288) with an anti-aliased minimal mark. |

### 2.3 UI (`ui/`)

| Area | LOC | Verdict | What changes |
|---|---|---|---|
| `package.json`, `vite.config.ts`, `tsconfig*.json`, `index.html` | 39 / 35 / 93 / 17 | KEEP | Drop `@fontsource/press-start-2p` and `vt323`; add one OFL variable UI font. Rename `LB_ENGINE_URL`; new port. |
| `main.tsx`, `App.tsx` | 25 / 87 | ADAPT | New fonts and favicon. New tabs: Projects, Book workspace, Voices, Lab, Renders/Queue, Settings. Keep screens mounted while hidden, the motion mirror and the progress in the window title. |
| `api/client.ts` | 430 | ADAPT (~50%) | Keep `request`, `ApiError`, the `pick`/`expectRecord`/`optionalRecord` helpers, timeouts, the 401 handler and SSE decoding with shape checks (1–172, 369–430). New endpoint methods. |
| `api/types.ts` | 669 | REPLACE (~30% kept) | Keep the Settings, GpuStatus, WorkerStatus, ExportSpec, Normalize, FormatInfo, Notice and LintHint shapes. |
| `state/bootstrap.ts`, `session.ts`, `toasts.ts` | 109 / 24 / 72 | KEEP | Rename. |
| `state/live.ts` | 167 | ADAPT | New events; subscribe to the open chapter; resync only that chapter. Keep the stale-stream watchdog and backoff (29–115). |
| `state/server.ts`, `ui.ts` | 111 / 47 | ADAPT | Lanes, resident models, lease holder, new tabs. |
| `state/jobs.ts` | 140 | REPLACE (keep the pattern) | A per-chapter segment store that applies updates in batches. Keep the `liveMark`/`fromReply` race guard (7–14, 21–32). |
| `state/takes.ts`, `takeActions.ts`, `library.ts` | 119 / 239 / 183 | ADAPT | Takes per segment (chosen, NQ verdict). Keep optimistic edits with rollback (105–119). |
| `state/studio.ts`, `studioActions.ts` | 503 / 159 | REPLACE | Segment-editor and Lab state. Keep the single in-flight submit guard. |
| `audio/player.ts` | 163 | ADAPT | Keep the one shared `<audio>` element and the animation-frame playhead. Add continuous chapter play with segment markers, take A/B at the same position, level matching and playback rate. |
| `audio/jingle.ts` | 84 | DROP | — |
| `lib/format.ts`, `motion.ts`, `useAction.ts` | 123 / 25 / 46 | KEEP | — |
| `lib/storage.ts`, `notify.ts`, `exportSpec.ts`, `keyboard.ts` | 54 / 49 / 96 / 191 | ADAPT | Drop the MusicPrompter-rename migration, the jingle and the pixel favicon. ACX/M4B helpers. New shortcuts: J/K segment, R regenerate, A/B, Enter approve. Keep the rules "never while typing" and "an open dialog owns the keys" (1–11). |
| `components/` (8 files) | 1,392 | Mixed | KEEP with new styling: `LoadFailed`, `SessionScreen`, `Toasts`. ADAPT: `ExportDialog` (renders, ACX report, M4B), `StatusBar` (VRAM meter, link LED, countdown; cartridge slots → resident-model chips), `takeParts`. REPLACE: `Header`, `TakeCard`. |
| `pixel/` (10 files) | 1,952 | REPLACE | **Salvage the logic of:**<br>• `Overlay.tsx` (native `<dialog>` and Popover API, 1–110)<br>• the `controls.tsx` fields, segmented controls, sliders, number fields and stars<br>• the `Waveform.tsx` seek, resize-observer and lazy-load plumbing (98–149)<br>**Drop:** `icons.ts` (790 LOC of bitmap icons), `Icon`, `Equalizer`, `HealthBar`, `Panel`, `favicon`. |
| `index.css` | 644 | REPLACE | New design tokens. Keep the `reduced` motion variant (15). |
| `screens/studio/` | 1,316 | REPLACE | Segment editor and Lab. Salvage `ParamsPanel`'s schema-driven `ModelSetting` (from line 124). |
| `screens/queue/` | 919 | ADAPT/REPLACE | `QueueList` controls and paused banner → a Renders view per chapter/lane. `ImportPanel`'s paste/drop/preview flow → manuscript import preview. |
| `screens/library/` | 872 | ADAPT | Take browser and Voices library. Keep full-text search, paging, the detail drawer and bulk trash. |
| `screens/settings/` | 392 | ADAPT | GPU manners, residency tier, NQ thresholds, mastering, cloud keys and budgets. |
| `tests/` | 686 | ADAPT | Keep `setup.ts` and `format.test.ts`. Adapt `client.test.ts`. Rewrite the `stores.test.ts` job tests for segments (drop the pixel-icon tests). Drop the rename test in `storage.test.ts`. Replace `studio.test.ts`. |
| `e2e/` | 1,487 | ADAPT | Keep `harness.ts` (engine in WSL plus installed Chrome, isolation and cleanup), `wsl-procs.sh` and `auth.e2e.ts`. Adapt `shots.ts`. Replace `app.e2e.ts`. |
| `mock/` | 2,226 | ADAPT/REPLACE | Keep `shoot.ts` (the screenshot driver) and the WAV/peaks helpers in `audio.ts`. Replace `server.ts` and `data.ts`. Drop `prompting.ts`. |

### 2.4 Docs and data

- `docs/SPEC.md` (845): rewrite on the same skeleton. The §0 ground rules carry over almost word for word, plus one rule allowing the shared lease file.
- `docs/PLAN.md` (88): new plan in the same layout.
- `README.md` and `ui/README.md`: ADAPT.
- `lists/*.csv` (Kaiten cue lists): DROP.

## 3. LyreBird assumptions that break for long-form TTS, and the change for each

### 3.1 Data model: job/take → project → chapter → segment → take

**LyreBird assumes:**
- A job is one prompt × N takes, at most 16 (`db.py:62`).
- Every take copies the full recipe.
- `kind` is music or sfx, enforced by a CHECK constraint (`db.py:164`), file naming (`library.py:122`), export (`export.py:71`) and the UI colours (`pixel/controls.tsx:326-327`).
- Batches are flat.
- The UI loads every job (`ui/src/state/jobs.ts:102-110`).

**Why it breaks:**
- A 100k-word novel is roughly 4,000–7,000 sentence-level segments.
- Text gets edited after generation, so older takes go stale.
- A segment needs a speaker, pauses, a chosen take and an NQ verdict.
- A chapter render must record which takes it used.

**Change:**
- Segments own the text (`text`, `spoken_text`, `text_rev`) and their state.
- A take records `segment_id`, `text_rev`, voice, model, seed and NQ result. Each segment points to one `chosen_take_id`.
- Chapters own the order and the render provenance.
- The queue becomes transient `work_items` derived from segment state.
- API and UI are scoped to one chapter and paged; nothing loads "all".

### 3.2 Scheduler for thousands of short segments

**LyreBird assumes:**
- One job runs at a time.
- The next take waits until the previous one is saved — QC, peaks, copy to `/mnt/c`, sidecar, database row (`scheduler.py:762-768`) — so the GPU sits idle.
- ETAs and timeouts scale with the requested duration (`scheduler.py:174`, `worker_client.py:90-92`), which a TTS request doesn't have.
- Retries happen only after a crash (`MAX_ATTEMPTS=2`, `scheduler.py:65`). The only content check is "every take silent" (`scheduler.py:896-901`).

**Proposal:**
- **Work items.** "Render chapter/book" inserts one generate item per pending, stale or failed unlocked segment, in one transaction. `seq` is reading order. Priority bands:
  - interactive regenerate: 100
  - chapter render: 10
  - book render: 0
- **Lanes, each with its own loop:**
  - `gpu`: local TTS, plus Whisper and enhancement when they run on the GPU;
  - `cloud`: concurrency per provider, rate limits, budget cap;
  - `cpu`: post-processing, CPU Whisper, assembly, export.
  - Only the `gpu` lane goes through the GPU arbiter.
- **Pipeline with back-pressure:** generate → save (async, bounded) → check → verdict. The GPU lane moves on as soon as the WAV is written, and stops if more than K items (for example 32) are waiting to be checked.
- **Model affinity.** Within a priority band:
  - prefer items whose model is already loaded and whose voice conditioning is cached;
  - then reading order, with a fairness cap (for example 200 items).
  - If narrator and characters use models from different environments, render in passes by model rather than in reading order. LyreBird measured model loads of 62–112 s (`docs/SPEC.md:190-193`).
- **Retry budgets per segment:**
  - **Content failures** (NQ fail, truncation, silence): new seed, up to 3 attempts. Optional escalation, e.g. lower temperature, then a fallback voice if the project allows it.
  - **Infrastructure failures** (crash, timeout): up to 2 attempts, which don't use up the content budget.
  - **Out of GPU memory:** pause the lane, never retry (`scheduler.py:913-920`).
  - **When budgets run out:** the segment goes to `failed` or `review` for a person to look at.
- **Circuit breakers:**
  - K consecutive NQ failures for one voice: pause that voice's items, with a reason.
  - 3 fatal CUDA incidents in 10 minutes: pause the GPU lane.
- **Resuming after a restart:**
  - State is saved at every transition.
  - At start-up, `running` items go back to `queued` with a note, and items in `checking` that already have a take are checked again.
  - Leftover temp files are swept.
  - The queue starts paused with a reason, as now (`scheduler.py:226-235`). Resume continues from the same `seq`.
  - Approved or locked segments are never regenerated by bulk actions.
- **Idempotency.** Request id = work item + attempt. The take row, the segment state and the item's completion are written in one transaction.
- **ETA.** Seconds per character per (model, voice), learned with the existing moving average (`db.py:1425-1471`), plus load time and the checking lane's throughput. Published per chapter.
- **Cancel** by item, segment, chapter or project. Keep the 10-second watchdog that kills an unresponsive worker (`scheduler.py:1045-1064`).

### 3.3 Worker protocol: several resident models and a separate Whisper/NQ worker

**Keep:**
- JSON-lines framing: events only on stdout, logs on stderr.
- `req_id`; `cancel` bypasses the queue; a fatal error ends with `exit(2)`.
- Supervision (`worker_client.py:141-655`) and the start-up hardening.

**Changes:**
- **Hosts, not backends.** One host process per Python environment, holding several models.
  - `load` takes `evict:[…]` instead of `exclusive` (`gpu_worker.py:1299-1318`).
  - `unload` takes an optional `model_keys` list (today it unloads everything, `gpu_worker.py:1268-1271`).
  - `loaded` reports each model's VRAM as the reservation measured before and after its load. LyreBird only records VRAM when a single model is loaded (`scheduler.py:727-730`), which can't work with several.
- **Voice conditioning cache.**
  - `voice.prepare {voice_id, model_key, ref_wav, ref_text}` answers `voice.ready {cache_mb}`.
  - Generation names the `voice_id`. The host keeps an LRU cache.
  - After a restart, `error code=voice_unknown` triggers one prepare-and-retry.
  - Conditioning from reference audio (Chatterbox's `prepare_conditionals`, for example) is then computed once per voice, not once per segment.
- **Generate.** `tts.generate {req_id, model_key, voice_id, text, language, seed, params, out_wav}` returns `result {sample_rate, channels, duration, gen_s, vram_peak_mb, text_chars}`. Progress events are optional and only forwarded for items someone is watching.
- **Separate NQ worker.** `python -m voxpop_engine.nq_worker --device cpu|cuda`, in its own environment, with the same framing.
  - `asr.transcribe {req_id, model_key, wav, language, word_timestamps, initial_prompt}` returns `{text, words:[[w,start,end,p]], avg_logprob, no_speech_prob, compression_ratio}`.
  - Scoring happens in the engine as pure, unit-tested Python, so thresholds can change without touching the worker: text normalisation, word alignment, word and character error rates, missing or inserted spans, repetition, speech-rate outliers.
- **Lease events.** `lease {state: waiting|acquired|released, holder}`.
  - The UI can show "waiting for the GPU (held by LyreBird, pid …)".
  - Generate timeouts only start at `acquired`.
- **Where the NQ worker can run:**

| Placement | Safe today? | Cost | When to use |
|---|---|---|---|
| CPU (e.g. faster-whisper int8) | Yes: no CUDA context | Slower, but runs in parallel with GPU TTS | Default until measured; fine if it keeps up with TTS |
| Inside the TTS host (same CUDA context) | Yes | Needs compatible dependencies | Best for interactive "regenerate and check" |
| Own GPU process, Tier 1 | Only by switching processes | A Whisper load at every switch | Batch passes per chapter (TTS pass → check pass → regenerate failures), never per segment |
| Own GPU process, Tier 2 (resident beside TTS, serialised by the lease) | Not proven (§3.4 test) | An extra CUDA context (a few hundred MB) | Only after the GPU test passes |

### 3.4 Why LyreBird kept one GPU process at a time, and a safe design for several resident models

**Evidence:**
- `worker_client.py:658-665` and `docs/SPEC.md:175-177`.
- Your memory note `C:\Users\david\.claude\projects\c--repos-MusicPrompter\memory\gpu-one-process-at-a-time.md:11-15`:
  - Starting a second CUDA process while another was generating made both fail with "CUDA error: unknown error", with about 18 GB of VRAM free.
  - ChapterStream hit the same error when AudioGen and Chatterbox overlapped.
  - MOSS once failed on its own, on the first take after a load.
- So free VRAM is not a safety signal.

**LyreBird's mitigations:**
- `WorkerPool.ensure_model` stops every other backend's worker first, even in performance mode (`worker_client.py:719-728`).
- `_gpu_lock` serialises jobs (`scheduler.py:217`).
- A fatal error restarts the worker with one retry.
- Idle workers hold no CUDA context (`gpu_worker.py:794-796`).

**Not covered by those mitigations:**
- other apps;
- context creation in one app while another app is generating;
- several resident models from different environments.

**Proposal:**
1. **One executor at any moment, across the machine.** At most one process may be in a CUDA-heavy section:
   - creating its CUDA context;
   - loading and warming up a model;
   - generating;
   - GPU transcription or enhancement;
   - `empty_cache`;
   - tearing down its context at exit.
2. **Two layers:**
   - (a) **Inside VoxPop**, a `GpuArbiter` sends at most one CUDA-heavy command at a time across all hosts, in priority order, and only to hosts the residency policy allows.
   - (b) **Across apps**, the worker itself takes an exclusive file lock (`flock`) on a shared lease file around exactly those sections, emits `lease` events, and releases it afterwards.
   - **Why the worker holds the lock:** the kernel only frees it when the process has really gone, including after SIGKILL. A process stuck in the driver (the case logged at `worker_client.py:381`) keeps holding it, which is correct.
   - **File handling:** open the lock file non-inheritable (Python's default) so ffmpeg and other child processes can't keep it.
   - **Location:** on ext4, never `/mnt/c`, e.g. `~/.local/state/gpu-lease/nvidia0.lock`, with a JSON note `{app, pid, purpose, since}` for display. The lock itself is the source of truth.
3. **Idle workers stay context-free, enforced.** Keep `PYTORCH_NVML_BASED_CUDA_CHECK=1`. The `ready` event reports `torch.cuda.is_initialized()`, and a test asserts it is false until the first leased command. Libraries that initialise CUDA on import must be imported inside `load`.
4. **Tier 1 (the default, proven safe).**
   - Only one GPU host process alive at a time, as in LyreBird. It can hold several models that share an environment.
   - Lay out environments so the audiobook-critical set (narrator model, character model if possible, Whisper) shares a `tts-core` environment. Lab-only models get their own environments and are switched to.
   - This already delivers the "several resident models" you approved, for models that share an environment.
5. **Tier 2 (opt-in after a test).**
   - Several host processes resident at once, with execution still serialised by the lease.
   - The gain is avoiding 1–2 minute reloads when a chapter alternates between models. It adds no parallel speed, and none is proposed given the evidence.
   - **Before enabling it**, you (or the orchestrator, after confirming nothing else is using the GPU) run a test script `tools/gpu_residency_probe.py` with two cases:
     - (a) two processes resident, strictly alternating short generations under the lease, 500 times;
     - (b) process B creating its context and loading a model while A sits idle and resident.
   - Check the Windows System log at every failure. The known crash cases (creating a context or generating while the other generates) are not re-run.
   - Enable Tier 2 only if (a) and (b) pass cleanly on repeated runs.
6. **Incident handling.** A fatal CUDA error in any GPU process counts as a device incident:
   - stop admitting GPU work;
   - stop all GPU hosts, since the evidence is that both contexts died;
   - wait for VRAM to settle, as the launcher does (`LyreBird.cs:2130-2153`);
   - restart and requeue the in-flight items as an infrastructure attempt.
   - 3 incidents in 10 minutes pause the GPU lane.
7. **Other apps.**
   - **LyreBird:** if it adopts the same lease (a few lines around `load`/`generate` in its worker), the two apps take turns safely at segment boundaries. That would change LyreBird, so it's your decision.
   - **ChapterStream** stays untouched, so it can't take part. For apps like it, VoxPop runs a guard before taking the lease after a quiet spell:
     - It samples `nvidia-smi` `utilization.gpu` and `memory.used`. Any utilisation while VoxPop holds no lease must be another app's, because VoxPop's own work is serialised.
     - It scans `/proc` for process patterns you configure. This only reads; nothing is called or signalled.
     - If the GPU is busy, it waits and shows a notice.
   - The guard lowers the risk but can't remove it, so incident handling (point 6) is the backstop.
   - Don't rely on per-process figures from `nvidia-smi`; under WSL they're usually not available.
8. **A diagnostic hypothesis (unverified).** The pattern (both contexts die; one failure right after a load) fits a Windows GPU timeout-and-reset (TDR) better than a memory problem.
   - After an incident, the engine can query the Windows System log through the existing PowerShell interop (`interop.py:80-92`) for display-driver reset events (for example Event ID 4101) and attach them to the incident note.
   - Changing the Windows `TdrDelay` setting is a system-wide decision for you and isn't proposed here.

### 3.5 Database schema (SQLite in WAL mode on ext4, fresh v1, using LyreBird's migration framework)

```sql
-- kept from LyreBird: settings, user_presets, perf (re-keyed to model+voice), FTS pattern, ids, ISO-ms UTC times
CREATE TABLE projects (id TEXT PRIMARY KEY,
  kind TEXT NOT NULL CHECK (kind IN ('audiobook','script','podcast','drama','lab')),
  title TEXT NOT NULL, author TEXT, narrator TEXT, language TEXT NOT NULL DEFAULT 'en-GB',
  sample_rate INTEGER NOT NULL DEFAULT 44100,
  settings_json TEXT NOT NULL DEFAULT '{}',            -- pauses, mastering, NQ thresholds, auto-approve
  source_path TEXT, source_sha256 TEXT, cover_path TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, archived_at TEXT);
CREATE TABLE chapters (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  position INTEGER NOT NULL, title TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'chapter',               -- opening_credits|chapter|closing_credits|retail_sample
  updated_at TEXT NOT NULL, UNIQUE (project_id, position));
CREATE TABLE assets (id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,                                  -- recording|reference|room_tone|cover|improved
  parent_id TEXT REFERENCES assets(id), chain_json TEXT, -- improvement passes applied to the parent
  path TEXT NOT NULL, sample_rate INTEGER, duration REAL, created_at TEXT NOT NULL);
CREATE TABLE voices (id TEXT PRIMARY KEY, name TEXT NOT NULL,
  provider TEXT NOT NULL,                              -- local model key | elevenlabs | google
  model_key TEXT, provider_voice_id TEXT, ref_asset_id TEXT REFERENCES assets(id), ref_text TEXT,
  language TEXT, params_json TEXT NOT NULL DEFAULT '{}',
  consent TEXT NOT NULL DEFAULT 'synthetic',           -- self|licensed|synthetic|stock
  notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, deleted_at TEXT);
CREATE TABLE speakers (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  name TEXT NOT NULL, voice_id TEXT REFERENCES voices(id), params_json TEXT NOT NULL DEFAULT '{}',
  UNIQUE (project_id, name));
CREATE TABLE segments (id TEXT PRIMARY KEY, chapter_id TEXT NOT NULL REFERENCES chapters(id) ON DELETE CASCADE,
  position REAL NOT NULL,                              -- midpoint inserts for split/merge; renumber occasionally
  speaker_id TEXT REFERENCES speakers(id),
  text TEXT NOT NULL, spoken_text TEXT,                -- normalised text actually sent to the model
  text_rev INTEGER NOT NULL DEFAULT 1,
  boundary TEXT NOT NULL DEFAULT 'sentence',           -- sentence|paragraph|scene
  pause_after_ms INTEGER,
  state TEXT NOT NULL DEFAULT 'pending',               -- pending|queued|generating|checking|review|approved|failed|skipped
  chosen_take_id TEXT, locked INTEGER NOT NULL DEFAULT 0,
  attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT, updated_at TEXT NOT NULL);
CREATE INDEX segments_order ON segments(chapter_id, position);
CREATE INDEX segments_state ON segments(chapter_id, state);
CREATE TABLE takes (id TEXT PRIMARY KEY, segment_id TEXT NOT NULL REFERENCES segments(id) ON DELETE CASCADE,
  text_rev INTEGER NOT NULL, spoken_text TEXT NOT NULL,
  voice_id TEXT, model_key TEXT NOT NULL, provider TEXT NOT NULL, seed INTEGER, params_json TEXT NOT NULL,
  path TEXT NOT NULL, sample_rate INTEGER NOT NULL, duration REAL NOT NULL, gen_s REAL, billed_chars INTEGER,
  qc_json TEXT, nq_json TEXT, nq_score REAL, nq_verdict TEXT,  -- pass|warn|fail|NULL = not checked yet
  peaks BLOB,                                          -- int8 min/max pairs (~1.2 KB) instead of ~8 KB of JSON
  rating INTEGER NOT NULL DEFAULT 0, notes TEXT NOT NULL DEFAULT '',
  candidate_id TEXT,                                   -- Lab comparisons
  created_at TEXT NOT NULL, deleted_at TEXT);
CREATE INDEX takes_segment ON takes(segment_id, created_at);
CREATE TABLE work_items (id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,                                  -- generate|check|enhance|render|export
  lane TEXT NOT NULL,                                  -- gpu|cloud|cpu
  project_id TEXT, chapter_id TEXT, segment_id TEXT REFERENCES segments(id) ON DELETE CASCADE,
  model_key TEXT, voice_id TEXT, priority INTEGER NOT NULL DEFAULT 0, seq INTEGER NOT NULL,
  status TEXT NOT NULL,                                -- queued|waiting|running|done|failed|cancelled
  content_attempts INTEGER NOT NULL DEFAULT 0, infra_attempts INTEGER NOT NULL DEFAULT 0,
  error TEXT, created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT);
CREATE INDEX work_runnable ON work_items(lane, status, priority DESC, seq);
CREATE TABLE renders (id TEXT PRIMARY KEY, project_id TEXT NOT NULL, chapter_id TEXT,
  kind TEXT NOT NULL,                                  -- chapter_master|acx_mp3|m4b|archive
  path TEXT NOT NULL, spec_json TEXT NOT NULL,
  manifest_json TEXT NOT NULL,                         -- [[segment_id, take_id, text_rev, start_s, end_s], ...]
  check_json TEXT, duration REAL, created_at TEXT NOT NULL);
CREATE TABLE lexicon (scope TEXT NOT NULL,             -- '' = global, else a project id
  term TEXT NOT NULL, say_as TEXT NOT NULL, ipa TEXT, case_sensitive INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (scope, term));
CREATE TABLE lab_candidates (id TEXT PRIMARY KEY, project_id TEXT NOT NULL, model_key TEXT, voice_id TEXT,
  params_json TEXT);
CREATE TABLE ratings (take_id TEXT NOT NULL REFERENCES takes(id) ON DELETE CASCADE,
  blind_order INTEGER, score INTEGER, created_at TEXT NOT NULL);
CREATE VIRTUAL TABLE segments_fts USING fts5(text, content='segments', content_rowid='rowid');
-- plus insert/update/delete triggers, as db.py:201-214 does for takes
```

**Notes on the schema:**
- **Staleness:** a render is stale when its manifest no longer matches the current `chosen_take_id`/`text_rev`. This is computed, not stored.
- **Chapter counts:** use `GROUP BY state` on the `segments_state` index (about 500 rows per chapter), cached in memory and published at most twice a second. LyreBird scans every runnable job on every event instead.
- **Lab:** experiments are projects of kind `lab`, so candidates go through the same generate-and-check pipeline.
- **Lexicon scope:** use `''` for global entries. SQLite treats NULLs in a primary key as distinct, so NULL wouldn't prevent duplicates.
- **Id prefixes:** keep single letters; `db.py:72` and `library.py:37` expect them.
- **Imports:** bring in thousands of segments as one `executemany` transaction.

### 3.6 SSE event volume

**Today, per take:**
- about 5 `job` events, 2–3 `queue` events and 1 `take`;
- progress up to 4 per second;
- `gpu` every 3 s.

**Server side:**
- Every `queue` publish calls `state()` → `_queue_eta()` → `db.runnable_jobs()`. That decodes every runnable row with three `json.loads` each (`scheduler.py:1014-1033`, `1103-1104`, `db.py:407-421`, `1027-1032`).
- `_pick` does the same on every step (`scheduler.py:505`).
- The launcher's 2-second status poll calls `state()` too (`app.py:715-720`, `LyreBird.cs:3126`).
- With 5,000 queued segments that is about 15,000 JSON decodes per call, several calls per segment, all on the event loop.

**UI side:**
- It copies the whole job map on every event (`ui/src/state/jobs.ts:56`) and scans it in a status-bar selector (`ui/src/components/StatusBar.tsx:32`).
- It renders every job without virtualisation (`ui/src/screens/queue/QueueList.tsx`).
- It reloads all jobs after a reconnect (`ui/src/state/live.ts:118-125`) and fetches each unknown job it hears about (`live.ts:147`).
- `GET /api/jobs` silently stops at 1,000 rows (`app.py:827`; the client sends no limit, `ui/src/api/client.ts:234-240`), so a book-sized queue would show incomplete.

**Proposal:**
- **Global events, small and throttled:**
  - `work.summary` (lanes, paused reason, active items, ETA; at most 2 per second, from in-memory counters);
  - `chapter.progress` (counts by state, only for chapters that changed; at most 2 per second);
  - `gpu` (adds resident models and lease holder);
  - `notice`, `incident`, `render.done`.
- **Segment events only for the chapter(s) a client has open:**
  - The `hello` frame carries a stream id, and `POST /api/events/subscribe {stream, chapters}` picks the chapters.
  - `segments.delta {chapter_id, changes:[{id, state, chosen_take_id, nq_verdict, attempts, last_error, take_count}]}` is coalesced per chapter (last value per segment wins) and flushed every 250 ms. This generalises `events.py:145-172`, with "superseded" keyed by entity.
- **Progress** only for watched items, such as an interactive regenerate. Chapter progress bars come from the counts.
- **UI:**
  - segments stored per chapter, with deltas applied once per animation frame;
  - virtualised lists;
  - after a reconnect, re-read only the open chapter (paged) and the summaries;
  - keep the `liveMark` race guard.
- **Result:** about one small delta per segment state change, batched, instead of ~10 full objects plus a full-queue snapshot per segment.

### 3.7 Export pipeline: chapters, ACX and M4B

**Carries over:** `export.render` — ffmpeg, filter order, two-pass loudnorm with its workarounds, never-overwrite placeholder files, ffprobe verification, tags.

**Breaking assumptions:**
- one source file per export;
- previews peak-normalised one take at a time (`audio.py:206-224`), which would make a narration's level jump between segments;
- a 96 MB in-memory preview cache (`app.py:70`), too small for an hour of audio;
- a fixed 600-second ffmpeg timeout (`export.py:403`);
- tags limited to title/comment/artist/copyright (`export.py:140`);
- float32 WAV masters with one JSON sidecar per take (`scheduler.py:815-838`).

**Proposal:**
1. **Chapter assembly (CPU lane, numpy and soundfile):**
   - Take the chosen takes in order and resample each from its model's native rate to the project rate (soxr).
   - Trim each take's leading and trailing silence to a target.
   - Insert pauses by boundary type (sentence, paragraph, scene; configurable), filled with room tone, never digital silence.
   - Add 0.5–1 s of room tone at the head and 1–5 s at the tail.
   - Output a master plus a segment map `[segment_id, take_id, text_rev, start, end]`.
   - Processed segment clips are cached, so re-assembling after changing one segment is cheap.
2. **Mastering and ACX check:**
   - A new `normalize.mode = 'acx'`: gain to about −20 dBFS RMS, then a look-ahead limiter at about −3.5 dBFS.
   - Analysis of RMS, peak, noise floor (quietest windows), head/tail room tone, sample rate, channels and length (at most 120 minutes per file), stored in `renders.check_json` as pass/warn/fail.
   - These follow ACX's published submission figures as I understand them; check them against the Soundbooth/ACX audit.
   - ACX's terms have also restricted AI narration. Check the current policy before aiming at ACX distribution; I haven't verified it.
3. **Deliverables:**
   - ACX MP3: 192 kbps CBR, 44.1 kHz, mono, one file per chapter, plus credits and a retail sample.
   - Archive copies as FLAC 24-bit.
   - Podcast loudness presets (−16/−19 LUFS) through the existing loudnorm path.
4. **M4B:**
   - Decode and concatenate the chapter masters, encode to AAC (`-c:a aac`).
   - Chapters from an `;FFMETADATA1` file (`[CHAPTER] TIMEBASE=1/1000 START END title`).
   - Cover as `attached_pic`, `-movflags +faststart`.
   - Tags: title, album, author, narrator, year, genre, description.
   - Verify with `ffprobe -show_chapters`; the timeout scales with duration.
5. **Preview matches export:**
   - The chapter preview is the mastered render, served from disk with Range requests. Recent Starlette `FileResponse` handles Range; otherwise reuse `parse_range`, `app.py:495-535`.
   - Segment previews use the chapter's master gain.
6. **Provenance:** each render stores its manifest, and the UI flags staleness ("Chapter 7 render is stale: 3 segments changed").
7. **Storage:**
   - Store takes as FLAC at the model's native rate, in per-chapter folders on the Windows library drive.
   - Write them asynchronously so the GPU never waits on the Windows-drive file system.
   - No per-take sidecars: one manifest per chapter/project, plus daily DB backups as now.
   - **Rough scale:** a 10-hour book (36,000 s) with about 2.5 takes per segment is ~8.6 GB as 24 kHz float32 WAV, against ~2.5–4 GB as FLAC, plus the masters.
   - I considered keeping takes inside the WSL virtual disk and don't recommend it: that disk grows and doesn't shrink by itself.

### 3.8 UI: from retro pixel art to a sleek, minimal voice studio

**Drop:**
- the Press Start 2P and VT323 fonts;
- the bevelled, stepped-corner frames (`ui/src/index.css`, 644 LOC; style guide `docs/SPEC.md:773-788`);
- the bitmap icons (`pixel/icons.ts`, 790 LOC), equaliser, segmented health bar, CRT overlay, chiptune and pixel favicon;
- the launcher's pixel splash and font, and the pixel-art app icon.

**Keep the behaviour (not the look):**
- the native `<dialog>` and the Popover API (`pixel/Overlay.tsx:1-5`);
- visible focus outlines and ARIA;
- the keyboard rules (`lib/keyboard.ts:1-11`);
- reduced-motion support;
- toasts plus the persistent message log (no silent failures);
- screens that stay mounted when hidden;
- `useAction` busy states, session screens, the `liveMark` race guard;
- schema-driven parameter controls.

**New:**
- **Look:** one bundled OFL variable font with tabular numerals; neutral dark and light themes with a single accent colour.
- **Chapter workspace:**
  - manuscript on the left;
  - segment rows with state chips, speaker colour and NQ verdict, in a virtualised list.
- **Waveform:** anti-aliased, high-DPI, with segment markers, zoom and region selection.
- **Player:** continuous chapter play and take A/B.
- **Cast:** a cast panel per project.
- **Voices library:** record, upload, improve, consent.
- **Lab:** blind, level-matched A/B, plus speed, VRAM and NQ figures per model.
- **Status bar:** resident models, VRAM meter (others / VoxPop / free), lease holder, lanes.

SPEC §17 says "no other UI libraries". List virtualisation is the one place where a small dependency (or about 150 hand-written lines) is justified.

### 3.9 Other assumptions that break

- **Durations vs text.** LyreBird's inputs are durations; TTS inputs are text. Estimates, budgets, timeouts and the "short" QC flag (`scheduler.py:809-810`) move to character counts and expected speaking rate.
- **Music/SFX `kind`** is hard-wired in the DB, file names, export and UI colours. Replace it with project kind and speaker role.
- **Online access.** LyreBird is offline by design (`config.py:356-364`). VoxPop adds an explicit online cloud lane in the engine:
  - async httpx;
  - API keys stored in WSL with 0600 permissions, or in Windows Credential Manager;
  - a cost estimate and confirmation before any book-sized cloud render;
  - backoff on 429/5xx.
  - GPU workers stay offline.
- **Recording and uploads:**
  - The browser's `MediaRecorder` works on 127.0.0.1 (it counts as a secure context); ffmpeg converts the result to WAV.
  - Multipart uploads need `python-multipart`.
  - Improvement passes (denoise, de-reverb, EQ, de-ess, level) become a new `enhance.process` task, on the CPU or under the lease.
- **Torch in the engine venv.** LyreBird's has torch only because audiocraft ran there (`config.py:316-317`, `worker_client.py:327-335`). VoxPop's engine venv has none.
- **Fake workers.** Today's fake worker synthesises music/SFX. VoxPop needs:
  - a fake TTS: speech-like audio whose length follows the text, deterministic per text, voice and seed;
  - a fake NQ that echoes the text with injectable errors.
  - Both are needed to keep the "never load a real model in tests" rule (`docs/SPEC.md:25`).
- **Studio features.** Prompt history, styles and reproduce/vary become "regenerate segment" (same or new seed) and voice presets.
- **Licences.** Keep the model licence in export tags (`export.py:348-372`). Add cloud-provider terms and voice consent to the project manifest.

## 4. Lessons from LyreBird that must carry over

**Process and lifecycle**

| # | Lesson | Where | Carry-over note |
|---|---|---|---|
| P1 | Standalone: never call, probe, start or stop other services; write only in your own folders; match your own processes by module path and app home only | `docs/SPEC.md:10-15`; `lifecycle.py:4-17, 99-191` | Rename the modules; VoxPop must never touch LyreBird or ChapterStream processes. The lease file is the one shared exception. |
| P2 | Orphan prevention: Job Object + stdin lifeline + parent-death signal on the worker + parent-gone check + sweep matched by path, with a pid-reuse guard; never `wsl --shutdown` | `PLAN.md:84-85`; `LyreBird.cs:12-13, 916-959, 1529-1530`; `gpu_worker.py:1373-1417`; `lifecycle.py:96` | Verbatim |
| P3 | The parent-death signal fires when the spawning thread exits, so spawn workers from the event-loop thread | `worker_client.py:21-23` | Applies to every host and the NQ worker |
| P4 | Stdin is the lifeline: read the launcher secret byte by byte; ffmpeg `-nostdin`; no buffered readers in daemon threads | `__main__.py:115-137`; `export.py:419-421`; `gpu_worker.py:1106-1113` | Verbatim |
| P5 | Machine-readable stdout must stay clean: workers claim stdout; third-party prints are redirected | `gpu_worker.py:1359-1370`; `export.py:954-955` | TTS libraries print a lot |
| P6 | Signals and exits: uvicorn's signal capture off; workers in their own session; `os._exit` after CUDA errors | `__main__.py:246-253`; `worker_client.py:338-344`; `gpu_worker.py:1420-1431` | Verbatim |
| P7 | After a crash, recover and start paused with a reason; shutdown lets an in-progress file write finish | `docs/SPEC.md:600-601`; `scheduler.py:226-235, 288-289` | Per segment |
| P8 | Launcher habits: byte-level relay when WSL localhost forwarding breaks; window-closed detection; keep the PC awake for unattended runs; Chrome only, with its own profile, started via the exe; `Expect100Continue` off; DPI awareness; VRAM receipts read after the value settles; C# 5 only | `PLAN.md:83`; `LyreBird.cs:14-15, 91-93, 104-107, 2130-2153, 2275-2277, 3033-3036, 3720-3733`; `docs/SPEC.md:803-824` | Overnight book renders depend on keep-awake and running in the tray |

**GPU and workers**

| # | Lesson | Where | Carry-over note |
|---|---|---|---|
| G1 | A second CUDA process during generation crashes both; free VRAM is not a safety signal; failures can also happen with one process | `worker_client.py:658-665`; `docs/SPEC.md:175-177`; memory note `:11-17` | §3.4 |
| G2 | Only workers import torch; the engine never holds a CUDA context; idle workers hold none either (NVML check) | `docs/SPEC.md:16-17`; `gpu.py:1-6`; `gpu_worker.py:794-796` | Enforce it with a test |
| G3 | Out of memory is not fatal (free memory, stay up); any other CUDA error poisons the context and is fatal (`exit(2)`); drop exception references before `empty_cache` | `docs/SPEC.md:243-244`; `gpu_worker.py:864-870, 899-905` | Verbatim |
| G4 | Failure policy: out of memory pauses and is never retried; a fatal error restarts with one retry; a load failure pauses; uninstalled models are refused at submit, not at load | `docs/SPEC.md:586-590`; `scheduler.py:909-938`; `app.py:805-806` | §3.2 retry budgets |
| G5 | Cancel through a flag checked each step; after libraries that swallow exceptions, re-check ("cancel wins"); kill after 10 s without acknowledgement | `gpu_worker.py:121-127, 1072-1073`; `scheduler.py:1045-1064` | Verbatim |
| G6 | Client robustness: a command whose caller gave up stays in line until answered, so later answers still match; sends never block; a real worker started where a fake was requested is refused; "load even when believed resident" | `worker_client.py:12-15, 369-372, 472-487`; `scheduler.py:684-687` | Verbatim |
| G7 | VRAM budget = max(guess, measured peak + 10%); rises fast, decays slowly; only measured when the figure is attributable; `nvidia-smi` for the whole card, failures logged once | `scheduler.py:427-431, 727-730`; `db.py:1429-1434`; `gpu.py:38-42` | Per-model deltas when several are resident |
| G8 | Loads take 62–112 s, so keep model switches to a minimum | `docs/SPEC.md:190-193` | Affinity scheduling and passes by model |
| G9 | Workers run offline with explicit model ids; downloads only at setup; `TORCHDYNAMO_DISABLE` (torch.compile recompiles in every process); pin third-party project roots and caches; `expandable_segments` | `config.py:302-311, 356-364`; `docs/SPEC.md:155-156`; `setup-backends.sh:12-14` | Same for TTS libraries |
| G10 | A fake worker with test tokens and simulated GPU memory; agents never load real models; real-GPU smoke tests only on purpose, after checking for other GPU work | `docs/SPEC.md:25, 245-250, 845`; `scheduler.py:80-84`; memory note `:17` | New fake TTS and fake NQ |
| G11 | Say "same recipe", not "identical" (the GPU isn't bit-exact); send every model parameter on every call | `docs/SPEC.md:145-153` | Applies to TTS seeds |
| G12 | Progress is computed by the worker, always moves forward, and is capped at 10 events per second | `docs/SPEC.md:237-240`; `gpu_worker.py:267-366` | Only for watched items |

**Data and files**

| # | Lesson | Where | Carry-over note |
|---|---|---|---|
| D1 | SQLite WAL only on ext4, `synchronous=NORMAL`; one connection + RLock; `BEGIN IMMEDIATE`; forward-only migrations with the version bump in the same transaction; refuse a newer schema | `db.py:6-14, 553-561, 635-650` | Verbatim |
| D2 | Fixed-width ISO UTC times with milliseconds (they sort as strings); search input sanitised before full-text search; search-index triggers limited to indexed columns | `db.py:110-118, 139-149, 198-214` | Used for segment search |
| D3 | Backup with `VACUUM INTO` on ext4, then copy via `.part` + `os.replace` to Windows; daily, keep 14 | `db.py:600-625`; `lifecycle.py:299-334` | Verbatim |
| D4 | Writes are atomic and never overwrite (`.part`, fsync, check again, `os.replace`); file names use local time | `library.py:12-15, 226-245` | Verbatim |
| D5 | Claim export names with `O_CREAT\|O_EXCL` placeholders (atomic and case-insensitive on `/mnt/c`); sweep old `.part` leftovers | `export.py:1007-1029`; `lifecycle.py:391-429` | Verbatim |
| D6 | Emptying the trash keeps the delivered files | `lifecycle.py:337-349` | Renders and exports too |
| D7 | Files are served by id, never by a client-supplied path; the library is not in OneDrive | `docs/SPEC.md:135`; `PLAN.md:12` | Verbatim |

**Audio and export**

| # | Lesson | Where | Carry-over note |
|---|---|---|---|
| A1 | What you hear is what you export: one gain function serves preview and export | `docs/SPEC.md:22`; `audio.py:88-97` | Use the chapter gain (§3.7) |
| A2 | Number hygiene: a floor on dB values (no −inf in JSON), NaN raises, clamp before converting to 16-bit | `audio.py:8-13, 210-213` | Verbatim |
| A3 | Loudnorm traps: always resample explicitly (it outputs 192 kHz); `measured_*` values equal to the defaults silently switch it to dynamic mode; LRA 50; dual mono measures 3 LU louder; short clips miss targets | `export.py:11, 404-410, 716-759, 777-801` | Essential for mastering |
| A4 | `atrim` needs `asetpts` or fades land in the wrong place | `export.py:629-633` | Verbatim |
| A5 | ffprobe checks the codec, rate, channels and duration of every export; ID3v2.3 so Windows Explorer reads the tags | `export.py:14-17, 108, 804-829` | Extend to M4B chapters |
| A6 | Avoid dependencies whose wheels pin versions that fight the GPU stack (basic-pitch with TensorFlow) | `export.py:873-875` | Applies to Whisper/enhancement choices |

**API and UI**

| # | Lesson | Where | Carry-over note |
|---|---|---|---|
| U1 | Handlers run on the event loop, so "check, then change" is atomic with the scheduler; blocking work goes to threads; multi-row creation has no awaits and rolls back fully | `app.py:4-7, 950-961`; `scheduler.py:4-8` | Bulk imports run in a thread holding the database lock |
| U2 | Request bodies use `extra=forbid`; every error has the `{error, message}` shape | `app.py:90-147, 185-187` | Verbatim |
| U3 | Localhost hardening (Host/Origin checks, launcher secret, nonce → HttpOnly SameSite cookie, never more than 127.0.0.1 without auth); port map | `auth.py:1-17`; `__main__.py:44, 91-93`; `config.py:18-21` | Add LyreBird's ports to the reserved list |
| U4 | Event bus: bounded buffers, drop superseded events first, throttle progress but deliver the last value | `events.py:1-16` | Generalise per entity (§3.6) |
| U5 | UI: live events beat REST replies (`liveMark`); stale-stream watchdog with resync; `localStorage` only for convenience | `ui/src/state/jobs.ts:7-14`; `ui/src/state/live.ts:5-11`; `ui/src/lib/storage.ts:1-6` | Verbatim |
| U6 | No silent failures; the style is polish and never costs readability | `docs/SPEC.md:20-21, 773`; `ui/src/state/toasts.ts:1-5` | Still applies with a minimal style |

**Setup and tests**

| # | Lesson | Where | Carry-over note |
|---|---|---|---|
| S1 | Never run a dependency-resolving `pip install` in a pinned environment; use `--no-deps`, a lock file and a smoke test | `docs/SPEC.md:18-19`; `setup-env.sh:9-16, 55-58`; `PLAN.md:86` | Each TTS environment |
| S2 | One environment per backend; torch from the cu128 index; prove sm_120 support without creating a CUDA context | `setup-backends.sh:7-10, 54-62` | Verbatim |
| S3 | A throwaway `--home` still uses the installed models (`install_home` vs `app_home`) | `config.py:89-96` | Verbatim |
| S4 | e2e isolation: a throwaway home on WSL `/tmp` (SQLite needs ext4), library in the Windows temp folder, proof that nothing is left behind; `MSYS_NO_PATHCONV` in Git Bash | `ui/e2e/harness.ts:5-13`; `ui/e2e/wsl-procs.sh`; `docs/SPEC.md:836-838` | Verbatim |

## 5. Suggested build order (follows from the reuse map)

1. **M0 skeleton:**
   - copy and rename the launcher, `__main__`, auth, lifecycle, interop, event bus, DB plumbing, worker client and protocol;
   - torch-free control environment;
   - fake TTS and fake NQ workers;
   - the new schema and an unstyled minimal UI shell.
2. **M1 single-voice chapter path:** import → segment → generate → check → review → assemble → master → ACX check, on the fake workers first, then one real model under Tier 1.
3. **M2 cast and cloud:** multiple speakers, the voice cache, the cloud lane, the M4B builder.
4. **M3 Lab:** blind, level-matched A/B and per-model figures.
5. **M4 recordings and improvement passes.**
6. **M5 Tier 2 residency,** only after the GPU test passes.

## 6. Open questions to settle before PLAN.md is final

- The Tier 2 GPU test (§3.4) and the TDR check: look in the Windows System log at the times of the 2026-11-28 crashes.
- Whether the audiobook-critical models and Whisper can share one sm_120 torch environment. This depends on the model-verification investigation.
- Where the NQ worker runs: measure CPU against GPU throughput.
- Whether LyreBird should adopt the shared lease. That would change LyreBird, so it's your decision.
- The port block: something outside 8642–8669 and 8765–8799, checked free.
- Library location: confirm the Windows drive and measure write latency there.
- ACX's current policy on AI narration, if ACX distribution is a goal.

---

## Key claims

| ID | Impact | Claim | Source |
|---|---|---|---|
| K1 | high | The process and safety shell carries over almost verbatim: launcher (~92% renaming, only the pixel splash, palette, font and ask-close form at LyreBird.cs:2599-2986 replaced), plus auth.py, __main__.py, interop.py, lifecycle.py and gpu.py. | c:/repos/MusicPrompter/launcher/LyreBird.cs |
| K2 | high | Keep WorkerClient (worker_client.py:141-655) and the worker protocol plumbing in gpu_worker.py (read_lines, ProtocolWriter, the Worker loop with its cancel thread, stdout claiming, parent-death signal, os._exit); drop the audiocraft window maths, the music/SFX fake synthesis and the MOSS/ACE backends (~30% of the file). | c:/repos/MusicPrompter/engine/lyrebird_engine/gpu_worker.py |
| K3 | high | Replace scheduler.py with a scheduler of per-segment work items: lanes (gpu/cloud/cpu), pipelining with back-pressure, model and voice affinity, separate content and infrastructure retry budgets, circuit breakers. Port LyreBird's policies: OOM pauses and is never retried, fatal errors restart with a retry, start paused after recovery, idle-unload modes, cancel watchdog. | c:/repos/MusicPrompter/engine/lyrebird_engine/scheduler.py |
| K4 | high | Replace the batches/jobs/takes schema with projects/chapters/speakers/voices/segments (text_rev, chosen_take_id)/takes/work_items/renders (manifest)/lexicon/assets; keep db.py's plumbing (WAL, RLock, BEGIN IMMEDIATE, forward migrations, validators, settings, backup, performance tracking). | c:/repos/MusicPrompter/engine/lyrebird_engine/db.py |
| K5 | high | LyreBird allowed one GPU process at a time because a second CUDA process starting during generation crashed both with CUDA error: unknown error even with ~18 GB free, ChapterStream hit the same error when AudioGen and Chatterbox overlapped, and one lone failure happened right after a load. Free VRAM is not a safety signal. | c:/repos/MusicPrompter/engine/lyrebird_engine/worker_client.py |
| K6 | high | Safe multi-model design: by default one GPU host process at a time that can hold several models sharing an environment; an engine-side GPU arbiter plus a file lock held by the worker process (released by the kernel on exit) serialising context creation, model loads, generation and teardown across apps; several resident processes only after a GPU test you run yourself passes. | C:/Users/david/.claude/projects/c--repos-MusicPrompter/memory/gpu-one-process-at-a-time.md |
| K7 | high | Queue events cost O(n) at book scale: every queue publish, every pick and the launcher's 2-second poll decode all runnable jobs (3 json.loads each), the UI copies its whole job map on every event, and GET /api/jobs silently stops at 1000 rows. SSE must become chapter-scoped coalesced segment deltas plus throttled summaries. | c:/repos/MusicPrompter/engine/lyrebird_engine/scheduler.py |
| K8 | high | Keep export.py's ffmpeg, two-pass loudnorm, placeholder and ffprobe-verification machinery (~85%); drop MIDI export (869-996); add an ACX normalise mode (RMS target plus limiter), an ACX MP3 preset, an M4B builder with ffmetadata chapters and cover art, wider tags and timeouts that scale with duration. | c:/repos/MusicPrompter/engine/lyrebird_engine/export.py |
| K9 | medium | What you hear must match the export, which breaks for narration: previews are peak-normalised one take at a time (audio.py:206-224) and the preview cache is 96 MB in memory (app.py:70). Segment previews must use the chapter's master gain, and chapter previews must be the mastered render served from disk with Range requests. | c:/repos/MusicPrompter/engine/lyrebird_engine/audio.py |
| K10 | medium | LyreBird waits for each take to be saved (QC, peaks, copy to /mnt/c, sidecar, DB row) before generating the next (scheduler.py:762-768), so the GPU idles; VoxPop must save asynchronously with a bounded queue. | c:/repos/MusicPrompter/engine/lyrebird_engine/scheduler.py |
| K11 | high | Separate Whisper/NQ worker with the same JSON-lines framing (asr.transcribe returning words with timestamps and confidences); scoring lives in the engine as pure Python. Placement: CPU by default (no CUDA risk, runs alongside GPU TTS), inside the TTS host when dependencies allow, its own GPU process only as chapter-level passes or under the second tier. | c:/repos/MusicPrompter/engine/lyrebird_engine/worker_client.py |
| K12 | medium | VoxPop's engine venv should be torch-free (LyreBird's has torch only because audiocraft ran on the engine interpreter, config.py:316-317); every TTS, ASR and enhancement model gets its own environment built with the setup-backends.sh pattern (pinned clone, uv venv, cu128 torch, sm_120 check without a CUDA context). | c:/repos/MusicPrompter/setup/setup-backends.sh |
| K13 | medium | Storage: store takes as FLAC in per-chapter folders on the Windows library drive, written asynchronously, with no per-take JSON sidecars; the SQLite database stays on WSL ext4 (WAL needs a local file system) with daily VACUUM INTO backups to Windows. | c:/repos/MusicPrompter/engine/lyrebird_engine/library.py |
| K14 | medium | Model loads took 62-112 s on the RTX 5090, so the scheduler must keep switches to a minimum: prefer resident models and cached voices, and render chapters in passes by model when narrator and characters use models from different environments. | c:/repos/MusicPrompter/docs/SPEC.md |
| K15 | medium | Fake workers keep the never-load-a-real-model test discipline: a fake TTS whose audio length follows the text and a fake NQ worker with injectable errors (#garble, #truncate, #repeat) alongside LyreBird's #oom/#cuda/#loadfail tokens. | c:/repos/MusicPrompter/docs/SPEC.md |
| K16 | medium | UI: replace the pixel kit (1,952 LOC), index.css (644) and the studio screens; keep the API client core, the session/toast/live stores, the liveMark race guard, the shared player, the native dialog and Popover overlays and the schema-driven parameter controls (~36% of UI source). | c:/repos/MusicPrompter/ui/src/pixel/Overlay.tsx |
| K17 | medium | listparse.py, presets.py and prompt_lint.py are music/SFX specific: replace them with a manuscript/script importer (salvaging the CSV header detection and key=value parsing), voice presets and a TTS text linter/normaliser that keeps the non-blocking hint shape. | c:/repos/MusicPrompter/engine/lyrebird_engine/listparse.py |
| K18 | low | Loudnorm traps must carry over into mastering: always resample explicitly (loudnorm outputs 192 kHz), nudge measured_* values that equal the defaults (otherwise dynamic mode), LRA 50 to stay linear, dual mono measures 3 LU louder. | c:/repos/MusicPrompter/engine/lyrebird_engine/export.py |
| K19 | medium | Orphan prevention must carry over verbatim: Job Object kill-on-close, stdin lifeline, parent-death signal armed by the worker (spawned from the event-loop thread), sweep matched by path with a pid-reuse guard, never wsl --shutdown. | c:/repos/MusicPrompter/engine/lyrebird_engine/lifecycle.py |
