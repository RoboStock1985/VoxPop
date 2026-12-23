# Baseline: M0's engine as built (input for M1 planning)

Gathered 2026-12-22 by the `voxpop-m1-gather` workflow, read-only. Sources: `engine/` (code, tests,
scripts), `docs/api/openapi-v1.json`, `docs/build/done/*.md`, `docs/build/spec-errata/*.md`,
`docs/build/followups-open.md`, and the frozen SPEC copy `docs/build/m1-planning/spec-v1-draft1.md`
(cited as SPEC §n.m). Path conventions: a bare module path (`scheduler.py:733`, `routes/booth.py:250`,
`backends/chatterbox.py`) is under `engine/voxpop_engine/`; `run-engine.sh`, `dev-engine.sh` and
`selfcheck.sh` are under `engine/`; a bare test file (`test_x.py`, `scenarios/…`, `helpers/…`) is
under `engine/tests/`; `tests/…` and `tests_gpu/…` are under `engine/`; every other path is
relative to `c:/repos/VoxPop/`. `:N` after a module repeats the module just named.

**Status of this file:** complete (2026-12-22). Every part was checked against the code that day.

Parts:

1. Overview and process layout
2. Modules, one by one
3. API routes as built
4. Schema v1 as migrated
5. One Booth line through the code
6. The settings registry and its keys
7. Storage, library, mirror and backup code
8. Fake workers and fault injection
9. Test tiers and harnesses
10. Seams for M1
11. Debts

---

## 1. Overview and process layout

- **The engine is one Python process in WSL**, `python -s -m voxpop_engine`, in the torch-free
  `control` environment. `engine/run-engine.sh` starts it for the Windows launcher: it checks the
  `control` environment's stamp against `setup/envs/control/env.lock.json` (exit 3 with a
  `VP_ERROR` line if missing or stale, `run-engine.sh:12-32`), clears the environment
  (`env -i`, keeping only `PATH`, `LANG`, `HOME`, `USER`, `LOGNAME`, the WSL interop variables
  and every `VOXPOP_*`, `run-engine.sh:36-49`) and `exec`s Python so signals and stdin EOF reach it.
- **It serves FastAPI on loopback**: port 8680, then 8681–8685 (`config.py:19-20`); dev 8690,
  tests 8691–8693, e2e 8694, UI dev 8695, UI mock 8696 (`config.py:21-25`). Auth is the
  launcher's (`--launcher-stdin`); `--dev-no-auth` needs `--fake` and a port in 8690–8694
  (`__main__.py:158-168`).
