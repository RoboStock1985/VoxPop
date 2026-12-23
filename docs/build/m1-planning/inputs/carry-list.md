# Carry list: what M0 leaves open for M1's plan

Written 2026-12-22 by the carry-list gatherer of workflow 1 (`voxpop-m1-gather`,
`docs/build/m1-planning/README.md`). Read-only work: no code, SPEC, PLAN or WSL file was changed.

Status: complete (2026-12-22). Sections A to G are final.

## Sources and method

- **Sources:** `docs/build/followups-open.md` (the sweep of 2026-12-15, with one line added on
  2026-12-22); the Follow-ups and Decisions of the 24 done files written after 2026-12-15 12:00
  (e2e-slice-status, fault-cuda-incident, fault-engine-killed, fault-foreign-holder,
  fault-fork-cpu-isolation, fault-hung-host, fault-vram-poison, fixture-db, m0-fake-exit,
  spec-module-map, w1-decide, w1-golden, w1-nq-probe, w1-parity-smoke, w1-preflight-baseline,
  w2-build-zonos3-ggml, w2-env-zonos3, w2-spike-chatterbox-v3, w2-spike-qwen3tts,
  w2-spike-voxcpm2, w2-spike-zonos3-cuda, w2-spike-zonos3-ggml, w2-wrapup, worker-orphans), and the
  errata files those Decisions point to, read for code changes only; `docs/STATUS.md` lines 70-133
  (M0 section and owner to-do); `docs/research/2026-12-16-gpu-window-1.md` and
  `docs/research/2026-12-16-gpu-window-2.md`.
- **Checking:** each item was checked against the tree on 2026-12-22 with grep, file reads and
  file dates. Since the sweep, only these code files changed (all on 2026-12-16 or 2026-12-17):
  `backends/faster_whisper.py`, `worker_client.py`, `envcheck.py`, `config.py`,
  `tools/spike/spike_voxcpm2.py`, `tools/spike/spike_zonos3.py`, their tests, the capability
  manifest and the fixtures. So an item in any other file is open unless a row says otherwise.
- **Still open:** "checked" means the code or a file on disk was read and shows the gap; "assumed"
  means no record says it was done, but it could not be shown in the code (for example, a flaky
  test, or a log that lives in WSL, which was not running and was not started).
- **Paths:** engine code is under `engine/voxpop_engine/` unless a path says otherwise; `done/`,
  `spec-errata/` and `followups-open.md` are under `docs/build/`. "Note w1" and "note w2" are the two
  window research notes above.
- **Size:** S is under one build unit (about 15 minutes of agent time: a few lines and a test); M is
  one or two units; L is several units or a slice's own feature.
- **Order:** section A first (it blocks M1a), then B (the rest of M1), C (shell and maintenance),
  D (the owner), E (later milestones). F lists what the sweep had open but is now closed; G says
  what was left out.
- **Count:** A 21, B 14, C 43, D 22, E 11: 111 rows.
- **In short:** A1-A9 are M1a's own work. A10-A16, A18 and A20 are small fixes (all S) that one
  shell unit can take before M1a's first real lines. A17 and A19 are GPU-safety changes (M); A17
  and A6 wait for the owner's rule, and A21 is the owner's answer. B1 must land before M1's first
  schema change, and B2 before M1's exit.

## A. Items that block M1a

M1a is "Booth" [PLAN §15 (lines 1644-1650)]: perform a line on Chatterbox parity, takes with NQ
badges, circle, export, a first voice, waits shown on the button, the Engine room with only tested
controls; done when the owner uses it for real lines and no take shows "passed" without a check.

### A.1 M1a's own scope, carried from M0

| # | Item | Evidence | Still open | Home | Size | What it blocks |
|---|---|---|---|---|---|---|
| A1 | Voices end to end. The arbiter already takes a `prepare` step and retries as `<id>.r2` (`arbiter.py:29-30`, `:269-347`), but the flow always sends `voice_key: None` (`scheduler.py:816`), and `voice.prepare` has never run on a real reference clip (no owner kit, M0-PLAN D13). | `followups-open.md:153`; `done/w1-parity-smoke.md:111` | Yes, checked | M1a | L | "A first voice" [PLAN §15 (line 1647)]. Real mode has no voice, so the owner sees an empty Booth (`STATUS.md:96-99`) |
| A2 | The Booth parts M0 left to M1a: `/preview`, renders, the circle route, presets, the waveform route's peaks (still `[min, max]` pairs, `audio.py:173-185`) and project base seeds (`seeds.new_base_seed`, `seeds.py:102`, has no caller). | `followups-open.md:153-156`; the route list in `routes/booth.py:250-358` | Yes, checked: no such routes | M1a | L | "Takes with NQ badges; circle; export" [PLAN §15 (line 1645)] |
| A3 | Take writer: store the adapter's `engine` block with the take, the patch version as the recipe's `patch_set`, and consider flagging `hit_token_cap` (SPEC §15.4 item 6, §12.5.2). Needs A11 first. | `followups-open.md:45`; `takes.py:308-319` reads only `ready.get("patch_set")` | Yes, checked | M1a | M | Each take's full provenance [PLAN §15 (line 1593), rule 6] |
| A4 | Raw state words in the Booth: `statusOf` prints a state it doesn't know as the raw word, such as `dispatched` (`ui/src/screens/booth/BoothPreview.tsx:40-52`). A words table is needed. | `followups-open.md:81`; `done/e2e-slice-status.md:25` | Yes, checked | M1a | S | "Waits shown on the button" [PLAN §15 (line 1649)] |
| A5 | NQ reason words: the engine passes the circled check's first reason code as it is (`views.py:231-244`), and the Booth shows it raw as the badge's title (`BoothPreview.tsx:111`, `:145`). | `followups-open.md:88` | Yes, checked: no words table | M1a | S | "Takes with NQ badges" [PLAN §15 (line 1645)] |
| A6 | Output over full scale. Chatterbox goes over 0 dBFS often: 11 of 30 golden cells in each run, peak +1.2 dBFS; in window 2, Multilingual V3's `p01` had 117 clipped samples. The take writer already applies one gain to −0.1 dBFS (`audio.py:253-280`), and NQ turns that `encode_gain` pass into a QC flag (`nq.py:268-280`), so the first real Booth take came out `listen` for that alone (`STATUS.md:119-120`). Decide: a limiter or peak normalisation, and whether `encode_gain` alone should make a take `listen`. | `done/w1-golden.md:134-135`; `done/w1-decide.md:129-130`; note w1 lines 58-60; `spec-errata/w1-golden.md:65-76` | Yes, checked: no decision recorded | Owner decides; then M1a | S | Meaningful NQ badges: today many real takes would show `listen` |
| A7 | The perf store is fed only in part. Per-take metrics are written: each finished generate folds `sec_per_char`, `rtf`, `bytes_per_s` and `vram_peak_mb` into `perf_stats` (`states.py:282-292`). `load_s`, the RAM metrics (`rss_load_peak_mb`, `rss_steady_mb`) and the lifecycle metrics are not written; nothing reads `perf_stats` (`get_perf`, `states.py:171`, is called only by tests); and `wire_gpu` gets no `CostBook` (`wiring.py:707-718`), so waits come from host bounds. Also unwired: admission's RAM figures (per engine or per model?), `ram_peak_mb` from `VmHWM` and `VmRSS` 60 s later, the `rtf` median for `SpillWatch.check`, measured peaks and the manifest's weight bytes for admission, and perf metrics for teardown, settle, spawn and a first start's compile (SPEC §12.4.6). | `followups-open.md:49-50` | Yes, checked | M1a (a perf-store unit) | M | Wait estimates on the button [PLAN §15 (line 1649)]; M1b's queue ETAs |
| A8 | The status chip is fed only partly: `chip_view` fills stopping, paused, lease wait, rendering and idle. The hung-host, incident, breaker, checker, sleep, memory, foreign-app, loading and mastering rows are not fed, so in the incident test the chip said "Ready" while the breaker had paused the lane. | `spec-errata/e2e-slice-status.md:13-16`; `done/e2e-slice-status.md:23`; `followups-open.md:61` | Yes, checked: `routes/state.py` `chip_view` | M1a (engine and UI) | M | Real use of the Booth: a paused or hung lane must show (SPEC §18.8) |
| A9 | Real mode has nothing to do until voices exist. The owner found the real window "mostly a blank screen" (2026-12-22), and the desktop shortcut is back on `VoxPop.exe --fake`. When M1a lands, run `setup\install.ps1` without `-Fake`; the first-run checklist and empty states offer only what's built [PLAN §15 (line 1643)]. | `STATUS.md:96-99`, `:125-128`; `spec-errata/m0-fake-exit.md:6-13` | Yes, checked | M1a (its exit step) | S | M1a's "done when you use it for real lines" [PLAN §15 (line 1650)] |

