# Open follow-ups after M0's fake exit

Swept on 2026-12-15 by `m0-fake-exit` (decided in STATUS on 2026-12-09: this unit lists every
follow-up still open).

**Method.** I read the Follow-ups part of all 136 done files in `docs/build/done/`. For each item I
checked the code with grep, or a later unit's done file. An item is **closed** if the code has it or
a later done file says it was done. Closed items are not listed here (the notable ones are at the
end). "Take it" names the unit, milestone or owner step that should do it. Nothing in another
unit's files was changed for this sweep.

Items marked *(checked)* were confirmed open in the code on 2026-12-15, with the evidence given.
The others are open because no later done file reports them done.

## 1. For the pending GPU units (windows 1 and 2)

| Follow-up | Raised by | Take it |
|---|---|---|
| At 11:42Z on 2026-12-10 a Windows `python.exe` (uv's cpython 3.12.13, PID 427372) held a compute context. Identify it before the window, and never kill it. | machine-baseline | `w1-preflight-baseline` |
| Run `--only preflight` with `--reply` (and `--sysmem-fallback` if the owner has given it), then `--only idle_baseline`. Compare `idle_baseline`'s `sources` (stream vs query) to learn whether `nvidia-smi.exe -lms` flushes through interop. Note the real `envcheck --mode full` times. | window1-steps, evidence-trail, gpu-readings, window-runner, window-baseline-kit | `w1-preflight-baseline` |
| Guard real-world checks: record a real PowerShell scan as a fixture; see what `--query-compute-apps` lists for WSL and ComfyUI's venv child; confirm the ComfyUI match; consider running the scan in parallel with the samples (a run takes 5–8 s). | guard, window-runner, window-baseline-kit | `w1-preflight-baseline` |
| Add real recordings to the six `gpu-readings` fixtures, confirm the invalid-field message and exit code 2, and add a read-only real query test under `tests_gpu/` (T2). | gpu-readings | `w1-preflight-baseline` or `tests-gpu`'s owner |
| T2's gate has never taken its passing path. | tests-gpu | the first GPU unit |
| The real-mode engine path (real readings, the guard's scans, the `nvidia-smi.exe` record stream, step 13's version queries) is wired but has never run; check step 13's `nvidia-smi` calls fit the 5 s start budget. | engine-wiring | `w1-preflight-baseline` / first real engine start (M1) |
| The wedge keeper's spawn is not exercised by T0 (it refuses the real lease). | window-runner | window 1 |
| First real `load`, `voice.prepare` on r01 and `tts.generate`: check `vram_model_mb`, `warmup_s`, the output dtype, `model.sr` = 24,000 and the telemetry log line. | backend-chatterbox | `w1-parity-smoke` |
| §16.7 probe checks on the real libraries: no `libcuda` mapped on CPU; the warm-up surfaces a missing cuBLAS/cuDNN in `load`; CTranslate2's OOM text matches `OOM_MARKERS`; `vram_model_mb` is sensible; warm-up cost per placement; transcribe a temperature-fallback take twice in one worker and compare. | backend-faster-whisper | `w1-nq-probe` |
| Compute golden metrics, tolerances, determinism, capability and safe length; run `nq_probe.py decide --window last-w1`, then `gpu_window.py run --window last-w1 --only wrap_up`; write `capabilities/chatterbox.json`. The H `label_checked` flag isn't in `kit.json` yet. | window1-steps, window-rules, registry | `w1-decide` |
| Record real settle curves after a crash and after a sleep; they may move the 2 s minimum or the 50 % share (§17). | incidents-settle | window 1 |
| `spike_zonos3.py`'s `ggml_server_argv` takes `LD_LIBRARY_PATH` from the lock's `CUDA_HOME` (12.8); use the build record's `toolchain.cuda_home` (13.3). *(checked: no `toolchain` in `tools/spike/spike_zonos3.py`)* | w2-build-zonos3-ggml | `w2-spike-zonos3-ggml` |
| Run `setup-engine.sh zonos3 build-ggml` again first (it should say "up to date"). Upstream's six CUDA ggml patches are "UNVERIFIED", so a numerical oddity may come from them. | w2-build-zonos3-ggml | `w2-spike-zonos3-ggml` |
| The CUDA server's first start JIT-compiles kernels into `<app home>/cache/zonos3/` (allow for it in `ready_timeout_s`); the JIT likely needs an nvcc that works on glibc 2.43 (12.8's doesn't, so check `host_env` `CUDA_HOME`). The speaker encoder loads on the first clone. Check the server exits within 120 s of SIGTERM. | w2-env-zonos3, w2-build-zonos3-ggml, window2-steps | `w2-spike-zonos3-cuda` |
| First real run of each spike script: nvidia-smi on the shim's PATH (fallback `/usr/lib/wsl/lib/nvidia-smi`, else `context_mb` is null); V3 caps T3 at 1,000 tokens; `jit_s` is null for voxcpm2; `envcheck --mode full` for qwen3tts never ran; the qwen3tts clone cut and `generate_voice_clone`/`dtype=` follow docstrings only. | w2-env-chatterbox-v3, w2-env-voxcpm2, w2-env-qwen3tts | `w2-spike-*` units |
| Run `--plan w2 --only preflight` first, then one `--only spike_<x>` per unit; `w2-wrapup` runs `judge`, `wrap_up`, then `report`. The real `~/.cache` listing may be large. | window2-steps | `w2-*` GPU units |

## 2. Engine code (an M0 tidy-up unit or M1)

| Follow-up | Raised by | Take it |
|---|---|---|
| **`last_user_action` is never recorded**, so `wire_gpu` gets None and a live engine always counts as unattended: B2 trips at the second incident. Record it in the request middleware (§10.9.4) and pass it to `wire_gpu`. *(checked: no assignment in `app.py`/`wiring.py`/`routes`)* | engine-wiring, fault-cuda-incident, fixture-db | app-core / M1 shell unit |
| **`settings.py` doesn't register `gpu.versions`, `gpu.idle_baseline` and `gpu.wedged_at`** as internal read-only keys, so `get_settings` logs "unknown key" once window 1 writes the baseline. Then store the version record at start and mark the baseline stale on a driver change (§10.10.5); give the engine's `Guard` a `baseline` callable reading the row (validated by `guard.parse_baseline`). *(checked: none of the three in `settings.py`)* | engine-wiring, evidence-trail, incidents-settle, window1-steps, guard, window-baseline-kit | `db-settings` owner; best before `w1-preflight-baseline` |
| The real `nq_worker` runs as `__main__`, and importing it by name makes a second copy: add `sys.modules.setdefault("voxpop_engine.nq_worker", sys.modules["__main__"])` (or move the adapter types to `backends/__init__.py`), then delete `_one_nq_worker_module()` from `faster_whisper.py`; add a real-mode subprocess test. *(checked: the shim is still at `backends/faster_whisper.py:61`)* | backend-faster-whisper | nq-worker owner |
| `gpu_worker`: add the adapter's `engine` block to `tts.generate`'s `done` (until then `render()` records `engine`, `hit_token_cap`, `speech_tokens` as null); copy `patch_set` and `adapter_version` into `ready`; optionally report device memory after the CUDA context in `load`. *(checked: neither in `gpu_worker.py`)* | backend-chatterbox, window1-steps | gpu_worker owner; best before `w1-parity-smoke` |
| `TtsHost._load`'s failure path: `raise … from None` still keeps `__context__`, whose frames hold the failed call's tensors; clear it so `free_memory` after `oom` can free them. *(checked: no `__context__ = None`/`clear_frames` in `gpu_worker.py`; the Chatterbox adapter does it for its own loads)* | backend-chatterbox | gpu_worker owner |
| Take writer: record `done.engine` with the take, store `patch_version` as the recipe's `patch_set`, consider flagging `hit_token_cap`. | backend-chatterbox | take-writer owner (M1a) |
| The lifecycle `load`'s LRU `evict`, for hosts holding several models. | arbiter-core, host-pool, arbiter-hosts, engine-wiring | arbiter owner (M1a) |
| The engine never calls `paid_guard.install()` in fake/dev mode, nor `netguard.install_from_env()` (the workers do). *(checked: no call in `__main__.py`/`app.py`)* | test-isolation, fault-fork-cpu-isolation | M2 paid-guard unit (also: refuse `paid_mode_*=live` in fake/dev mode, add adapter constructors to the guard test) |
| `vram_headroom_mb` (default and minimum 3072) and `ram_headroom_mb` (4096) aren't settings yet; `Headroom.from_settings` can't be built. *(checked)* | admission | `db-settings` owner (M1) |
| Admission's other wiring: the perf store's RAM figures (per engine or per model?), `ram_peak_mb` from `VmHWM` and `VmRSS` 60 s later, the `rtf` median for `SpillWatch.check`; the NQ worker's `raise_oom_score_adj(500)` and ffmpeg's `choom_argv(argv, 700)` *(checked: neither called)*; tag incidents `memory_pressure`; remove the sister app's `gpu.vram_check` once nothing imports it *(still at `gpu.py:708`)*. | admission | perf-store unit (M1a/M4) and the NQ/ffmpeg owners |
| Measured peaks and the manifest's weight bytes for admission; perf metrics for `teardown`, `settle`, `spawn` and a first start's compile (§12.3 rule 8). | engine-wiring, arbiter-lane | perf-store unit (M1a/M4) |
| `dbcheck`: skip the `perf_stats.voice_id = ''` sentinel, then drop the filter in `test_db_upgrade.py`. | fixture-db | dbcheck owner |
| `tools/db_upgrade_check.py` and the Settings endpoint should call `check_database`. *(checked: no caller)* | dbcheck | M1 settings/maintenance unit |
| `states.py`: add `adopted` to `TAKE_COLUMNS` (recovery has a shim). *(checked)* | recovery | states owner |
| A `queued` check in lane `cpu` left from a GPU-placement run isn't re-laned. | pipeline-flow, recovery | pipeline/scheduler owner |
| A GPU check that errors fails its item instead of becoming a `not_run` check; `at: load` faults can't ride on the arbiter's own `load`. | pipeline-flow | pipeline / arbiter owner |
| The fake ASR: a bare `{{fault:asr_hang}}` doesn't hang through the engine (the sidecar's `hang_s` null reads as "no hang"); mark "for ever" in the sidecar. `fake_tts._hang` could restore SIGTERM itself. | worker-orphans | owner of the fakes |
| The host-pool `Sampler.scan` `IndexError` guard (see `spec-errata/fault-foreign-holder.md`). | fault-foreign-holder | host-pool owner |
| The settle's step 4 ends "settled (unexplained)" while VoxPop's own just-exited process still holds VRAM, if it's slow to return and the guard calls it foreign; consider excluding the stopped processes' own memory. | window2-steps | incidents/settle owner |
| Routes: a literal `drain_s` in the shutdown response *(checked: none)*; `admin_eta`; `hosts_info`'s `env_key`/`bound_s` and the real `nq` host state in `gpu_view`; `residency_probe_passed` in the settings PATCH; `nq_placement` is read at start only (a change needs a restart). | engine-shutdown, engine-wiring, routes-gpu, routes-state | routes owners (M1) |
| Optional: `GpuStack.close(abandon_inflight=True)` to replace the drain's duplicate. | engine-shutdown, engine-wiring | shutdown owner (optional) |
| The chip is fed only partly: the incident, breaker, hung, checker, memory, foreign-app, loading and mastering rows. | e2e-slice-status | engine owner (M1) |
| `worker_client.engine_code_sha256()` should be pinned at engine start. *(checked: not called at start)* | worker-client | app-core owner |
| `interop.set_tool_env(...)` at start-up, so the PowerShell scan carries the identity marks. *(checked: only defined, never called; `wiring.py` passes `tool_environment` elsewhere)* | guard, helpers-nokill | engine-startup owner; before window 1's guard runs in a live engine |
| `server_shim.py` imports `hostenv`, `config` and `credentials`, which `WORKER_MODULES` doesn't list, so `code_sha256` doesn't cover them; consider exporting `VOXPOP_HOME` to every host. | server-shim | protocol owner (M4) |
| `registry.ModelInfo.progress` holds `synthesize`/`transcribe`, but §8.6 says command names. | protocol-messages, gpu-worker-host | registry owner + SPEC |
| `config.Paths.library_dir` still uses the old `Library/` layout (`config.py:185`). | library-paths | config owner |
| `library._fsync_file`/`_fsync_dir`/`_link_no_clobber` should become public names. | take-writer | library owner |
| `app.py`: 500 handlers should use `redact.new_error_ref()`; the keystore must call `redact.register_secret()` on loaded keys. | redact-logging | M2 keystore unit |
| §13 housekeeping: 14-day retention for `kernel-*.log` and `lease-*.jsonl`, and a retention rule for `logs/incidents/`. | evidence-trail, incident-notes | M1 housekeeping unit |
| The first schema change must read the stored library before opening the database, so the pre-migration backup works. | engine-startup | the first migration unit |
| The engine should serve `/gallery.html` statically (§6). *(checked: no route)* | ui-gallery | app-core owner |
| **Log noise:** the real home's settings table holds `gpu.idle_baseline`, which `voxpop.settings` doesn't know, so every settings read logs "ignoring stored setting 'gpu.idle_baseline': unknown key": 1,289 warnings in 3 minutes on 2026-12-18, about 8 a second with nothing running. Register the key (or migrate it out) and warn once per key. *(engine-20261218.log)* | owner's first run, 2026-12-22 | settings owner / M1 shell unit |
| Hosts that wait could import `lifecycle` and `config` up front (the first holder identification takes about 150 ms). | lease-locking | lease owner (minor) |
| Replace `fixtures/lease/sister_*.json` with bytes written by the patched LyreBird `gpu_lease.py`. | lease-files | lease test owner (minor) |

