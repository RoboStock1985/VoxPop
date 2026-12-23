# M1 inputs, part B: what SPEC v1 §8–§11 already fixes for M1

**Source.** The frozen copy `docs/build/m1-planning/spec-v1-draft1.md` (SPEC v1 draft 1), lines 3177–6060:
§8 worker protocol, §9 fakes and tests, §10 GPU safety, §11 the LyreBird lease patch. "L<n>" is a line
in that copy. PLAN is `docs/PLAN.md` v0.3; "PLAN L<n>" is a line there. Code paths are relative to
`c:/repos/VoxPop`. Gathered on 2026-12-22 for the M1 plan (workflow 1, "Gather").

**Status:** complete (2026-12-22). Written part by part; a later run that finds it should only correct it.

**Columns.** SPEC § (frozen line) | what it fixes now | what M1 must add | slice | M0 code status.
Code status is one of *implemented*, *partly*, *stub* (code exists but nothing calls it) or *none*,
with the path. "FU L<n>" is line n of `docs/build/followups-open.md` (the open follow-ups after M0's
fake exit, 2026-12-15); `done/<unit>.md` is `docs/build/done/<unit>.md`.

**Slices** (PLAN §15, L1641–1689): M1a Booth; M1b one chapter end to end; M1c Review and NQ
calibration; "M1" means M1 generally or its exit.

---

## 1. Rules tagged M1, M1a, M1b, M1c, M1+ or "later"

A grep of L3177–6060 for `M1` finds 11 lines (L3567, L3678, L4002, L4005, L4125, L4201, L4202, L4466,
L4519, L4606, L4607); each is read in context below. No line in this range uses the tags M1a, M1b or
M1c. "Later" as a milestone word appears at L3347, L3956 and L6058 only (L3956 is M4+, listed in 1.2).

### 1.1 Rules for M1

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code status |
|---|---|---|---|---|---|
| 1 | §8.5 `ready.tasks` (L3347) | A host lists the tasks it serves: `tts`, `asr`; "later the names of §8.16". | When the NQ worker gains VAD and pitch commands (row 4), `ready.tasks` lists `vad` and `pitch`, and the client's `ready` checks (§8.5, L3355–3364) accept them. | M1a | Implemented for `tts` and `asr` only (`engine/voxpop_engine/protocol.py:98-102`, `COMMANDS` and `COMMAND_TASKS`). |
| 2 | §8.7.5 `asr.transcribe` (L3563–3567) | The result goes to a file (`out_json`), not the event line, "because a chapter proof's transcript (M1) can pass the 1 MiB line limit". | Nothing new in the protocol. M1b's chapter proof transcribes each master through this command (PLAN §9.8, L943–950). Its time bound and its place in the queue are open (Conflicts C1, Gaps G2). | M1b | Implemented: `nq_worker.py:514` (`result_document`), `scheduler.py:938` (`run_check`, which reads and verifies the document). |
| 3 | §8.9.2 `vad` in the ASR result (L3677–3678) | `vad` holds "the speech intervals the judge's VAD found"; "M0 may leave it null; M1's gate needs it (PLAN §10 item 7)". | Gate v1 needs real intervals: invented audio is "VAD speech with no aligned word, or speech after the last word" (PLAN §10 item 5, L1113), and an empty transcript where VAD finds speech is uncertain (item 7, L1134–1136). M1 must fill `vad.intervals` on real takes, inside `asr.transcribe` or through `vad.detect` (row 4). | M1a | Partly: the real adapter writes `speech_s` from `info.duration_after_vad` and `intervals: null` (`backends/faster_whisper.py:345`, `vad_row`); the fake writes both (`fake_asr.py:197`); gate v0 reads only `speech_s` (`nq.py:349`, `gate_v0_result`). |
| 4 | §8.16 reserved names (L4002–4007) | Reserved within protocol v1, "each defined when it is built": `vad.detect`, `pitch.track` and `spk.embed` (the NQ worker: VAD, pYIN, ECAPA; "M1–M2"); `asr.second_opinion` (Parakeet-TDT, batched per chapter; M2); `enhance.process` (M3); `lab.score` (M4). Tasks `vad`, `pitch`, `spk`, `enhance`, `lab`. | `pitch.track` for gate v1's pitch check ("pYIN with a per-voice p95", PLAN §10 L1052; "centres on its pitch history, then the clip's median", L1102–1104). `vad.detect` unless VAD runs inside `asr.transcribe` (row 3). For each: fields, `done` payload, bounds, error codes, the fake, and a ModelInfo (Gaps G3). `spk.embed` stays M2: PLAN puts the voice-consistency triggers there (§15 M2, L1704–1706), and ECAPA needs torch, which the `nq` environment excludes in M0 (`setup/envs/nq/requirements.in:1`: "torch is forbidden here in M0"; SPEC §14.1's `nq` row, L7886, and rule 2, L7896–7897); adding it is an M2 decision. | M1a (pitch, VAD); M2 (`spk.embed`, `asr.second_opinion`) | None: `protocol.py:98` lists only M0's eight commands. The `nq` environment already has what pitch and VAD need: librosa 1.0.1 (pYIN) and onnxruntime 1.32.0 (`setup/envs/nq/requirements.lock.txt`), and faster-whisper 1.2.1 ships `faster_whisper/assets/silero_vad_v6.onnx` (seen in the installed `nq` env, read-only, 2026-12-22). |
| 5 | §9.3.2 what the fake TTS says (L4124–4127) | The fake says whatever text the host receives; "from M1 that is the normalised spoken text, so the fake says 'nineteen eighty-four' where the manuscript had '1984', and NQ's comparison is exercised as it will be on real takes". | M1b's spoken-form normaliser (PLAN §9.2, the Roman-numeral rules, the lexicon) produces the host's `text`, and NQ's expected text is that same spoken text. | M1b | None: the scheduler sends the typed line (`scheduler.py:816`). `textnorm.py` is NQ's Whisper comparison normaliser (`whisper-en-1`), not the spoken-form normaliser. |
| 6 | §9.4 the fake `pitch.track` (L4201–4202) | "M1+: `pitch.track` answers from the sidecar's `f0_hz` (a real pYIN may also run on the fake audio, which is voiced at known pitches)". | The fake command and its T0 tests, so gate v1's pitch check runs on fakes. | M1a | Partly: the sidecar records `f0_hz` per word (`fake_tts.py:240`); no `pitch.track`. |
| 7 | §9.4 two new ASR faults (L4202–4203) | "M1 adds `asr_digits` and `asr_us_spelling` faults (number words written as digits and British spellings written American, as Whisper does) for NQ's matching". | Two §9.5.3 catalogue rows (`at: asr`), recorded by the fake TTS and applied by the fake ASR, and tests that NQ's matching forgives both (`_match_key`'s numbers and British→American spellings, PLAN §10 L1049–1051). | M1a (gate v1) | None: `faults.py:46-72` holds M0's 25 faults only. |
| 8 | §9.4 composed sidecars (L4203–4204) | "composed sidecars, with a key that survives gain, for assembled masters". | A way for the fake ASR to transcribe an assembled master, so chapter proof runs on fakes (M1b's "done when" starts "on fakes in the test suite", PLAN L1664). As reserved it clashes with mastering (Conflicts C2). | M1b | None. |
| 9 | §9.8.1 the library under `%TEMP%` (L4466–4467) | "From M1, a suite that must check library files through Windows paths and `/mnt/c`'s semantics puts `library/` under `%TEMP%\vp-e2e-<8 hex>\`". | M1b's mirror and export suites rely on it. | M1b | Implemented early: every e2e root's library is already under the Windows temp folder (`ui/e2e/harness.ts:194-203`). |
| 10 | §9.9.2 the walkthrough shots (L4519–4520) | "`e2e/shots.ts` comes back with M1's walkthrough. M0's gallery screenshots use the mock and `mock/shoot.ts` (§18)." | An e2e screenshot suite for the walkthrough of each room that the owner signs off (PLAN §15, L1683–1686). | M1 (exit) | None: `ui/e2e/` has `auth`, `slice` and `status` suites; `ui/mock/shoot.ts` serves the gallery. |
| 11 | §9.12 the exit fixture (L4605) | Each milestone saves `engine/tests/fixtures/db/m<N>-exit.db` from its fake scenarios with `tools/make_fixture_db.py --milestone m<N>`, committed. | `m1-exit.db` from M1's fake scenarios: voices, a project, a rendered and proofed chapter, Review flags, an approval. | M1 (exit) | Partly: `tools/make_fixture_db.py:150-153` accepts only `m0`; `m0-exit.db` is committed. |
| 12 | §9.12 the upgrade on the previous fixture (L4606) | "from M1": `test_db_upgrade.py` opens every committed fixture with the current engine; the migrations succeed, `PRAGMA quick_check` is `ok`, and every fixture row reads back through the current API. | It must pass on `m0-exit.db` once M1 changes the schema. M1's first migration must read the stored library before opening the database, so the pre-migration backup works (FU L70). | M1 | Implemented early: `engine/tests/test_db_upgrade.py`; it filters dbcheck's `perf_stats.voice_id = ''` false positive (FU L51). |
| 13 | §9.12 the upgrade on a live backup (L4607) | "from M1": `tools/check_upgrade.py <backup>` migrates a copy of the latest live backup in a temporary root; run by the owner or with the owner's OK, never by a test. Also §9.13's script table (L4653). | The tool, and its run as a review step at M1's exit (PLAN §15, L1581–1583). | M1 (exit) | None: no `tools/check_upgrade.py` (FU L52 names `tools/db_upgrade_check.py`, which doesn't exist either). |
| 14 | §11.4 lease v2 (L6058–6059) | "Changes later: any change to §10.2–§10.3 is lease v2: a new LyreBird patch and the owner's approval (§1.6)." | Nothing. No M1 feature found here needs a lease change. | — | Lease v1 implemented (`lease.py`); the LyreBird patch is committed by the owner as `154858e` (`docs/STATUS.md:104`). |