### A.2 Fix before M1a's first real lines

| # | Item | Evidence | Still open | Home | Size | What it blocks |
|---|---|---|---|---|---|---|
| A10 | The capability manifest isn't read: `registry.DEFAULT_CAPABILITIES_DIR` is the repo root's `capabilities/` (`registry.py:411`), which doesn't exist. Window 1 wrote `engine/voxpop_engine/capabilities/chatterbox.json` (M0-PLAN D6). The engine still serves the provisional 120 s call, 180 s load and determinism `not_run` (`registry.py:420`, `:435`), not the measured 64 s, 137 s and `seed_reproducible`. Make sure the JSON ships with the package. | `done/w1-decide.md:110-111`; `spec-errata/w1-decide.md:7-26`; note w1 lines 125-128 | Yes, checked | M1 shell unit | S | Waits on the button and the Engine room's tested controls [PLAN §15 (line 1649)] |
| A11 | Provenance from the real host: `build_ready` drops the adapter's `patch_set` and `adapter_version` (`gpu_worker.py:719-738`; the adapter gives them at `backends/chatterbox.py:263-268`), so a real take's recipe has `patch_set` null (`takes.py:315`; SPEC §12.5.2). `tts.generate`'s `done` has no `engine` block (`gpu_worker.py:648-656`; SPEC §15.4 item 6), so `speech_tokens` and `hit_token_cap` survive only in the host log. Optional: device memory after the CUDA context in `load`. | `followups-open.md:43`; `done/w1-parity-smoke.md:112-117`; `done/w1-golden.md:110-112`; `done/w1-nq-probe.md:83-84`; `STATUS.md:110` | Yes, checked | M1 shell unit (`gpu_worker`) | S | A3; full provenance on real takes |
| A12 | Unregistered internal settings: `gpu.versions`, `gpu.idle_baseline` and `gpu.wedged_at` are not in the registry (`settings.py:113-132`), so every settings read logs "ignoring stored setting … unknown key" (`settings.py:157-160`): 1,289 warnings in 3 minutes on 2026-12-18. Register them as internal and read-only, and warn once per key. | `followups-open.md:41`, `:72`; `done/w1-preflight-baseline.md:86-87`; `done/m0-fake-exit.md:67-70` | Yes, checked | M1 shell unit | S | Usable engine logs in real mode |
| A13 | The version record is compared but never stored: `wiring.py:657-661` reads the setting `gpu.versions`, but nothing writes it, so a driver, WSL kernel or torch change never pauses the lane (SPEC §10.10.5). | `followups-open.md:41` ("store the version record at start") | Yes, checked: no writer in `engine/` or `tools/` | M1 shell unit | S | GPU safety after a driver update [PLAN §6 (line 380)] |
| A14 | `last_user_action` is never recorded: `wiring.build` passes none to `wire_gpu` (`wiring.py:707-718`; the parameter is at `host_pool.py:1795`). A live engine always counts the owner as away, so breaker B2 trips at the second incident (SPEC §10.9.4). Record the last state-changing UI request and pass it in. | `followups-open.md:40`; `done/fault-cuda-incident.md:25-27`; `done/fixture-db.md:10` | Yes, checked | M1 shell unit | S | Correct incident handling while the owner works in the Booth |
| A15 | The Settings drawer isn't mounted: `ui/src/App.tsx:75-77` shows a placeholder, and `SettingsDrawer` (`ui/src/shell/SettingsDrawer.tsx:156`) is mounted only in the gallery. The chip's "GPU settings" should open Advanced > GPU. Settings > About links `/gallery.html` (`SettingsDrawer.tsx:293-296`), which the engine doesn't serve (no route in `app.py`). | `followups-open.md:71`, `:80`; `done/e2e-slice-status.md:22` | Yes, checked | M1 shell unit | S | Reaching Settings and Advanced > GPU in the real app |
| A16 | `TtsHost._load`'s failure path re-raises `from None` (`gpu_worker.py:551-559`) but keeps `__context__`, whose frames hold the failed call's tensors, so `free_memory` after `oom` can't free them. The Chatterbox adapter clears its own (`backends/chatterbox.py:321`). | `followups-open.md:44` | Yes, checked | M1 shell unit | S | Recovery after an out-of-memory load |
| A17 | A host start-up failure counts as a device incident. "No CUDA-capable device" before any context (2026-12-16, `i_82897b9925a7d5c8`) should be a start-up failure. Also "no kernel image is available" (an arch mismatch, not a sticky device error) is classed `cuda_fatal` by SPEC §8.12.3's markers. SPEC §10.9.1 counts any fatal `cuda` error as `cuda_error`, so SPEC changes too. | `done/w1-nq-probe.md:78-80`; `spec-errata/w1-nq-probe.md:158-160`; `done/w2-spike-zonos3-cuda.md:224-225`; `spec-errata/w2-spike-zonos3-cuda.md:98-113`; `STATUS.md:109` | Yes, checked: `incidents.py` and `host_pool.py` unchanged since the sweep | Owner decides the rule; then an M1 GPU-safety maintenance unit | M | False breaker trips on real starts |
| A18 | No T1 test decodes a real FLAC through `judge_audio()` (`backends/faster_whisper.py:181`) in the `nq` env. T0 never reaches PyAV, which is how the PyAV 19 clash passed every test. | `done/w1-nq-probe.md:76-77`; `done/w1-golden.md:122`; `STATUS.md:107` | Yes, checked: no test names `judge_audio` | M1 maintenance | S | Trust in NQ gate v1's real checks [PLAN §15 (lines 1645-1646 and 1650)] |
| A19 | The guard ignores an unmatched compute-only context: `unmatched_compute` is collected (`guard.py:551`, `:601`, `:954`) but doesn't make the verdict busy, so an unknown app with a CUDA context (RoboStock's worker, a RoboStock test run) passes. With no idle baseline the guard says `not_measurable` and lets a new foreign compute app go by. Count such a context as `unknown`. | `spec-errata/w1-preflight-baseline.md:7-19`; `spec-errata/w2-spike-zonos3-cuda.md:164-172`; `done/w1-preflight-baseline.md:102-104` | Yes, checked: `guard.py` unchanged since 2026-12-09 | M1 GPU-safety maintenance | M | Safe real use while the owner's other GPU apps run [PLAN §6 (line 380)] |
| A20 | The real-mode start was never timed: whether step 13's `nvidia-smi` queries fit the 5 s start budget. The first real start (2026-12-17) worked, but no timing is recorded. | `followups-open.md:24`; `STATUS.md:118-121` | Yes, assumed | M1a (its first real-mode unit) | S | A slow real start failing the launcher's wait |