## 3. UI and launcher

| Follow-up | Raised by | Take it |
|---|---|---|
| `App.tsx` still shows a placeholder `<Drawer>`; mount `<SettingsDrawer …>` *(checked: mounted only in the gallery)*. The chip's "GPU settings" should open Advanced > GPU. | ui-settings, ui-chip, e2e-slice-status | M1 shell unit |
| The Booth shows raw work-item state words such as "dispatched"; a words table is needed. | ui-booth, e2e-slice-status | M1a UI |
| No node test covers `StateView.chip` or the `chip` event. | e2e-slice-status | UI owner |
| The launcher's `ShowAlerts` should honour an alert's `tray` field, instead of `ui_clients` at poll time. *(checked: only `AlwaysShow` for `gpu_wedged`)* | incident-notes | launcher owner |
| The gallery should set `data-gallery-ready`. *(checked: absent)* | ui-shooter | gallery owner |
| Re-run the shots now that the Booth is mounted, check the line/take selectors (the pending entries should vanish), and run `setup/make_icon.py --frames` for all icon sizes. | ui-shooter | shots owner |
| e2e check of `document.fonts` (§18.4). *(checked: absent)* | ui-fonts | e2e owner |
| e2e coverage of Modal, confirm and Drawer; a reset icon. | kit-choices-overlays | M1 UI |
| The UI's `nq.reason` text from `reasons_json`. | nq-gate | M1 UI |
| The engine should report paths, `schema_version` and weights in state/engines, a `reduce_motion` setting and an open-folder route; then a THIRD_PARTY_NOTICES modal and a Settings > About link. | ui-settings, ui-gallery | M1 |
| `LoadFailed` in the shell; Meter budget tones (§18.8.6); a spend/unit Meter format. | kit-status, ui-gallery | M1/M2 UI |
| Remove the unused `useUi.logOpen`. | ui-shell, ui-settings | anyone (minor) |
| Drop the `tests/setup.ts` entry in `tsconfig.e2e.json`. | skel-ui-build | UI owner (minor) |
| Optional: stronger runtime shape checks per view. | ui-api-state | optional |
| Launcher behaviour not covered by automation: the tray, the quit and hung-choice dialogs with a live drain. | launcher-quit, launcher-window | the owner's double-click check (D17), see `docs/build/m0-fake-exit.md` |