- **Hosts are child processes** started on demand by `worker_client.WorkerClient` and driven over
  JSON lines (worker protocol v1, `protocol.py`):
  - `voxpop_engine.gpu_worker --host chatterbox` in the `chatterbox` environment (the parity
    engine; the only TTS host in M0, `registry.py:364-367`);
  - `voxpop_engine.nq_worker --device cpu|cuda` in the `nq` environment (faster-whisper; CPU
    int8 is M0's placement, setting `nq_placement` default `cpu`, `settings.py:118`).
  - `voxpop_engine.server_shim` exists for supervised model servers (ZONOS3, M4), but no host
    uses it in the engine yet.
- **Start-up** is SPEC §4.5's numbered sequence in `__main__.start` (`__main__.py:407-527`):
  2 credentials scrubbed; 3 folders; 4 logging; 5 launcher secret; 7 sweep of an earlier run's
  processes (`lifecycle.sweep`); 8 `engine.lock` and pid file; 9 database open and migrate,
  `db_uuid`; 10 stored library; 12 recovery (`recovery.recover`); 13 GPU checks and
  `wiring.build` (the GPU stack, the `Flow` and the scheduler, nothing started); 14 the
  `Engine` and its parts; 15 bind. `serve` then starts the wiring on the loop, prints
  `VP_READY` (17) and runs `background_maintenance` once (18: the daily backup only,
  `__main__.py:541-556`, `:824-825`).
- **The queue always starts paused** (`wiring.py:724-726`, `start_paused=True`; reason `restart`
  or a failed check's reason, `__main__.py:494-499`). The owner resumes it (UI or tray).
- **Fake mode** (`--fake`) swaps every outside reading and every model for fakes: the fake TTS and
  ASR in the hosts, the fake device for GPU readings, a fake lease directory, scripted kernel log
  and Windows events (§8 below).
- **Size:** 53 top-level modules plus `backends/` (3), `routes/` (5) and `paid/` (1), 39,121
  lines with `sql/schema_v1.sql` (`wc -l`, 2026-12-22); 91 test files in `tests/`, 12 in
  `tests/scenarios/`, 1 in `tests_gpu/`. M0's fake exit ran 2,804 T0 tests passed and 1 flaky
  failure; `spec-module-map` later gave 2,805 passed (`docs/STATUS.md`, 2026-12-15 22:27 entry).

---

## 2. Modules, one by one

Paths are under `engine/voxpop_engine/`. "API" lists what M1 code will call or extend; private
helpers are left out. "Tests" are files under `engine/tests/` (T0 unless marked). The done file
of each module's unit is `docs/build/done/<unit>.md`; its choices where SPEC was silent are in
`docs/build/spec-errata/<unit>.md`.

### 2.1 Process, HTTP and safety

| Module | Responsibility | API M1 will call or extend | Tests |
|---|---|---|---|
| `__main__.py` (897 lines; units `main-cli`, `engine-startup`, `engine-shutdown`, `engine-wiring`) | the command line and `VP_*` lines; SPEC §4.5 start-up (`start`, `:407-527`); `serve` (`:783`); the one-shot `background_maintenance` (`:541-556`); the §4.6 drain (`Drain`, `:616`); `main` (`:859`) | add start-up steps (Booth and `last_open` at step 9, reconcile after step 12), a real maintenance loop, `raw_body_prefixes` at `create_app(engine)` (`:510`) | `test_main.py`, `test_startup.py`, `test_shutdown.py`, `test_run_engine.py` |
| `app.py` (`app-core`) | `Engine` (holds `paths`, `db`, `events`, `auth`, `fake`, and every service in `parts`; `part(name)` raises 503 `Unavailable`, `:404-471`); `build_engine`; `create_app` (`:489`); the error model (`ApiError`, `BadRequest`, `NotFound`, `Conflict`, `Unauthorized`, `MethodNotAllowed`); `Body` (unknown fields refused); request rules (1 MiB JSON bodies, `raw_body_prefixes` for uploads, `:222-312`); `path_id`, `page_limit`, `encode_cursor`/`decode_cursor`, `query_bool`, `query_int` | every new route module; uploads via `raw_body_prefixes` (unused so far) | `test_app.py`, `test_openapi.py` |
| `auth.py` (`auth-requests`, `auth-sessions`) | launcher secret, launch token, nonces → session cookie, Host/Origin/Fetch-Site checks; `AuthMiddleware` outermost | `last_user_action` belongs in this request path (not recorded today) | `test_auth.py`, `test_auth_requests.py`, `test_auth_sessions.py` |
| `routes/__init__.py`, `routes/admin.py`, `routes/state.py`, `routes/booth.py`, `routes/gpu.py`, `routes/events.py` | the routes of §3; `register(app, engine)` per module; `MODULES` order (`routes/__init__.py:17`); `admin.QueueTracker`, `admin._work`; `state.state_view`, `state.chip_view`; `booth.serve_audio`, `booth.parse_range`; `gpu.gpu_view`; `events.frame`, `events.parse_topics` | new modules are added to `MODULES`; `serve_audio` serves any stored FLAC with Range (renders, previews); `state_view` has `chapters: []` and `spend: None` placeholders (`routes/state.py:88`) | `test_routes_admin.py`, `test_routes_state.py`, `test_routes_booth.py`, `test_routes_gpu.py`, `test_events_stream.py` |
| `wiring.py` (`engine-wiring`) | step 13's build of the GPU side, the `Flow` and the scheduler (`build`, `:595-727`); `GpuWiring` (`:199`): `parts()`, `attach`, `start`/`shutdown`, the publisher, event hooks (`item_changed`, `flow_event`, `lease_event`, `section`, `notice`), `budget`; `segment_delta` | the place to add M1's services to `engine.parts` and to build a chapter-render path beside `Flow` | `test_wiring.py` (18 in-process, 1 live fake engine) |
| `config.py` (`config-roots`) | ports, `Paths` (app home, library, install home, models root, lease dir), `default_paths`, Windows/WSL path conversion, `VERSION` `0.0.1` | `Paths` for new folders | `test_config.py` |
| `lifecycle.py` (`lifecycle-identity`, `sweep`) | process identity, pid file, `engine.lock` (`EngineLock`), the start-up `sweep` (`:691`) and its `Leftovers` | none expected | `test_lifecycle.py`, `test_sweep.py` |
| `ids.py` | `new_id(prefix)`, `check_id`, `short_id`, `canonical_json`, `derived_id`, `now_iso`, `parse_iso`, `check_instant`, `day_name`/`moment_name`; `IdCollisionError` | every new record id and instant | `test_ids.py` |
| `helpers.py` (`helpers-nokill`) | CPU helpers that are never killed: `run_helper` (SIGTERM, then abandoned), `SamplerGuard`, `tool_environment` | ffmpeg or other tools for mastering and exports must go through `run_helper` | `test_helpers.py` |
| `hostenv.py` | a host's environment built from nothing (`build`), `cache_vars`, `identity_marks`, `tool_env` | new hosts (M4), mastering tools | `test_hostenv.py` |
| `credentials.py`, `redact.py` | environment scrub, no core dumps, key-file state; log and message redaction (`register_secret`, `redact_text`, `RedactingFormatter`, `new_error_ref`) | M2's keystore | `test_credentials.py`, `test_redact.py` |
| `netguard.py`, `paid/guard.py` (`test-isolation`) | loopback-only sockets for tests and fake processes; the paid-call guard (`install`, `check(provider)`) | M2 | `test_isolation.py`, `scenarios/test_fault_isolation_guards.py` |
| `interop.py` | Explorer reveal, open folder, copy to clipboard, `run_powershell`, `windows_path`; `set_tool_env` (never called, `followups-open.md` §2) | M1a/M1b "reveal" and "open folder" buttons | `test_interop.py` |

### 2.2 Data: database, records, states, settings, views

| Module | Responsibility | API M1 will call or extend | Tests |
|---|---|---|---|
| `db.py` (`db-core`, `db-schema`) | `Database` (one RLock'd connection; `write()` = one `BEGIN IMMEDIATE`, re-entrant; `read()`; `open_readonly()`; `backup_to`; `quick_check`; `close`), the open sequence, `MIGRATIONS` (`:65`), `run_sql_file` | migration 2 if M1 needs one; bulk imports in one `write()` | `test_db.py`, `test_db_schema.py`, `test_db_upgrade.py` |
| `sql/schema_v1.sql` | schema v1 (§4) | — | `test_db_schema.py` |
| `dbcheck.py` (`dbcheck`) | read-only consistency checks (`check_database`, `run_checks`: segment text, block text, segment state, take NQ, voice rights, recipes, paths, ids and times) and FTS search (`search_segments`, `fts_query`) | chapter search (M1b); the Settings check route (no caller yet) | `test_dbcheck.py` |
| `records.py` (`db-records`) | `ensure_booth`, `project_base_seed`, `mint_base_seed`, `ensure_recipe`/`recipe_id`/`check_recipe`, `ensure_judge`, `ensure_fixture_voice` | projects (base seed), recipes with real voices | `test_records.py` |
| `states.py` (`db-states`) | `segment_state` / `recompute_segment_state(_cx)` (SPEC §12.6.1, `:31-91`), `recompute_chapter_cx`, `state_mismatches`, `chapter_counts`; `complete_generate` (`:230-293`); `update_perf(_cx)`, `get_perf`; `next_seq` | every M1 transaction that changes a segment input (new text revision, circle, flags) must call `recompute_segment_state_cx`; `chapter_counts` for `chapter.progress` | `test_states.py` |
| `settings.py` (`db-settings`) | the settings registry (`_REGISTRY`, `:114-133`), `get_settings`, `update_settings`, `set_guard_decision`; properties (`PROPERTY_KEYS`, `get_property`, `set_property`, `ensure_db_uuid`) | new keys go into `_REGISTRY` (§6 below) | `test_settings.py` |
| `views.py` (`views`) | SPEC §6.16's views: `segment_view`, `take_view`, `work_item_view`, `voice_object`, `nq_object`, `work_summary`, `lane_view`, `gpu_status_view`, `incident_view`, `alert_view`, `drain_view`, `collection`, `json_text`, `instant`, `num` | new views (project, chapter, voice, render, flag) | `test_views.py` |

### 2.3 Storage and audio

| Module | Responsibility | API M1 will call or extend | Tests |
|---|---|---|---|
| `library.py` (`library-paths`) | stored paths `work:` / `library:` (`make_stored`, `parse_stored`, `check_rel`); `Library.resolve`, `to_stored`, `to_windows`, `ensure_dirs`; layout helpers `project_dir`, `voice_dir`, `work_take`, `work_nq`, `work_master`, `work_lab`, `work_quarantine`; `unique_path`, `store_file`, `place` (atomic, never overwrites); `folder_name`, `slugify` | masters (`work_master` exists), mirrors, exports, voice clips and references (`voice_dir`), quarantine | `test_library.py` |
| `takes.py` (`take-writer`) | `TakeWriter.write` / `apply` (SPEC §13.5.1), `peaks_blob` (600 bins), `TakeOutcome` | reused for every generate; M1 adds the `engine` telemetry block, `patch_set` and a limiter decision | `test_takes.py` |
| `audio.py` (`audio-flac`) | `read_audio`, `analyze` (QC), `encode_take` (24-bit FLAC, encode gain), `compute_peaks` (old JSON-pair form), `preview_wav_bytes`, `silence_fraction`, `BadAudio` | previews, peaks route, mastering QC | `test_audio.py` |
| `recovery.py` (`recovery`) | start-up recovery (`recover`, `:339-362`): intents (`take`, `nq_words` applied; other kinds left as `deferred_intents`, `:229-233`), interrupted items, purges, `.part` and `tmp/` sweeps, `RecoveryReport` | `render`, `export`, `mirror`, `asset` intents need their apply here | `test_recovery.py`, `scenarios/test_fault_engine_killed.py` |
| `backup.py` (`backup-disk`) | `make_backup`, `daily_backup`, `premigrate_backup`, `list_backups`, `prune_backups`, `sidecar_ok`; reasons `daily, approval, premigrate, prerestore, manual` (`:29-31`) | `approval` (M1c), `manual` and restore (M1b) | `test_backup.py` |
| `disk.py` (`backup-disk`) | disk readings and levels `ok, low, stop, floor` (`DiskMonitor`, `DiskStatus.admits`, `writes_wait`) | not wired anywhere yet (§11) | `test_disk.py` |
| `seeds.py` (`seeds-nq-text`) | `seed_for(base_seed, key, attempt, range)`, `new_base_seed`, `probe_seed`, `seed_range` | chapter renders and "Perform again" (attempt + 1) | `test_seeds.py` |

### 2.4 The queue, events and the status chip

| Module | Responsibility | API M1 will call or extend | Tests |
|---|---|---|---|
| `scheduler.py` (`scheduler-items`, `pipeline-flow`) | `WorkStore` (SPEC §12.6.2 transitions, `:106-399`); `Scheduler` (lanes `gpu` 2 and `cpu` 1, pause/resume/cancel, `tick`, `shutdown`, `:408-666`); `Flow` (one line: `perform_line`, `build_request`, `apply`, `run_check`, `_circle_best`, `:687-984`); `LineError`, `WorkError`, `TransitionError`; `req_id`, `PRIORITY_VALUE` | chapter enqueues (`WorkStore.batch` + `enqueue`), Perform again, retries, the `io` lane runner, voices in `build_request` | `test_scheduler.py`, `scenarios/test_pipeline.py`, `scenarios/test_slice.py` |
| `events.py` (`events-stream`, `events-coalesce`) | `EventBus` (`publish` from any thread, `open`, `run`, `release`, `set_topics`, `subscribe`, `close`); delivery kinds; topics `booth`, `segment:`, `chapter:`, `lab:` (`:51-52`); 16 streams, 64 topics, 512-event buffer | `chapter.progress` (already a snapshot kind, `:207-209`), `render.done` | `test_events.py`, `test_events_coalesce.py`, `test_events_stream.py` |
| `chip.py` (`chip-engine`) | `compose(ChipInputs)` → the status chip (SPEC §18.8); `admin_tooltip`; fixtures CLI | the rows not yet fed (incident, breaker, hung, checker, memory, foreign app, loading, mastering) | `test_chip.py` |

### 2.5 GPU control

| Module | Responsibility | API M1 will call or extend | Tests |
|---|---|---|---|
| `arbiter.py` (`arbiter-core`, `arbiter-lane`, `arbiter-hosts`) | `GpuArbiter` (`submit`, `run`, `cancel`, `waiting`, `pause`, `resume`, `wedge`, `begin_recovery`/`end_recovery`, `proceed_once`, `gpu_status`, `lease_status`, `announce`, `busy`); `GpuRequest` (`prepare`, `switch`, `chapter_id`, `long_call`, `expected_s`); `GpuResult`, `Outcome`, `Step`, `Budget`, `RuleAdmission`; priorities `recovery > interactive > production > background`; `switch_cost`, `CostTable` | voice `prepare` (M1a); `switch` choices `now/after_chapter/queue` and the estimate route (M1a); production priority for chapters (M1b); LRU `evict` on lifecycle loads | `test_arbiter.py`, `test_arbiter_lane.py`, `scenarios/test_arbiter_hosts.py` |
| `host_pool.py` (`host-pool`, `arbiter-hosts`) | `HostPool` (one `WorkerClient` per host, Tier 1, idle unload, hung hosts, `stop_hung`, `unload_idle`, `cpu_nq`, `ensure_fresh`, `status`, `close`); `GpuStack`; `wire_gpu` (`:1780-1963`) | new TTS hosts (M4); nothing new for M1 beyond voices | `test_host_pool.py` |
| `worker_client.py` (`worker-client`, `worker-orphans`) | `WorkerClient` (`start`, `load`, `unload`, `prepare_voice`, `generate`, `transcribe`, `request`, `cancel`, `ping`, `stop`, `request_drain`, `ready_info`); `WorkerError`, `Cancelled`; never kills | `prepare_voice` exists for M1a | `test_worker_client.py`, `test_worker_orphans.py` |
| `admission.py` (`admission`) | VRAM/RAM budgets and rules (`Admission`, `admit_load`, `admit_generate`, `admit_cpu_load`, `Decision`, `MemoryWait`, `WindowsMemory`, `OomTracker`, `SpillWatch`, `Headroom`, `plan_eviction`) | perf-store figures for budgets; headroom settings | `test_admission.py` |
| `lease.py` (`lease-files`, `lease-locking`) | GPU lease v1 shared with LyreBird: `LeaseClient`, notes, holders, `WaitResult`, `resolve_lease_dir`, the real-lease guard | none | `test_lease_files.py`, `test_lease_locking.py` |
| `guard.py`, `foreign_apps.py` (`guard`) | the foreign-GPU guard (`Guard.run`, `GuardResult`, baselines, process scans); the table of other GPU apps | none | `test_guard.py` |
| `gpu.py` (`gpu-readings`) | readings behind interfaces (`DeviceMemory`, `WindowsGpu`, `Clock`; real and fake; `readings_for`); `vram_check` is the sister app's leftover (`:708`) | none | `test_gpu.py` |
| `incidents.py` (`incidents-procedure`, `incidents-settle`) | device incidents: `IncidentProcedure` (`handle`, `resume`, `owe_canary`, `at_start`, `wedge`), breakers, canary, `VramSettle`, `SleepWatch`, `start_check`, `DbIncidentRows`, `DbWedgeMarker`, `is_unattended` | `last_user_action` | `test_incidents.py`, `test_incidents_settle.py`, `scenarios/test_fault_cuda_incident.py`, `scenarios/test_fault_vram_never_settles.py` |
| `evidence.py` (`evidence-trail`, `incident-notes`) | kernel log, rolling GPU record, Windows events, lease log, version record, `NoticeBoard` (notices and alerts), `IncidentNotes`, `evidence_for` | `run_finished` / `overnight` alerts (M1b) through `NoticeBoard.notify` | `test_evidence.py`, `test_incident_notes.py` |

### 2.6 Hosts, models and environments

| Module | Responsibility | API M1 will call or extend | Tests |
|---|---|---|---|
| `protocol.py` (`protocol-messages`, `protocol-loop`) | worker protocol v1: framing, `CommandParser`, event builders, `HostError`, exit codes, `code_sha256`, `check_ready`; the host side (`start_host`, `HostLease`, `HostLoop`, `CommandContext`, `HostBackend`, `serve`) | none for M1 | `test_protocol.py`, `test_protocol_loop.py` |
| `gpu_worker.py` (`gpu-worker-host`, `gpu-worker-faults`) | the TTS host: `TtsHost` (`load` with `evict`, `unload`, `voice.prepare` with a per-model LRU voice cache, `tts.generate`, `voice_unknown`), `FakeAdapter`, `build_host`, `build_ready`, `--selfcheck` | real `voice.prepare` runs for M1a clones | `test_gpu_worker_fake.py`, `test_gpu_worker_faults.py` |
| `nq_worker.py` (`nq-worker-fake`) | the NQ host: `NqHost`, `AsrAdapter`, `TranscribeJob`, `Transcript`; CPU at nice 10 or GPU | none | `test_nq_worker_fake.py` |
| `backends/__init__.py` | `TtsAdapter` contract, `GenerateJob`, `Generated`, `Loaded`, `load_adapter`, `ADAPTERS = {"chatterbox": "chatterbox"}` (`:43`), `snapshot_dir` | M4's adapters | through the backend tests |
| `backends/chatterbox.py`, `backends/chatterbox_patches.py` (`backend-chatterbox`, `chatterbox-patches`) | the parity adapter (`ChatterboxAdapter`, `create_adapter`, `selfcheck`) and patch set `chatterbox-parity-1` (`PreparedConds`, `ConditionalsCache`, `reference_sha256`, `generate_kwargs`) | `voice.prepare` from a reference file (M1a) | `test_backend_chatterbox.py`, `test_chatterbox_patches.py` |
| `backends/faster_whisper.py` (`backend-faster-whisper`) | the judge adapter (`FasterWhisperAdapter`, `judge_audio`, `transcribe_kwargs`, `Placement`) | clip transcripts for New voice (M1a, `transcript_source` `whisper`) | `test_backend_faster_whisper.py` |
| `server_shim.py` (`server-shim`) | how a supervised model server starts (ZONOS3, M4) | M4 | `test_server_shim.py` |
| `registry.py` (`registry`) | `MODELS` (`chatterbox-en`, `chatterbox-mtl-v2` (Lab-only), `faster-whisper-large-v3`, `-turbo`, `:325-331`), `ENVIRONMENTS`, `HOSTS` (`:364-367`), `ParamSpec`/`validate_params`, `capability_facts`, `load_capabilities`, `manifest` (`offered_params`) | new models (M4); presets for voices | `test_registry.py` |
| `capabilities/chatterbox.json` (`w1-decide`) | the measured capability manifest: `chatterbox-en` probes `cfg_weight` and `exaggeration` both `effect: false`; determinism `seed_reproducible`; times | read from the wrong folder (§11) | — |
| `envs.py` (`env-control`, `env-parity`, `env-nq`) | engine catalogue and environment health from files only (`engine_keys`, `engine_view`, `engine_views`, `quick_check`, `health_check`, `fake_health`); real mode lists no presets (`:229`) | voices in the engine view (M1a) | `test_envs.py` |
| `envcheck.py` (`env-control`) | the environment self-check, run inside each environment | none | via `test_env_clone.py` and the GPU-window tests; no file of its own |

### 2.7 NQ

| Module | Responsibility | API M1 will call or extend | Tests |
|---|---|---|---|
| `nq.py` (`nq-gate`) | judges (`judge_record`, `judge_id`, `store_judge`, `fake_judge`, `no_judge`, `judge_from_report`), gate v0 (`gate_v0`, `gate_v0_result`, `Verdict`, `not_run`, `not_run_for_error`, `qc_flags`), check rows (`check_take`, `record_check`, `apply_check_cx`, `CheckResult`) | gate v1 with thresholds (`nq_thresholds`), retries (`retry`), proof checks (`kind` `proof`), flags | `test_nq.py` |
| `textnorm.py` (`seeds-nq-text`) | normaliser `whisper-en-1` (vendored), `compare`, `align`, `failures`, `stretches`, `pooled` | gate v1, the proof listen | `test_textnorm.py` |

### 2.8 Fakes and fault injection (detail in §8)

| Module | Responsibility | Tests |
|---|---|---|
| `fake_tts.py` (`fake-tts-audio`, `fake-tts-faults`) | speech-like audio, deterministic per model, voice, seed, text, params and faults; sidecar of what was said | `test_fake_tts.py`, `test_fake_tts_faults.py` |
| `fake_asr.py` (`fake-asr`) | answers `asr.transcribe` from the take's sidecar, with ASR faults | `test_fake_asr.py` |
| `fake_device.py` (`fake-device`) | scripted card (`device.json`), per-process reservations, section ledger, fake time scale | `test_fake_device.py` |
| `faults.py` (`faults`) | `{{fault:…}}` tokens, `place_faults`, `CrashPoints` (`VOXPOP_FAKE_CRASH_AT`) | `test_faults.py` |

---

## 3. API routes as built

All 35 paths in `docs/api/openapi-v1.json` (generated by `tools/export_openapi.py`; the contract
test `engine/tests/test_openapi.py` fails when the file is stale). Every one is an M0 row of
SPEC §6.4; no reserved route is built. Route modules register in `routes/__init__.py:17`'s order
(`admin`, `state`, `booth`, `gpu`, `events`); the static UI catch-all is last (`app.py:533`).
Classes are SPEC §5.3.4's: `public` needs no credential; `admin` needs `X-VP-Launcher`; `app`
needs the session cookie (or nothing with `--dev-no-auth`).

### 3.1 Built in M0

| Method | Path | Class | Purpose | Code |
|---|---|---|---|---|
| GET, HEAD | `/api/health` | public | liveness, versions, launch token; no DB, no GPU | `app.py:512` |
| POST | `/api/v1/session` | public | nonce → session cookie | `app.py:520` |
| POST | `/api/v1/admin/nonces` | admin | register a window's nonce (120 s) | `routes/admin.py:228` |
| GET | `/api/v1/admin/status` | admin | tray status from memory only (queue counts, drain, alerts, tooltip) | `routes/admin.py:236` |
| POST | `/api/v1/admin/host` | admin | Windows free/total RAM for admission | `routes/admin.py:240` |
| POST | `/api/v1/admin/power` | admin | suspend/resume → `SleepWatch` | `routes/admin.py:250` |
| POST | `/api/v1/admin/queue` | admin | pause or resume from the tray | `routes/admin.py:259` |
| POST | `/api/v1/admin/unload` | admin | unload idle hosts | `routes/admin.py:265` |
| POST | `/api/v1/admin/shutdown` | admin | pause (`quit`) and request shutdown; returns the drain | `routes/admin.py:277` |
| GET | `/api/v1/state` | app | `StateView`: settings, work summary, GPU, chip, engines; `chapters: []`, `spend: null` | `routes/state.py:96` (view at `:81-88`) |
| GET, PATCH | `/api/v1/settings` | app | read; validate-all-or-nothing patch; `settings` event | `routes/state.py:100`, `:104` |
| GET | `/api/v1/engines` | app | the engine catalogue (`envs.engine_views`) | `routes/state.py:119` |
| GET | `/api/v1/engines/{engine_key}` | app | one engine | `routes/state.py:129` |
| POST | `/api/v1/engines/{engine_key}/check` | app | health check in a thread (files only); `engine` event | `routes/state.py:133` |
| POST | `/api/v1/booth/segments` | app | perform a line: 202 `{segment, work_item}` | `routes/booth.py:250` |
| GET | `/api/v1/booth/segments` | app | recent Booth lines, keyset-paged | `routes/booth.py:283` |
| GET | `/api/v1/segments/{segment_id}` | app | one line (`SegmentView`) | `routes/booth.py:302` |
| GET | `/api/v1/segments/{segment_id}/takes` | app | its takes, newest first, paged | `routes/booth.py:306` |
| GET | `/api/v1/takes/{take_id}` | app | one take with provenance (`TakeView`) | `routes/booth.py:325` |
| GET, HEAD | `/api/v1/takes/{take_id}/audio` | app | the take's FLAC: one `bytes=` range, ETag = audio SHA-256, 304, 416; marks `file_state` `missing` when absent | `routes/booth.py:329` (`serve_audio` `:203-242`) |
| GET | `/api/v1/queue` | app | the work summary | `routes/booth.py:333` |
| POST | `/api/v1/queue/pause` | app | stop admitting work (`owner`) | `routes/booth.py:337` |
| POST | `/api/v1/queue/resume` | app | admit work again (also resumes a lane paused for `owner`/`restart`) | `routes/booth.py:342` |
| GET | `/api/v1/work-items/{work_item_id}` | app | one work item | `routes/booth.py:354` |
| POST | `/api/v1/work-items/{work_item_id}/cancel` | app | cancel at the next boundary; 409 when finished | `routes/booth.py:358` |
| GET | `/api/v1/gpu` | app | `GpuStatus` | `routes/gpu.py:106` |
| POST | `/api/v1/gpu/unload` | app | unload idle models now | `routes/gpu.py:110` |
| POST | `/api/v1/gpu/lane/resume` | app | resume a paused lane (409 when wedged or not paused) | `routes/gpu.py:119` |
| POST | `/api/v1/gpu/guard/check` | app | run the foreign-GPU guard now | `routes/gpu.py:132` |
| POST | `/api/v1/gpu/guard/decisions` | app | remember `wait` / `proceed_unproven` for an app | `routes/gpu.py:141` |
| POST | `/api/v1/hosts/{host_key}/decision` | app | keep waiting for a hung host, or stop it | `routes/gpu.py:154` |
| GET | `/api/v1/incidents` | app | incidents, `state=open|closed`, paged | `routes/gpu.py:170` |
| GET | `/api/v1/incidents/{incident_id}` | app | one incident | `routes/gpu.py:203` |
| POST | `/api/v1/incidents/{incident_id}/reveal` | app | open its folder in Explorer | `routes/gpu.py:207` |
| GET | `/api/v1/events` | app | SSE stream; `topics` query; 16-stream limit; `hello`, keepalive 15 s, `gpu` tick 10 s | `routes/events.py:92` |
| PUT | `/api/v1/events/streams/{stream_id}/topics` | app | replace a stream's topics | `routes/events.py:113` |
| any | `/{path}` | — | static `ui/dist` (not in the schema); `/api/...` with no route → 404 JSON | `app.py:533` |

Shared request rules live in `app.py` (`RequestRulesMiddleware`, `app.py:222`; `Body` refuses
unknown fields, `app.py:212`; `reject_unknown_query`, `app.py:329`; `path_id`, `app.py:346`;
cursors, `app.py:382-401`). Once shutdown starts every route but `/api/health` and
`/api/v1/admin/*` answers 503.

**What the M0 Booth route refuses** (`routes/booth.py:250-281`, `scheduler.Flow.perform_line`,
`scheduler.py:733-800`): an unknown `engine_key` (400); an engine not installed or failing its
health (409 `engine_unavailable`); a `voice` other than exactly one of `preset`/`voice_id`
(400); **any voice but `{"preset": "default"}`** (400, `scheduler.py:764-765`); `confirm` (400,
"this engine is free"); `when` outside `now|after_chapter|queue` (a valid `when` is checked,
then ignored: `perform_line` has no `when` argument); empty text; fault tokens outside fake
mode; a param the capability manifest doesn't offer (400 `param_not_supported`,
`routes/booth.py:100-116`); a Lab-only model; text over the model's `safe_chars` (350 for
Chatterbox, 400 `text_too_long`, `scheduler.py:755-759`, `registry.py:413-422`); a bad seed.

### 3.2 Reserved in SPEC, not built

From SPEC §6.4 and §6.14. None has code, a test or an OpenAPI entry.

| Method | Path | M | Note |
|---|---|---|---|
| POST | `/api/v1/segments/{segment_id}/renders` | M1a | another take of a line ("Perform again") |
| POST | `/api/v1/segments/{segment_id}/circle` | M1a | the owner's circle (`circled_by = 'owner'` exists in the schema) |
| GET, HEAD | `/api/v1/takes/{take_id}/preview` | M1a | the take through the default delivery preset |
| GET | `/api/v1/takes/{take_id}/peaks` | M1a | waveform peaks (the take row already stores `peaks`, see §4) |
| POST | `/api/v1/estimates` | M1a (waits), M2 (costs) | SPEC §6.12; `arbiter.switch_cost` (`arbiter.py:950`) and `GpuArbiter.announce` (`arbiter.py:1394`) already compute the wait |
| GET | `/api/v1/work-items` | M1b | list work items |
| POST | `/api/v1/work-items/{id}/resend-decision` | M4b | paid "check before re-sending" |
| — | `/api/v1/voices…` (list, one, clips upload, rights) | M1a | SPEC §6.14 |
| — | `/api/v1/takes/{id}/exports`, `/api/v1/exports/{id}/file` | M1a | SPEC §6.14 |
| — | `/api/v1/projects…`, `/api/v1/chapters/{id}…` (segments, renders) | M1b | SPEC §6.14 |
| — | `/api/v1/projects/{id}/manuscripts`, `/api/v1/lexicon`, `/api/v1/suggestions` | M1b, M2 | SPEC §6.14 |
| — | `/api/v1/renders/{id}`, `/audio`, `/api/v1/chapters/{id}/flags`, `/listening`, `/approve` | M1b–M1c | SPEC §6.14 |
| GET, PUT, DELETE | `/api/v1/settings/keys…`, `/api/v1/spend`, `/api/v1/budgets…` | M2 | SPEC §6.13 |
| — | recording, Lab, outside clients | M3, M4, later | SPEC §6.14 |

The event stream already knows chapter topics: `chapter:<id>` is validated against `chapters`
(`routes/events.py:72-78`), and `lab:` is refused as "arrive in M4" (`:74-75`).

---

## 4. Schema v1 as migrated

**One migration.** `db.MIGRATIONS = [migration_1]` (`db.py:59-65`) runs `sql/schema_v1.sql`
(912 lines; 112 statements: 40 tables plus the `segments_fts` index, 29 triggers, 41 indexes,
SPEC §12.4) statement by statement in one `BEGIN IMMEDIATE` transaction, sets
`application_id` 1448103760 and `user_version` 1, and inserts the `migrations` row
(`db.py:186-212`). Every table is `STRICT`; ids are `<prefix>_<16 hex>` (CHECK `length(id) = 18`);
recipes `q_` and judges `j_` are derived from their canonical JSON (`records.py:75-145`).
`test_db_schema.py` keeps the file equal to SPEC §12.4's SQL blocks. The open sequence
(`db.py:132-177`) is SPEC §12.2's steps 1–8; a `premigrate` backup is made before any later
migration (`db.py:179-184`).

**What a real database holds after M0** (the exit fixture `engine/tests/fixtures/db/m0-exit.json`,
made by `tools/make_fixture_db.py` on fakes): 1 Booth project and chapter, 5 segments and text
revisions, 4 takes, 4 recipes, 1 judge, 4 NQ checks, 9 work items, 2 incidents, 4 `perf_stats`
rows, 2 properties (`db_uuid`, `last_daily_backup`); **0 voices**, 0 settings rows, and every
other table empty.

"Code" below says which engine modules read (R) or write (W) the table today (grep for
`FROM|JOIN|INSERT INTO|UPDATE <table>`, tests excluded). "First written" is SPEC §12.1's plan.

### 4.1 Engine state

| Table | Key columns and states | First written | Code |
|---|---|---|---|
| `migrations` | `version`, `applied_at`, `app_version` (constant `"0.0.0"`, `db.py:26`), `backup_name`, `duration_ms` | M0 | W `db.py` |
| `properties` | `key`, `value_json`. Keys allowed: `settings.PROPERTY_KEYS` (`settings.py:228-229`) | M0 | R/W `settings.py`, `backup.py`; only `db_uuid` and `last_daily_backup` are ever written |
| `settings` | `key`, `value_json` (see §6) | M0 | R/W `settings.py`; W `incidents.py` (`gpu.wedged_at`) |
| `file_intents` | `kind` ∈ `take, nq_words, render, export, mirror, asset, listening_copy`; `record_id`; `files_json`; `apply_json` (the rows to write on completion); unique (`kind`, `record_id`) | M0 | W `takes.py`, `nq.py`; R/W `recovery.py`, `states.py`. Only `take` and `nq_words` are produced |

### 4.2 Projects and the manuscript (created for M1b, except the Booth)

| Table | Key columns and states | First written | Code |
|---|---|---|---|
| `projects` | `kind` ∈ `book, script, show, line_list, booth, lab` (one `booth`, unique index); `title`, `author`, `language` (default `en-GB`), `narration` ∈ `ai, owner, both`; `folder` (fixed at creation: `Projects/<slug>_<id6>`); `settings_json` (holds `base_seed`); `archived_at` | M0 (Booth only) | W `records.ensure_booth`; R `scheduler.py`, `views.py`, `routes/booth.py` |
| `manuscript_revisions` | `project_id`, `n`, `parent_id`, `reason` ∈ `import, reimport, edit`, `source_asset_id`, `parser_version` | M1b | R `dbcheck.py` only |
| `chapters` | `project_id`, `position` (REAL), `kind` ∈ `chapter, front_matter, back_matter, opening_credits, closing_credits, episode, booth, lab`; `narrate` + `skip_reason`; `narrator_role_id`; `current_render_id`, `frozen_render_id`, `approved_at`; `removed_at` | M0 (Booth only); M1b | W `records.ensure_booth`; R `scheduler.py`, `states.py`, `takes.py`, `nq.py`, `views.py`, `dbcheck.py` |
| `blocks` | `chapter_id`, `position`, `kind` ∈ `heading, paragraph, scene_break, footnote, epigraph, quote, list_item, table, credits, other`; `narrate`; current `text` kept by the `block_texts_current` trigger | M1b | R `states.segment_state` (its `narrate`), `dbcheck.py` |
| `block_texts` | append-only (`block_id`, `manuscript_rev_id`) text history; triggers refuse UPDATE/DELETE | M1b | R `dbcheck.py` only |
| `roles` | `kind` ∈ `narrator, section_narrator, character` (one live narrator per project); `voice_id`, `engine_key`, `post_json` (speed, pitch, tone filter), `profile_json` | M1b | none |

### 4.3 Segments, text revisions, edits and the lexicon

| Table | Key columns and states | First written | Code |
|---|---|---|---|
| `segments` | `chapter_id`, `block_id`, `position`, `role_id`, `boundary` (9 values), `pause_after_ms`; **`state`** ∈ `pending, queued, rendering, checking, pass, listen, failed, skipped, removed` (derived by `states.segment_state`, SPEC §12.6.1); `text_rev` + current `manuscript_text`/`spoken_text`/`spoken_sha256` (kept by the `segment_texts_current` trigger); `circled_take_id` + `circled_by` ∈ `nq, owner` + `circled_reason`/`circled_at`; `approved_at`; `removed_at` | M0 (Booth lines) | W `scheduler.Flow.perform_line`, `states.py`, `Flow._circle_best`; R `views.py`, `takes.py`, `nq.py`, `wiring.py`, `routes/booth.py`, `dbcheck.py` |
| `segment_texts` | append-only, consecutive `text_rev` from 1; `manuscript_text`, `spoken_text`, `spoken_sha256`; `normaliser_version`, `splitter_version`, `lexicon_sha256`, `edit_ids_json`; `reason` ∈ `new, manuscript_edit, lexicon, normaliser, edit, booth_edit`; span columns | M0 (rev 1, reason `new`) | W `perform_line` only (always `text_rev` 1, `scheduler.py:790-792`); R `scheduler.py`, `takes.py`, `dbcheck.py` |
| `segments_fts` | FTS5 over `manuscript_text`, `spoken_text` (external content, triggers) | M0 | R `dbcheck.search_segments` only |
| `edits` | `kind` ∈ `respell, direction, adaptation_replace, adaptation_insert, adaptation_skip, pause`; `status` ∈ `suggested, accepted, rejected, superseded`; `source` ∈ `owner, llm, normaliser, import` | M1b | none |
| `lexicon_entries` | `project_id` (NULL = global), `engine_key` ('' = every engine), `term`, `say_as`, `ipa`; `status` ∈ `suggested, accepted, author_confirmed, default_confirmed, rejected`; `source` ∈ `owner, llm_scan, seed, import, gate` | M1b | none |

### 4.4 Voices and assets (created for M1a)

| Table | Key columns and states | First written | Code |
|---|---|---|---|
| `assets` | `kind` (10 values: `reference_clip`, `raw_recording`, `consent_document`, `derived_reference`, `zonos3_embedding`, `manuscript_file`, `upload` …); `origin`; `path` (stored path); `sha256`; audio facts; `parent_asset_id`; `passes_json`; `file_state` ∈ `present, missing, corrupt`; provenance columns immutable (trigger) | M1a | none |
| `voices` | `source` ∈ `clone, design, preset, cloud` (immutable, trigger); `bound_engine_key` (presets, cloud, embedding-only clones); `design_json` + `design_state` ∈ `designing, locked` + `locked_reference_asset_id`; `language`; `folder`; `preview_take_id`; `archived_at` | M0 (fixture voice); M1a | W `records.ensure_fixture_voice`, which no engine code calls (tests only); R `views.py`, `dbcheck.py` |
| `voice_rights` | `basis` ∈ `own_voice, licensed_person, engine_preset, designed, cloud`; `label` ∈ `voice_replica, ai_voice`; consent fields; `commercial_use`; `watermark`; `presentation`; `real_person` | M1a | W `ensure_fixture_voice` only |
| `voice_engines` | PK (`voice_id`, `engine_key`); `state` ∈ `not_prepared, preparing, ready, failed, unsupported`; `provider_voice_id`; `reference_asset_id` + `reference_sha256` + `reference_transcript`; `derivation_version`; `tweaks_json`; `nq_calibration_json` | M1a | W `ensure_fixture_voice` only; R `views.py` |
| `voice_clips` | PK (`voice_id`, `position`); `asset_id`; `transcript` + `transcript_source` ∈ `script, whisper, owner`; `transcript_check`, `gate_state` ∈ `pass, fail, not_run`; `snr_db` | M1a | none |

### 4.5 Recipes, takes and NQ

| Table | Key columns and states | First written | Code |
|---|---|---|---|
| `recipes` | derived `q_` id from canonical `recipe_json` (20 fields, `records.py:23-27`); copies `engine_key`, `model_key`, `model_rev`, `env_lock_sha256`, `device` ∈ `cuda, cpu, cloud`, `precision`, `voice_id`, `fake`; immutable | M0 | W `records.ensure_recipe` (from `states.complete_generate`); R `views.py` |
| `judges` | derived `j_` id from `config_json`; immutable | M0 | W `records.ensure_judge` (from `nq.py`) |
| `nq_thresholds` | (`judge_id`, `profile` ∈ `tts, human`, `version`); `thresholds_json`, `evidence_json`, `approved_at` | M1a (gate v1) | none |
| `takes` | `segment_id`, `text_rev`, `attempt` (unique per render attempt), `retry_step` ∈ 1–3; `source` ∈ `render, recording, import, derived`; `recipe_id`, `parent_take_id`, `source_asset_id`; `seed`; `engine_text`, `spoken_text`, `spoken_sha256`; `passes_json`, `generative`; paid/cost columns; `work_item_id`, `req_id`; `path`, `audio_sha256`, `bytes`, `sample_rate`, `channels`, `bit_depth` (24), `frames`, `duration_s`, `peak_dbfs`, `rms_dbfs`, `qc_json`, **`peaks` BLOB**; `gen_s`, `rtf`, `vram_peak_mb`, `rss_mb`; `nq_state` ∈ `pass, listen, retry, not_run`, `nq_score`, `nq_check_id`; `keep`, `rating`, `notes`, `trashed_at`; `file_state` ∈ `present, missing, corrupt, purging, purged`; `mirror_state` ∈ `none, pending, done, missing, failed` + `mirror_path`, `mirrored_at`; `adopted` ∈ `crash, restore`. Provenance columns immutable; never deleted | M0 | W `states.complete_generate`, `nq.apply_check_cx`, `recovery.py`, `routes/booth._mark_missing`; R `views.py`, `scheduler.py`, `wiring.py`, `dbcheck.py` |
| `nq_checks` | `kind` ∈ `take, proof`; `take_id` or `render_id`; `judge_id`; `role` ∈ `primary, second_opinion`; `profile`; `thresholds_version`; `state` ∈ `pass, listen, retry, fail, not_run` (`take` checks: no `fail`); `score` 0–10; `reasons_json`, `components_json`; `expected_sha256`, `heard_text`, `words_path`; immutable | M0 (`take` checks) | W `nq.py`; R `views.py`, `scheduler.py`, `dbcheck.py` |

### 4.6 Queue, incidents and measurements

| Table | Key columns and states | First written | Code |
|---|---|---|---|
| `work_items` | `kind` ∈ `generate, check, proof, master, encode, mirror, prepare_voice, canary, score, listening_copy, enhance, align`; `lane` ∈ `gpu, cloud, cpu, io`; **`status`** ∈ `queued, waiting, dispatched, done, failed, cancelled, quarantined, check_before_resend`; `origin` ∈ `booth, project, lab, system, client`; `reason` (open); `priority` (higher first) + `seq`; `project_id`, `chapter_id`, `segment_id`, `take_id`, `render_id`, `voice_id`, `lab_run_id`; `engine_key`, `model_key`, `host_key`; `text_rev`, `attempt`, `retry_step`, `seed`, `params_json`; `paid`, `est_cost_usd_micro`; `dispatch_n` (`req_id` = `<id>:<n>`), `infra_attempts`, `incident_ids_json`; `not_before_at`, `wait_reason`, `cancel_requested_at`; `error_code`, `error_message`; `result_json`; `parent_item_id`. One live generate per (`segment_id`, `text_rev`, `attempt`) | M0 | W `scheduler.WorkStore`, `states.complete_generate`, `nq.py`, `recovery.py`; R `views.py`, `wiring.py`, `routes/admin.py`, `routes/booth.py`. Only kinds `generate` and `check` are ever made (plus `mirror` for paid takes, which no M0 path creates) |
| `incidents` | `kind`, `state` (open enums, §10); `summary`; `opened_at`, `closed_at`; host/engine/model; `work_items_json`, `quarantined_json`; `lease_json`; `memory_pressure`; VRAM; `proceed_unproven_json`; `breaker`; `canary_state` ∈ `pass, fail, not_run`; `kernel_log` ∈ `captured, unavailable, fake`; `versions_json`; `fake` | M0 | R/W `incidents.py`; R `routes/gpu.py` |
| `perf_stats` | PK (`engine_key`, `model_key`, `voice_id`, `metric`); `ema`, `median`, `samples`, `window_json` (≤ 64) | M0 | W `states.update_perf_cx` (`sec_per_char`, `rtf`, `bytes_per_s`, `vram_peak_mb` per generate, `states.py:282-291`); R `states.get_perf`, which nothing outside tests calls |

### 4.7 Renders, Review and exports (created for M1b–M1c)

| Table | Key columns and states | First written | Code |
|---|---|---|---|
| `renders` | `kind` ∈ `chapter_master, sample`; **`state`** ∈ `building, current, superseded, frozen, retired, failed` (one `current` and one `frozen` per chapter and kind); `path`, `audio_sha256`, audio facts; `chain_json`, `targets_json`, `timeline_json`, `manifest_sha256`; `frozen_from_id`; `work_item_id`; `file_state` ∈ `present, missing, corrupt, deleted`; sealed once it leaves `building` | M1b | none |
| `render_segments` | PK (`render_id`, `position`); `segment_id`, `take_id`, `text_rev`, `start_s`, `end_s`, `gain_db`, `pause_after_s`, `clip_json`; append-only | M1b | none |
| `flags` | `chapter_id`, `segment_id`, `take_id`, `render_id`, `at_s`; `source` ∈ `nq, proof, owner, storage, system`; `category` (open); `state` ∈ `open, accepted, fixed, closed, withdrawn` + `reason_code` | M1b, M1c | R `states.segment_state` (unresolved flags block `pass`); never written |
| `plays` | listen log: `chapter_id`, `render_id`, `start_s`, `end_s`, `rate`; append-only | M1c | none |
| `approvals` | `action` ∈ `approve, approve_waived, reopen`; `heard_frac`; append-only | M1c | none |
| `exports` | `render_id` xor `take_id`; `profile_key`, `format`, `path`, `sha256`; `master_start_s`/`end_s`; `spec_json`; `qa_state` ∈ `pass, fail, not_run` | M1b (chapter files), M1a (take exports per SPEC §6.14) | none |

### 4.8 Lab (created for M4)

`lab_systems` (derived `y_` ids), `lab_runs` (`state` ∈ `draft, frozen, generating, scoring,
listening, reported, cancelled, failed`; frozen manifest), `lab_entries`, `lab_scorers`,
`lab_scores`, `listening_copies` (`o_` ids), `lab_trials`. No engine code touches them; the
event stream refuses `lab:` topics (`routes/events.py:74-75`).

### 4.9 Notes for M1 on the schema

- Every M1 table already exists, so M1a–M1c need **no migration** for projects, chapters, blocks,
  segments, text revisions, edits, lexicon, voices, assets, clips, renders, render segments,
  flags, plays, approvals or exports (SPEC §12.1 "Decided here"). The first migration is planned
  for M2 (SPEC §12.9.6).
- Migration 1 is **frozen** now: M0's exit saved its fixture database
  (`engine/tests/fixtures/db/m0-exit.db`, SPEC §12.9.2; committed at `661b16f`, §11.3),
  and `test_db_upgrade.py` runs the migration checks on it. Any M1 schema change is the next numbered migration (2 for
  the first; no two slices share a number, req-cross X-022), must pass SPEC §12.9.5 on every earlier
  fixture, and must read the stored library before the database opens so the `premigrate`
  backup can be written (open follow-up from `engine-startup`, `followups-open.md` §2).
- `db.APP_VERSION` is the constant `"0.0.0"` (`db.py:26`), so `migrations.app_version` and
  backups don't carry the release version (`followups-open.md` §8, "backups … with the release
  version").
- `properties.last_daily_backup` is written as a full instant (`__main__.py:548`, `now_iso()`),
  where SPEC §12.8 says the UTC day `YYYYMMDD`; `last_open`, `created_version` and
  `last_clean_shutdown_at` are never written (no writer outside `settings.py`'s key list).

---

## 5. One Booth line through the code

Proved end to end on fakes by `tests/scenarios/test_slice.py` (SPEC §9.10's nine steps plus a
garble variant) and once for real on 2026-12-17 (`chatterbox-en`, default voice, a 3.76 s take,
`docs/STATUS.md`). Line numbers are today's.

### 5.1 The request (HTTP → database), on the event loop

1. `POST /api/v1/booth/segments` (`routes/booth.py:250-281`): fault field → tokens (fake only),
   engine view and health (`envs.engine_view`, in a thread), voice shape, `when`, `confirm`,
   empty text, the capability manifest's offered params (`_check_params`, `:100-116`).
2. `Flow.perform_line` (`scheduler.py:733-800`): NFC, fault tokens stripped
   (`faults.strip_faults`), model from the registry (`_default_model`: only
   `chatterbox` → `chatterbox-en`, `scheduler.py:987-988`), Lab-only refusal, `safe_chars`
   (350), **the voice must be `{"preset": "default"}`** (`:764-765`), params validated
   (`ModelInfo.validate_params`), seed range.
3. `records.ensure_booth` (`records.py:38-62`) creates the Booth project (with a minted
   `base_seed` in `settings_json`) and its one `booth` chapter on first use.
4. One transaction (`WorkStore.batch`, `scheduler.py:172-184`): the seed, if not given, is
   `seeds.seed_for(base_seed, segment_id, attempt 1, model seed range)`; the `segments` row
   (next `position`), `segment_texts` rev 1 (reason `new`; `manuscript_text` keeps the typed
   text with fault tokens, `spoken_text` is the clean text), and the `generate` work item
   (lane `gpu`, origin `booth`, reason `perform`, priority `interactive`, `host_key` = the
   model's engine, `text_rev` 1, `attempt` 1, `voice_id` NULL) through `Scheduler.enqueue`
   (`scheduler.py:484-489`). If the queue is paused the item moves at once to `waiting`
   (`lane_paused`). `on_change` fires only after the commit.
5. The route publishes `segments.delta` on `booth` (`routes/booth.py:279-280`) and answers 202
   `{segment, work_item}`. `WorkStore._changed` → `GpuWiring.item_changed`
   (`wiring.py:405-417`) publishes `work_item` (interactive items only) and the line's delta.

### 5.2 The scheduler (queue → GPU request)

6. `Scheduler._loop` wakes (`scheduler.py:547-554`); `tick` (`:559-589`) releases back-offs and,
   unless paused, fills each lane's slots (`gpu` 2, `cpu` 1, `:430`; no `io` or `cloud`
   lane is served) from `WorkStore.runnable` (priority, then `seq`). `WorkStore.dispatch`
   commits `queued → dispatched` with `dispatch_n + 1` **before** anything is sent
   (`scheduler.py:241-251`); the segment's state is recomputed in the same transaction
   (`rendering`).
7. `_run_gpu` (`scheduler.py:636-661`) asks `Flow.build_request` (`:804-825`) for an
   `arb.GpuRequest`: `id` = `req_id` `<item id>:<dispatch_n>`, `host` = the model's engine,
   `command` = `tts.generate` with `voice_key: None`, the spoken text, language from the
   project, the seed, params, `out_wav` in `<app home>/tmp/`, and the placed faults in fake
   mode. No `prepare` is set (M0 has no voices). Then `await arbiter.run(request)`.

### 5.3 The arbiter (one GPU command at a time)

8. `GpuArbiter.submit` (`arbiter.py:1140-1154`) checks and queues it; the dispatch loop `_run`
   (`:1484`) picks by SPEC §10.5.3's order (`pick`, `:431`) and `_dispatch`es
   (`:1597-1649`):
   - `HostPool.ensure_ready(host)` (`host_pool.py:551`) spawns the host if needed (no lease:
     spawn → `ready` holds none) or tears another host down first (Tier 1 switch);
   - `_step_for` (`arbiter.py:1651-1663`): a model not yet loaded gets a lifecycle `load`
     step first (`arb:load:<n>`), as its own section; the request keeps its place;
   - `_acquire` (`:1682`): the lease on the host's OFD, waiting on a `vp-lease` thread; a
     higher-rank arrival withdraws the wait;
   - the guard where SPEC §10.8.1 requires it (`_check_card`, `:1926`), then admission
     (`RuleAdmission` over `wiring.GpuWiring.budget`, `wiring.py:376`);
   - `_send` (`:2027`): the command goes out through `PoolHostClient.send`
     (`host_pool.py:339`) → `HostPool._send` (`:1473`) → `WorkerClient`; its terminal event
     releases the lease; a fatal error or exit goes to the incident procedure with the lease
     held; a timeout marks the host hung.
   - Lease events reach `GpuWiring.lease_event` (`wiring.py:447`): `work_item.progress` with
     `wait.reason: waiting_lease` and then "lease acquired" for an interactive item.

### 5.4 The host (TTS)

9. `gpu_worker` (`TtsHost`, `gpu_worker.py:395`): `load` through the adapter
   (`backends/chatterbox.py`, or `FakeAdapter` over `fake_tts` with `--fake`,
   `gpu_worker.py:271`); `_generate` (`:615-659`) runs `adapter.generate`, calls
   `ctx.gpu_done()` (synchronise, end of GPU work), checks the samples, writes a float32 WAV to
   `out_wav` atomically (`publish_file`, `:239`), and answers `done` with frames, duration,
   `gen_s`, `rtf`, VRAM and RSS figures, `seed_used`, `params_resolved`, and `model_key`,
   `model_rev`, `device`, `precision`. The arbiter returns a `GpuResult` (`arbiter.py:599`).

### 5.5 The take writer (result → take), in a thread

10. `Scheduler._run_gpu` → `Flow.apply` (`scheduler.py:859-876`) → `TakeWriter.apply`
    (`takes.py:212-222`, `asyncio.to_thread`) → `TakeWriter.write` (`takes.py:127-210`), SPEC
    §13.5.1's steps: (1) the item must still be `dispatched` with this `dispatch_n`, else
    `late` and the files are deleted; (2–4) encode the WAV to a 24-bit FLAC `.part` at the
    native rate under `work:takes/<project>/<chapter>/<take id>.flac`, fsync, hash, re-read;
    (3) the recipe **as run** (`_recipe`, `takes.py:284-319`; a mismatch with what was asked
    is `provenance_mismatch`); (5) a `file_intents` row; (6) link into place without clobber,
    fsync the folder; (7) `states.complete_generate` (`states.py:230-293`): compare-and-set
    the item to `done`, `ensure_recipe`, insert the take (QC, peaks BLOB, measurements), queue
    the `check` item (lane `cpu`, reason `nq_check`) when the take is of the current text
    revision, queue a `mirror` item only for a paid take, recompute the segment state
    (`checking`), delete the intent, update `perf_stats`; (8) delete the host's WAV.
    Crash points `take.part_written`, `take.file_placed`, `take.in_transaction`,
    `take.committed` sit between the steps.
11. After the commit, the writer's `publish` → `Flow._take_created` (`scheduler.py:924-926`)
    → `GpuWiring.flow_event` (`wiring.py:419-434`): the `take` event (`TakeView`) and the
    line's delta. `Flow.apply` then announces the items the take brought (the check), and
    `Scheduler._finish` (`scheduler.py:626-634`) only announces the item's `done` (the
    writer already committed it), so `take` comes before the item's `done`, as SPEC §6.9
    requires. With `nq_placement` `gpu`, `Flow.apply` moves the check to lane `gpu`
    (`scheduler.py:864-871`).

### 5.6 NQ (the check), CPU lane

12. `tick` dispatches the `check` item on lane `cpu` to `Flow.run_check` (`scheduler.py:938-955`):
    `HostPool.cpu_nq()` (`host_pool.py:838`) gives the CPU NQ `WorkerClient` (no lease, no
    arbiter; the worker runs at nice 10, `nq_worker.py:168`), `load` of
    `faster-whisper-large-v3` if needed, then `transcribe` with the take's FLAC path and an
    `out_json` in `tmp/`. A worker error becomes a `not_run` check, never a failed item.
    With `nq_placement` `gpu` the same command goes through the arbiter to host `nq`
    (`Flow._check_request`, `scheduler.py:851-857`).
13. `Flow._record_check` (`scheduler.py:957-984`): the result file is read, checked against
    `out_json_sha256` and deleted (`_read_result_file`, `:991`); the judge comes from the
    worker's report (or `fake_judge` / `no_judge`); `nq.check_take` (`nq.py:582`) runs gate v0
    (`nq.gate_v0`, `nq.py:299`: `pass` or `listen` with reasons `mismatch`, `gap`,
    `nothing_heard`, `qc`; never `retry`) and `nq.record_check` (`nq.py:518`) writes the word
    rows to `work:nq/<project>/<chapter>/<check id>.json` under an `nq_words` intent, then
    `apply_check_cx` (`nq.py:435-469`) in one transaction: the check item `done`
    (compare-and-set), the `nq_checks` row, the take's `nq_state`/`nq_score`/`nq_check_id`,
    the segment state.
14. `Flow._circle_best` (`scheduler.py:897-922`), M0's best-take rule: circle the take when the
    line has none, or when it ranks strictly better (verdict, then WER); never over the owner's
    circle; recompute the state (`pass` or `listen`). Then a second `take` event and the
    line's delta.

### 5.7 Events a Booth client sees

`work_item` (queued) → `segments.delta` (booth) → `work_item` (dispatched) →
`work_item.progress` (lease wait, lease acquired) → `take` → `work_item` (done) → `work_item`
for the check → `take` (with the verdict) → `segments.delta`; `gpu` and `work.summary` are
coalesced alongside, and `chip` whenever the status chip changes (the publisher,
`wiring.py:527-560`: a 250 ms tick, `gpu` at least every 2 s while busy). Delivery rules are
`events.py`'s (SPEC §7.4): deltas merged per line and flushed every 250 ms; `take` goes only to
streams subscribed to `booth` or `segment:<id>` (`events.py:201-206`).

### 5.8 What a chapter render can reuse, and what is Booth-only

| Reusable as is | Booth-only or M0-only today |
|---|---|
| `WorkStore` transitions, `batch`, `enqueue`, `requeue`/`quarantine`, `retry_quarantined` (`scheduler.py:106-398`) | `perform_line` (one segment, `text_rev` 1, `attempt` 1, origin `booth`, reason `perform`, priority `interactive`) |
| `Scheduler` lanes, pause/resume/cancel, `shutdown` | `_default_model` maps only `chatterbox`; the `"preset": "default"` voice rule |
| `GpuArbiter` (priority classes `recovery`, `interactive`, `production`, `background`; `chapter_id` and `switch` fields on `GpuRequest`, `arbiter.py:264-284`) | `build_request` always sends `voice_key: None` and no `prepare` |
| `TakeWriter` (any generate item; `_ids` falls back to the segment's chapter, `takes.py:228-236`) | `check_lane="cpu"` is fixed in `TakeWriter.write` (`takes.py:188-189`); `Flow.apply` re-lanes afterwards |
| `states.complete_generate`, `segment_state` (already reads `blocks.narrate`, `chapters.narrate`, unresolved `flags`) | `_circle_best` is gate v0's rule, not SPEC §16's v1 rule |
| `nq.check_take` / `record_check` / `apply_check_cx` | `segment_delta` builds each `chapter:<id>` delta from the database, one per change (`wiring.py:149-157`); SPEC §7.4's in-memory path for chapter volume is not built |
| `seeds.seed_for` (any key and attempt) | `take` events reach every `booth` subscriber, chapter takes included (`events.py:201-206`; M1b must keep chapter takes off `booth`), and never a `chapter:<id>` subscriber |

---

## 6. The settings registry and its keys

**How it works** (`settings.py`). `_REGISTRY` (`settings.py:114-133`) maps each key to
`(default, validator)`; `DEFAULT_SETTINGS` is built from it (`:135`). `get_settings` (`:152-171`)
returns the defaults with every valid stored row over them, logs and skips an unknown key or a
value that no longer validates, and resets both disk thresholds if they disagree.
`update_settings` (`:174-208`) validates the whole patch and stores all or none: unknown or
read-only keys and bad values are `bad_request`; `keep_models_loaded: true` is `conflict` unless
`residency_probe_passed` (the route never passes it, so it is always refused). The route
publishes `settings` only when something changed (`routes/state.py:104-117`). No key may look like
a secret (assert at `settings.py:140-141`). `READ_ONLY_KEYS = {"gpu_guard_decisions"}`
(`:138`); its one writer is `set_guard_decision` (`:211-223`).

### 6.1 Registered keys (21)

| Key | Default | Range | SPEC | Read by engine code today |
|---|---|---|---|---|
| `close_behaviour` | `keep_running` | `keep_running`, `pause_quit`, `ask` | §6.7, M0 | `routes/admin.py` (cached from `settings` events, `:204-226`) |
| `idle_unload_s` | 600 | 60–86400 | §6.7, M0 | `wiring.py` → `HostPool.set_idle_unload_s` on change (`wiring.py:261-271`) |
| `notify_desktop` | true | bool | §6.7, M0 | UI only |
| `nq_placement` | `cpu` | `cpu`, `gpu` | §6.7, M0 | `wiring.build` at start only (`wiring.py:722-723`); a change needs a restart |
| `gpu_guard_decisions` | `{}` | app key → `wait`/`proceed_unproven`; read-only in PATCH | §6.7, M0 | the arbiter's `decisions` (`wiring.py:711`) |
| `keep_models_loaded` | false | bool; `true` refused | §6.7, M4a | nothing (Tier 2 is refused) |
| `library_root_win` | `C:\Users\david\Music\VoxPop` | a local Windows path | §6.7, M1b | `__main__.stored_library` at start-up step 10 (`__main__.py:359-368`), raw from the table |
| `paid_mode_anthropic`, `paid_mode_openai`, `paid_mode_elevenlabs`, `paid_mode_google` | `mock` | `mock`, `live` | §6.7, M2/M4b | nothing |
| `paid_confirm_threshold_usd_micro` | null | int ≥ 0 or null | §6.7, M2 | nothing |
| `price_overrides` | `{}` | provider → model → prices | §6.7, M2 | nothing |
| `llm_stages` | `{}` | stage → provider, model, effort | §6.7, M2 | nothing |
| `purge_age_floor_days` | 14 | 1–3650 | §13.11, M1b | nothing (no purge yet) |
| `purge_keep_rejects` | 2 | 2–50 | §13.11, M1b | nothing |
| `trash_purge_days` | 30 | 1–3650 | §13.11, M1b | nothing |
| `disk_warn_free_gb` | 50 | 10–100000, above stop | §13.11, M0 | `disk.DiskMonitor`'s constructor takes them, but no engine code builds one |
| `disk_stop_free_gb` | 20 | 5–100000 | §13.11, M0 | as above |
| `wsl_disk_drive` | `c` | one letter | §13.11, M0 | as above |
| `cache_max_gb` | 10 | 1–1000 | §13.11, M1b | nothing |

### 6.2 Rows the engine writes outside the registry

| Row in `settings` | Written by | Read by | Problem |
|---|---|---|---|
| `gpu.wedged_at` | `incidents.DbWedgeMarker` (`incidents.py:1192`, `:1246-1253`) | the same, at start (`wiring.py:293`) | not in `_REGISTRY`, so every `get_settings` logs "unknown key" while it exists |
| `gpu.idle_baseline` | `tools/gpu_window.py`'s `idle_baseline` step (window 1, `tools/gpu_window.py:3961-4016`) | `wiring.stored_setting` for the guard (`wiring.py:672-674`, `guard.py:68`) | not registered: 1,289 "unknown key" warnings in 3 minutes on the owner's real home (2026-12-18, `followups-open.md` §2 "Log noise") |
| `gpu.versions` | **nobody**: the version record is read and compared at start (`wiring.py:656-664`) but never stored | `wiring.py:659-660` | every start compares with nothing, so a driver change is never detected (`engine-wiring` done file, "Left: storing `gpu.versions`") |

### 6.3 Keys SPEC or follow-ups want that don't exist yet

- `vram_headroom_mb` (default and minimum 3072) and `ram_headroom_mb` (4096) for
  `admission.Headroom.from_settings` (`followups-open.md` §2, `admission` row).
- UI preferences such as `reduce_motion` (`followups-open.md` §3; `config.py` has an unused
  `reduce_motion` in its old `DEFAULT_SETTINGS`).
- Any M1 key (voices, renders, mastering, Review) must be added to `_REGISTRY` with its validator
  and to SPEC §6.7 or the owning section's table.

### 6.4 Properties

`PROPERTY_KEYS` (`settings.py:228-229`): `db_uuid` (minted at start, `ensure_db_uuid`),
`created_version`, `last_open`, `last_clean_shutdown_at`, `last_daily_backup` (written by
`background_maintenance`), `last_reconcile`, `last_purge`, `restored_from`. Only `db_uuid` and
`last_daily_backup` have writers.

### 6.5 Dead configuration

`config.py:288-321` still holds the skeleton's `GPU_MODES`, `CLOSE_BEHAVIOURS`, a different
`DEFAULT_SETTINGS` (`gpu_mode`, `idle_unload_min`, `polite_unload_s`, `vram_headroom_mb`,
`strict_order`, `reduce_motion`), `WORKER_ENV` and `RuntimeOptions`. Nothing imports them
(grep over `engine/`, `tools/` and `setup/`). `Paths.library_dir` (`Library/`, the old layout)
and `Paths.ensure()` (`config.py:183-199`) are unused by the engine (only the test `paths`
fixture calls `ensure()`); the engine makes its folders in `__main__.make_dirs` and
`Library.ensure_dirs`.

---

## 7. Storage, library, mirror and backup code

### 7.1 Roots and stored paths (`library.py`)

- Two roots (`library.py:26-28`): `work` = `<app home>/work` on ext4, and `library` = the
  library root on Windows (`/mnt/c/Users/david/Music/VoxPop` in real mode, `config.py:72`).
  Rows store `work:<rel>` or `library:<rel>`; `Library.resolve` refuses any escape, symlinks
  included (`library.py:172-182`); `to_stored` goes the other way.
- `Library.ensure_dirs` (`:163-168`) creates the library root, its six folders `Projects`,
  `Voices`, `Recordings`, `Lab`, `Exports`, `Backups` (`:31`) and `work/`; start-up step 10 calls it.
- Layout helpers exist for M1's files already: `work_take`, `work_nq`, **`work_master`**
  (`work:masters/<project>/<chapter>/<render id>.flac`), `work_lab`, `work_quarantine`,
  `project_dir` (`Projects/<slug>_<id6>`), `voice_dir` (`Voices/<slug>_<id6>`)
  (`library.py:204-236`).
- Writing: a file goes to `<name>.<8 hex>.part` in its destination folder, is fsynced, linked
  into place without clobbering and the folder fsynced (`_link_no_clobber`, `_fsync_file`,
  `_fsync_dir`, `library.py:318-353`, still private names). `Library.place` and `store_file`
  (`:254-286`) do this for library files and pick `-2`, `-3` … on a clash; a library file is
  never overwritten.
- Written today: takes (`work:takes/…`, 24-bit FLAC at the native rate), NQ word rows
  (`work:nq/…`, JSON), and backups. Nothing else is written to the library: no take mirror, no
  sidecar for a library file except the backup's `.db.json`, no export, no project or voice
  folder on disk (the Booth's `Projects/booth_<id6>` exists only as a column).

### 7.2 Write intents and recovery

- `file_intents` rows make every write recoverable: the take writer registers `take`
  intents (`takes.py:354-363`) and `nq.record_check` registers `nq_words` intents
  (`nq.py:558-563`); the completion transaction deletes them.
- `recovery.recover` (`recovery.py:339-362`), start-up step 12, before any host or scheduler:
  applies or drops `take` and `nq_words` intents, **leaves any other kind in place**
  (`deferred_intents`, `:229-233`), requeues interrupted items (paid ones go to
  `check_before_resend`), finishes purges left in `purging`, sweeps `.part` files and `tmp/`,
  recomputes touched segments, and says whether the queue starts paused. Proved by
  `scenarios/test_fault_engine_killed.py` at four kill points.

### 7.3 Mirror (SPEC §13.6, M1b): not built

- Only the queueing exists: `states.complete_generate` queues a `mirror` item (lane `io`,
  reason `mirror`) and sets `mirror_state = 'pending'` **for a paid take only**
  (`states.py:275-278`). No M0 take is paid, so none is queued.
- No `io` lane runner exists: `Scheduler.slots` has only `gpu` and `cpu` (`scheduler.py:430`),
  so a mirror item would wait for ever.
- Circling (`Flow._circle_best`, `scheduler.py:897-922`) queues no mirror item, though SPEC §12.7
  item 5 and §13.6 say a circle does.
- No mirror writer, sidecar writer (SPEC §13.3.5), reconcile (SPEC §13.7), deep verify, purge
  (SPEC §13.9) or quarantine mover exists. `recovery.finish_purges` (`recovery.py:274-296`)
  finishes a purge that something else started; nothing starts one.

### 7.4 Backups (`backup.py`)

- `make_backup` (`backup.py:103-151`): `VACUUM INTO` a hidden copy on the read-only connection,
  `quick_check`, hash, copy to `library:Backups/<name>.<8 hex>.part`, fsync, link without clobber,
  write the `.db.json` sidecar (`schema`, `db_uuid`, `record.schema_version`, `reason`,
  `chapter_id`, `bytes`, `sha256`), prune per reason (`KEEP`, `:31`: daily 14, approval 14,
  premigrate 10, prerestore 5; manual never).
- Callers: `premigrate_backup` from `Database._backup_premigrate` (`db.py:179-184`) before a
  migration; `daily_backup` from `__main__.background_maintenance` **once, at start-up**
  (`__main__.py:541-556`, `:825`). An engine left running across midnight UTC makes no new
  daily backup until it restarts; SPEC §13.8.1 says "at the first maintenance run of each UTC
  day", with maintenance every 6 hours (SPEC §13.11).
- `approval`, `prerestore` and `manual` are valid reasons with no caller; restore (SPEC §13.8.3)
  is not built. `app_version` is passed as `config.VERSION` by maintenance but defaults to
  `"0.0.0"` elsewhere.

### 7.5 Disk (`disk.py`)

`read_disk` / `DiskMonitor` / `DiskStatus` compute the `ok`, `low`, `stop`, `floor` levels from
three readings (the drive holding `ext4.vhdx`, ext4 itself, the library's drive;
`disk.py:73-130`), and `STOP_KINDS` names the writing items the `stop` level refuses
(`:25`). **Nothing in the engine builds a `DiskMonitor`**: the take writer's `disk` argument
(`takes.py:115-123`) is never passed (`scheduler.py:708-709`; `Flow` gets no `writer_options`
from `wiring.py:722-723`), no admission checks `admits`, and no notice or chip row reports disk
levels.

### 7.6 Audio serving

`GET /api/v1/takes/{id}/audio` (`routes/booth.py:203-242`) streams the take's FLAC from the
`work:` copy with one-range support, a strong ETag (the audio SHA-256) and an immutable cache
header; a missing file sets the take's `file_state` to `missing` (`:195-200`) and answers 404
`file_missing`. There is no preview transcode, peaks route or render audio yet.

---

## 8. Fake workers and fault injection

Fake mode is the same engine with fakes behind its seams (SPEC §9.1 rule 4): the arbiter, lease,
host pool, worker client, take writer, NQ code and database run unchanged.

### 8.1 What `--fake` changes

| Seam | Fake | Real | Where chosen |
|---|---|---|---|
| TTS backend | `FakeAdapter` over `fake_tts.FakeTts` in `control`'s Python: precision `fake`, `vram_method` `fake`, 40-zero `model_rev`, device `fake` | `backends/chatterbox.py` in `chatterbox` | `gpu_worker.build_host` (`gpu_worker.py:694`) |
| ASR backend | `fake_asr.FakeAsr`: words read back from the take's sidecar | `backends/faster_whisper.py` in `nq` | `nq_worker.main` |
| GPU readings | `fake_device.FakeDeviceMemory`, `FakeWindowsGpu`, `FakeGpuStream` from `<home>/fake/device.json` (re-read every query; defaults `fake_device.py:39-43`: a 32,607 MiB card) | `WslDeviceMemory` (`nvidia-smi`), `InteropWindowsGpu` (`nvidia-smi.exe`) | `gpu.readings_for` (`gpu.py:741`) |
| Kernel log, Windows events | `ScriptedKernelLog`, `ScriptedWindowsEvents` (the `kmsg` and `windows_events` of `device.json`) | `/dev/kmsg`, `Get-WinEvent` | `evidence.evidence_for` |
| Guard scans | `guard.FakeProcessScan` | `/proc`, PowerShell | `guard.scan_for` |
| Lease directory | `VOXPOP_GPU_LEASE_DIR` or `<home>/tmp/fake-gpu-lease/`, never the real one (C10); the real directory is guarded against any opening | `~/.local/state/gpu-lease/` (from the password database) | `lease.resolve_lease_dir` |
| Idle baseline | the fake card's (`wiring.fake_baseline`, `wiring.py:131`) when none is stored | stored `gpu.idle_baseline` | `wiring.build` |
| Timers | every GPU-safety timer × `VOXPOP_FAKE_TIME_SCALE` (0 < s ≤ 1); fake audio costs `VOXPOP_FAKE_SEC_PER_SEC` wall seconds per second (default 0.05) | unscaled | `fake_device.time_scale`, `sec_per_sec` |
| Engine catalogue | every environment installed and passing; the `default` preset listed | files checked | `envs.engine_view` (`envs.py:211-212`, `:229`) |
| Roots | `--home` is required, and the home, model cache and lease directory must not be the real ones (`config.py:239-262`) | the real roots | `config.default_paths` |
| Real-mode refusals | — | any `VOXPOP_FAKE_*` variable is refused in real mode (`config.py:266-267`); a `fault` field or token is refused (`routes/booth.py:74-76`, `scheduler.py:747-748`) | |

### 8.2 The fake TTS (`fake_tts.py`)

`render` is a pure function of model, voice key, seed, text, params and faults: speech-like
audio on the 2⁻¹² grid, with a per-voice band (`voice_band`) and a pace from the params
(`pace_factor`). `FakeTts` (`:398`) implements `load`, `unload`, `prepare` (a voice's band; extra
reference files must decode, else `voice_invalid`) and `generate` in 20 ms steps that check for a
cancel. Each fake take writes a sidecar (`sidecar_dict`, `write_sidecar`, `:343-366`) keyed by
the audio, recording what was said, so the fake ASR can answer without being told the text
(SPEC §9.1 rule 3). Fake processes register their VRAM (`<home>/fake/vram/<pid>.json`) and write
`enter`/`exit` lines to the section ledger (`<home>/fake/sections.log`), which tests replay to
prove one GPU section at a time (`fake_device.replay_ledger`, `:362`).

### 8.3 The fake ASR (`fake_asr.py`)

`FakeAsr` (`:139`) keys the audio, loads its sidecar, and reports words, segments, VAD and a judge
of `asr: "fake"` (`nq.fake_judge`), applying the ASR faults. It never sees the expected text.

### 8.4 Fault injection (`faults.py`)

- **Tokens in text:** `{{fault:<name>[@<stage>][=<value>]}}`, parsed by `strip_faults`
  (`faults.py:118`), which returns the clean text and the faults; the typed text keeps the tokens,
  the spoken text doesn't (`scheduler.py:744`, `:790-792`).
- **The `fault` field** on `POST /api/v1/booth/segments` becomes tokens (`routes/booth.py:70-90`).
- **Placement** by stage (`place_faults`, `:154-170`): `load` faults go on the `load` command (or
  on `tts.generate` when the model is already loaded), `prepare` faults on `voice.prepare`, the rest
  on `tts.generate`. In M0 `Flow.build_request` always places with `model_loaded=True`
  (`scheduler.py:813`), so an `at: load` fault rides on `tts.generate`, not on the arbiter's own
  lifecycle `load` (open follow-up, `followups-open.md` §2).
- **Catalogue** (`CATALOGUE`, `faults.py:46-72`): audio faults `garble`, `truncate`, `repeat`,
  `insert`, `gap`, `silent`, `clip`, `hot`, `nan`; GPU faults `oom`, `cuda`, `crash`,
  `load_fail`; voice faults `voice_invalid`, `voice_unknown`; timing faults `slow`, `hang`,
  `fork`; determinism faults `unseeded`, `nondeterministic`; ASR faults `mishear`, `deaf`,
  `asr_fail`, `asr_slow`, `asr_hang`.
- **Crash points** (`CrashPoints`, `faults.py:206-229`): `VOXPOP_FAKE_CRASH_AT=<point>[#<n>]`
  SIGKILLs the process the n-th time the point is reached. M0's points are the take writer's
  `take.part_written`, `take.file_placed`, `take.in_transaction`, `take.committed`
  (`faults.py:177-178`); `register_crash_point` (`:182`) lets M1 add its own (mastering, mirror,
  approval).
- **The fake device file** (`device.json`) scripts the machine: foreign memory and processes,
  Windows utilisation, `settle` false (VRAM never returns), `smi_fail`, kernel-log lines and
  Windows events (`fake_device.py:39-43`; `write_device`, `:61`).

### 8.5 Known gaps in the fakes

From `followups-open.md` §2 and `worker-orphans`' done file: a bare `{{fault:asr_hang}}` doesn't
hang through the engine (the sidecar's `hang_s` null reads as "no hang"); `fake_tts._hang` relies
on the adapter to restore SIGTERM.

---

## 9. Test tiers and harnesses

### 9.1 Tiers (SPEC §9.7)

| Tier | Command (from Git Bash, SPEC §9.13) | What it is | Size today |
|---|---|---|---|
| T0 (engine) | `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q` | pytest in `control`, fakes only, on fresh `/tmp/vp-test-<8 hex>/` roots | 91 unit files + 12 scenario files; the last full runs gave 2,804 passed + 1 flake (`m0-fake-exit`), 2,805 (`spec-module-map`) and 2,806 (`w1-decide`); a full run takes about 24–28 minutes (`docs/STATUS.md` 2026-12-10 13:15; `w1-decide` done file: 28 min 12 s) |
| T0 (UI) | `cd ui && npm run typecheck && npm test && npm run build` | the UI's own node tests | — |
| T0 (e2e) | `cd ui && npm run build && npm run e2e` | Node's test runner + `playwright-core` driving installed Chrome headless against a fake engine on 8694 | `ui/e2e/auth.e2e.ts`, `slice.e2e.ts`, `status.e2e.ts` |
| T1 | `engine/selfcheck.sh [control chatterbox nq]` | per environment: the fake host loop on that interpreter (`--fake --selfcheck`), then the real imports (`--selfcheck`, no CUDA context, no lease, no weights); `control` must fail `import torch` | `engine/selfcheck.sh` (72 lines) |
| T2 | `VOXPOP_GPU_WINDOW=<today UTC> … py.sh -m pytest -q tests_gpu --gpu` | real environments under the real lease, only in a GPU window | `tests_gpu/test_smoke.py` (envcheck smoke and the gate's own tests); the real model work runs as steps of `tools/gpu_window.py` |

`engine/pytest.ini` holds only `testpaths = tests`, so T2's folder is never collected by accident.
No custom markers exist in T0; `tests_gpu/conftest.py:47-48` registers `no_gate` (tests of the
gate itself, which always run). Live-engine and scenario tests are not marked, so a quick run
cannot skip them by marker; they are told apart by folder (`tests/scenarios/`) and file name.

### 9.2 The pytest layout

- `tests/conftest.py`, autouse for every test: the **socket guard** (`netguard.install`, loopback
  and Unix only; children get `VOXPOP_NETGUARD=1`), the **paid guard** (`paid.guard.install`), and
  the **leftover-process check** (after each test, any process whose `--home` or
  `VOXPOP_OWNER_HOME` lies in a root the test made must be gone within 5 s, else the test fails;
  checked again at session end; unit `worker-orphans`).
- Fixtures: `vp_root` (`/tmp/vp-test-<8 hex>/` with `home`, `library`, `lease`, `models`; kept on
  failure), `paths` (a `config.Paths` over it, checked against the real roots, `ensure()`d),
  `db` (a migrated `Database`), `library` (`Library` with its folders), `own_addresses`,
  `windows_temp_dir` (a drvfs folder; skips without interop).
- `tests/helpers/`:
  - `roots.py`: `make_root`, `assert_not_real`, `assert_paths_not_real` (real roots from the
    password database, never `$HOME`).
  - `live_engine.py`: `LiveEngine` runs a real `python -m voxpop_engine --fake --dev-no-auth`
    (or `--launcher-stdin`) on 8691–8693 with its own root, `VOXPOP_GPU_LEASE_DIR` and
    `VOXPOP_MODELS`; a per-port cross-process `flock` (`<tmp>/voxpop-live-engine-<port>.lock`,
    900 s wait) makes concurrent runs take turns; PDEATHSIG ties the engine to the test process;
    `wait_for("VP_READY")`, `get(path)`, `finish()` (stdin EOF), `stop_signal`, `kill`.
  - `procs.py`: the pytest twin of `ui/e2e/wsl-procs.sh` (find and, for fakes only, kill a home's
    leftovers).
  - `lease_holder.py`: plays another app (`otherapp`) on a test lease, for the foreign-holder
    fault test and `status.e2e.ts`.
  - `tools.py`: `load_tool(name)` imports a `tools/*.py` script by path.
- `tests/scenarios/`: cross-module tests. `test_pipeline.py` (one line through the real arbiter,
  fake hosts, take writer and fake NQ, in-process; both NQ placements); `test_arbiter_hosts.py`
  (its `Rig` is the shared in-process GPU stack fixture); `test_slice.py` (SPEC §9.10's nine steps
  on a live fake engine, port 8691); and the nine SPEC §9.11 fault tests:
  `test_fault_foreign_holder.py` (1), `test_fault_cuda_incident.py` (2),
  `test_fault_vram_never_settles.py` (3), `test_fault_poison_pill.py` (4),
  `test_fault_hung_host.py` (5), `test_fault_engine_killed.py` (6, live engines at each crash
  point), `test_fault_forked_child.py` (7), `test_fault_cpu_nq_no_cuda.py` (8),
  `test_fault_isolation_guards.py` (9).
- `tests/fixtures/`: `db/m0-exit.db` and `.json` (the frozen schema-v1 fixture, read by
  `test_db_upgrade.py`), `golden/` (`parity-v1-builtin.json`, `texts-v1.json`), `nq/20261216-w1/`
  (66 real judge fixtures), `gpu/`, `guard/`, `lease/`, `proc/`, `sweep/` (recorded or written
  readings), `format_vectors.json` (shared with the UI tests).
- Cross-cutting T0 checks M1 code must also pass: `test_hygiene.py` (no tracked file outside
  `docs/` names the sister app, and no path `repos/ChapterStream`; exceptions are listed in the
  test), `test_openapi.py` (regenerate `docs/api/openapi-v1.json` after any route change),
  `test_db_schema.py` (the SQL equals SPEC §12.4), `test_db_upgrade.py` (every committed
  `m*-exit.db` migrates), `test_isolation.py`, `test_setup_scripts.py`, `test_dev_scripts.py`.

### 9.3 The e2e harness (`ui/e2e/harness.ts`, unit `e2e-harness`)

A real engine in fake mode inside WSL with its app home under WSL `/tmp` and its library under
the Windows temp folder; installed Chrome headless through `playwright-core`; helpers for the
engine (`Engine`: start, `api()` with `X-VP-Launcher` in launcher mode, `device()` to write
`device.json`, `ledger()`, `timeScale`, `crashAt`), `launchChrome`, `openPage`, `until`,
`runWsl`, `untrackedInRepo` (the run must leave no untracked file in the repo); clean-up asks the
engine to shut down, then checks with `ui/e2e/wsl-procs.sh` that nothing of its home is left.
Port 8694 by default (8691–8693 allowed). Suites: `auth.e2e.ts`, `slice.e2e.ts` (the M0 slice
through the Booth preview, with muted playback), `status.e2e.ts` (the status chip against
`lease_holder.py`).

### 9.4 The launcher self-test (unit `launcher-selftest`)

`launcher\VoxPop.exe --selftest` runs SPEC §4.12's 15 checks against a fake engine on port 8694
under `/tmp/vp-selftest-<hex>`: engine start with every root under the throwaway root, power
suspend and resume, a scan of the launcher and engine logs for the secret, nonce and health token,
and no leftovers (`wsl-procs.sh` list mode). It passed 15/15 in 6.2 s (`launcher-selftest` done
file) and again at M0's fake exit (`install.ps1 -Fake`).

### 9.5 Dev commands

`engine/dev-engine.sh`: a fresh `/tmp/vp-dev-<8 hex>/` root, `--fake --dev-no-auth --port 8690`,
roots older than 24 h removed (`dev-engine.sh:9-16`). `engine/py.sh`: the `control` Python with
`engine/` as working directory. `engine/run-engine.sh`: the launcher's real entry (§1).

### 9.6 What M1's tests can build on

- In-process: `wiring.build(...)` over a throwaway root (as the fault tests do) or the
  `test_arbiter_hosts.Rig` + `scenarios/test_pipeline.Studio` pair, for chapter-render flows with
  real fake hosts and no HTTP.
- Live: `LiveEngine` for route-level and restart tests; `VOXPOP_FAKE_CRASH_AT` with new crash
  points for the mastering, mirror and approval writers.
- Fixtures: `m0-exit.db` for M1's upgrade test; M1's exit must add `m1-exit.db` (SPEC §9.12).
- Flakes to know (`followups-open.md` §4): `test_gpu_window_w2::test_a_hung_server_is_never_killed`,
  `test_arbiter::test_at_most_one_command_in_flight` under load, `test_slice.py`'s SSE reader
  warning; the suites are timing-sensitive under parallel load.

---

## 10. Seams for M1

Where each M1 feature (PLAN §15, lines 1641–1689) plugs into what exists. "Exists" means code
M1 can call as it is; "add" means the place to put new code.

### 10.1 M1a: Booth

| Feature | Exists | Add |
|---|---|---|
| A real voice on a Booth line | `work_items.voice_id` column (schema); `GpuRequest.prepare` and the arbiter's `voice_unknown` → `voice.prepare` → retry as `<id>.r2` (`arbiter.py:283`, `:1651-1663`, `:1896-1916`); `TtsHost` voice cache and `voice.prepare` (`gpu_worker.py:583-613`); `ChatterboxAdapter.prepare` and `chatterbox_patches.ConditionalsCache`; `WorkerClient.prepare_voice` (`worker_client.py:453`); `TakeWriter.write(voice_ref_sha256=, provider_voice_id=)` (`takes.py:127-131`); `views.voice_object` (`views.py:154-171`) | lift the M0 voice rule (`scheduler.py:764-765`); set `voice_id` on the item (`scheduler.py:794-798`); `voice_key` and `prepare` in `Flow.build_request` (`scheduler.py:816`); pass `voice_ref_sha256` / `provider_voice_id` from `Flow._context` (`scheduler.py:878-889`); presets in `envs.engine_view` (`envs.py:229`) |
| New voice: clips, clip gate, Whisper transcripts, own-voice rights | tables `voices`, `voice_rights`, `voice_engines`, `voice_clips`, `assets` with their triggers (§4.4); `records.ensure_fixture_voice` as the insert pattern (`records.py:150-170`); `Library.voice_dir` (`library.py:210-212`) and `Library.place` (`:263`); upload bypass `raw_body_prefixes` (`app.py:222-235`, `create_app` `:489-490`); the CPU judge `HostPool.cpu_nq()` + `WorkerClient.transcribe` (`host_pool.py:838`, `worker_client.py:461`); `audio.analyze` for SNR and clipping | a voices route module in `routes/__init__.py:17`; pass `raw_body_prefixes` at `__main__.py:510`; an `asset` intent kind already allowed by `file_intents` (schema) but not applied by recovery (`recovery.py:229-233`) |
| Circle (the owner's) | `segments.circled_by` ∈ `nq, owner`, trigger `segments_circle_check`; `_circle_best` never overrides `owner` (`scheduler.py:906-907`); `states.recompute_segment_state_cx` | `POST /api/v1/segments/{id}/circle`; queue the mirror item in the same transaction (SPEC §12.7 item 5) |
| Perform again | `WorkStore.enqueue`, the unique index `work_one_generate_per_attempt` (schema); `seeds.seed_for(base_seed, segment_id, attempt, range)` (`seeds.py:89`); `retry_quarantined` shows the next-attempt rule (`scheduler.py:382-398`) | `POST /api/v1/segments/{id}/renders`; a `perform_again` path in `Flow` (today only `perform_line` makes generate items) |
| NQ gate v1 with badges | `nq.gate_v0` (`nq.py:299`), `Verdict` with `retry` allowed by the `takes.nq_state` CHECK; `nq_thresholds` table; `textnorm.compare`, `failures`, `stretches`; `nq_object` in `TakeView` (`views.py:229-249`); `segment_state` never passes without a `pass` verdict (`states.py:65-76`) | gate v1 beside gate v0 in `nq.py`; `_circle_best`'s rank (`scheduler.py:891-895`) per SPEC §16's v1 rule |
| Export of a take | `exports` table; `Library.place` (never overwrites, `-2` …); `helpers.run_helper` for an encoder; `audio.read_audio` | `/api/v1/takes/{id}/exports` and `/api/v1/exports/{id}/file`; the `export` intent's apply in `recovery` |
| Preview and peaks | `audio.preview_wav_bytes` (`audio.py:206`); `takes.peaks` BLOB written by `peaks_blob` (`takes.py:61`); `routes/booth.serve_audio` Range handling (`routes/booth.py:203-242`) | `/api/v1/takes/{id}/preview`, `/peaks`; settle on the BLOB, not `audio.compute_peaks`' JSON pairs (`audio.py:173`) |
| Waits on the button (`POST /api/v1/estimates`) | `GpuArbiter.announce` (`arbiter.py:1394`) → `Announcement.wait()` (`arbiter.py:978-983`) in SPEC §6.12's shape; `switch_cost` (`arbiter.py:950`); `CostTable` (`arbiter.py:902`); `perf_stats` rows from every generate (`states.py:282-291`) | the route; a `CostBook` fed from `perf_stats` passed to `wire_gpu(costs=…)` (today none: `wiring.py:707-718`) |
| `when` (now / after the chapter / queue) | accepted and validated (`routes/booth.py:263-264`); `GpuRequest.switch` (`arbiter.py:281`) and `SWITCH_CHOICES` (`arbiter.py:82-85`) | pass `when` through `perform_line` into the request |
| Engine room with only tested controls | `registry.manifest(...)["offered_params"]` (`registry.py:456-472`); `_check_params` (`routes/booth.py:100-116`); `capabilities/chatterbox.json` | fix the manifest folder first (§11 D1) |

### 10.2 M1b: one chapter end to end

| Feature | Exists | Add |
|---|---|---|
| Projects, chapters, import, segmentation, lexicon, revisions | all tables (§4.2–§4.3) with their triggers (`segment_texts_current`, `block_texts_current`, FTS); `records.mint_base_seed` (`records.py:31`); `Library.project_dir` (`library.py:206-208`); `db.write()` for bulk inserts in one transaction; `dbcheck.search_segments` for Ctrl+K (`dbcheck.py:53`) | project and chapter routes (SPEC §6.14); the import pipeline (ChapterStream ports); a new-text-revision transaction (SPEC §12.7 item 1) that cancels older generate items and calls `recompute_segment_state_cx` |
| The render queue | `WorkStore.batch` + `enqueue` (`scheduler.py:172-184`, `:203-225`); priority `production` (`arbiter.py:76`); `chapter_id` on `GpuRequest` (`arbiter.py:279`); generate and check already separate items (`states.py:271-273`); requeue/quarantine (`scheduler.py:356-380`, `infra_failure` at `:367`); recovery requeues interrupted items (`recovery.py:243`); the queue starts paused | a chapter `Flow` or a dispatcher by item kind/origin (today `build_scheduler` wires one `build_request` and one `apply`, `scheduler.py:714-722`); NQ retries (`reason` `nq_retry`, `retry_step`); the 15-minute checkpoint (nothing exists); `GET /api/v1/work-items`; chapter cancel (`cancel_run`) |
| Mastering on the CPU lane | `renders`, `render_segments` (sealed by triggers); `Library.work_master` (`library.py:222-224`); `file_intents.kind` `render`; `Scheduler(runners=…)` (`scheduler.py:414-439`); `helpers.run_helper` | a `master` runner; a CPU-lane policy (one `cpu` slot is shared with the CPU judge, `scheduler.py:430`); the `render` intent's apply in `recovery` |
| Chapter proof and pre-delivery QA | `nq_checks.kind` `proof` with `render_id` (schema); `textnorm`; `nq.judge_*` | a proof path (`nq.record_check` is take-only, `nq.py:518`) |
| Chapter events | topic `chapter:<id>` (`events.py:51-52`); `chapter.progress` throttled as a snapshot (`events.py:207-209`); `states.chapter_counts` (`states.py:114`); `StateView.chapters` placeholder (`routes/state.py:88`); `QueueTracker` as an in-memory counter pattern (`routes/admin.py:43-88`) | SPEC §7.4's in-memory path (no DB read per event); a `chapter.progress` publisher; keep chapter takes off `booth` (`events.py:201-206`) |
| Storage safety | mirror queueing for paid takes (`states.py:275-278`); `Library.place`; `backup.make_backup` with every reason (`backup.py:29-31`); `recovery.finish_purges` (`recovery.py:274`); `disk.DiskMonitor` (`disk.py:102`) and the take writer's `disk` hook (`takes.py:115-123`); purge, disk and cache settings registered (`settings.py:126-132`) | an `io` lane runner (`Scheduler.slots`, `scheduler.py:430`); mirror on circle; sidecars (SPEC §13.3.5); reconcile at start-up (after step 12, `__main__.py:483-491`); a periodic maintenance task (`__main__.py:541-556`, `:825`); restore; the purge |

### 10.3 M1c: Review

| Feature | Exists | Add |
|---|---|---|
| Straight-through play, flags, approval | `plays`, `approvals`, `flags` tables; `segment_state` already blocks `pass` on unresolved flags (`states.py:70-76`); `renders.state` `frozen`/`retired` and `renders_one_frozen`; `chapters.approved_at`, `frozen_render_id` | flag, listening and approval routes (SPEC §6.14); the approval transaction (SPEC §12.7 item 6) |
| Frozen master into the library | `Library.place`; `backup.make_backup(reason="approval", chapter_id=…)` (`backup.py:103-106`) | the freeze copy and its sidecar |
| Render audio with Range | `routes/booth.serve_audio` (`routes/booth.py:203-242`) | `/api/v1/renders/{id}/audio` over the same helper |
| NQ calibration | `nq_thresholds` (with `evidence_json`); `textnorm.pooled`; the window-1 judge fixtures (`tests/fixtures/nq/20261216-w1/`) | the labelling flow and threshold versions |

---

## 11. Debts

Half-built things M1 must finish, with evidence. Items marked **(D…)** are referred to above.
Each was checked in the code on 2026-12-22 unless it says otherwise. `followups-open.md` is
`docs/build/followups-open.md` (swept 2026-12-15, before the GPU windows).

### 11.1 Fix before M1 code builds on it

| # | Debt | Evidence | Why it blocks M1 |
|---|---|---|---|
| D1 | **The measured capability manifest is never read.** `registry.DEFAULT_CAPABILITIES_DIR` is `<repo>/capabilities` (`registry.py:411`), which doesn't exist; window 1 wrote `engine/voxpop_engine/capabilities/chatterbox.json`. Nothing passes `capabilities_dir` in the live engine (`wiring.GpuWiring.parts`, `wiring.py:239-247`; `__main__.py:506-508`) | `docs/build/done/w1-decide.md` "Decisions" and "Left" [1]; `spec-errata/w1-decide.md` §1 | the live engine serves the provisional 120 s / 180 s call and load times instead of the measured 64 s / 137 s, no determinism class (`seed_reproducible` measured) and no engine-view `capabilities` (None, `envs.py:217-219`). `offered_params` is `["seed"]` either way: the two probed params have `effect: false` and the other four weren't probed. M1a's "Engine room with only tested controls" and the wait estimates read this |
| D2 | **`last_user_action` is never recorded**, so `wire_gpu` gets none and the studio always counts as unattended: breaker B2 trips at the second device incident within 60 minutes | `incidents.is_unattended` treats None as unattended (`incidents.py:480-491`); `hp.wire_gpu(...)` in `wiring.py:707-718` passes no `last_user_action`; no assignment in `app.py`, `auth.py`, `routes/`, `wiring.py` (grep) | real chapter renders run for hours; a second incident would pause the lane though the owner is at the desk |
| D3 | **Internal settings rows aren't registered** (`gpu.wedged_at`, `gpu.idle_baseline`, `gpu.versions`), and **the version record is never stored** | `settings._REGISTRY` (`settings.py:114-133`) lacks them; every `get_settings` logs "unknown key" for each row: 1,289 warnings in 3 minutes on the owner's real home (`followups-open.md` §2, "Log noise"); `wiring.py:656-664` compares with a `gpu.versions` that nothing writes | the log is unreadable in real use; a driver change is never noticed (SPEC §10.10.5) |
| D4 | **Take provenance misses the engine block and the patch set.** `tts.generate`'s `done` has no `engine` block and `ready` has no `patch_set` or `adapter_version` | `TtsHost._generate`'s return (`gpu_worker.py:648-659`); `build_ready` (`gpu_worker.py:719-737`); the recipe copies `ready.get("patch_set")` (`takes.py:315`), so it is always null; `followups-open.md` §2 rows 4 and 6; `w1-golden` errata 4 | provenance is permanent (`takes_provenance_immutable`, `recipes_no_update`): every real take made before the fix keeps a null `patch_set` and no `hit_token_cap` |
| D5 | **Disk levels aren't enforced.** `disk.DiskMonitor` is never built; the take writer's `disk` hook is never passed; no admission or notice uses the `stop` or `floor` level | grep: no `DiskMonitor(` outside `disk.py`; `takes.py:115-123`; `scheduler.py:708-709`; SPEC §13.1 lists the disk readings and the `stop` level as M0 | a chapter render writes thousands of takes; a full ext4 disk would fail them one by one instead of pausing |
| D6 | **The daily backup runs once, at start-up only.** There is no maintenance loop | `__main__.background_maintenance` (`__main__.py:541-556`) is created once at step 18 (`:825`); SPEC §13.8.1 ("the first maintenance run of each UTC day") and §13.11 ("maintenance every 6 hours") | a studio left running for days has no daily backups; M1b's reconcile, purge and deep verify need the same loop |
| D7 | **A decision on output over full scale is owed** (limiter or peak normalisation) | `w1-golden` done file ("For M1's take path"); `w1-parity-smoke` errata 5 (`r01-builtin.flac` 9 clipped samples); the first real take had QC flag `encode_gain`, peak 0.99 (`docs/STATUS.md`, 2026-12-17) | it changes the take writer's encode step and what every M1 take records |

### 11.2 Finish inside the M1 slice that needs it

| # | Debt | Evidence | Slice |
|---|---|---|---|
| D8 | Booth voices: one hard-coded voice; `voice_id` never set; `voice_key` always None; no `prepare`; real mode lists no presets | `scheduler.py:764-765`, `:794-798`, `:816`; `envs.py:229`; the owner saw "No voices yet" in real mode (`docs/STATUS.md`, owner to-do 1) | M1a |
| D9 | Lifecycle `load` never sends `evict`, so a host holding several models can't make room by LRU | `arbiter._step_for` sends `{"cmd": "load", "model_key": …}` only (`arbiter.py:1657-1660`); `followups-open.md` §2 | M1a |
| D10 | Admission and estimates have no measured figures: the budget uses the registry's VRAM guess and 2 GiB RAM; `wire_gpu` gets no `costs`, so the arbiter's `CostTable` is empty and waits come from host bounds | `wiring.GpuWiring.budget` docstring "no perf store in M0" (`wiring.py:376-381`); `wiring.py:707-718` (no `costs=`); `vram_headroom_mb` / `ram_headroom_mb` aren't settings (`followups-open.md` §2) | M1a (estimates), M1b (long renders) |
| D11 | Event volume: the publisher reads the database for every `work.summary` and every segment delta | `views.work_summary` selects every active item (`views.py:356-357`) and is published from `wiring.py:542-545`; `GpuWiring._delta` reads the segment and builds a full `segment_view` per change (`wiring.py:436-440`, `views.py:289-336`); SPEC §7.4 "Volume": no publisher reads the database | M1b, before a chapter render |
| D12 | `take` events go to every `booth` subscriber, chapter takes included | `events.py:201-206`; `engine-wiring` done file ("the M1b `booth` check for chapter takes") | M1b |
| D13 | The `io` lane has no runner and circling queues no mirror item; a paid take's `mirror` item would wait for ever | `scheduler.py:430`; `states.py:275-278`; `Flow._circle_best` (`scheduler.py:897-922`) | M1b |
| D14 | Recovery applies only `take` and `nq_words` intents and leaves the rest | `recovery.py:229-233` | M1a (`asset`, `export`), M1b (`render`, `mirror`) |
| D15 | `nq_placement` is read only at start; a change needs a restart | `wiring.py:722-723`; `engine-wiring` done file | M1c (calibration may move NQ to the GPU) |
| D16 | The NQ worker's state never reaches the GPU status: `nq.host_state` is always `absent` | `routes/gpu.py:76-79`, `routes/state.py:41-42` | M1a (the Booth shows checking) |
| D17 | A queued CPU `check` left from a GPU-placement run isn't re-laned; a GPU check that errors fails its item instead of becoming a `not_run` check; `at: load` faults can't ride on the arbiter's own `load` | `followups-open.md` §2 (`pipeline-flow`); `Flow._check_request` sends through the arbiter, whose error fails the item (`scheduler.py:851-857`, `:658-661`) | M1b, M1c |
| D18 | `states.TAKE_COLUMNS` lacks `adopted` (recovery has a shim) | `states.py:194-198`; `followups-open.md` §2 | M1b (reconcile adopts takes) |
| D19 | The status chip is fed only partly (incident, breaker, hung, checker, memory, foreign app, loading and mastering rows) | `followups-open.md` §2; `routes/state.chip_view` (`routes/state.py:45-78`) | M1a–M1b |
| D20 | Routes left over from M0: no literal `drain_s` in the shutdown answer, no `admin_eta`, `hosts_info` without `env_key`/`bound_s` | `routes/admin.py:277-287`, `routes/admin.py:142`, `routes/gpu.py:76`; `followups-open.md` §2 | M1 shell |
| D21 | Views query per row: `segment_view` runs four to seven queries per line and `take_view` three to six per take | `views.py:289-336`, `views.py:252-286` | M1b (a chapter of thousands of lines) |
| D22 | A fatal CUDA error before any CUDA context ("no CUDA-capable device") counts as a device incident, not a host start-up failure | `incidents.classify` (`incidents.py:133-143`); `w1-nq-probe` done file [5] (incident `i_82897b9925a7d5c8`) | any slice that adds GPU hosts; it trips breakers on a configuration mistake |
| D23 | `TtsHost._load`'s failure path keeps `__context__` frames that hold the failed call's tensors, so `free_memory` after `oom` can't free them | `followups-open.md` §2 (checked: no `__context__ = None` in `gpu_worker.py`) | M1a (real loads) |

### 11.3 Minor and housekeeping

- `config.py:288-321` dead skeleton settings; `Paths.library_dir` and `Paths.ensure()` unused by
  the engine (`config.py:183-199`).
- `db.APP_VERSION = "0.0.0"` (`db.py:26`) goes into `migrations` rows; `properties` keys
  `last_open`, `created_version`, `last_clean_shutdown_at` have no writer; `last_daily_backup`
  holds an instant, not SPEC §12.8's `YYYYMMDD` (`__main__.py:548`).
- The Booth is created lazily on the first line (`records.ensure_booth` from `perform_line`), not
  at start-up as SPEC §12.2 step 9 says.
- `worker_client.engine_code_sha256()` isn't pinned at start; `interop.set_tool_env` is never
  called; the real `nq_worker` runs as `__main__` with a shim in `backends/faster_whisper.py:61`;
  `gpu.vram_check` (`gpu.py:708`) is the sister app's leftover (`followups-open.md` §2).
- `library._fsync_file`, `_fsync_dir`, `_link_no_clobber` are private but used by `takes.py` and
  `backup.py`.
- Logs: no retention for `kernel-*.log`, `lease-*.jsonl` or `logs/incidents/` (`followups-open.md`
  §2, "§13 housekeeping").
- The engine doesn't serve `/gallery.html`; `StateView` and the OpenAPI export don't list `chip`
  (`followups-open.md` §2 and §5).
- Flaky tests: `test_gpu_window_w2.py::test_a_hung_server_is_never_killed`,
  `test_arbiter.py::test_at_most_one_command_in_flight` under load; `test_slice.py`'s SSE reader
  warning; duplicate operation ids for the `HEAD` routes in `test_openapi.py`
  (`followups-open.md` §4).
- Models: `setup/download_models.py` still writes to the ext4 cache, while the owner's rule puts
  every new model on `E:\AI Models` (`docs/STATUS.md`, 2026-12-16 16:40 and 2026-12-17). M1 uses
  only Chatterbox and faster-whisper, which are already in place.
- The T2 gate's `real_app_home()` doesn't expand `~` (`tests_gpu/conftest.py:64-66`), so gate step
  4 takes the engine lock under the working directory instead of the real app home
  (`tests_gpu/conftest.py:96` → `tools/gpu_window.py:721`). The stray untracked
  `engine/~/.local/share/voxpop/engine.lock` (created 2026-12-16 15:08 UTC) is that lock, so the
  "no other engine" check didn't look at the real engine in that run (`w1-parity-smoke`
  errata 6).
- M0 is committed: when this baseline was read, 73 paths were uncommitted on top of `da9a21c`;
  the owner then committed them as `661b16f` ("VoxPop Development", 2026-12-22 15:43:58 UTC, 187
  files), among them `engine/voxpop_engine/capabilities/`, `tests/test_worker_orphans.py` and the
  regenerated `tests/fixtures/db/m0-exit.db` and `.json`. So the fixture M1's upgrade test uses is
  committed at `661b16f`; the code read here is the same.
- The owner's open steps that touch M1's start: review the arbiter and incident choices
  (`followups-open.md` §7), and the golden verdicts and the optional capability A/B (`w1-decide`).
  The commit of M0 is done (`661b16f`).