### A.3 An owner decision M1a needs (A6 is another)

| # | Item | Evidence | Still open | Home | Size | What it blocks |
|---|---|---|---|---|---|---|
| A21 | `exaggeration`: pace or style? It changes pace measurably but fails SPEC §17.7's style metrics, so it is hidden. If it counts as pace, M1a offers it. The blind A/B (about 10 minutes) is optional. | `done/w1-decide.md:114-115`; `spec-errata/w1-decide.md:28-48`; note w1 lines 108-112 | Yes, checked: no answer recorded | Owner | S | Which controls M1a's Engine room shows |

## B. Needed in M1 after M1a (M1b, M1c and M1's exit)

| # | Item | Evidence | Still open | Home | Size | What it blocks |
|---|---|---|---|---|---|---|
| B1 | The pre-migration backup: when the library comes from the stored setting, the database opens with `backups_dir=None` (`__main__.py:460-462`), so a migration at that open has no backup. Read the stored library before opening the database. | `followups-open.md:70` | Yes, checked | The first M1 unit that changes the schema | M | Any M1 schema change, M1a's too if it needs one |
| B2 | There is no upgrade-check tool: neither `tools/db_upgrade_check.py` nor `tools/check_upgrade.py` exists (M0-PLAN E7: M1 picks the name), and `dbcheck.check_database` (`dbcheck.py:292`) has no caller. The Settings endpoint should call it too. | `followups-open.md:52`; `docs/build/M0-PLAN.md:127` | Yes, checked | M1 maintenance | M | M1's exit: the upgrade must pass on `m0-exit.db` and a copy of the latest backup [PLAN §15 (lines 1581-1583); SPEC §9.12, §12.10] |
| B3 | dbcheck flags `perf_stats.voice_id = ''`, the "no voice" sentinel; `engine/tests/test_db_upgrade.py:30-34` filters that finding. Skip the sentinel, then drop the filter. | `followups-open.md:51`; `done/fixture-db.md:10` | Yes, checked | With B2 | S | A clean upgrade report |
| B4 | `states.TAKE_COLUMNS` lacks `adopted` (`states.py:194-198`); recovery has a shim. | `followups-open.md:53` | Yes, checked | M1b (storage safety) | S | Recovery and reconcile writing through `states` |
| B5 | Log retention: 14 days for `kernel-*.log` and `lease-*.jsonl`, and a rule for `logs/incidents/` (SPEC §10.10, §13.9). Only the hourly rolling record is pruned (`evidence.py:893-899`). | `followups-open.md:69` | Yes, checked | M1b (storage safety, with the purge) | M | Disk use over long renders |
| B6 | The 30 % parity slowdown while the CPU judge runs: run B's RTF rose from 0.73 to 0.96 with the judge working beside it, and the judge ran at RTF 1.05 under load. M1's scheduler should allow for it. | `done/w1-decide.md:129-130`; note w1 lines 37-41; `spec-errata/w1-decide.md:130-137` | Yes, assumed: the scheduler is unchanged | M1b (the render queue) | M | Chapter render times and ETAs |
| B7 | M1b parts deferred by design: `cancel_run` (the chip offers it, `chip.py:200`, but there's no route), an in-memory event path for chapter renders, keeping chapter takes away from `booth` subscribers, the `run_finished` and `overnight` alerts (titles only, `evidence.py:168-169`), and step 8's reconcile. | `followups-open.md:156-158`; `done/e2e-slice-status.md:22` | Yes, checked: no route | M1b | L | M1b's queue and storage safety [PLAN §15 (lines 1656-1663)] |
| B8 | M1 parts deferred by design: backups on approval, on restore and by hand, with the release version; the circle and new-text-revision transactions must call `recompute_segment_state_cx` (the NQ-result one already does, `nq.py:467`). The queue's pause and resume routes exist (`routes/booth.py:337-342`); cancelling a run is B7's `cancel_run`. | `followups-open.md:158-159` | Yes, checked (the NQ part is closed) | M1b and M1c | M | Storage safety; segment states after a circle or a text edit |
| B9 | `config.Paths.library_dir` and `Paths.ensure()` still use LyreBird's `Library/` folder (`config.py:183-198`); only tests call `ensure()`. SPEC puts projects in `Projects/<slug>_<id6>/` (SPEC §13.2). | `followups-open.md:66`; `done/library-paths.md:5` | Yes, checked | M1b (projects) | S | A stray `Library/` folder in the owner's library if anything calls `ensure()` |
| B10 | NQ placement: rule R1 set `cpu_int8` only provisionally (no H set); M1c re-decides it with about 300 labelled segments (SPEC §16.8). | note w1 lines 22-24; `done/w1-decide.md:13-17` | Yes, by design | M1c | M | M1c's NQ calibration [PLAN §15 (lines 1674-1680)] |
| B11 | A queued `check` left in lane `cpu` from a GPU-placement run isn't re-laned: only a new take's check is moved (`scheduler.py:865-870`). | `followups-open.md:54` | Yes, checked | M1c | S | Changing `nq_placement` with checks queued |
| B12 | A GPU check that errors fails its item instead of becoming a `not_run` check: `apply` records only a result (`scheduler.py:859-863`), while the CPU runner records `not_run` (`scheduler.py:938-952`). `at: load` faults can't ride on the arbiter's own `load`. | `followups-open.md:55` | Yes, assumed: code unchanged | M1c, if NQ moves to the GPU | M | NQ on a GPU host |
| B13 | SPEC §16.7's checks never provoked on the real libraries: CTranslate2's OOM text against `OOM_MARKERS`, a missing cuBLAS or cuDNN surfacing in `load`, a temperature-fallback take transcribed twice, and a sensible `vram_model_mb`. The no-CUDA check and the warm-up costs were measured. | `followups-open.md:27`; `done/w1-nq-probe.md:16-27` | Yes, assumed: window 1 doesn't report them | M1c (with a GPU-placement probe) | S | Trusting a GPU placement |
| B14 | The model manager: one model root only (`config.py:150`, `:168-169`, `:245-247`), and `setup/download_models.py` writes to `<home>/models` (`setup/download_models.py:36`). The owner's rule puts every new model in `E:\AI Models` (HF layout); support more than one root or a per-model link. Loads from E: are slow: Whisper turbo took 61 s, against 4.8 s from ext4. | `STATUS.md:112-117`, `:161-174` | Yes, checked | M1 maintenance (`STATUS.md:116` says M1) | M | Any new download (M4's engines, `pkuseg`, D12); not M1a |