## 4. Tests and flakes

| Follow-up | Raised by | Take it |
|---|---|---|
| `test_gpu_window_w2.py::test_a_hung_server_is_never_killed` is flaky: after it SIGKILLs the hung fake server, pytest still holds a descriptor of the lease's open file description. Close the runner's descriptor deterministically, or let the test wait for the lock. It was the only failure in m0-fake-exit's full run, and then passed 2 of 3 runs alone. | worker-orphans, slice-t0, m0-fake-exit | window2-steps owner |
| `test_slice.py`'s SSE reader thread raises `AttributeError: 'NoneType' object has no attribute 'peek'` when its response is closed under it (a `PytestUnhandledThreadExceptionWarning`, not a failure); stop the thread before closing. | m0-fake-exit | slice-t0 owner (minor) |
| `test_openapi.py` warns of duplicate operation ids for the `HEAD` twins of `/api/health` and the take audio route. | m0-fake-exit | openapi owner (minor) |
| `test_arbiter::test_at_most_one_command_in_flight` flakes under load (84 sends against 85 sections). | window1-steps, worker-orphans | arbiter owner |
| A test that never stops its live engine holds its port lock until the pytest process exits. | suite-green | test owner (minor) |
| `_quarantine/` isn't exercised (no crash point leaves an unadoptable FLAC). | fault-engine-killed | a later unit with a corrupt intent |
| The suites are timing-sensitive under parallel load (short sleeps, a 2 s cancel bound). | gpu-worker-faults | informational |