### 1.2 Tagged for M2 or later (not M1; listed so they stay out of M1's scope)

| SPEC § (line) | Tag | What |
|---|---|---|
| §8.1 (L3195) | M4 | The served-engine supervisor (`gpu_worker --host zonos3` through the shim). |
| §8.7.3 (L3516) | M4 | `voice.prepare`'s `embedding` input. |
| §8.14 (L3956) | M4; "later" | The server shim; vLLM-Omni or SGLang-Omni "later". |
| §8.16 (L4005–4006) | M2, M3, M4 | `asr.second_opinion`, `enhance.process`, `lab.score`. |
| §9.8.2 (L4472), §9.11 (L4596–4597) | M4 | Port 8697 and the fake ZONOS3 HTTP server test. |
| §10.1 (L4670), §10.3.2 (L4812), §10.3.3 (L4824), §10.3.6 (L4883), §10.3.9 (L4934–4946) | M4+ | Supervised servers and the residency probe's lease use. |
| §10.4.4 (L5040), §10.4.8 (L5115) | M4+ | Stopping a supervised server; the sweep's Server role. |
| §10.5.1 (L5160) | M4+ | `long_call`. |
| §10.5.2 (L5168–5169) | M3, M4+ | GPU enhancement in `production`; the `background` class. |
| §10.6.1 (L5277), §10.6.2 (L5291–5309) | M4+ | "M0 builds only" Tier 1; Tier 2, its pair record (an M4 migration) and its probe. |
| §10.7.2 (L5336–5338) | M4+ | A supervised server's memory budget. |
| §10.7.4 (L5379–5381) | M3, M4+ | `oom_score_adj` for Lab scorers, DeepFilterNet3 and compile jobs (ffmpeg's +700 is untagged, so it applies from M1: see 2.3). |
| §10.9.1 (L5552, L5561), §10.9.5 (L5619) | M4+ | `server_error`; incidents counted per engine; settle over a server group. |

---

## 2. M0 contracts in §8–§11 that M1's features extend

§8–§11 own the worker protocol, the fakes and tests, GPU safety and the LyreBird patch. The route index,
the event catalogue and the schema belong to §6, §7 and §12 (other parts of this gather); 2.4 and 2.5
list only the settings, paths, schema items, routes, events and UI parts that §8–§11 fix or point to.

### 2.1 The worker protocol (§8): processes, commands, events, telemetry

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code status |
|---|---|---|---|---|---|
| 1 | §8.1 processes (L3188–3205) | Four process kinds: TTS host, CPU NQ worker, GPU NQ worker, served-engine supervisor. "One host process per environment" (L3197). The CPU NQ worker never gets the lease or a CUDA device. | No new kind. If M1c's calibration shows GPU fp16 is more accurate, NQ moves to a GPU `nq` host for every engine (PLAN §15 M1c, L1679–1680; PLAN §6 Rule 2, L431–436): the real GPU NQ worker then runs in production for the first time. | M1c (only if NQ moves) | Implemented: `gpu_worker.py`, `nq_worker.py` (`--device cpu` or `--device cuda`). The real GPU NQ worker has run only in window 1's probe. |
| 2 | §8.2 command line and environment (L3207–3254) | argv, the environment built from an allowlist, one model cache `VOXPOP_MODELS` (L3239), `TMPDIR`, `--oom-score-adj` for expendable helpers. | Nothing for M1's own features. If M1's model manager adds model roots on `E:` (Gaps G5), the single `VOXPOP_MODELS` path must change. | M1 | Implemented (`worker_client.py`); the CPU NQ worker gets `--oom-score-adj 500` at spawn (`worker_client.py:852`). |
| 3 | §8.5 `ready` and its checks (L3314–3367) | `ready`'s fields; `code_sha256` over the worker-side modules and `registry_sha256` over the registry entries a host serves; the client's refusals. | New VAD and pitch entries join `registry_sha256`; new backend modules join `code_sha256` (row 15). `tasks`: Part 1 row 1. | M1a | Implemented (`protocol.py:130` `READY_FIELDS`, and the client's checks). FU L62: `worker_client.engine_code_sha256()` isn't pinned at engine start. |
| 4 | §8.6 ModelInfo and ParamSpec v1 (L3369–3436) | Per model: `voice` (`inputs`, `default_voice`, `cache_max`), `max_chars` (the hard limit; the safe length for segmenting "lives in the manifest", L3394), `progress`, `params` with `role` (`voice`, `pace`, `sampling`, `other`; retry step 2 changes only `sampling`, L3423). The UI and API offer only params whose capability test showed a measurable effect (L3374–3377). `params_resolved` on `done` is the take's resolved settings (L3434–3436). | M1a: the Engine room offers "only tested controls" (PLAN §15 M1a, L1649), so the engine must read the measured manifest. M1b: retry step 2 varies only `sampling` params (PLAN §9.5, L833–838); segmentation uses the manifest's safe length, not `max_chars`. M1: ModelInfo for VAD and pitch (Gaps G3). | M1a, M1b | Partly. `registry.py:68` (ParamSpec) and `registry.py:203` (ModelInfo) build them; Chatterbox's `sampling` params are temperature, repetition_penalty, min_p and top_p (`registry.py:277-290`). The manifest reader looks in `<repo>/capabilities/` (`registry.py:411`), but window 1 wrote `engine/voxpop_engine/capabilities/chatterbox.json`, so its measured times, determinism and safe length aren't served and `offered_params` is `seed` alone (`done/w1-decide.md:110-111`). Even when read, its probes show `effect: false` for `cfg_weight` and `exaggeration` (provisional, D13). `progress` lists `synthesize`/`transcribe`, not command names (`registry.py:313,320`; FU L65). The scheduler's 350-character refusal reads the static `safe_chars` (`scheduler.py:761`). |
| 5 | §8.7.1 `load` (L3458–3484) | `evict` unloads named models in the same section; an already-loaded model answers at once; the warm-up; load telemetry. | Choose the least recently used idle model to evict when a host holds several (FU L46). Only matters if `chatterbox-mtl-v2` (Lab only) and `chatterbox-en` share the host in M1. | M1a | Partly: hosts implement `evict` (`gpu_worker.py`); the arbiter's lifecycle `load` never sends one (FU L46). |
| 6 | §8.7.3 `voice.prepare` (L3498–3524) | The engine-made `voice_key` = `<voice id>:<16 hex>` of the inputs' canonical JSON (L3510–3513); a per-model LRU cache of `voice.cache_max`; `ref_audio` is "the engine's derived reference" (L3514–3515); a restarted host answers `voice_unknown`, and the dispatcher prepares and retries once (L3521–3524). Example reference path `<app home>/work/voices/<voice id>/chatterbox/ref.flac` (L3503). | M1a: the derived Chatterbox reference (the composite, primary clip first: §15.6, L8442–8443), the `voice_key`, and a `voice.prepare` before every voiced Perform and render. | M1a | Partly. Worker side implemented (`gpu_worker.py:581-630`; `backends/chatterbox.py:393-455`, `prepare_conditionals` once per file hash); client (`worker_client.py:453`); arbiter prepare-and-retry (`arbiter.py:1896-1915`); a canary in the trigger's voice (`incidents.py:660-689`). The scheduler always sends `voice_key: None` (`scheduler.py:816`); no engine code derives a `voice_key`. Deferred to M1a by design (FU L153). |
| 7 | §8.7.4 `tts.generate` (L3526–3548) | `text` is exactly what the model is asked to say, "the performance layer already applied" (L3536–3539); `language` is BCP 47; `seed` comes from the seed schedule (§15) (L3543–3544). | M1a: seeds from the project's base seed (`seeds.seed_for`). M1b: `text` from the spoken-form normaliser (Part 1 row 5). | M1a, M1b | Partly: the protocol is complete; `seeds.seed_for` and `seeds.new_base_seed` exist but nothing calls them (`seeds.py:89,102`; FU L153–156). |
| 8 | §8.7.5 `asr.transcribe` (L3550–3571) | The judge's fixed settings; no decoding options, `initial_prompt` or expected text; `audio` is decoded by the worker; `language` is never detected; an empty transcript is a success; no fallback to another device or model. | Two new callers. M1a: Whisper-checked transcripts for a new voice's uploaded clips (PLAN §8 step 4, L676–677). M1b: the chapter proof of each master (PLAN §9.8, L943–950), a 44.1 kHz/24-bit FLAC (PLAN §9.9, L966). | M1a, M1b | Implemented for take checks. The worker decodes with PyAV through `judge_audio` (`backends/faster_whisper.py:181`); no T1 test decodes a real FLAC yet (`docs/STATUS.md:106`). |
| 9 | §8.7.6–§8.7.8 `cancel`, `ping`, `shutdown` (L3573–3610) | `cancel` and `ping` answered at once by the reader thread; `found`; `ping` as a liveness signal. | Nothing new. M1's "every long job ... can be cancelled" (PLAN L1684–1685) builds on these, including a chapter proof stopped at a Whisper segment boundary (`cancel: "step"`). | M1b | Implemented (`protocol.py` `HostLoop`; `worker_client.py`). |
| 10 | §8.8 events, `progress` (L3612–3638) | `progress` events (`phase`, `frac`, at most 10 a second) only when the command asks for them and the model lists the command. | Long jobs show progress (PLAN L1684–1685): a model load (for the button's wait) and a chapter proof's transcription. The engine must ask for them and forward them. | M1a, M1b | Partly: hosts emit them (`protocol.py:123` `PROGRESS_PHASES`); the client can ask (`worker_client.py:584-588`, `on_progress`); the arbiter and host pool never pass `on_progress`. `work_item.progress` is published with `progress` 0 or null and `eta_s` null (`wiring.py:471-479`). |
| 11 | §8.9.1 audio from TTS hosts (L3642–3655) | Float32 WAV at the native rate, no normalisation; the engine checks it, encodes the FLAC take and records any gain or clipping it had to apply (§13). | A decision on a limiter or peak normalisation for output over full scale before M1's take path (`done/w1-golden.md:134`; `done/w1-decide.md:129-130`): the parity reference render peaked at +0.31 dBFS with 9 clipped samples (`done/w1-parity-smoke.md:58`). | M1a | Implemented (`takes.py`); the first real take carried the QC flag `encode_gain` (`docs/STATUS.md:118-121`). Limiter: none. |
| 12 | §8.9.2 the ASR result document (L3657–3682) | `words` (trimmed, validated, with `probability`), `segments` statistics, `vad`, `judge`; the engine derives the judge id (`j_`). | Gate v1 marks a mismatch uncertain when "the word has low ASR probability" (PLAN §10 item 4, L1092–1093), from `words[].probability`. `vad`: Part 1 row 3. | M1a | Implemented except `vad.intervals` (`nq_worker.py:485` `check_words`, `nq_worker.py:514` `result_document`). |
| 13 | §8.9.3 telemetry on `done` (L3684–3708) | Per-call figures (`gen_s`, `rtf`, VRAM, RSS, seed, `params_resolved`, lease wait and hold); the client logs one line per terminal event. | Feed the perf store (§12): learned `expected_s` (§10.4.1), `switch_s` and wait estimates (§10.5.5), RAM peaks (§10.7.4), spill medians (§10.7.6) and the render queue's ETA "from learned speed" (PLAN §9.5, L819–820). | M1a (waits), M1b (ETA) | Partly: the figures are logged, and each finished generate writes `sec_per_char`, `rtf`, `bytes_per_s` and `vram_peak_mb` to `perf_stats` (`states.py:282-292`). `load_s`, the RAM peaks and the lifecycle metrics are not written, and nothing reads the store: admission still uses the registry's guess ("no perf store in M0", `wiring.py:377`) and `wire_gpu` gets no `CostBook` (`wiring.py:707-718`; FU L49–50). |
| 14 | §8.11.2 bounds (L3768–3812) | Per-command bounds; real values are "starting values only: GPU window 1 measures them, and they change only with that evidence" (L3782–3784). An unleased command (the CPU NQ worker) is bounded by its `limits` from send (L3792). | Adopt window 1's measurements where they exist (`expected_load_s` 137 and `expected_call_s` 64 in `capabilities/chatterbox.json`). A CPU chapter proof gets 30 + 2.0 × its duration; the CPU judge measured RTF 0.912 alone and 1.052 under load (`docs/STATUS.md:72-78`; `done/w1-nq-probe.md:74`), which fits. | M1b | Implemented: `protocol.py:177` `REAL_LIMITS`; the client's bound (`worker_client.py:726-739`). |
| 15 | §8.13 the engine-side client and `HostPool` (L3910–3952); §8.4 one command at a time (L3310–3311) | One client per host key; the arbiter sends one GPU-heavy command at a time; "The CPU NQ worker sits outside the arbiter" (L3951–3952); a host never queues more than one command. | The one CPU NQ worker will serve take checks, clip transcripts, VAD and pitch calls and whole-chapter proofs, one at a time. Their order is not fixed (Gaps G2). | M1a, M1b | Implemented: `worker_client.py`, `host_pool.py`; the CPU lane's runner is `scheduler.py:938` (`run_check`), with one CPU slot (`scheduler.py:418`). |
| 16 | §8.15 worker-side modules (L3981–4000) | They import only the standard library, numpy and soundfile at module level; `code_sha256` covers exactly these files and `backends/`. | New VAD and pitch adapters (e.g. under `backends/`) keep the import rule: librosa and onnxruntime are never imported at module level (L3983–3985), and the CPU worker still never maps `libcuda` (§8.3 step 6, L3275–3276; §9.7.2, L4416–4417). | M1a | Implemented: `protocol.py:187-189` (`WORKER_MODULES`, `WORKER_MODULE_DIRS`). FU L64: `server_shim.py` imports modules the hash doesn't cover (M4). |
| — | Unchanged for M1: §8.3 start-up, §8.4 framing, §8.7.2 `unload`, §8.10 the lease inside a host, §8.11.1 cancel, §8.11.3–§8.11.5 exit codes, drain and signals, §8.12 errors, §8.17 the LyreBird differences (L3256–3312, L3486–3496, L3710–3766, L3814–3908, L4009–4024) | The host rules every command follows. | New commands (Part 1 row 4) must fit them: one terminal event each, the cancel cases, the error codes. | M1a | Implemented (`protocol.py`, `gpu_worker.py`, `nq_worker.py`). |

### 2.2 Fakes, faults, test tiers and the harness (§9)

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code status |
|---|---|---|---|---|---|
| 17 | §9.1 principles (L4037–4052) | Below T2 no test loads a real model, "not even small CPU ones such as Silero VAD" (L4041); fakes get only what the real counterpart gets; every fake is deterministic. | M1's VAD and pitch steps are tested on fakes only (the sidecar's `speech` and `f0_hz`), never with Silero or pYIN in T0. | M1a | Implemented (conftest guards; `fake_asr.py`). |
| 18 | §9.2 fake mode and its refusals (L4054–4088) | A fake engine refuses the real home, library, lease directory and model cache, and non-fake ports; real mode refuses `{{fault:` text and any `VOXPOP_FAKE_*`. | Nothing new. M1b's mirroring and backups write only the root's `library/` in fake runs. | M1b | Implemented (start-up checks; `scenarios/test_fault_isolation_guards.py`). |
| 19 | §9.3.1–§9.3.3 the fake TTS (L4094–4147) | Same model keys, ModelInfo and ParamSpecs as the real host; a voice band from the SHA-256 of `voice_key` (L4109); `exaggeration`, `cfg_weight` and `temperature` change the audio, every other setting doesn't (L4118–4124); `voice.prepare` checks each `ref_audio` file decodes (L4146–4147). | M1a: voices give distinct fake bands, so voice tests and capability tests on fakes see differences. Voice fixtures in tests must be decodable audio files. | M1a | Implemented (`fake_tts.py`; the band at `fake_tts.py:541`). |
| 20 | §9.3.4 the sidecar (L4149–4175) | Keyed by an audio key that survives the WAV-to-FLAC step; `said` with each word's interval, `f0_hz`, `heard_as` and probability; `speech` is "the fake VAD's answer" (L4171). | The fake VAD and fake pitch answer from it (Part 1 rows 3, 6); composed sidecars for masters (Part 1 row 8). | M1a, M1b | Implemented (`fake_tts.py:240`). |
| 21 | §9.4 the fake ASR (L4177–4199) | It reads the audio, computes its key and loads the matching sidecar; "No sidecar: `error` `bad_request` ('The fake ASR has no record of this audio.')" (L4180–4182). Its judge is `fake-asr`, so fake verdicts never compare with a real judge's. | M1a's New voice flow transcribes uploaded clips the fake TTS never made: on fakes those calls fail (Gaps G1). | M1a | Implemented for takes (`fake_asr.py`). |
| 22 | §9.5.1 fault tokens in text (L4208–4224) | `{{fault:<name>[@<at>][=<value>]}}`; "In fake mode the dispatcher removes every token before anything else reads the text" (L4214–4217); refused in real mode; recorded in `params_resolved.fault`. | Chapter tests put faults on particular segments of a manuscript, which import, segmentation and normalisation read before dispatch (Conflicts C3). | M1b | Implemented for Booth lines (`routes/booth.py:70` `_fault_tokens`; `faults.py`). |
| 23 | §9.5.2–§9.5.3 the `fault` field and catalogue (L4226–4275) | Stage placement (`load`, `prepare`, ASR faults ride on `tts.generate`); 25 faults: garble, truncate, repeat, insert, gap, silent, clip, hot, nan, oom, cuda, crash, load_fail, voice_invalid, voice_unknown, slow, hang, fork, unseeded, nondeterministic, mishear, deaf, asr_fail, asr_slow, asr_hang. | The two M1 faults (Part 1 row 7). Chapter scenarios reuse `truncate`, `insert`, `gap`, `repeat`, `silent` and `clip` to drive gate v1 and chapter proof. | M1a, M1b | Implemented (`faults.py:46-72`). FU L56: a bare `{{fault:asr_hang}}` doesn't hang through the engine. |
| 24 | §9.6.1–§9.6.5 the fake device, VRAM, seams, section ledger, fake time (L4277–4335) | The scripted fake machine and its seams. | Nothing new. | — | Implemented (`fake_device.py`, `gpu.py`). |
| 25 | §9.6.6 crash points (L4337–4350) | `VOXPOP_FAKE_CRASH_AT=<point>[#<n>]`; M0's four `take.*` points; "A section adds points by name when it needs one"; an unknown point stops the engine at start-up. | Points for M1b's own writes (the render queue's checkpoint, mastering, mirror and backup), so tests prove "A restart mid-chapter resumes" (PLAN §15 M1b, L1666–1667). | M1b | Implemented mechanism: `faults.py:177` (`CRASH_POINTS`), `faults.py:182` (`register_crash_point`); the four take points are reached in `takes.py:169-195`. No M1 points. |
| 26 | §9.7.1 T0 (L4360–4399) | The command, the autouse guards (socket, paid SDKs, paths), stub libraries for real backends, live engines on 8691–8693, the UI's T0, and M0's inventory. | T0 files for every M1 module, and for the VAD and pitch adapters against stubs (as `test_backend_faster_whisper.py` does). | M1 | Implemented (`engine/tests/conftest.py`; 91 unit test files and 12 scenario files). |
| 27 | §9.7.2 T1 self-checks (L4401–4424) | Per environment: the fake loop, then the real imports without a CUDA context; "§14's environment health check and the first-run checklist reuse it (PLAN §4.4)" (L4423–4424). | M1's first-run checklist (PLAN §15 M1, L1642–1643; PLAN §4.4, L249–256) reuses it. If the `nq` worker gains VAD and pitch adapters, the real-imports step imports them and still finds `libcuda` unmapped. | M1 | Partly: `engine/selfcheck.sh` and `envcheck.py`; the engine check route is `POST /api/v1/engines/{engine_key}/check` (`routes/state.py:133`). No first-run checklist in `ui/src`. |
| 28 | §9.7.3 T2 (L4426–4442) | `tests_gpu/` runs only with `--gpu`, today's `VOXPOP_GPU_WINDOW`, the real lease acquired in 60 s, the guard `clear` and no other engine; which checks run in which window is §17's. | M1b's "done when" needs a real chapter on Chatterbox (PLAN L1664–1666): T2 tests or a §17 window plan for it. | M1b | Partly: `engine/tests_gpu/test_smoke.py` only; "T2's gate has never taken its passing path" (FU L23). |
| 29 | §9.8 isolation: roots, ports, clean-up (L4444–4486) | Fresh roots per run; ports 8690–8697; leftover checks. | Nothing new (library under `%TEMP%`: Part 1 row 9). | — | Implemented. |
| 30 | §9.9.1–§9.9.2 the e2e harness and suites (L4488–4520) | `Engine.start`, `engine.device`, `engine.ledger`, headless installed Chrome; M0's suites `auth`, `slice`, `status`. | Suites for M1a (a voice and Perform), M1b (manuscript to master) and M1c (Review keyboard triage), and the walkthrough shots (Part 1 row 10). | M1 | Implemented: `ui/e2e/harness.ts`, `auth.e2e.ts`, `slice.e2e.ts`, `status.e2e.ts`. |
| 31 | §9.10 the M0 slice test (L4536–4570) | Perform a line through §6's perform-line route; events in order; one take with full provenance; FLAC losslessly the host's audio; one NQ check; Range playback; a `garble` variant; clean stop. | Each M1 slice needs an end-to-end test of the same kind: Perform with a voice (M1a), manuscript to approved master (M1b, M1c). | M1 | Implemented: `engine/tests/scenarios/test_slice.py`, `ui/e2e/slice.e2e.ts`. |
| 32 | §9.11 the nine M0 fault tests (L4572–4597) | Foreign holder, CUDA incident, VRAM never settles, poison pill, hung host, engine killed, forked child, CPU NQ without CUDA, isolation guards. | They must keep passing on M1's paths. M1b's restart-mid-chapter and cancel tests (PLAN L1666–1667) are new. | M1b | Implemented: `engine/tests/scenarios/test_fault_*.py`. FU L100, L103: two flaky tests. |
| — | Unchanged for M1: §9.9.3 the launcher self-test (L4522–4534) | Headless launcher checks on a fake engine. | Nothing. | — | Implemented (`launcher/VoxPop.cs:72, 107`, `--selftest`). |
| 33 | §9.13 dev commands (L4611–4653) | `py.sh`, `run-engine.sh`, `dev-engine.sh`, `selfcheck.sh`, `wsl-procs.sh`, `make_fixture_db.py`, `check_upgrade.py`. | `tools/check_upgrade.py` (Part 1 row 13). | M1 | Partly: all but `check_upgrade.py`. |

### 2.3 GPU safety (§10)

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code status |
|---|---|---|---|---|---|
| 34 | §10.1 the GPU lane and CPU lanes (L4677) | "CPU lanes (CPU NQ, mastering, mirroring) are separate and keep running when the GPU lane stops." | M1b adds the mastering and mirroring work, which must keep running while the GPU lane is paused, hung or wedged. | M1b | Partly: lanes `gpu`, `cloud`, `cpu`, `io` (`scheduler.py:52`); only the CPU NQ runner exists (`scheduler.py:718`). |
| 35 | §10.2–§10.3 lease v1; §10.4.2, §10.4.5–§10.4.6, §10.4.8 hung hosts, signals, drain, the sweep; §10.5.4 the dispatch loop; §10.11 test hooks (L4680–4946, L4984–5013, L5047–5076, L5106–5138, L5192–5208, L5850–5890) | The lease files, locking, turn-taking and holder identification; the no-kill rules; "Keep waiting" and "Stop it"; the drain; the sweep; the dispatch loop; the fakes' injection points. | Nothing. A change to §10.2–§10.3 is lease v2 (L6058). | — | Implemented: `lease.py`, `host_pool.py` (hung at `:662-700`), `lifecycle.py`, `arbiter.py`; the chip's hung choices (`ui/src/shell/ChipPopover.tsx:113-127`). |
| 36 | §10.4.1 timeouts (L4956–4982) | `timeout_s = clamp(3 × expected_s, floor_s, max_hold_s)`; `expected_s` is "the learned 90th percentile for that model, and for `tts.generate` that voice ... once the perf store (§12) has 5 samples" (L4962–4964); a request whose `expected_s` exceeds `max_hold_s` is refused with `gpu_call_too_long` (L4965–4966); `asr.transcribe` "(GPU or CPU)": floor 30 s, maximum hold 600 s (L4973). | Feed learned times per model and voice (M1a voices make "that voice" real). Settle how a chapter proof fits these caps (Conflicts C1). | M1a, M1b | Partly: the table and formula (`arbiter.py:171-258`), the refusal (`arbiter.py:351-353`); nothing is learned, so every timeout comes from §10.4.1's defaults (`arbiter.py:233-258, 2032-2035`; `wiring.py:377`); for `asr.transcribe` that is the 600 s cap. The CPU lane uses §8.11.2's bound instead (`worker_client.py:726-727`). |
| 37 | §10.4.3 cancel (L5015–5027) | Queued: removed; waiting: withdrawn; in a section: `cancel` sent, the lease released only after `cancelled`; outside a section: 10 s, then hung. | Cancelling a chapter render cancels its queued items and the in-flight line "at a segment boundary" (PLAN §9.5, L819). | M1b | Partly: per item, `POST /api/v1/work-items/{work_item_id}/cancel` (`routes/booth.py:358`); the run-level `cancel_run` is deferred to M1b (FU L156). |
| 38 | §10.4.4 every situation that stops a process (L5029–5045) | The complete list for engines, GPU hosts and servers. "CPU helpers are outside this section: open questions, §20" (L5032–5033). | For ffmpeg, which M1b starts for mastering and encoding: a CPU-helper row in §10.4.8's sweep and per-job timeouts. Cancel, timeout and quit are already §3.3's and §4.6's (Gaps G4). | M1b | None (no ffmpeg in M0). |
| 39 | §10.4.7 quit (L5078–5104) | Quit finishes the in-flight line; the response carries `drain_s`; the status shows "Finishing the current line…"; the launcher's timers. | With chapter renders running, quit stops dispatch after the current line and the queue comes back paused (§10.9.9). The response must carry `drain_s`. | M1 | Partly: the shutdown route (`routes/admin.py:277`) has no literal `drain_s` (FU L59). |
| 40 | §10.5.1 GPU requests (L5146–5160) | `GpuRequest`: `host`, `command`, `priority`, `enqueued_at`, `work_item_id`, `chapter_id`, `expected_s`, `switch`, `long_call` (M4+). The render queue, Booth and Lab handlers, incident recovery and lifecycle steps submit them. | M1a: Booth requests with a voice's `prepare`. M1b: render requests carrying `chapter_id`. | M1a, M1b | Implemented: `arbiter.py:264` (`GpuRequest`, with `prepare`). |
| 41 | §10.5.2 priority classes (L5162–5172) | `recovery` 0; `interactive` 1: "Booth Perform, voice and Lab previews, a re-take the owner asks for in Review"; `production` 2: "Chapter and book renders and their retries; GPU `nq` passes"; `background` 3 (M4+). | M1a: Perform and voice previews are `interactive`. M1b: chapter renders and retries are `production`. M1c: Review's R key (new take) is `interactive`. | M1a–M1c | Implemented: `arbiter.py:74-79`. |
| 42 | §10.5.3 order and fairness (L5174–5190) | Lowest rank, then warm before cold (unless the cold one has waited 10 min), then age; minimum residency; `after_chapter` waits for the last production chapter's requests; nothing pre-empts. | `after_chapter` works only when M1b's production requests carry `chapter_id`. | M1b | Implemented: `arbiter.py:395-421` (`order_key`, `hold_reason`). |
| 43 | §10.5.5 switch costs, announced waits and estimates (L5210–5222) | `switch_s` from perf-store medians (host bounds before measurements); a request needing a switch, an idle-unload reload or a first-start compile "is announced before it is queued. The API answer carries `switch_s` and what it pauses" (L5216–5219); an interactive request's wait estimate; `null` with the holder named while another app holds the lease. | M1a's "Waits shown on the button" (PLAN §15 M1a, L1649; PLAN §4.3, L221–224). With one engine in M1 there is no Tier 1 switch: the waits are the reload after an idle unload (window 1 measured `expected_load_s` 137) and the work ahead of the request. | M1a | Partly: `start_cost`, `switch_cost`, `Announcement` and `GpuArbiter.announce` exist (`arbiter.py:936-976, 1394-1421`) but no route calls `announce`; no cost book is passed (`host_pool.py:1790`, `costs=None`), so only host bounds count. The Perform button shows no wait (`ui/src/screens/booth/BoothPreview.tsx:302`); the Booth route accepts `when` (`routes/booth.py:29,263`). |
| 44 | §10.5.6 lane states and the GPU status (L5224–5273) | Ten lane states in a fixed display order; ten pause reasons; the GPU status object (lane, lease, guard, device, hosts, `in_flight`, tier, incidents), served by §6 and published by §7 on every change; §18's chip shows it. | M1's top bar shows render progress beside the GPU status (PLAN §4.3's sketch, L238). Nothing new in the object for M1. | M1 | Implemented: `arbiter.py:98-125` (states, reasons, words), `routes/gpu.py:67` (`gpu_view`), `views.py:38`. FU L59: `hosts_info`'s `env_key` and `bound_s` and the real `nq` host state are missing; FU L61: the chip is fed only partly. |
| 45 | §10.6.1 Tier 1 (L5277–5289) | One VoxPop GPU host at a time; idle unload after 10 min; a switch is teardown, settle, spawn, guard, load; the CPU `nq` worker runs beside any host. "If NQ moves to the GPU, ... under Tier 1 it runs chapter-level passes: TTS, then NQ, then retries" (L5287–5289). | M1b's render queue must be able to run chapter-level passes, in case M1c moves NQ to the GPU (Gaps G8). | M1b, M1c | Partly: Tier 1 implemented (`host_pool.py`); checks are queued per take on the placement's lane (`scheduler.py:682` `CHECK_LANES`); no chapter-level passes. |
| 46 | §10.7.1–§10.7.3, §10.7.5 readings, budgets, admission, out of memory (L5313–5361, L5383–5395) | Whole-card readings from WSL `nvidia-smi`; per-host VRAM; `need_mb` = max(registry guess, 1.10 × measured peak); `gen_increment_mb` learned (1,024 until measured); admission rules; headroom settings "can be raised in Settings → Advanced, never lowered" (L5358–5361); one item's second `oom` fails that item only. | Measured peaks and increments from the perf store; the headroom settings (row 54). | M1a | Partly: `admission.py` implements the rules; the engine passes only the registry's guess and a no-weights RAM figure (`wiring.py:376-392`); `vram_headroom_mb` and `ram_headroom_mb` aren't settings (FU L48). |
| 47 | §10.7.4 RAM and the out-of-memory order (L5363–5381) | `ram_peak_mb` from `VmHWM`, steady use from `VmRSS` 60 s later, both per model in the perf store; `oom_score_adj`: CPU `nq` +500; "ffmpeg; DeepFilterNet3 (M3) \| +700 \| Started through `/usr/bin/choom -n 700 --`" (L5380). | M1b starts ffmpeg (mastering, MP3 for pre-delivery QA) through `choom -n 700`. | M1b | Partly: CPU `nq` +500 at spawn (`worker_client.py:852`); `choom_argv` exists but nothing calls it (`admission.py:865`); RAM figures aren't recorded (FU L49). |
| 48 | §10.7.6 possible spill (L5397–5407) | Once a (model, voice) pair has 20 generations, an RTF above 2.0 × its median is flagged `possible_vram_spill` on the telemetry and in the rolling record. | M1a's voices make the pairs real; the flag needs the per-pair RTF median. | M1a | Stub: `SpillWatch` (`admission.py:807`), not fed (FU L49). |
| 49 | §10.8 the foreign-GPU guard (L5409–5539) | When it runs; Windows samples; the idle baseline stored as `gpu.idle_baseline` (L5455); the verdict (`clear` at ≤ 1,536 MiB foreign); the apps table, where "Adding an app is a SPEC change" (L5482–5483); remembered "proceed while loaded" per app, never for `unknown` (L5518–5523); `lyrebird_sharing`. | First real use in M1a. The baseline window 1 measured includes RoboStock's idle context (`docs/STATUS.md:175-186`), and the table has no RoboStock row (Gaps G6). ComfyUI, which the owner now allows for VoxPop's pictures (FLUX, `docs/STATUS.md:132`), is already listed with `memory` residency (L5493): VoxPop waits while it holds models. | M1a | Implemented: `guard.py` (baseline read on every run, `wiring.py:672-674`), `foreign_apps.py:163-185`. FU L72: the stored `gpu.idle_baseline` isn't a registered setting, so every settings read logs a warning. |
| 50 | §10.9.1–§10.9.4 incidents, infrastructure attempts, quarantine, breakers (L5541–5612) | Record kinds; the procedure; `infra_incidents` per work item (L5586); requeue at 1, quarantine at 2, and "The owner can retry it" (L5594); B1 burst, B2 unattended (no UI action for 15 min, `last_user_action_at`, L5609–5610), B3 after a restart. | M1b: a retry action for quarantined chapter items in the UI and API; B2 must see real attendance before unattended chapter renders. | M1b | Partly: `incidents.py` implements the procedure and breakers; `scheduler.py:382` (`retry_quarantined`) has no route; `last_user_action` is never recorded, so a live engine always counts as unattended and B2 trips at the second incident (FU L40). |
| 51 | §10.9.5–§10.9.9 settle, wedged, canary, sleep, engine start (L5614–5690) | Settle rules; the wedged lane and `gpu.wedged_at` (L5649); the canary "with the model and voice of the request that triggered it" (L5657–5660); sleep and the 5 s backstop; the lane starts paused (`restart`) when work was queued (L5686). | M1a: canaries in a real voice. M1b: the persistent queue relies on the `restart` pause (PLAN §9.5, L811). | M1a, M1b | Implemented: `incidents.py` (canary in the trigger's voice `:660-689`; wedge marker `:1192`; sleep backstop `:2311-2354`); `/api/v1/admin/power` (`routes/admin.py:250`). |
| 52 | §10.10.1–§10.10.6 the evidence trail (L5692–5827) | Files under `<app home>/logs/`: `kernel-<date>.log`, hourly `gpu-record-*.jsonl` (newest 24 kept), `lease-<date>.jsonl`, `incidents/<id>/`; "their retention is §13's (14 days unless stated)" (L5696–5697). | M1b's retention purge and housekeeping apply 14 days to the kernel and lease logs and need a rule for `logs/incidents/`, which no section sets (FU L69). | M1b | Partly: written by `evidence.py`; no retention. |
| 53 | §10.10.7 notices and the overnight summary (L5829–5848) | Ten notice kinds with level and tray flag; the UI raises a Chrome notification "for the same ones" (L5831–5832); "The overnight summary on the Continue card (PLAN §4.4; §18) counts the period's device incidents, quarantined items and the time the lane spent paused, hung or wedged" (L5847–5848). | M1b: finished-run and overnight alerts, the Continue card's summary (PLAN §4.4, L262–265), Chrome notifications (Conflicts C4). | M1b | Partly: notices are published and shown as in-app toasts; the tray shows them through the launcher (FU L83). Stubs: alert keys `run_finished` and `overnight` have no producer (`evidence.py:168-169, 1328-1346`); `ui/src/lib/notify.ts` is imported nowhere. No Continue card. |
| 54 | §10.12 constants and the GPU policy settings (L5892–5932) | Every number in §10. Editable in Settings → Advanced → GPU policy (§18): VRAM and RAM headroom ("raise only", L5915), idle unload (5–60 min, L5919), minimum residency (0–60 min, L5920). | M1's Settings drawer (PLAN §15 M1, L1642–1643) with these controls (Conflicts C5). | M1 | Partly: `ui/src/shell/SettingsDrawer.tsx:243-282` shows read-only GPU rows and is mounted only in the gallery; `App.tsx:75-77` shows a placeholder drawer (FU L80). `settings.py:116` has `idle_unload_s` (60–86,400 s); no headroom or residency keys. |

### 2.4 Settings keys, storage paths and schema items that §8–§11 name

§12 owns the tables and §6 the settings table; these rows list only what §8–§11 fix or point to.

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code status |
|---|---|---|---|---|---|
| 55 | Setting `gpu.idle_baseline`: §10.8.3 (L5455–5459) | `{measured_at, used_mb, util_p95_pct, driver_version}`; stale when the driver changes; without it every context creation asks the owner. | Register it as an internal read-only key, so settings reads stop logging "unknown key"; mark it stale on a driver change (§10.10.5, L5783). | M1 | Partly: written by window 1 into the real home's database, read by `guard.py:68` through `wiring.py:672-674`; not registered in `settings.py` (FU L41; 1,289 warnings in 3 minutes on 2026-12-18, FU L72). |
| 56 | Setting `gpu.proceed_while_loaded`: §10.8.6 (L5518–5521) | `{app key: instant chosen}`, listed and revocable in Settings → Advanced → GPU policy; every incident note lists the choices in force. | One key and one shape (Conflicts C6). | M1 | Partly: the code keeps §6's `gpu_guard_decisions` = `{app: "wait" or "proceed_unproven"}` with no instant (`settings.py:119`, read-only at `:138`; FU L147); the drawer lists and forgets them (`SettingsDrawer.tsx:195, 208, 271`). |
| 57 | Setting `gpu.wedged_at`: §10.9.6 (L5649–5650) | The next start comes back paused (`wedged_previous_run`); the first GPU work after resume runs the canary. | Register it (as row 55). | M1 | Partly: `incidents.py:1192`; not registered (FU L41). |
| 58 | Setting `gpu.versions`: §10.10.5 (L5772–5785) | The version record with `recorded_at`; a change pauses the lane (`versions_changed`) and asks the owner to re-run the smoke tests or continue; either choice is recorded. | Register it (as row 55). | M1 | Partly: `evidence.py:107`, `wiring.py:65`; not registered (FU L41). |
| 59 | `last_user_action_at`: §10.9.4 (L5609–5610), "§6 records" it | "Unattended" means no state-changing UI request in the last 15 minutes. | Record it on every state-changing request (B2 for overnight chapter renders). | M1b | None (FU L40). |
| 60 | `<app home>/tmp/`: §8.2 (L3240), §8.7.4 (L3546), §8.7.5 (L3563) | Hosts write `out_wav` and `out_json` there, as `.part` then rename. | Nothing new; a chapter proof's document lands there too. | M1b | Implemented. |
| 61 | `<app home>/work/voices/<voice id>/chatterbox/ref.flac`: §8.7.3 (L3503, an example) | Only the shape of a derived reference path in an example command. | M1a fixes the derived reference's path and asset record (§12's asset kind `derived_reference`, L6446; §15.6, L8442). | M1a | None. |
| 62 | `<app home>/fake/`: §9.3.4 (L4152), §9.6.1 (L4281), §9.6.2 (L4301), §9.6.4 (L4322) | Sidecars, `device.json`, `vram/`, `sections.log`; exists only in fake mode. | Composed sidecars for masters (Part 1 row 8); fixture sidecars for clips (Gaps G1). | M1a, M1b | Implemented. |
| 63 | `<app home>/logs/` and `logs/incidents/<id>/`: §10.10 (L5695–5697, L5789–5799) | The evidence files, the incident notes and `canary.flac`. | Retention (row 52). | M1b | Implemented, without retention. |
| 64 | The model cache: §8.7.1 (L3470–3472), §8.2 (L3239) | Offline loads from one root, `<VOXPOP_MODELS>/hf/hub/models--<org>--<repo>/snapshots/<model_rev>/`. | Only if M1 adds a model root on `E:` (Gaps G5). | M1 | Implemented. |
| 65 | `work_items.infra_incidents`: §10.9.3 (L5586) | The count of incidents an item was in flight at, separate from NQ retries. | M1b's chapter items carry it. | M1b | Implemented as `work_items.infra_attempts` (`engine/voxpop_engine/sql/schema_v1.sql:593`), a known §10/§12 naming difference. |
| 66 | The `incidents` row: §10.10.6 (L5826–5827) | `id`, `kind`, `device_incident`, `detected_at`, `ended_at`, `outcome`, `host`, `model_key`, the note path. | M1b's overnight summary counts incidents from it. | M1b | Implemented under §12's names (`opened_at`, `closed_at`, `state`; `sql/schema_v1.sql:624-647`). |
| 67 | The perf store: §10.4.1 (L4962–4964), §10.5.5 (L5212–5214), §10.7.4 (L5365–5367) | Learned per-model and per-voice times, lifecycle medians and RAM peaks live there (§12). | Feed it from §8.9.3's telemetry and the lifecycle logs (row 13). | M1a | Partly: `perf_stats` exists (`sql/schema_v1.sql:651`); it is written per take (four metrics, `states.py:282-292`) and read by nothing (`wiring.py:377`, `:707-718`). |
| 68 | The judge id: §8.9.2 (L3679–3682) | The engine derives `j_` from the `judge` object; fake verdicts get their own judge. | If M1c moves NQ to GPU fp16, or to `large-v3-turbo`, a new judge id starts, and earlier results are "not comparable" (PLAN §10, L1070–1073). | M1c | Implemented: `nq.py:143` (`judge_id`). |

### 2.5 Routes, events and UI parts that §8–§11 name (owned by §6, §7 and §18)

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code status |
|---|---|---|---|---|---|
| 69 | `gpu_call_too_long`: §10.4.1 (L4965–4966), "§6 maps it" | A refusal before dispatch. | The Booth and render routes show it in plain words. | M1a | Implemented in the arbiter (`arbiter.py:351-353`). |
| 70 | The announced wait in the API answer: §10.5.5 (L5216–5219) | "The API answer carries `switch_s` and what it pauses ... the owner chooses Now, After this chapter or Queue (§6)." | The Perform button's wait (row 43). | M1a | Partly: the Booth route accepts `when` (`routes/booth.py:29, 263`); no announcement. |
| 71 | "Keep waiting" and "Stop it": §10.4.2 (L4996–5008) | The hung-host notice and the owner's two choices. | Nothing new. | — | Implemented: `POST /api/v1/hosts/{host_key}/decision` (`routes/gpu.py:154`); `ChipPopover.tsx:113-127`. |
| 72 | "Release the GPU lease anyway": §10.9.6 (L5642–5643), "(§6)" | An owner action while wedged. | Conflicts C9. | M1 | None: no route in `routes/gpu.py`, nothing in `ui/src`. |
| 73 | The quit response's `drain_s`: §10.4.7 (L5085–5086) | `drain_s` and "Finishing the current line…". | Row 39. | M1 | Partly (FU L59). |
| 74 | Sleep and resume: §10.9.8 (L5671–5672), "the endpoint is §6's" | The launcher forwards Windows power events. | Nothing new. | — | Implemented: `POST /api/v1/admin/power` (`routes/admin.py:250`). |
| 75 | The GPU status and lease status: §10.3.8 (L4915–4932), §10.5.6 (L5245–5246) | §6 serves them, §7 publishes them on every change; lease transitions `waiting`, `holder`, `acquired`, `released`. | Nothing new. | — | Implemented: `GET /api/v1/gpu` (`routes/gpu.py:106`); the `gpu` snapshot event (`events.py:49`). |
| 76 | Notices: §10.10.7 (L5829–5848) | §7 carries them; tray and Chrome as the table says. | Row 53. | M1b | Partly (row 53). |
| 77 | The status chip and its popover: §10.5.6 (L5245–5246) | §18's chip shows the GPU status. | Render progress beside it (§18). | M1 | Implemented: `ui/src/shell/StatusChip.tsx`, `ChipPopover.tsx`; fed only partly (FU L61). |
| 78 | Settings → Advanced → GPU policy: §10.8.6 (L5519–5520), §10.12 (L5895–5896) | Remembered app choices, headroom, idle unload, minimum residency. | Row 54. | M1 | Partly (row 54). |
| 79 | The Continue card's overnight summary: §10.10.7 (L5847–5848) | What it counts from §10. | Row 53. | M1b | None. |

### 2.6 The LyreBird lease patch (§11)

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code status |
|---|---|---|---|---|---|
| 80 | §11.1–§11.4 (L5934–6059) | Scope (lease v1 only), files, conformance tests C1–C10, delivery as a plain diff the owner applies and commits. | Nothing. Open LyreBird items (a flaky cancel test, a short-section turn-taking refinement, a SIGTERM-drain patch) each need the owner's approval and are not M1 work (FU L140). C2's LyreBird note fixtures could now be bytes from the committed patch (FU L74). | — | Implemented: applied 2026-12-10, committed by the owner as `154858e` (`docs/STATUS.md:56-64, 104`); `tools/lease_conformance.py`, `tools/lyrebird_patch.sh`. |

---

## 3. Reserved or stubbed for M1: an index

### 3.1 Reserved in SPEC (the contract names it and waits for M1)

- `vad.detect` and `pitch.track`, with tasks `vad` and `pitch` (Part 1 row 4); `vad.intervals` filled on real takes (row 3); `ready.tasks` growing (row 1).
- The fake `pitch.track`, the faults `asr_digits` and `asr_us_spelling`, and composed sidecars (rows 6–8).
- The normalised spoken text as the host's `text` (row 5).
- Crash points added "by name when it needs one" (2.2 row 25).
- `e2e/shots.ts`, `m1-exit.db`, the fixture upgrade test and `tools/check_upgrade.py` (rows 10–13).
- `GpuRequest.switch` and the announced wait (2.3 row 43): built for Tier 1 switches, which M1's single engine doesn't make; M1 uses the idle-unload reload case.

### 3.2 Stubbed in M0's code (it exists; nothing calls it yet)

| Code | For | Path |
|---|---|---|
| `GpuArbiter.announce`, `start_cost`, `switch_cost`, `CostTable` | Announced waits (§10.5.5) | `engine/voxpop_engine/arbiter.py:902-976, 1394-1421`; no cost book passed (`host_pool.py:1790`) |
| `on_progress` | Forwarding host progress (§8.8) | `worker_client.py:584-588` |
| `seeds.seed_for`, `seeds.new_base_seed` | Project base seeds (§8.7.4's seed schedule) | `seeds.py:89, 102` |
| `Scheduler.retry_quarantined` | The owner's retry of a quarantined item (§10.9.3) | `scheduler.py:382` |
| Alert keys `run_finished`, `overnight` | M1b's alerts (§10.10.7) | `evidence.py:168-169, 1328-1346` |
| `notifyDesktop` | Chrome notifications (§10.10.7, §18) | `ui/src/lib/notify.ts` (imported nowhere) |
| `choom_argv` | ffmpeg at `oom_score_adj` +700 (§10.7.4) | `admission.py:865` |
| `SpillWatch` | `possible_vram_spill` (§10.7.6) | `admission.py:807` |
| `perf_stats` | The perf store (§10.4.1, §10.5.5, §10.7.4) | `sql/schema_v1.sql:651` |
| `make_fixture_db.py --milestone` | Exit fixtures (§9.12); `m0` only | `tools/make_fixture_db.py:150-153` |
| `registry.manifest` | The capability manifest (§8.6); reads a folder that doesn't exist | `registry.py:411, 456-472` |
| The Booth route's `voice: {"voice_id": …}` | Voices (§8.7.3); the shape is accepted, voices aren't built | `routes/booth.py:259-261` |
| `work_items.kind` values `proof`, `master`, `encode`, `mirror`, `prepare_voice`, `align` (§12's schema) | M1b's work items on the CPU and io lanes | `sql/schema_v1.sql:568` |
| Event topic `chapter:c_<16 hex>` (§7) | M1b's chapter streams | `events.py:51-52` |

---

## Gaps

Things M1 clearly needs that §8–§11 neither fix nor reserve.

- **G1. The fake ASR for audio the fake TTS didn't make (M1a).** §9.4 refuses audio without a
  sidecar ("The fake ASR has no record of this audio.", L4180–4182), and §9.1 rule 3 gives the fake
  only what the real ASR gets, so a test can't pass the expected words in (L4043–4044). M1a's New
  voice flow transcribes uploaded clips (PLAN §8 steps 2–4, L670–677; §15 M1a, L1647), so on fakes
  every clip check fails. M1 needs a rule: for example, the test writes a fixture sidecar for each
  clip's audio key, or makes its clips with the fake TTS. The clip gate's own failures (noisy,
  clipped, too short) need fixture audio too.
- **G2. Order on the one CPU NQ worker, and balance between lanes (M1b).** Take checks, clip
  transcripts, VAD and pitch calls and whole-chapter proofs share one process, one command at a time
  (§8.1 item 1, L3197; §8.4, L3310–3311); the CPU lane has one slot (`scheduler.py:418`). At the CPU
  judge's measured RTF (0.912 alone, 1.052 under load: `docs/STATUS.md:72-78`;
  `done/w1-nq-probe.md:74`), a 30-minute master's proof holds the worker for about 30 minutes and
  every take check waits behind it. The CPU judge is also slower than parity generation (median RTF
  about 0.74, `done/w1-golden.md:33`), and parity slows by about 30 % while it runs
  (`done/w1-decide.md:129-130`), so checks back up during a render. §8 and §10 fix no priority
  among CPU work, no splitting of a long transcription, and no backpressure (PLAN §9.5, L821–822).
- **G3. Protocol definitions for VAD and pitch (M1a).** §8.16 leaves them to "when it is built"
  (L4004). §8.6 makes every model a `setup/models.lock.json` entry with a 40-hex `model_rev`
  (L3386–3388), but pYIN has no weights and Silero VAD's weights ship inside the faster-whisper wheel
  (`faster_whisper/assets/silero_vad_v6.onnx`). §8.11.2's `limits` have no VAD or pitch keys
  (L3772–3780); §8.9.3's telemetry, §8.12.1's error codes and §9.4's fakes don't cover them. SPEC
  must also say whether the VAD uses the judge's `vad_parameters`, so that `vad` stays "the speech
  intervals the judge's VAD found" (L3677).
- **G4. The start-up sweep and timeouts for CPU helpers (M1b).** M1b runs ffmpeg for mastering and
  encoding (PLAN §9.8–§9.9). Cancel, timeout and quit are already fixed: on a timeout or a cancel
  the engine sends SIGTERM, waits 10 s, then abandons the helper and logs it, and the next start's
  sweep removes it as a lease-free orphan (§3.3, L1016–1023); quit gives CPU work 10 s, then stops
  its helper as §3.3 says and leaves its `.part` files (§4.6 step 2, L1304–1306). Two things are
  missing. §10.4.8's role table (L5111–5115) lists only Engine, Host and Server, so no row matches
  the CPU helper that §3.3 says the sweep removes. And no part of SPEC v1 sets the per-job timeouts
  for mastering, encoding, decoding or loudness that §3.3 relies on (spec-a G19). (§10.4.4's pointer
  to "open questions, §20", L5032–5033, finds no such question in §20.)
- **G5. More than one model root (M1, only if M1 downloads a model).** The owner's rule of
  2026-12-16 puts every new model in `E:\AI Models` and asks M1's model manager to "support more
  than one model root, or a per-model link" (`docs/STATUS.md:161-173`). §8.2 (L3239) and §8.7.1
  (L3470–3472) fix one `VOXPOP_MODELS` root, and §9.2 checks one (L4071). M1's NQ steps need no
  download (pYIN, and the Silero VAD bundled with faster-whisper), so this may wait for M2's
  Parakeet and ECAPA.
- **G6. RoboStock in the guard's apps table (M1a).** The owner allowed VoxPop's GPU work beside
  RoboStock's idle worker (`python -m robostock.cli worker`, an idle context of about 2.7 GB;
  `docs/STATUS.md:175-186`), and window 1's idle baseline includes it. §10.8.5 has no RoboStock row,
  and adding one "is a SPEC change" (L5482–5483). If the baseline is measured again without
  RoboStock (an owner to-do), its 2.7 GB is above the 1,536 MiB threshold, and it shows as
  `unknown`, which can be proceeded only once and never remembered (L5522–5523): every context
  creation would ask.
- **G7. A render's progress and ETA (M1b).** §10.5.5 defines wait estimates for interactive
  requests only (L5220–5222), and §8.8's `progress` is per command. PLAN wants an ETA "from learned
  speed, shown beside the proof-listening time" (§9.5, L819–820) and progress on every long job
  (§15, L1684–1685). Neither §8 nor §10 says where a chapter's ETA comes from (it may belong to §6
  or §12).
- **G8. Moving NQ to the GPU during M1 (M1c).** If calibration moves NQ to GPU fp16 (PLAN §15 M1c,
  L1679–1680), every engine's checks change judge and lane at once, and Tier 1 then needs
  chapter-level passes (§10.6.1, L5287–5289). §10 doesn't say what happens to checks already queued
  on the CPU lane (M0 leaves them there, FU L54), or which class a clip check or a chapter proof
  gets on a GPU `nq` host: §10.5.2 names previews and renders, not these (L5167–5168).

## Conflicts

Places where a contract M1 will use clashes with PLAN v0.3, with another part of SPEC, or with M0's
code as built.

- **C1. Chapter proof against §10.4.1's caps (M1b, M1c).** §10.4.1 gives `asr.transcribe` "(GPU or
  CPU)" a maximum hold of 600 s (L4973) and refuses a request whose `expected_s` exceeds it
  (L4965–4966); the default is 1.0 s per audio second, so on a GPU `nq` host any master over 10
  minutes is refused until 5 samples are learned. PLAN transcribes "each master" whole (§9.8,
  L943–945), a delivered file may run to 119 minutes (L956), and M1c may move NQ to the GPU
  (L1679–1680).
  The code differs again: with no `expected_s`, the timeout is the 600 s cap (`arbiter.py:2032-2035`),
  so at the measured GPU RTF of 0.140 (`docs/STATUS.md:78`) a proof of a master longer than about 71
  minutes is marked hung, not refused. One whole-chapter section would also hold the lease for
  minutes, against §10.3.5's "One command per section" (L4864–4866). On the CPU, the code uses
  §8.11.2's bound instead of this row (`worker_client.py:726-727`). M1 must choose: a proof in
  windows of a few minutes, aligned and joined, or a proof-specific bound.
- **C2. Composed sidecars that "survive gain", against mastering (M1b).** §9.4 reserves "composed
  sidecars, with a key that survives gain, for assembled masters" (L4203–4204). PLAN's master is not
  the takes plus gain: it adds pauses, a constant bed under the speech, an 80 Hz high-pass, gentle
  compression and a true-peak limiter (§9.8, L892–931), at 44.1 kHz/24-bit (§9.9, L966), so the
  fake's 24 kHz takes are resampled too. No gain-invariant key of the takes matches the master. The
  sidecar needs the finished master's own key, written in fake mode after mastering, with each word
  moved to its segment's place in the master.
- **C3. Fault tokens and manuscripts (M1b).** §9.5.1: "the dispatcher removes every token before
  anything else reads the text, so normalisation, the expected spoken text ..., the take's spoken
  text and the host's `text` never contain one" (L4214–4217). For a book, import, segmentation and
  normalisation read the manuscript long before dispatch (PLAN §9.1–§9.4; §15 M1b, L1652–1655), and
  the segmenter must not count or split a token. The rule needs a manuscript form, for example
  tokens lifted out at import into a per-segment fault list.
- **C4. Chrome notifications (M1b).** §10.10.7: "the UI raises a Chrome notification for the same
  ones" as the tray (L5831–5832). §18.6.5: Chrome notifications "only for events §10 doesn't cover
  (finished runs and the overnight summary)", arriving in M1b (L9686–9691). PLAN §4.4 wants
  incidents, a paused lane and finished runs to raise "a tray or Chrome notification" (L264–265).
  M0 follows §18: `notify.ts` is unused and the tray shows §10's notices.
- **C5. The GPU policy settings (M1).** §10.12 makes VRAM and RAM headroom (raise only), idle unload
  (5–60 min) and minimum residency (0–60 min) editable (L5915, L5919–5920; also §10.7.3,
  L5358–5361). §6's settings table has `idle_unload_s` at 60–86,400 s (L2594) and no headroom or
  residency key; the code follows §6 (`settings.py:116`; FU L48).
- **C6. The remembered guard choices (M1).** §10.8.6 stores `gpu.proceed_while_loaded` =
  `{app key: instant chosen}` (L5518–5520), and an incident note's `card` carries
  `proceed_while_loaded: {app: instant}` (§10.10.6, L5816). §6 stores `gpu_guard_decisions` =
  `{app: "wait" or "proceed_unproven"}` (L2597), and the code follows §6 with no instant
  (`settings.py:119`; FU L147).
- **C7. The three `gpu.*` settings (M1).** §10 names `gpu.idle_baseline`, `gpu.wedged_at` and
  `gpu.versions` as §12 settings (L5455, L5649, L5779); §6's settings table doesn't list them, and
  the code writes them without registering them, so every settings read logs a warning (FU L41,
  L72). M1's Settings drawer reads settings often.
- **C8. The idle baseline's size (minor).** §10.8.3 and §10.12 say 60 samples (L5453–5454, L5914);
  §17 says 120 (L8982), and window 1 took 120 (`done/w1-preflight-baseline.md:32`).
- **C9. "Release the GPU lease anyway" (M1).** §10.9.6 offers it "(§6)" (L5642–5643); neither §6
  nor the code has it (`routes/gpu.py`). M1's real renders are the first time a real wedge can
  happen.
- **C10. Progress names (M1a).** §8.6: `progress` lists "the commands for which the model reports
  progress" (L3398); the registry lists `synthesize` and `transcribe` (`registry.py:313, 320`;
  FU L65). Forwarding progress in M1 needs one form.
- **C11. The capability manifest isn't served (M1a; code against SPEC).** §8.6: the manifest is
  "this object plus the kit's measured probe results", and the UI and API offer only params with a
  measured effect (L3372–3377). The engine reads `<repo>/capabilities/` (`registry.py:411`), but
  window 1 wrote `engine/voxpop_engine/capabilities/chatterbox.json`, so the measured load time,
  call time, determinism and safe length aren't served (`done/w1-decide.md:110-111`). M1a's Engine
  room and button waits depend on them.
- **C12. Names that differ between §10 and §12 (known errata).** `infra_incidents` (§10.9.3, L5586)
  is `infra_attempts` in the schema (`sql/schema_v1.sql:593`); the `incidents` row's `detected_at`,
  `ended_at` and `outcome` (§10.10.6, L5826–5827) are `opened_at`, `closed_at` and `state`
  (`sql/schema_v1.sql:624-647`). M1b's overnight summary reads both. The errata fold (workflow 2)
  may already settle these.
- **C13. `spk.embed`'s milestone (scope, not a clash).** §8.16 groups `spk.embed` (ECAPA) with VAD
  and pYIN as "M1–M2" (L4004–4005); PLAN puts the voice-consistency triggers in M2 (§15 M2,
  L1704–1706), and ECAPA needs torch, which the `nq` environment excludes in M0
  (`setup/envs/nq/requirements.in:1`; SPEC §14.1, L7886 and L7896–7897); adding it is an M2 decision.
  M1 should build only VAD and pitch.