## C. M1 shell and maintenance: engine, tests, tools, UI and setup

None of these blocks a slice by itself. They fit a shell unit at M1's start or small maintenance
units between slices.

### C.1 Engine

| # | Item | Evidence | Still open | Home | Size | What it blocks |
|---|---|---|---|---|---|---|
| C1 | `engine_code_sha256()` should be pinned at engine start. It is first called at the first host start (`worker_client.py:94-102`, `:980`), so code edited before then isn't caught. | `followups-open.md:62` | Yes, checked | M1 shell unit | S | `code_mismatch` for code edited after the engine started |
| C2 | `interop.set_tool_env()` is never called (`interop.py:36-42`), so the guard's PowerShell scan runs without the identity marks. | `followups-open.md:63` | Yes, checked | M1 shell unit | S | Telling VoxPop's own interop processes apart |
| C3 | Admission headroom settings: `vram_headroom_mb` (default and minimum 3072) and `ram_headroom_mb` (4096) are not settings (`settings.py:113-132`), so `Headroom.from_settings` (`admission.py:332-336`) always reads the minimums. | `followups-open.md:48` | Yes, checked | M1 shell unit (settings) | S | Raising headroom from Settings > Advanced |
| C4 | The OOM-killer order (SPEC §10.7.4), ffmpeg half: nothing wraps ffmpeg with `choom_argv(argv, 700)` (`admission.py:865`, no caller; M0 starts no ffmpeg). The CPU NQ worker already runs at +500 from spawn (`worker_client.py:75`, `:852`; written at `protocol.py:2532`; asserted by `test_worker_client.py:316-318`), so `admission.raise_oom_score_adj` (`admission.py:870`) is an unused duplicate to drop. LyreBird's `gpu.vram_check` (`gpu.py:708`) is still there with no importer. | `followups-open.md:49` | Yes, checked | M1 maintenance; the ffmpeg part with M1b's mastering | S | Which process the kernel kills first when RAM runs out |
| C5 | The real `nq_worker` runs as `__main__`, so importing it by name makes a second copy; a shim covers it (`backends/faster_whisper.py:61-72`). Move the fix into `nq_worker` (or the adapter types into `backends/__init__.py`) and add a real-mode subprocess test. | `followups-open.md:42` | Yes, checked | M1 maintenance | S | — |
| C6 | Routes: no literal `drain_s` in the shutdown response (`routes/admin.py:277-287` returns `drain`); `admin_eta` has no producer (`routes/admin.py:142`); `hosts_info` carries only `fake` (`routes/gpu.py:76`); `nq.host_state` is always `absent` (`routes/gpu.py:78-79`); the settings PATCH never passes `residency_probe_passed` (`routes/state.py:111`); `nq_placement` is read at start only (`wiring.py:722-723`). | `followups-open.md:59` | Yes, checked | M1 shell unit (routes) | M | The launcher's ETA; the GPU view's NQ host; changing the placement without a restart (M1c) |
| C7 | The engine's state lacks paths, `schema_version`, `lease_dir` and weights, which Settings already reads (`ui/src/shell/SettingsDrawer.tsx:211-213`). There is no `reduce_motion` setting, no open-folder route and no THIRD_PARTY_NOTICES modal from Settings > About. | `followups-open.md:89` | Yes, checked | M1 shell unit | M | A complete Settings > About and Advanced |
| C8 | The settle's step 4 ends "settled (unexplained)" while VoxPop's own just-exited host still holds VRAM, if the guard calls it foreign. The fake guard does the same with a dead host's reservation (`spec-errata/fault-vram-poison.md:9-15`). Consider discounting the stopped processes' own memory (SPEC §10.9.5). | `followups-open.md:58` | Yes, assumed: `incidents.py` unchanged | M1 GPU-safety maintenance | M | Accurate settle verdicts |
| C9 | Guard matchers and fixtures: ChapterStream's backend runs as `uvicorn main:app`, which `chapterstream-whisper` (`foreign_apps.py:176-179`) doesn't match; ComfyUI's match was never confirmed; the PowerShell scan fixture is written from documented behaviour, not recorded (`engine/tests/fixtures/guard/powershell.json`, its `_about`); the per-process counters `\GPU Engine(pid_<pid>*)` and `\GPU Process Memory(pid_<pid>*)` could check an allowed foreign app; the scan could run beside the samples (a run takes 5–8 s). | `spec-errata/w1-preflight-baseline.md:59-79`; `spec-errata/w1-golden.md:87-98`; `followups-open.md:21` | Yes, checked: those files unchanged since 2026-12-09 | M1 GPU-safety maintenance (with A19) | M | Recognising the owner's other GPU apps |
| C10 | The WSL `nvidia-smi` version parse fails on driver 617.68: every window run logged "… no 'NVIDIA-SMI ... Driver Version ... CUDA Version' header" (`gpu.py:282`), so the version record's `wsl` half is an error. The six `gpu-readings` fixtures (`engine/tests/fixtures/gpu/`, 2026-12-09) are still not real recordings; confirm the invalid-field message and exit code 2; add a read-only real query test under `tests_gpu/`. | `done/w2-spike-chatterbox-v3.md:131-133`; `done/w2-spike-qwen3tts.md:126`; `followups-open.md:22` | Yes, checked: `gpu.py` unchanged since 2026-12-09 | M1 GPU-safety maintenance (with A13) | S | The WSL half of the version record |
| C11 | LRU eviction at `load` for a host holding several models: the lifecycle `load` step carries no `evict` list (`arbiter.py:1656-1660`); the arbiter unloads only after an admission shortfall (`admission.py:496-509`, `arbiter.py:2118-2120`). | `followups-open.md:46` | Yes, checked | M1a if one host must hold two models (such as the Lab-only Multilingual V2); otherwise M4 | S | A second model in one host |
| C12 | `XDG_CACHE_HOME` is set (`hostenv.py:51`) but not created before the host starts (only `HOME` is, `hostenv.py:101-103`), so the watermarker warns that its kernel cache "could not be created" and turns it off. | `done/w1-parity-smoke.md:121-124` | Yes, checked | M1 maintenance | S | — (harmless now) |
| C13 | `envcheck --mode full` has no weights check for `chatterbox`: `WEIGHT_MODELS` lists only `nq` (`envcheck.py:362-366`). | `spec-errata/w1-preflight-baseline.md:97-103`; `done/w1-preflight-baseline.md:90-91` | Yes, checked | M1 maintenance | S | A bad parity weight file is caught only at load |
| C14 | envcheck's JSON has `"cuda_archs": []`, hard-coded (`envcheck.py:479`), while the `cuda_arch` check passes. | `done/w2-env-zonos3.md:124-125` | Yes, checked | M1 maintenance | S | — |
| C15 | No T0 tests for the two envcheck fixes made in window 2: a module that prints on import must leave stdout pure JSON (`stdout_to_stderr`), and `check_files` with a path two distributions ship. | `done/w2-spike-qwen3tts.md:138-139`; `done/w2-spike-zonos3-cuda.md:226-227` | Yes, checked: no test names them | M1 maintenance | S | Regressions in a window's preflight |
| C16 | The fakes: a bare `{{fault:asr_hang}}` doesn't hang through the engine, because the sidecar's `hang_s` is null and reads as "no hang" (`fake_tts.py:291`, `fake_asr.py:65-66`). `fake_tts._hang` could restore SIGTERM itself (the adapter does it now). | `followups-open.md:56`; `done/worker-orphans.md:132-135` | Yes, checked | M1 maintenance | S | Fault tests that need a hung check |
| C17 | `registry.ModelInfo.progress` holds `synthesize` and `transcribe` (`registry.py:313`, `:320`); SPEC §8.6 says command names. Code and SPEC change together. | `followups-open.md:65` | Yes, checked | M1 maintenance | S | — |
| C18 | `library._fsync_file`, `_fsync_dir` and `_link_no_clobber` are private names that `backup.py:22` imports; make them public. | `followups-open.md:67` | Yes, checked | M1 maintenance | S | — |
| C19 | Optional: `GpuStack.close(abandon_inflight=True)` to replace the drain's duplicate (`__main__.py:699-714`). | `followups-open.md:60` | Yes, checked | Optional | S | — |
| C20 | Optional: hosts that wait could import `lifecycle` and `config` up front (the first holder identification takes about 150 ms). | `followups-open.md:73` | Yes, assumed: `lease.py` unchanged | Optional | S | — |