## 5. Repo, setup and environments

| Follow-up | Raised by | Take it |
|---|---|---|
| `.gitattributes`: add `*.diff text eol=lf` (or `-text`) so the LyreBird diff stays applyable on a Windows checkout, and `*.svg text eol=lf`. *(checked: neither present)* | lb-patch-lease, lb-patch-diff, lb-apply, icon-mark | owner (skel-repo) |
| Reword the LyreBird mention in `setup/envs/control/requirements.in`'s header and drop its hygiene exception. *(checked: still there)* | skel-repo | owner |
| Regenerate and commit `THIRD_PARTY_NOTICES.md` whenever an input changes (each env rebuild; window 2's envs since). | notices | owner |
| Re-run `tools/export_openapi.py` whenever a route or model changes; `docs/api/openapi-v1.json` and SPEC §6/§7 should list `chip` in `StateView` and the `chip` event. *(checked: no `chip` in the export)* | openapi, e2e-slice-status | openapi owner + SPEC owner |
| A build could warn about, or remove, a stale `envs/<env>.old-*`; `envcheck`'s JSON shows `"cuda_archs": []` while `cuda_arch` passes. | w2-env-zonos3 | setup / envcheck owner |
| Consider moving `lock_pin_violations`' JSON update into `env_tools.py lock-write`. | w2-env-chatterbox-v3 | env_tools owner |
| Optional: the ggml and textnorm submodules as `build_only` sources in zonos3's `env.lock.json`. | w2-build-zonos3-ggml | w2-env-zonos3 owner |
| Optional: `--no-build` (sdist build requirements are unhashed). | w2-env-voxcpm2 | owner |

## 6. SPEC owner: errata to fold into SPEC.md

Each unit's `docs/build/spec-errata/<unit>.md` has the details. Still to fold, as their done files
ask: §9.10 step 3's device is `cuda` (slice-t0, e2e-slice-status, engine-wiring); §8.11.4, §9.5.3,
§4.6 step 3, §9.8.3, §9.11 #4 and #6 (worker-orphans, fault-engine-killed); `hang=<s>` is unscaled
(fault-hung-host); fault-vram-poison's two errata; §8.5, §8.7, §8.8, §8.9, §8.13, §8.11.2, §8.15
(gpu-worker-host, worker-client, backend-chatterbox, nq-worker-fake); §8.10, §10.4.6, §8.12.1
(protocol-loop); §8.14 (server-shim); §14.1, §14.4, §14.5, §14.7 (env-parity, w2-env-*); §15.3,
§15.4, §15.9, §15.12 (chatterbox-patches, backend-chatterbox); §16.1–§16.3 (backend-faster-whisper,
nq-worker-fake); §17.5 and §17.6 (window2-steps, w2-env-zonos3, w2-build-zonos3-ggml); SPEC 4.10
step 3's `mode` body (launcher-selftest); a "call"-mode / `ping`-during-hang wording
(gpu-worker-faults). PLAN §5.4: cite the machine-baseline note, correct "12.8 … already at
`/usr/local`", and update C:'s free space (machine-baseline, w2-build-zonos3-ggml).

## 7. Owner steps

| Follow-up | Raised by |
|---|---|
| **Double-click the VoxPop desktop icon** (it starts `VoxPop.exe --fake`) and run one line end to end; the steps are in `docs/build/m0-fake-exit.md`. | m0-fake-exit (D17) |
| Review and commit the LyreBird lease patch in `c:\repos\MusicPrompter` (uncommitted, 11 files). Open there too: the flaky `test_an_unacknowledged_cancel_kills_the_worker`, the short-section turn-taking refinement (a shared-protocol change), the optional "try at once" in `acquire`, a SIGTERM-drain follow-up patch, and the launcher-timeout risk (a quit or unload now also waits for VoxPop's section and the settle). | lb-apply, lb-patch-diff, lb-patch-worker, lease-locking |
| Record the owner kit (r01, g01–g10, p01, texts in `texts-v1.json`) into `C:\Users\david\Music\VoxPop\Lab\m0-owner-kit\`, then `kit-check --verbatim all`. *(checked: the folder doesn't exist yet)* | window-baseline-kit |
| Read NVIDIA Control Panel's "CUDA - Sysmem Fallback Policy" (global and per program) for `--sysmem-fallback`. | machine-baseline, window-baseline-kit |
| Look at the `WHEA-Logger` warning (event 17, a corrected hardware error) logged at 2026-12-08T17:16:46Z; it may matter to the November crash. | evidence-trail |
| Trim `nvidia-smi -q`'s process list from the machine-baseline note before sharing the repo publicly, if wanted. | machine-baseline |
| Decide whether `nq_placement` stays `cpu`/`gpu` (§12) or becomes `cpu_int8`/`gpu_fp16` (§16.4). | window-rules |
| Confirm the arbiter and incident choices listed in those done files: what "Queue" means as a switch choice; reusing a clear context-guard verdict for ≤ 30 s; "Proceed once" re-checks and lasts one episode; the lane shows `running` from the lease acquisition; host bounds before measurements; a hung host stops all GPU dispatch; the `hung` record's endings; the `<id>.r2` retry id; `oom` loads aren't retried; the canary works in `<app home>/tmp/canary/`; B3 doesn't trip when the incident quarantines its item; the NQ canary's probe fallback; every record kind gets an `incidents` row; the settle keeps reading to 120 s; `gpu.wedged_at` clears only on a passing canary; the order of the start pause reasons. | arbiter-core, arbiter-lane, arbiter-hosts, incidents-procedure, incidents-settle |
| §10.8.6 wants the instant of each guard choice, but `gpu_guard_decisions` keeps only the choice. | arbiter-lane |
| Sign off the gallery, the icon, the splash PNGs and the shot pack (§18.11.4). | icon-mark, launcher-look, ui-shooter |
| Commit the build's files (the owner commits). | every unit |

## 8. Deferred by design to later milestones

Not M0 work; listed so nothing is lost. M1a: voices (`voice_id`, `prepare` on `GpuRequest`, the
`<id>.r2` retry), `/preview`, renders, circle, presets, the waveform route's peaks (still the old
JSON-pair form in `audio.compute_peaks`), project base seeds (`seeds.new_base_seed`,
`seeds.seed_for`). M1b: `cancel_run`, an in-memory event path for chapter renders, keeping chapter
takes from `booth` subscribers, `run_finished`/`overnight` alerts, step 8's reconcile. M1 generally:
routes-queue's pause/resume/cancel, backups on approval/restore/manual with the release version,
the NQ-result, circle and new-text-revision transactions calling `recompute_segment_state_cx`.
M2/M4b: the Spend block, cloud fields on takes, cloud and io lane runners. M4: a Tier 2 variant of
the foreign-holder test; how model servers with a CUDA context but no lease fd are protected;
Tier 1 `confirm`/`switch_needed`.

## Notable follow-ups found closed

The sister-app hygiene hits in `make_icon.py`, `fields.tsx` and `arbiter.py` (suite-green); the
stale `test_quit_chain_steps` and `test_gpu_window_w1` assertions and the fake-device overlap flake
(suite-green); the poison-pill request ids and the worker orphans (worker-orphans); the 350-character
refusal (`scheduler.py`); the `oom` retry's `_retry_id` (`arbiter.py`); the 500-line host stderr
buffer (`host_pool.STDERR_KEEP`); the Booth and the real status chip mounted (e2e-slice-status);
`format_vectors.json` in the UI tests; every live `notice` shown as an in-app toast (`live.ts`,
proved by `status.e2e.ts`) and `gpu_wedged` always shown from the tray (`AlertItem.AlwaysShow`);
the launcher tooltip's 63-character cut
(`TextUtil.Clamp(…, 63)`); the shooter's mock port 8696; the engine's `keep_waiting` route; the
env builds and `selfcheck.sh` (env-parity, env-nq); `test_auth` passing in full (auth units); the
GPU-stack wiring, the `Flow` and the event mapping (engine-wiring); ggml built with CUDA 13.3
(w2-build-zonos3-ggml, 21:06 update).