### C.2 Tests

| # | Item | Evidence | Still open | Home | Size | What it blocks |
|---|---|---|---|---|---|---|
| C21 | Flaky `test_gpu_window_w2.py::test_a_hung_server_is_never_killed`: after it SIGKILLs the hung fake server, pytest still holds a descriptor of the lease's open file description, so `lab.lock_free()` (`engine/tests/test_gpu_window_w2.py:842`) fails. It failed again on 2026-12-16. | `followups-open.md:100`; `done/worker-orphans.md:129-131`; `done/w2-spike-qwen3tts.md:77-82` | Yes, checked | M1 maintenance | S | A green full suite at the end of each unit |
| C22 | `test_arbiter::test_at_most_one_command_in_flight` flakes under load (84 sends against 85 sections). | `followups-open.md:103` | Yes, assumed | M1 maintenance | S | The same |
| C23 | `test_slice.py`'s SSE reader thread (`engine/tests/scenarios/test_slice.py:55`) raises `AttributeError` when its response is closed under it (a warning, not a failure). | `followups-open.md:101` | Yes, assumed | M1 maintenance | S | — |
| C24 | `test_openapi.py` warns of duplicate operation ids for the `HEAD` twins of `/api/health` and the take audio route. | `followups-open.md:102` | Yes, assumed | M1 maintenance | S | — |
| C25 | A test that never stops its live engine holds its port lock until pytest exits. The launcher self-test and `npm run e2e` both use port 8694, so they must run one after another. | `followups-open.md:104`; `spec-errata/m0-fake-exit.md:32-37` | Yes, assumed | M1 maintenance | S | Running suites in parallel |
| C26 | `_quarantine/` is never exercised: no crash point leaves an unadoptable FLAC. | `followups-open.md:105`; `done/fault-engine-killed.md:23` | Yes, assumed | M1b (storage safety: a test with a corrupt write intent) | S | Proof of the quarantine path |
| C27 | `tests_gpu/conftest.py` `real_app_home()` doesn't expand `~` (`engine/tests_gpu/conftest.py:64-66`), so the listed T2 command reports `not_run` unless `VOXPOP_HOME` is spelled out. | `done/w1-parity-smoke.md:119-120`; `spec-errata/w1-parity-smoke.md:45-54` | Yes, checked | M1 maintenance | S | The next T2 run |
| C28 | The host-pool test's `Sampler.scan` can raise `IndexError` on a `/proc/<pid>/cmdline` that ends in `--home` (a process half-way through exec): `args[args.index("--home") + 1]` (`engine/tests/test_host_pool.py:144`) has no bounds check. Seen once. | `followups-open.md:57`; `spec-errata/fault-foreign-holder.md:17-19` | Yes, checked | M1 maintenance | S | A rare false failure in the full suite |
| C29 | The sister-app lease fixtures (`engine/tests/fixtures/lease/sister_holder.json` and `sister_waiter.json`, 2026-12-09) were written by hand. Replace them with bytes written by the patched LyreBird `gpu_lease.py`, now committed (`154858e`). | `followups-open.md:74` | Yes, checked: the files date from 2026-12-09 | Lease test owner (minor); VoxPop never runs LyreBird itself (`STATUS.md:603`), so the owner may need to supply the bytes | S | Proof that VoxPop reads the sister app's real format |
| C30 | The suites are timing-sensitive under parallel load (short sleeps, a 2 s cancel bound). For information. | `followups-open.md:106` | — | For information | — | — |

### C.3 The GPU-window tool (`tools/gpu_window.py`, unchanged since 2026-12-15)

| # | Item | Evidence | Still open | Home | Size | What it blocks |
|---|---|---|---|---|---|---|
| C31 | `find_baseline` compares `window_key` `(date, part)`, so window 2 skipped window 1's same-day baseline: the guard fell back to D11's test and `wrap_up`'s `memory_back` was `not_measurable`. Compare `(date, n, part)`, or read the setting `gpu.idle_baseline` through `Machine.baseline`. | `spec-errata/w2-spike-chatterbox-v3.md:6-22`; `done/w2-wrapup.md:122-124` | Yes, assumed | M1 maintenance, before the next GPU window | S | A second window on the same UTC day |
| C32 | A judge that transcribed nothing still reports `pass` (`judge_one`); it should be `fail` or `not_measurable`, named in the step's reason. | `done/w1-nq-probe.md:80-81`; `spec-errata/w1-golden.md:26-33`; `STATUS.md:108` | Yes, assumed | M1 maintenance, before the next GPU window | S | Trusting a window's judge results |
| C33 | `report`'s draft counts `wrap_up` as running. | `spec-errata/w1-nq-probe.md:270-276`; `done/w1-nq-probe.md:82` | Yes, assumed | M1 maintenance | S | — |
| C34 | Kit tooling: the H set's `label_checked` flag isn't in `kit.json`; the step's `rss_hwm_mb` is the last call's peak, not the load peak. | `done/w1-decide.md:121-122`; `spec-errata/w1-golden.md:78-85` | Yes, assumed | M1 maintenance, before the owner-kit window (D5) | S | The owner-kit window |
| C35 | Spike tooling: `list_caches` stops at 200,000 entries; `passage_record` should accept a `pieces` list; the JIT toolchain should be an explicit `Override`; `ram_load_peak_mb` sums `VmHWM` over every process, compilers included; `<step>/spike.json` isn't refreshed after `judge`. | `done/w2-spike-voxcpm2.md:130-133`; `done/w2-spike-zonos3-cuda.md:217-223`; `done/w2-wrapup.md:125` | Yes, assumed | M4 (the spikes are re-run there) | S | M4's spike records |

### C.4 UI and launcher

| # | Item | Evidence | Still open | Home | Size | What it blocks |
|---|---|---|---|---|---|---|
| C36 | The launcher's `ShowAlerts` decides by `UiClients` at poll time, not by the alert's `tray` field (`launcher/VoxPop.cs:4802-4812`; only `gpu_wedged` always shows, `:2496`). | `followups-open.md:83` | Yes, checked | M1 shell unit | S | Tray notices while a window is open |
| C37 | No node test covers `StateView.chip` or the `chip` event (handled at `ui/src/state/server.ts:53` and `ui/src/state/live.ts:204`). | `followups-open.md:82`; `done/e2e-slice-status.md:27` | Yes, checked | M1 shell unit | S | — |
| C38 | e2e gaps: no `document.fonts` check (SPEC §18.4); no Modal, confirm or Drawer coverage. (The reset icon exists: `ui/src/kit/icons.ts:38`.) | `followups-open.md:86-87` | Yes, checked | M1a UI, with the first screens that use them | S | — |
| C39 | Re-run the shot pack now that the Booth is mounted (the last pack, `%LOCALAPPDATA%\VoxPop\shots\20261210-095312Z`, has 4 entries pending), check the line and take selectors, and run `setup/make_icon.py --frames` for all icon sizes. | `followups-open.md:85`; `done/ui-shooter.md:13-17` | Yes, checked: no pack after 2026-12-10 | M1 shell unit, before the owner's sign-off (D10) | S | The sign-off |
| C40 | `LoadFailed` (`ui/src/shell/LoadFailed.tsx`) is used only in the gallery, not in the shell. Meter budget tones and a spend/unit Meter format are still to do. | `followups-open.md:90` | Yes, checked | `LoadFailed`: M1 shell unit; the Meter formats: M2 | S | Showing a room that failed to load |
| C41 | Tidy-ups: remove the unused `useUi.logOpen` (`ui/src/state/ui.ts:17`, `:43`, `:46`); drop `tests/setup.ts` from `ui/tsconfig.e2e.json:22`; optionally, stronger runtime shape checks per view. | `followups-open.md:91-93` | Yes, checked | M1 shell unit | S | — |

### C.5 Repo and setup

| # | Item | Evidence | Still open | Home | Size | What it blocks |
|---|---|---|---|---|---|---|
| C42 | The OpenAPI export is stale: `docs/api/openapi-v1.json` (2026-12-10) has no `chip` in `StateView` and no `chip` event. Re-run `tools/export_openapi.py` after each route change. | `followups-open.md:115`; `done/e2e-slice-status.md:24` | Yes, checked | M1 shell unit | S | An outside client reading the API [PLAN §15 (line 1595)] |
| C43 | Setup: warn about, or remove, a stale `envs/<env>.old-*` before a build; move `lock_pin_violations`' JSON update (`setup/setup-engine.sh:203`) into `env_tools.py lock-write`; optionally, the ggml and textnorm submodules as `build_only` sources in zonos3's lock; optionally, `--no-build`. | `followups-open.md:116-119`; `spec-errata/w2-env-zonos3.md:95-99` | Yes, checked | Owner, or a setup maintenance unit | S | — |

## D. The owner

Decisions, listening, recording, machine checks and commits. Claude may not do these, or needs
the owner's answer first (`STATUS.md:65-66`, `:599-607`).

| # | Item | Evidence | Still open | Home | Size | What it blocks |
|---|---|---|---|---|---|---|
| D1 | Commit VoxPop. **Done:** the owner committed M0 as `661b16f` ("VoxPop Development", 2026-12-22 15:43:58 UTC, 187 files), including the GPU units' fixes, `engine/voxpop_engine/capabilities/chatterbox.json` and the fixtures (`engine/tests/fixtures/db/m0-exit.db`, `.json`); `git status` is clean apart from `docs/build/m1-planning/`. When this list was gathered, 73 paths were uncommitted on top of `da9a21c` (2026-12-15). `STATUS.md:103` still lists the step as open. | `STATUS.md:103`; `git log` on 2026-12-22 | No (done 2026-12-22) | Owner | S | A clean base for M1's units; the hygiene test reads untracked files too (M0-PLAN D7) |
| D2 | Review every "decided by Claude" item and `docs/build/spec-errata/`. Among them: the ggml server built with CUDA 13.3; the judge's decode fix; the GPU NQ host's `CUDA_VISIBLE_DEVICES` rule; window 2's run-3 SIGTERM and its incident's classification. | `STATUS.md:102`; `done/w1-nq-probe.md:55-65`; `done/w2-build-zonos3-ggml.md:130-137`; `done/w2-spike-zonos3-cuda.md:234-236` | Yes, assumed | Owner | M | The decisions M1 builds on |
| D3 | Confirm the arbiter and incident choices listed in `followups-open.md:146` (what "Queue" means as a switch choice, reusing a clear guard verdict for up to 30 s, "Proceed once", the `<id>.r2` retry id, no retry of `oom` loads, the settle reading to 120 s, and the rest). | `followups-open.md:146` | Yes, assumed | Owner | S | — |
| D4 | The golden verdicts (about 15 minutes, no GPU): pass or flag each of run A's 30 renders, with defect types. `owner_verdict` is null in all 30 cells of `engine/tests/fixtures/golden/parity-v1-builtin.json` and in all 66 files of `engine/tests/fixtures/nq/20261216-w1/`. | `STATUS.md:100-101`; note w1 lines 103-107 | Yes, checked | Owner | S | NQ fixtures with verdicts, M1c's starting point |
| D5 | The owner kit: record `r01`, `g01`–`g10` and `p01` into `C:\Users\david\Music\VoxPop\Lab\m0-owner-kit\` (absent on 2026-12-22), then `kit-check --verbatim all`. It unlocks `parity-v1`, the H set and its label check, a real R2–R6 decision and the capability tests on the owner's voice, and lets M4 re-run the spikes on the owner's `r01`. Needs a short GPU window. | `followups-open.md:141`; note w1 lines 113-119; note w2 line 163 | Yes, checked | Owner, then a short GPU window | M | M1c's placement beyond rule R1; M4's spike re-runs |
| D6 | Re-measure the idle baseline with RoboStock's worker closed: the stored 2,676 MiB includes its idle CUDA context. Command: `gpu_window.py run --window <id> --only idle_baseline`. | `done/w1-preflight-baseline.md:105-107`; note w1 lines 90-92; note w2 line 162 | Yes, assumed | Owner closes RoboStock; then Claude | S | The guard's foreign-memory figure, which is wrong once that context goes |
| D7 | Read NVIDIA Control Panel's "CUDA - Sysmem Fallback Policy" (global and per program) for `--sysmem-fallback`: the one check of SPEC §17.2 not measured. | `followups-open.md:142`; `done/w1-preflight-baseline.md:29-31`, `:85` | Yes, assumed | Owner | S | The version record's `sysmem_fallback` |
| D8 | `nq_placement`'s values: `cpu` and `gpu` (`settings.py:118`; SPEC §6.7, frozen 2596) or `cpu_int8` and `gpu_fp16` (SPEC §16.4, frozen 8698–8700)? | `followups-open.md:145` | Yes, checked | Owner | S | M1c's placement setting |
| D9 | SPEC §10.8.6 wants the instant of each guard choice, but `gpu_guard_decisions` keeps only the choice (`settings.py:81-85`). Keep it so, or add the instant? | `followups-open.md:147` | Yes, checked | Owner decides; then M1 GPU-safety maintenance | S | — |
| D10 | Sign off the gallery, the icon, the splash PNGs and the shot pack (SPEC §18.11), after C39. | `followups-open.md:148` | Yes, assumed | Owner | S | — |
| D11 | Listen to window 2's four `p01`s: `chatterbox-v3` (117 clipped samples; "fated" for "faded"), `qwen3tts` ("every every"), `voxcpm2` and ZONOS3 ggml. | note w2 lines 155-159; `done/w2-wrapup.md:135-136` | Yes, assumed | Owner | S | M4's choice of engines |
| D12 | Where should `pkuseg`'s 34.6 MB download live? It is in VoxPop's WSL cache; the owner's rule puts new model files in `E:\AI Models`. | `done/w2-spike-chatterbox-v3.md:143-144`; note w2 lines 160-161 | Yes, assumed | Owner | S | M4's `chatterbox-v3` adapter (E6); B14 |
| D13 | LyreBird's side: the flaky `test_an_unacknowledged_cancel_kills_the_worker`; the short-section turn-taking refinement (a shared-protocol change, so VoxPop's lease code would change too); the optional "try at once" in `acquire`; a SIGTERM-drain follow-up patch; the launcher-timeout risk (a quit or unload now also waits for VoxPop's section and the settle). The lease patch itself is committed (`154858e`). | `followups-open.md:140`; `STATUS.md:104-105` | Yes, assumed: no LyreBird commit after `154858e` | Owner (LyreBird) | M | A shared-protocol change would need a VoxPop lease unit too |
| D14 | `.gitattributes`: add `*.diff text eol=lf` (or `-text`) and `*.svg text eol=lf`. | `followups-open.md:112` | Yes, checked | Owner | S | Applying the LyreBird diff from a Windows checkout |
| D15 | Reword the LyreBird mention in `setup/envs/control/requirements.in`'s header, and drop its hygiene exception (`engine/tests/test_hygiene.py:31`). | `followups-open.md:113` | Yes, checked | Owner | S | — |
| D16 | Regenerate and commit `THIRD_PARTY_NOTICES.md`: it dates from 2026-12-10, and window 2's environments changed since. | `followups-open.md:114` | Yes, checked: the file's date | Owner | S | C7's notices modal |
| D17 | `STATUS.md` links: it names window 1's request note (`STATUS.md:93`) but not window 1's research note, `docs/research/2026-12-16-gpu-window-1.md`, nor window 2's request note (SPEC §17.1 asks for the link). | `done/w2-spike-chatterbox-v3.md:142`; `spec-errata/w2-wrapup.md:71-74`; `STATUS.md:92-94` | Yes, checked | Owner, or the next `STATUS.md` edit | S | — |
| D18 | Look at the `WHEA-Logger` warning (event 17, a corrected hardware error) logged at 2026-12-08T17:16:46Z; it may bear on the November crash. | `followups-open.md:143` | Yes, assumed | Owner | S | — |
| D19 | Optional: trim `nvidia-smi -q`'s process list from the machine-baseline note before sharing the repo. | `followups-open.md:144` | Yes, assumed | Owner | S | — |
| D20 | Launcher behaviour no test covers: the tray, the quit dialog and the hung-choice dialog with a live drain. The double-click of 2026-12-18 checked only that the window opens. | `followups-open.md:94`; `STATUS.md:96-99` | Yes, assumed | Owner, at M1a's first real use | S | — |
| D21 | Optional: ask Zyphra about sm_120 support for ZONOS3-Mini's head_dim 32. | `done/w2-spike-zonos3-cuda.md:237`; note w2 line 164 | — | Owner | S | M4's ZONOS3 CUDA path |
| D22 | PLAN §5.4 (line 360) text: cite the machine-baseline note; line 364's "12.8 and 13.3 already at `/usr/local`" needs the 2026-12-15 facts (the owner added 12.8's nvcc, which can't compile on glibc 2.43); update C:'s free space. PLAN text isn't part of the SPEC fold. | `followups-open.md:132-133`; `done/w2-build-zonos3-ggml.md:126-128`; `STATUS.md:143-155` | Yes, checked: PLAN line 364 unchanged | Owner (the PLAN is the owner's) | S | — |

## E. Later milestones, listed so nothing is lost

| # | Item | Evidence | Still open | Home | Size | What it blocks |
|---|---|---|---|---|---|---|
| E1 | The paid guard: the engine never calls `paid_guard.install()` or `netguard.install_from_env()` (only hosts call netguard: `gpu_worker.py:1030`, `nq_worker.py:989`, `protocol.py:2513`). `paid_mode_*` accepts `live` (`settings.py:122`) and should be refused in fake or dev mode. Add the provider adapters' constructors to the guard test. | `followups-open.md:47`; `done/fault-fork-cpu-isolation.md:21`; `spec-errata/fault-fork-cpu-isolation.md:4` | Yes, checked | M2 | M | Any paid call |
| E2 | The keystore must call `redact.register_secret()` on the keys it loads. (The 500 handlers already use `new_error_ref()`, `app.py:199`.) | `followups-open.md:68` | Yes: no keystore yet | M2 | S | — |
| E3 | Spend and cloud: the Spend block, cloud fields on takes, the cloud and io lane runners, the spend/unit Meter format. | `followups-open.md:90`, `:160` | Yes, by design | M2 and M4b | L | — |
| E4 | Tier 2 and model servers: a Tier 2 variant of the foreign-holder test; protecting model servers that hold a CUDA context but no lease fd; Tier 1's `confirm` and `switch_needed`. | `followups-open.md:160-162`; `done/fault-foreign-holder.md:13-14`; `spec-errata/fault-foreign-holder.md:3-9` | Yes, by design | M4 | L | — |
| E5 | `server_shim.py` imports `hostenv`, `config` and `credentials`, which `WORKER_MODULES` doesn't list (`protocol.py:187-190`), so `code_sha256` doesn't cover them. Consider exporting `VOXPOP_HOME` to every host. | `followups-open.md:64` | Yes, checked | M4 (protocol) | S | Model servers |
| E6 | The `chatterbox-v3` adapter: its multilingual tokenizer builds the Chinese segmenter at every load, and `spacy_pkuseg` downloaded `spacy_ontonotes.zip` (34.6 MB) despite `HF_HUB_OFFLINE`. Pre-provision it or build it only for `zh`; load `Cangjie5_TC.json` from the snapshot; consider hosts with no network. | `done/w2-spike-chatterbox-v3.md:134-140`; `spec-errata/w2-spike-chatterbox-v3.md:24-44`; note w2 lines 65-74 | Yes | M4 | M | — |
| E7 | The `qwen3tts` adapter: cache the voice-clone prompt (28.5 s to build); RTF 1.87 was without flash-attn and non-streaming, so try flash-attn for sm_120, other `attn_implementation` values and streaming; silence the import-time prints; measure the CUDA context with `torch.cuda.mem_get_info`. | `done/w2-spike-qwen3tts.md:140-146`; note w2 lines 75-82 | Yes | M4 | M | — |
| E8 | The `voxcpm2` adapter: load with `device="cuda"`, never `"cuda:0"`, or torch.compile silently turns off (test that `_feat_encoder_raw` is set); keep the inductor and triton caches per environment and measure a warm load; TF32; RAM peaks at 11.4 GB while loading; silence Triton's `_POSIX_C_SOURCE` warnings. | `done/w2-spike-voxcpm2.md:134-143`; note w2 lines 83-90 | Yes | M4 | M | — |
| E9 | ZONOS3: the ggml-CUDA server is the working path (RTF 0.128). Size it with `--batch` and `--max` (8 slots took 12.4 GB); decide `--reference-idle-unload`; consider a higher-precision backbone; cloning needs `ffmpeg` on PATH; the speaker encoder loads on the first clone. The CUDA server needs an attention path for head_dim 32 on sm_120 (FA4, a newer FlashInfer, SDPA or Triton), plus the toolkit view and `TVM_FFI_CUDA_ARCH_LIST`, or a CUDA 13 torch. | `done/w2-spike-zonos3-ggml.md:132-137`; `done/w2-spike-zonos3-cuda.md:198`, `:228-233`; note w2 lines 91-126 | Yes | M4 | L | — |
| E10 | Capability tests might use a narrower pYIN range, fixed before their data. | `done/w1-decide.md:128`; `spec-errata/w1-decide.md:59-61` | Yes | M4 | S | — |
| E11 | GPU evidence not yet seen: the wedge keeper's spawn (T0 refuses the real lease, and no wedge has happened); settle curves after a crash and after a sleep, which may move SPEC §17's 2 s minimum or 50 % share (the windows' settles took 2.2–4.3 s; none followed a sleep). | `followups-open.md:25`, `:29` | Yes, assumed | Any later GPU window | S | — |

## F. Closed since the 2026-12-15 sweep (not carried)

Checked in the tree on 2026-12-22:

- The Whisper judge's audio decoding: `judge_audio()` (`backends/faster_whisper.py:181`, used at
  `:556`). The T1 test is still open (A18).
- The GPU NQ host's `CUDA_VISIBLE_DEVICES`: `worker_client.py:860-863`, tested by
  `engine/tests/test_worker_client.py:1109`.
- The model cache may lie under `/mnt/`: `config.py:245-247`, `spec-errata/config-roots.md:11-17`.
  The models are back on ext4 since 2026-12-17 (`STATUS.md:112-115`), so that erratum's sentence
  "`<app home>/models` is a symlink to `/mnt/e/AI Models/VoxPop/models`" is out of date: a point for
  the SPEC fold.
- `spike_zonos3.py`'s ggml `LD_LIBRARY_PATH` comes from the build's CUDA 13.3
  (`done/w2-spike-zonos3-ggml.md:21-23`).
- envcheck's stdout banner (`stdout_to_stderr`) and a path two distributions ship (`check_files`)
  are fixed in `envcheck.py`. Their T0 tests are still open (C15).
- T2's gate has taken its passing path (`done/w1-parity-smoke.md:78-82`).
- The guard reads the stored idle baseline (`wiring.py:672-684`) and treats one measured on another
  driver as stale (`guard.py:119-147`, `:900`): this half of `followups-open.md:41` is done; the
  settings half is A12 and the version half A13.
- Incidents carry `memory_pressure` from the last device reading (`wiring.py:355-361`, passed
  to `wire_gpu` as `device`).
- The 500 handlers use `redact.new_error_ref()` (`app.py:199`); the keystore half is E2.
- The gallery sets `data-gallery-ready` (`ui/src/gallery/Gallery.tsx:888`); the reset icon exists
  (`ui/src/kit/icons.ts:38`).
- The owner's double-click (D17 of M0-PLAN) was done on 2026-12-18 (`STATUS.md:96-99`).
- LyreBird's lease patch is committed (`154858e`; `STATUS.md:104-105`).
- The NQ-result transaction calls `recompute_segment_state_cx` (`nq.py:467`).
- `followups-open.md` §1 (lines 19-34), the GPU units' items: RoboStock's `python.exe` was
  identified; the preflight, the idle baseline, the golden runs, the NQ probe, the decision and
  both research notes are done; rtf_cpu under load was measured (1.052); each spike script ran for
  real; the ZONOS3 ggml build was re-checked; the CUDA server's JIT and SIGTERM checks were done.
  What remains of that section is carried as A20, B13, C9, C10, C34, D5, D7, E9 and E11.
- `STATUS.md` links window 2's research note (`STATUS.md:92`) and records window 2 as done.

## G. Left out

- **Pure SPEC-text errata.** `followups-open.md` §6 (lines 121-133) and each unit's
  `docs/build/spec-errata/<unit>.md`: workflow 2 is folding them into `docs/SPEC.md`. Where an
  erratum also needs code, the code change is a row here: A17 (incident classification), C8 (the
  fake guard and a dead host's memory), C17 (`progress` names), D8 (`nq_placement` values) and D9
  (the guard choice's instant).
- **SPEC §19's origin letters** (A against K, `done/spec-module-map.md:11`): SPEC text only.
- **Images.** Nothing here needs a new picture. If one is needed later, the owner allows FLUX
  through ComfyUI, as ChapterStream's `scripts/genre_banners.py` does, under the GPU rules; the icon,
  splash and UI icons stay code-drawn (`STATUS.md:132-133`).
