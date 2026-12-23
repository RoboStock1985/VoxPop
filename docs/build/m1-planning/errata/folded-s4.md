# Errata folded into SPEC §4 (spec-work/04.md)

Folder for §4 (Engine CLI, start-up and the launcher). Started 2026-12-22.
Only `docs/build/m1-planning/spec-work/04.md` and this ledger are edited.

Status: complete (2026-12-23). All 108 items have a row. The first run edited §4.1–§4.9; the
second run edited §4.8 (two small changes), §4.10–§4.14 and the §4.12 rows that the first run's
ledger rows for launcher-selftest check 14, auth-sessions and launcher-start already described.

## Ledger

| Errata file and item | Kind | Outcome | Where | Note |
|---|---|---|---|---|
| run-engine.md (SPEC 4.2 step 4: "lock stamp" and "lock's SHA-256" not defined) | spec_gap | applied | §4.2 step 4 | Stamp `<install home>/envs/control/voxpop-env.json`'s `env_lock_sha256` vs `sha256sum` of `<repo>/setup/envs/control/env.lock.json`; either missing is `env_mismatch`; read with `sed`, no Python (`run-engine.sh:21-32`). Also gave the as-built `env_mismatch` message ("…is out of date. In WSL run: …"). |
| run-engine.md (the error message's repo path is $REPO) | spec_change | applied | §4.2 step 3 | `<repo>` in both messages, defined as the checkout the script runs from (`run-engine.sh:6-10`). |
| config-roots.md (§4.3 vs §9.2: real paths from `$HOME`) | spec_gap | partly | §4.3 intro; §4.3 Real mode (new bullet) | `~` is `$HOME`, else the password database (`config.real_home`). Added that the lease client still accepts only the password database's directory, so a real engine whose `$HOME` differs fails with `startup` (`lease.py:138-142`, `:919-923`). The §9.2 sentence is cross-section. |
| config-roots.md (§4.3 fake mode: the library only from `--library`) | spec_change | applied | §4.3 Fake mode | `VOXPOP_LIBRARY` ignored too (`config.py:271-274`). Same bullet now says "be or lie under … `Music` folder, ignoring case", the code's regex on the lower-cased path (`config.py:209-212`), which §9.2's fold points at. |
| config-roots.md (§4.3 the OneDrive check) | spec_gap | applied | §4.3 Real mode | Any path segment starting with `onedrive`, ignoring case (`config.py:216-217`). |
| config-roots.md (Windows-style app home, install home and model paths) | spec_gap | applied | §4.3 intro | `C:\…` for the homes and the model cache is refused as relative; only the library takes `C:\…`/`C:/…`. |
| config-roots.md (Added 2026-12-17: the model cache may lie under `/mnt/`) | already_in_spec | rejected (no change) | §4.3 table | The Model cache row already says it (owner, 2026-12-16); `config.py:244-249` has no `/mnt/` check on it. |
| config-roots.md (§4.3 real mode: the `VOXPOP_FAKE_*` refusal) | already_in_spec | rejected (no change) | — | §9.2's rule (`config.py:266-267`, `startup`); nothing in §4. |
| config-roots.md (`ConfigError` and `check_port`) | already_in_spec | rejected (no change) | §4.7 codes | The two codes are §4.7's; the class and helper are implementation. |
| config-roots.md (§9.2's "the library is the real one" subsumed by §4.3's Music-folder rule) | spec_change | rejected (nothing in §4) | §4.3 Fake mode | §4.3 already has the Music-folder rule (now "ignoring case"); the §9.2 rows are cross-section. Note for §9.2: the code compares the `normpath`, not the `realpath` (`config.py:203-212`), so the fold's "after `realpath`" isn't as built. |
| config-roots.md (§3.6 vs the skeleton: `Paths.models_dir`) | spec_change | rejected (nothing in §4) | §4.3 table | §4.3's `VOXPOP_MODELS`, else `<app home>/models` is as built (`config.py:168-169`); the §9.2 rows are cross-section. |
| engine-startup.md 4 (§4.3/§4.5 step 2: a stored library, setting name and placeholder) | spec_change | applied | §4.3 table (Library row), §4.3 library bullets; §4.5 steps 2 and 10 | `library_root_win` (§6.7). New bullet: real mode, with neither `--library` nor `VOXPOP_LIBRARY`, the other roots are resolved with the never-created placeholder `/mnt/c/Users/voxpop-pending/Music/VoxPop` and the library at step 10 (`__main__.py:332`, `:359-368`, `:469-474`). Written to the §4.3 precedence (setting above `--default-library`); the as-built order is engine-startup 4 (precedence), a code follow-up. |
| engine-startup.md 4 (§4.3/§4.5 step 2: a stored library, precedence) | code_followup | code follow-up | §4.3 (unchanged precedence) | As built the engine resolves `--default-library` at step 2 (`__main__.py:419-426`) and reads `library_root_win` only when no source at all names a library; the launcher always passes `--default-library` (`VoxPop.cs:1309-1310`), so a library chosen in Settings never takes effect. Spec keeps cli, env, setting, default. Owner review asked for (classifier); no marker since the spec doesn't change. |
| skel-engine-paths.md 2 (no library fallback) | already_in_spec | rejected (no change) | §4.3 Real mode | `ConfigError('library', 'No library folder is set. …')` (`config.py:276-281`), word for word. |
| skel-engine-paths.md 3 (config: dropped LyreBird settings, added work_dir and models_dir) | already_in_spec | rejected (no change) | §4.3 | Nothing in §4 names the dropped settings; `work_dir`/`models_dir` are §1.8.2's. |
| lifecycle-identity.md (§4.4: model_server or helper) | spec_gap | applied | §4.4 table, new **Roles** bullet | Model server: marked, neither host module, `/proc/<pid>/exe` resolves under `<install home>/envs/`; else helper (also when `exe` can't be read); same sweep treatment (`lifecycle.py:252-266`). |
| lifecycle-identity.md (§4.4: a relative or empty VOXPOP_OWNER_HOME) | spec_gap | applied | §4.4 Paths bullet | Must be absolute; empty or relative never matches (`lifecycle.py:253-255`). |
| lifecycle-identity.md (§4.4: the matcher returns every match, children flagged orphan) | spec_gap | applied | §4.4 Orphan bullet | Every process of H, children flagged, engines never; the sweep acts on orphaned children only (`lifecycle.py:272-296`, `:557`). |
| lifecycle-identity.md (§3.6: the engine lock's helper) | already_in_spec | rejected (no change) | §4.5 step 8 | File, `flock(LOCK_EX \| LOCK_NB)` and `O_CLOEXEC` already there; the helper's name is code. |
| server-shim.md 10 (Python servers aren't "an executable under envs/<key>/") | code_followup | code follow-up | §4.4 (rule kept) | A uv venv's `bin/python` resolves to `<install home>/python/…`, so a Python server is labelled `helper`; harmless, since the sweep treats both alike. Follow-up (done/server-shim.md): classify by the marker plus `argv[0]` under `<install home>/envs/<key>/`. |
| sweep.md 1 (§10.4.8's table against §4.4) | spec_change | rejected (nothing in §4) | §4.4 | §4.4 already matches children by `VOXPOP_OWNER_HOME` and servers under `<install home>/envs/`, and its *Decided here* rules out `TMPDIR`; the §10.4.8 table fix is cross-section. |
| launcher-selftest.md (check 14 runs ui/e2e/wsl-procs.sh in list mode) | spec_gap | applied | §4.12 row 14; §4.4 intro | Row 14: `wsl-procs.sh <root>/home` (§9.8.3), list mode only, exit 0 and no output, run up to 10 times a second apart (`VoxPop.cs:5384-5413`); its old "(§4.4)" is gone. Consequence in §4.4's intro: the self-test and the e2e harness use §9.8.3's lister (argv `--home` or `VOXPOP_OWNER_HOME`), not §4.4's matcher (`ui/e2e/harness.ts:386`). |
| engine-startup.md 1 (§4.5 step 7 vs §4.7: `stale_engine` or `engine_running`) | spec_change | partly | §4.5 steps 7 and 8; §4.7 example `VP_ERROR` | Both steps fail with `engine_running`; step 8 gives the as-built message (`__main__.py:444-455`). The §4.7 example's message replaced by the sweep's real one (`lifecycle.py` `STALE_ENGINE_MESSAGE`). §10.4.8 item 1's wording is cross-section. |
| engine-startup.md 3 (§4.5 steps 9-11: the migration happens inside the open) | spec_change | applied | §4.5 steps 9 and 11; Time; Why this order | Step 9 backs up into `Backups\` and migrates inside the open; step 11 only reports it after the open (`migrated_from` > 0, "Updated the database from schema v<n>."), so a failure is step 9's `db`. Why this order: with a library known only from the stored setting the open gets no backups folder, so a migration would fail with `db`; the raw read-only read before the open is a code follow-up for the first schema change. Note: fixing engine-startup 4 (precedence) alone would make that the launcher's normal case, so the two follow-ups belong together. |
| engine-startup.md 8 (§4.5 step 2 logging order) | spec_gap | applied | §4.5 step 4 | The removed-credentials warning is logged once the file handler exists (`__main__.py:412-433`). |
| engine-startup.md 5 (§4.5 step 13: GPU checks) | superseded | applied (the remainder) | §4.5 steps 13 and 16; Why this order | The superseding wiring is as described, but two things weren't in §4: a lease directory or lock file that can't be made gives the queue `lease_dir_failed` (§6.9 already cites §4.5 step 13 for it; `__main__.py:385-404`, `:494-498`); and the evidence trail (kernel log, rolling record) and §10.9.9's start decision run in `GpuWiring.start` at step 16, before uvicorn serves (`wiring.py:276-318`, `__main__.py:810-812`). |
| engine-startup.md 6 (§4.5 step 14: scheduler) | superseded | applied (the remainder) | §4.5 step 14 | The `Flow` and its scheduler over the arbiter replaced the minimal build, but `start_paused=True` stayed: the scheduler is always built paused, with `<check>_failed`, else `restart_recovery`, else `restart` (`__main__.py:494-502`, `wiring.py:722-726`), where §4.5 said "paused if step 12 says so". |
| engine-wiring.md 18 (a failing start decision never fails the start) | spec_gap | partly, owner-review marker | §4.5 step 13 (On failure) | `procedure.at_start` raising: lane paused `owner`, canary owed (`wiring.py:300-307`). The §10.9.9 sentence is cross-section. |
| sweep.md 6 (a lease-free engine that survives SIGKILL, state D) | spec_gap | partly | §4.5 step 7 | It doesn't fail the sweep; logged at ERROR and kept among the leftovers; step 8 then fails, with `engine_running` (the fold's `stale_engine` is engine-startup 1's old name). §10.4.8 step 1 is cross-section. |
| sweep.md 9 (timing details) | spec_gap | partly | §4.5 step 7 | Polled every second; a `VP_STARTING sweep` line when the wait starts, then every 15 s (`lifecycle.py:311-316`, `:655-672`). The 10 s child grace and the 2 s after `SIGKILL` are §10.4.8's (cross-section). |
| engine-startup.md 7 (§4.5 step 16: uvicorn) | already_in_spec | rejected (no change) | §4.5 step 16; §4.6 step 5 | No-op `capture_signals`, `loop.add_signal_handler`, `timeout_graceful_shutdown=5` (`__main__.py:787-818`); the mechanism is implementation. |
| engine-startup.md 10 (shutdown) | superseded | rejected (no change) | §4.6 | `Drain` runs steps 1–4 and `shutdown_engine` is step 5's tail (`__main__.py:600-856`). |
| main-cli.md (§4.5 step 2: remove credential variables) | superseded | rejected (no change) | §4.5 step 2 | `credentials.scrub_environment()` and `disable_core_dumps()` (`__main__.py:411-417`). |
| main-cli.md (§4.5 step 5 / §4.7: only VP_STARTING listen) | superseded | rejected (no change) | §4.5 | All six steps are printed (`__main__.py:444-511`). |
| redact-logging.md 4 (__main__ not yet wired to the redactor and the scrub) | superseded | rejected (no change) | §4.5 steps 2 and 4 | Wired (`__main__.py:405-430`). |
| slice-t0.md (Run 1: nothing wires the flow into the live engine) | superseded | rejected (no change) | — | `wiring.py:702-726`; nothing in §4. |
| worker-client.md (§8.5 `code_sha256` "computed once at start") | code_followup | code follow-up | — (§4.5 unchanged) | Nothing calls `engine_code_sha256()` at start-up (`worker_client.py:94-101`; only `_await_ready` at `:980`), so a host started after the code was edited isn't refused. Fix: call it in §4.5's start-up. Owner review asked for (classifier); no marker since the spec doesn't change. |
| engine-wiring.md 15 (no events before serving) | spec_gap | rejected (nothing in §4) | — | §7.4 has it already (`07.md:156-157`, folded there). |
| engine-wiring.md 9 (§4.6 step 2: running items get 10 s, never cancelled) | spec_gap | applied, owner-review marker | §4.6 step 2 | 10 s in all, none after stdin EOF, never cancelled (`Scheduler.shutdown`, `__main__.py:718-730`, `scheduler.py:520-545`); a still-running item is left to recovery; an item still queued in the arbiter goes back to `queued`. "Step 4 stops its host or helper": M0's CPU work is the NQ check on the CPU nq worker (`scheduler.py:938-955`), a host step 4 stops. |
| engine-wiring.md 8 (a never-sent item goes back to queued at quit) | spec_gap | partly | §4.6 step 2 | §4.6's part is in step 2 (and its owner-review marker, shared with item 9). The §12.6.2 row is already folded (`12.md:1179`). |
| engine-wiring.md 11 (shutdown_mode session_ending) | spec_gap | applied, owner-review marker | §4.6 first paragraph and stdin EOF bullet | `{"mode": "session_ending"}` stops the drain waiting, as stdin EOF does; either mode gives reason `shutdown` (`__main__.py:646-652`, `:830-832`). |
| engine-shutdown.md 3 (VP_EXIT.reason vs the admin route) | spec_gap | applied | §4.6 first paragraph; §4.7 `VP_EXIT` | "(either mode, §6.6; reason `shutdown`)", and in §4.7 "any other internal reason is printed as `shutdown`" (`__main__.py:557`, `:830-832`). |
| engine-shutdown.md 4 (§10.4.7 drain_s) | spec_change | partly | §4.6 step 1 | "The shutdown response's `drain.bound_s` (§6.6) is §10.4.7's `drain_s`". The §10.4.7 sentence is cross-section; §6.6 is already folded. |
| engine-shutdown.md 7 (a dead stdout makes Python exit 120) | spec_gap | applied | §4.6 last bullet | No later line, stdout replaced by `/dev/null` (`__main__.py:95-114`); `ValueError` (a closed stdout) is caught too. |
| engine-shutdown.md 1 (§4.6 step 1: SSE keeps working until step 5) | code_followup | code follow-up | §4.6 steps 1 and 5 (kept) | `Engine.request_shutdown` still closes the bus at once (`app.py:436-447`); §4.6 keeps the streams until step 5, as §6.2 and §7.3 now do. Fix the code and `tests/test_events_stream.py:250-265`. |
| events-stream.md (§7.1: bye when shutdown is requested) | already_in_spec | rejected (no change) | §4.6 step 5 | Conflicts with engine-shutdown 1: §4.6 (and §7.3 as folded) end the streams at step 5; the early close is that item's code follow-up. |
| engine-shutdown.md 2 (stdin EOF always ends the waits) | code_followup | code follow-up | §4.6 (kept) | Nothing sets `Engine.stdin_eof` (`app.py:420`, `:436-454`; the lifeline only calls `request_shutdown("stdin_eof")`, `__main__.py:803-805`), so stdin EOF never shortens a drain, as the reason or later; only `session_ending` does. `tests/test_shutdown.py` sets the event by hand. |
| engine-shutdown.md 6 (abandoning a command, stdin EOF) | code_followup | code follow-up | — | `Drain._close_stack` repeats `GpuStack.close` without `arbiter.close()` (`__main__.py:763-771`); optional `GpuStack.close(abandon_inflight=True)`. No spec text differs. |
| engine-shutdown.md 8 (CPU work in flight finishes within 10 s) | superseded | rejected (no change) | §4.6 step 2 | `Drain.finish_work` times it now (`__main__.py:718-731`); step 2 reworded under engine-wiring 9. |
| engine-wiring.md 13 (the drain read pool.wedged() as a method) | already_in_spec | rejected (no change) | §4.7 `VP_EXIT` | A code fix (`__main__.py:760-761`); `wedged` is in `VP_EXIT`. |
| routes-admin.md (`/admin/shutdown`) | already_in_spec | rejected (no change) | §4.6 step 1 | Pauses `quit`, records `shutdown_mode`, `request_shutdown` (`routes/admin.py:277-287`); §6.6 and §4.6 cover it. |
| worker-orphans.md 1 (a fake hang outlives a dead engine) | spec_change | rejected (nothing in §4) | — | §4.6 step 3 is about real hosts; the fakes' orphan check is §9.5.3's (cross-section). |
| worker-orphans.md 8 (a dev engine outlives a killed test process) | spec_gap | rejected (nothing in §4) | — | The engine is unchanged; the helper's `PR_SET_PDEATHSIG` wrapper is §9.7.1's (cross-section). |
| engine-shutdown.md 5 (GPU stack not wired at start; hung deadlines) | spec_gap | applied | §4.7 `VP_STOPPING` `deadline_at` and `hung` rows | `deadline_at` is the latest of the sections' and hung hosts' deadlines; a hung host's is `since` + `bound_s` × (1 + Keep waiting answers) (`__main__.py:571-595`). The "stack not wired" half is superseded (engine-wiring). Also said a `hung` entry carries the host key and no label (launcher-quit's hung-dialog item relies on it). |
| auth-sessions.md (VP_READY's health_token vs launch_token, §4's text) | spec_change | applied | §4.7 `health_token` row; §4.8 step 7; §4.12 rows 5, 10 and 12 | The row now says vestigial: not returned by `/api/health`, nothing checks it, to be dropped (§5.3.2). §4.8 step 7 checks `launch_token`. §4.12 row 5 says `launch_token`; row 10 is written as built (see launcher-start's health-token row). |
| auth-sessions.md (VP_READY's health_token vs launch_token, code) | code_followup | code follow-up | §4.7 `health_token` row | `__main__.py:503-508`, `:538` still mint and print it; drop it from `VP_READY`, the launcher (`VoxPop.cs:1052`, `:1072`, `:1738-1744`, `:2166-2171`) and the self-test's log scan (`:5349`). |
| engine-startup.md 2 (§4.7 `health_token` vs §5.3.2 `launch_token`) | code_followup | code follow-up | §4.7 `health_token` row | Same follow-up as auth-sessions (code). The row's "returns the same value" is removed under launcher-start's item. |
| main-cli.md (§4.7 lease_dir is a string) | already_in_spec | rejected (no change) | §4.7 `VP_READY` | `""` only when unresolved, which a started engine never is (`__main__.py:536`, `config.py:285`). |
| main-cli.md (oversize lines raise ValueError) | already_in_spec | rejected (no change) | §4.7 Format | 64 KiB cap; `format_line` raises (`__main__.py:83-91`); messages are cut to 200 characters (`:117-122`). |
| launcher-start.md (§4.8 step 7 vs §5.3.2/§6: the health token) | spec_change | applied | §4.7 `health_token` row; §4.8 step 7; §4.9 health row; §4.12 rows 5 and 10 | Healthy: 200, `app` `voxpop`, `launch_token` equal to the launcher's own (a matching `health_token` also accepted); `ok` not required; the probe's client has no `X-VP-Launcher`, the secret's client is built after (`VoxPop.cs:2146-2176`, `:2993-3009`). §4.9's Reads is `app`, `launch_token`: not `api` as the fold said, since the probe never reads it (VP_READY's `api` is step 6's). §4.12 row 10 doesn't compare a token as built (`ProbeAppAsync`, `VoxPop.cs:2180-2193`, `:5494`), so it says `app` is `voxpop`, not "the right launch token". |
| launcher-start.md (§4.8 step 6 / VP_READY: the port check) | spec_gap | applied | §4.8 step 6 | `port` must be a candidate passed (8694 for the self-test); a mismatch is cause `startup` (`VoxPop.cs:1084-1101`, `:2986-2991`). |
| launcher-start.md (§4.8 failure table) | spec_gap | applied | §4.8 start-failure table | `exited` (no `VP_ERROR`) joins `startup`'s row (`VoxPop.cs:1886-1887`); the relay sentence carries the actual port (`StartFailure.Compose`, `:1274-1283`). |
| launcher-start.md (§4.8 fake root removal) | superseded | rejected (no change) | §4.8 `--fake` row; §4.10 step 8 | Removed only after a `graceful` end and for the pattern (`VoxPop.cs:4423-4435`, `:1129-1130`), as written. |
| launcher-start.md (§1.8.9 vs §4.8 root name) | already_in_spec | rejected (no change) | §4.8 `--fake` row; §4.12 | `/tmp/vp-launcher-fake-<8 hex>`, `/tmp/vp-selftest-<8 hex>`, four folders made by `mkdir -p` (`VoxPop.cs:1120-1150`). |
| launcher-quit.md (§3.3 / start-failure cleanup) | spec_gap | applied | §4.8 Start failure | No dialogs: stdin closed at once, the deadlines followed, no `stop` to a hung host, the Job Object closed at the backstop (`VoxPop.cs:2822-2826`, `:3030-3031`, `:3192-3215`); the self-test's chain too (without hooks). |
| launcher-quit.md (TerminateProcess in the spawn-failure path) | spec_gap | applied | §4.8 start step 4 | No `TerminateProcess`: a failed Assign leaves a never-run suspended `wsl.exe`; a failed Resume is ended by the Job Object's disposal (`VoxPop.cs:1590-1612`). |
| skel-launcher.md 2 (launcher port fallbacks 8681-8685) | already_in_spec | rejected (no change) | §4.8 step 2 | §4.8's candidates `--port`..8685 are as built (`VoxPop.cs:274-278`, `:1291-1304`). |
| launcher-window.md (SPEC 4.9 status fields vs 6.6's AdminStatus) | spec_change | applied | §4.9 table (status and queue rows), Tooltip bullet, window-closed balloon, background note | Reads `{"status": AdminStatus}` (§6.6): `ui_clients`, `busy`, `close_behaviour`, `tooltip`, `work.paused`, `work.paused_reason`, `work.left`, `alerts`; a bare AdminStatus and the old `summary`, `queue`, `notifications` are fallbacks (`VoxPop.cs:2516-2573`). Queue row: reads success, then polls the status for `work.paused` (`:4948-4968`). The background balloon's `<summary>` is now `<tooltip>`; the "Work paused" note needs `work.paused` and `work.left` > 0 (`:4785-4794`). The tooltip's own states gained "restarting the engine…" and "connecting…" (`:5020-5053`). |
| launcher-window.md (SPEC 4.9 notifications "in id order" vs 7.7 "once per key") | spec_change | applied | §4.9 Notifications, first two bullets | `alerts` (AlertView, §6.16), newest first; each key once per launcher run, shown oldest first; an entry without `key` uses its `id`, so an old engine's `notifications` read the same (`VoxPop.cs:2541-2570`, `:4798-4830`). "Marked seen without a balloon while a window is connected, `gpu_wedged` aside" is written as the as-built behaviour beside incident-notes' `tray` rule. |
| launcher-window.md (SPEC 4.9 nonce route /admin/nonce vs /admin/nonces) | spec_change | applied | §4.9 table | `POST /api/v1/admin/nonces` (`VoxPop.cs:4518`, `:5311`). |
| launcher-window.md (SPEC 4.9 "Session end" vs 6.6's session_ending shutdown) | spec_change (secondary) | partly | §4.9 Windows session end | §4.9: stdin closed, 3 s, the Job Object closed if `wsl.exe` still runs, no shutdown request, so nothing waits on HTTP; stdin EOF has `session_ending`'s effect (`StopNow`, `VoxPop.cs:3306-3313`, `:4441-4459`). §6.6's row is already folded (`06.md:169`). As built, stdin EOF doesn't yet shorten a drain (engine-shutdown 2, a code follow-up). |
| launcher-window.md (the hung-choice route: {"decision"} at /hosts/{host_key}/decision) | spec_change | partly | §4.9 table; §4.10 step 4 | Route and body applied: `POST /api/v1/hosts/{host_key}/decision`, `{"decision"}` (§6.11; `VoxPop.cs:3253-3264`, `routes/gpu.py:37-38`). Not folded: "Keep waiting sends nothing". The spec keeps `keep_waiting` or `stop`, since the route now takes `keep_waiting` and extends the bound (`routes/gpu.py:154-167`, `host_pool.py:662-674`), which §4.6 step 3 needs: launcher-quit's code follow-up. |
| launcher-window.md (keep-awake follows busy and the quit chain; a background flag) | already_in_spec | rejected (no change) | §4.9 Keep-awake; background bullet | `SetKeepAwake(status.Busy)` (`VoxPop.cs:4786`), on while a quit runs (`:4347`); the `background` flag quits when work ends (`:4789-4795`). |
| launcher-start.md (§6.6 vs §4.9 routes, D19) | spec_change | applied | §4.9 table; §4.10 step 3 | `/api/v1/admin/*`, `nonces`, `{"status": AdminStatus}`, `{"mode": "graceful"}`; `/api/health` unversioned. Not folded: "`session_ending` when Windows ends the session": the launcher closes stdin then and sends nothing (`VoxPop.cs:4441-4459`); the quit chain sends `session_ending` only for a reason no caller passes (`:3119`), which §4.10 step 3 now says. |
| launcher-start.md (nonce format) | spec_change | applied | §4.9 table | 16 random bytes as 32 lowercase hex characters (`Secrets.NewToken(16)`, `VoxPop.cs:588-601`), within §5.3.1's 22–128. |
| launcher-quit.md (§4.10 step 3 vs §4.9 table: the hung-choice route) | spec_change | applied | §4.9 table; §4.10 step 4 | `POST /api/v1/hosts/{host_key}/decision` (§6.11) with `{"decision": "keep_waiting" \| "stop"}`. |
| incident-notes.md (§4's launcher wording against §6.6 and §7.7's `alerts`) | spec_change | applied, owner-review marker | §4.9 Notifications; status row | As launcher-window's notifications item. Marker: "(incident-notes, launcher-window) … the launcher reads `alerts` by key, once per key per run". |
| incident-notes.md (§10.10.7, §7.7 one surface each: AlertView's `kind` and `tray`) | spec_change (secondary) | partly, owner-review marker | §4.9 Notifications, second bullet | The launcher shows the alerts whose `tray` is true (§7.7), with the marker for fixing the surface when the alert is raised. As built the status route drops `tray` and `kind` (`views.py:43`, `:497-502`, `routes/admin.py:153`) and the launcher decides by its own poll (`VoxPop.cs:4810-4818`): an as-built note, a code follow-up. §6.16 and §7.7 are folded (`06.md:660-664`, `07.md:242-252`). |
| incident-notes.md (§10.10.7 `gpu_wedged` always shows) | spec_change (secondary) | partly, owner-review marker | §4.9 Notifications, second bullet | §4.9's *Decided here* now ends "so nothing appears twice, `gpu_wedged` aside", with the owner-review marker (`evidence.py:172`; `AlwaysShow`, `VoxPop.cs:2495-2499`). §7.7's sentence is folded (`07.md:254-256`). |
| chip-engine.md 6 (Tooltip) | already_in_spec | rejected (no change) | §4.9 Tooltip | The launcher clamps `VoxPop — <text>` to 63 characters, 62 plus "…" (`VoxPop.cs:5053`, `TextUtil.Clamp` `:780-787`); AdminStatus `tooltip` is the chip's text cut the same way (`chip.py:84-95`, §6.6). |
| admission.md (§10.7.3 the launcher report's age and field) | already_in_spec | rejected (no change) | §4.9 host row | `win_free_ram_mb` is `ullAvailPhys` (`VoxPop.cs:2701-2702`); the 30 s age rule is §10.7.3's. |
| suite-green.md 2 (test_quit_chain_steps expects the shutdown body {"mode"}) | spec_change | applied | §4.10 step 3 and Restart engine; §4.9 shutdown row | `{"mode": "graceful"}` for quit and Restart engine alike (`VoxPop.cs:3119`; `routes/admin.py:186` refuses extra fields). Step 3 adds that the M0 launcher never sends `session_ending` (no caller passes that reason; session end closes stdin). "Restart engine is the quit chain with the reason `restart`" became "with the same shutdown request (step 3)": the reason only reaches the launcher's log. |
| launcher-selftest.md (SPEC 4.10 step 3's shutdown body {"reason":"quit"} vs §6's {"mode"}) | spec_change | applied | §4.10 step 3; §4.9 shutdown row | As suite-green 2. |
| launcher-quit.md (§4.10 step 3 body) | superseded | rejected (no change) | §4.10 step 3 | launcher-selftest went back to §6.6's `{"mode"}`; folded under that item. |
| launcher-quit.md (§4.10 step 4: Keep waiting sends nothing) | code_followup | code follow-up | §4.10 step 4 (`keep_waiting` kept) | `VoxPop.cs:3182-3190` posts only `stop`; the route takes `keep_waiting` and extends the bound (`routes/gpu.py:160-161`, `host_pool.py:662-674`). Without it the hung host's `VP_STOPPING` deadline stays past, so the backstop asks 30 s later. Fix: send `{"decision": "keep_waiting"}` too. Related (§6.2's follow-up): while stopping, `app.py:246-249` answers 503 to every path but `/api/health` and `/api/v1/admin/*`, so in a quit chain even `stop` is refused as built. |
| launcher-quit.md (hung dialog host label) | spec_change | applied, owner-review marker | §4.10 step 4 | `<host>` is the `hung` entry's host key (`VoxPop.cs:3182-3185`). Also written as built: asked once per entry (`host`, `since`; `:3176-3181`), and `<bound>` as "<n> s" below 120 s, else "<n> min" (`:3266-3274`). |
| launcher-quit.md (receipt text) | spec_change | applied | §4.10 step 7 | Title "VoxPop closed"; the text is the quit's note, if any, then "Released X.X GB VRAM." (`Receipt()`, `VoxPop.cs:2865-2892`; `Notify("VoxPop closed", …)`, `:4409-4420`). Also as built: "(nothing was loaded)" comes before the full stop, and a missing reading gives "VRAM could not be measured (nvidia-smi unavailable).". |
| launcher-quit.md (§4.10 step 8 pattern) | already_in_spec | rejected (no change) | §4.10 steps 7–8 | `^/tmp/vp-(launcher-fake\|selftest)-[0-9a-f]{8}$` (`VoxPop.cs:1129`); removed after the receipt, only after a `graceful` end (`:4420-4435`). |
| launcher-look.md 1 (the launcher's colour class: Tokens, not Palette) | spec_change (secondary) | partly | §4.11 table, `Palette` row | §4.11 already said `Tokens`; added `VoxPop.cs:3331-3350` and pointers to §18.3.5's field list and `engine/tests/test_palette.py`. The §18.3.5 sentence is folded (`18.md:225-233`). |
| launcher-look.md 2 (the splash icon: no 96 px ICO frame) | spec_change (secondary) | partly | §4.11 `SplashForm` row | The 96 px icon is the 128 px PNG frame drawn smaller, read from the ICO's directory (`LoadLogo`, `VoxPop.cs:3407-3441`). §18.5.4's Icon row is folded (`18.md:381`). |
| launcher-selftest.md (SPEC 4.12 check 12: "neither log") | spec_gap | applied | §4.12 row 12 | `launcher-<YYYYMMDD>.log` and `engine-<YYYYMMDD>.log` of the run's `Log.DateStamp` (`VoxPop.cs:412-427`, `:1718`); both must be read; scanned after the quit chain, reported in table order (`:5340-5382`). The values scanned are the secret, the nonce and `VP_READY`'s `health_token` (`:5346-5349`). |
| m0-fake-exit.md 3 (§4.13 step 5: the self-test reads the card's memory) | already_in_spec | applied (clarified) | §4.12 intro | Nothing conflicts, but the unit had to decide it, so §4.12 now says why "needs no GPU" holds: the quit chain only queries `nvidia-smi.exe` (`Vram.ReadUsedMb`, `VoxPop.cs:2596-2658`; §4.10 steps 1 and 6), with no lease and no CUDA context. |
| m0-fake-exit.md 4 (ports: the self-test and the e2e suite share 8694) | already_in_spec | rejected (no change) | §4.12 intro | "port 8694 exactly, which it shares with the e2e harness" (`SelfTestPort`, `VoxPop.cs:221`); §9.8.2 says "never while the self-test runs". |
| m0-fake-exit.md 1 (which shortcut stays on the Desktop after the fake exit) | superseded | rejected (no change) | §4.13 shortcut | The mechanism, `install.ps1` with or without `-Fake` (`install.ps1:333-352`), is as written; when to switch is a STATUS matter. |
| ui-shooter.md 4 (step 6: icon sizes) | code_followup | code follow-up | §4.13 `make_icon.py` (rule kept) | §18.11.3 step 6 records a missing `voxpop-<size>.png` in the manifest, but the shooter records `missing` only when none exists (`ui/mock/shoot.ts:456-463`), and `make_icon.py --frames` hasn't been run (`docs/build/followups-open.md:85`). §4.13 now points at §18.5.2 for `--frames` (changes without an erratum, below). |
| skel-launcher.md 1 (make_icon.py frame list) | superseded | rejected (no change) | §4.13 `make_icon.py` | `FRAME_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)` (`setup/make_icon.py:31`), as written. |
| launcher-look.md 3 (launcher version equals config.VERSION in three places) | spec_change | applied | §4.13 `build.ps1`; §4.14 (new row) | `Program.Version` "0.0.1", `AssemblyVersion` and `AssemblyFileVersion` "0.0.1.0" (`VoxPop.cs:53-54`, `:65`); `test_launcher_version.py` checks both forms. Added the test to §4.14's table. |
| install-ps1.md (§4.13 steps 2-3: a second run) | spec_gap | applied | §4.13 intro | No installed state changes (packages, icon, shortcut); `ui\dist\` and `VoxPop.exe` are rebuilt every run (`install.ps1:275-331`; `build.ps1` compiles every time). The erratum's "settings" is left out: `install.ps1` changes none. |
| skel-install.md (SPEC 4.13 step order: self-test last) | already_in_spec | rejected (no change) | §4.13 steps 4–5 | Shortcut, then self-test (`install.ps1:385-432`). |
| skel-install.md (the CR check when engine/run-engine.sh is absent) | spec_gap | applied | §4.13 step 1 | A missing prerequisite, with the as-built message (`install.ps1:208-220`). |
| skel-install.md (WSL-side checks skipped when the distro probe fails) | spec_gap | applied | §4.13 step 1 | Also when `wsl.exe` is missing (`install.ps1:168-206`); the CR check runs either way (`:208-220`). |
| main-cli.md (§4.1 / §5.3.5 --dev-no-auth needs an explicit dev port) | already_in_spec | rejected (no change) | §4.1 | "with a port outside 8690–8694" covers the 8680 default and every `--ports` value (`__main__.py:157-182`). |
| fault-fork-cpu-isolation.md (§9.11 #9 library) | spec_change (secondary) | rejected (nothing in §4) | §4.3, §4.7 | §4.7's `library` row has "a root §4.3 refuses", and §4.3's fake-mode rule names the Music folders; the §9.2 and §9.11 text is cross-section. |
| engine-startup.md 9 (§9.2 library refusal) | spec_change (secondary) | rejected (nothing in §4) | §4.3, §4.7 | As fault-fork-cpu-isolation: §4.3 and §4.7 agree with `config.py:209-212` and `__main__.py:422-424`; the §9.2 rows are cross-section. |
| tests-gpu.md (§9.7.3 item 4 "no other engine") | spec_change (secondary) | rejected (nothing in §4) | §4.5 step 8 | The gate takes §4.5 step 8's `engine.lock` on the real app home (`engine/tests_gpu/conftest.py:65-97`); the §9.7.3 wording is cross-section. |
| library-paths.md 1 (§1.8.6 six folders; config.Paths still makes Library/) | code_followup | code follow-up | §4.3 library bullets, §4.5 step 10 (kept) | Start-up makes the root and the six folders (`Library.ensure_dirs`, `__main__.py:475-480`), as §4.3 says, and `_quarantine` on demand. Leftover: `config.Paths.library_dir` (`<root>/Library`, `config.py:183-185`) and its mkdir in `Paths.ensure()` (`:195-198`), called only by `engine/tests/conftest.py:248` and `tools/export_openapi.py:29`: drop both. |
| helpers-nokill.md (§3.4 identity marks for interop tools) | code_followup | code follow-up | §4.4 (rule kept) | Nothing calls `interop.set_tool_env(helpers.tool_environment(paths))` (`interop.py:35-42`, `:120`), so `powershell.exe`, `nvidia-smi.exe` and `explorer.exe` run through interop without §3.4's marks, and §4.4's matcher can't see them. Fix: make that call at start-up. |
| launcher-look.md 4 (hung and backstop dialogs: ChoiceForm restyled with Tokens) | spec_gap | applied | §4.11 table, "New" row | One `ChoiceForm` titled "VoxPop" (`VoxPop.cs:3802-3893`), shown with `Show()` and closed when the engine exits first (`:4304-4313`). As built only the risky button's label is red; its border is `LineStrong`, where §18.3.1 rule 4 gives the UI's `danger` button a red label and border: written as built. |

## Changes made without an erratum

| Where | Change | Why |
|---|---|---|
| §4.8 usage line and options table | Added `--render-splash DIR`: four PNGs of the splash, exit 0, starts nothing | §18.5.4 calls it "a launcher option in §4's table", which lacked it; as built (`VoxPop.cs:97-103`, `:224-230`, `:259-266`). |
| §4.13 `make_icon.py` | Pointed at §18.5.2 for `--svg-dir DIR`, `--frames` and `--check` | The usage line gave only `[OUT_DIR]`; `setup/make_icon.py:4-10`, `:398-404` and §18.5.2 have all of them, and §18.11.3 step 6 relies on `--frames` (ui-shooter 4). |
| §4.8 Start failure | Rewrapped, and cited the failed start's drain (`VoxPop.cs:3028-3031`) | Layout; the first run left a short line. |

## Observations: mismatches no erratum records (not folded)

For the check step or the owner; the spec text is unchanged.

1. §4.8 `--fake` row: the tray tooltip doesn't say "(fake)" (`UpdateTray`, `VoxPop.cs:5020-5053`), and the
   splash badge reads "Fake workers" (§18.5.4; `:3512-3514`), where §4.8 and §4.11 say "a FAKE badge".
2. §4.10 intro: tray Quit while busy asks "<n> jobs are still waiting or running. Quit anyway? They stay in
   the queue, paused, until you start VoxPop again." and, on Yes, pauses the queue first, as `pause_quit`
   does (`QuitFromMenuAsync`, `VoxPop.cs:4318-4333`).
3. §4.10 step 4 and Restart engine: the splash's status lines are upper case ("STOPPING VOXPOP",
   "RESTARTING ENGINE", "STARTING ENGINE"), and `VP_STARTING` messages are upper-cased too
   (`VoxPop.cs:2959-2963`, `:3172`, `:4271`), against §18.5.4's sentence case; the 40-character clip
   is as §18.5.4 says (`SplashArt.Clip`, `:3449-3453`).
4. §4.8 timers: Unload models waits up to 30 s (`Timeouts.Unload`, `VoxPop.cs:2071`), not the 5 s of an
   admin request.
5. §4.10 steps 1–2: with `pause_quit`, the pause is sent before `vram_before` is read
   (`CompleteQuitAsync`, `VoxPop.cs:4364-4378`; `StopAsync`, `:3109-3113`).
6. §4.10 step 4 backstop: as built it counts from the latest `VP_STOPPING` line's `deadline_at` (+30 s),
   or, when that line has none, from the line itself or the start of the drain (+60 s); a new line with
   the same `deadline_at` doesn't extend it (`DrainAsync`, `VoxPop.cs:3193-3200`).
7. §4.12 check 15: the self-test removes its root with a plain `rm -rf -- <root>` after every run
   (`Cleanup`, `VoxPop.cs:5501-5513`), whatever the quit chain's method, without §4.10 step 8's pattern
   check (the name comes from `FakeRoot.Create`, so it matches by construction).
8. §4.9 "The launcher's own balloons": Unload models also shows one, "Models unloaded: VoxPop's VRAM is
   free for other apps." (`VoxPop.cs:4988-4989`).
9. check:s13's cross-section note on §4.5 step 12 (`fold-results.json`): M0's recovery already holds a
   paid item in `check_before_resend` (§13.5.2 step 2) and sweeps every `.part` file, not only stale ones
   (§13.5.2 step 4). Not applied: it isn't one of this step's items, and it touches step 12's "M2+:"
   reservation.

## Code follow-ups from these items

1. engine-startup 4: read the stored `library_root_win` before falling back to `--default-library`
   (`__main__.py:419-426`; the launcher always passes `--default-library`), together with engine-startup
   3's raw read-only read before the open, needed before the first schema change.
2. worker-client: call `engine_code_sha256()` at start-up (`worker_client.py:94-101`).
3. engine-shutdown 1: `Engine.request_shutdown` shouldn't close the event bus at once (`app.py:436-447`);
   fix `tests/test_events_stream.py:250-265` with it.
4. engine-shutdown 2: set `Engine.stdin_eof` on stdin EOF, also after another reason (`app.py:420`,
   `:436-454`; `__main__.py:803-805`); `tests/test_shutdown.py` sets it by hand.
5. engine-shutdown 6: optional `GpuStack.close(abandon_inflight=True)` instead of `Drain._close_stack`'s
   copy (`__main__.py:763-771`).
6. auth-sessions, engine-startup 2: drop `health_token` from `VP_READY` (`__main__.py:503-508`, `:538`),
   the launcher's check and mask (`VoxPop.cs:1738-1744`, `:2166-2171`) and the self-test's scan (`:5349`).
7. server-shim 10: classify `model_server` by the marker plus `argv[0]` under `<install home>/envs/<key>/`
   (`lifecycle.py:260-266`).
8. launcher-quit: send `{"decision": "keep_waiting"}` for Keep waiting (`VoxPop.cs:3182-3190`); with §6.2's
   follow-up, let the hung-choice route through while stopping (`app.py:246-249`).
9. helpers-nokill: call `interop.set_tool_env(helpers.tool_environment(paths))` at start-up.
10. library-paths: drop `config.Paths.library_dir` and its mkdir in `Paths.ensure()` (`config.py:183-198`).
11. ui-shooter 4: record each missing `voxpop-<size>.png` in the manifest (`ui/mock/shoot.ts:456-463`) and
    run `make_icon.py --frames`.
12. incident-notes: pass `kind` and `tray` through the status route (`views.py:43`, `:497-502`) and show
    balloons by `tray` in the launcher (`VoxPop.cs:4810-4818`).

## Cross-section

Every other section's part of these items is already folded there:
§10.4.8 (sweep 1, 6, 9; engine-startup 1: `10.md:617-660`), §9.2 and §9.11 test 9 (config-roots,
engine-startup 9, fault-fork-cpu-isolation: `09.md:42-50`, `:861`), §9.5.3 (worker-orphans 1: `09.md:303`),
§9.7.1 (worker-orphans 8: `09.md:545`), §9.7.3 (tests-gpu: `09.md:671`), §10.9.9 (engine-wiring 18:
`10.md:1707`), §10.4.7 (engine-shutdown 4: `10.md:577`), §12.6.2 (engine-wiring 8), §7.4 (engine-wiring
15), §6.6 (launcher-window session end: `06.md:169`), §6.16 and §7.7 (incident-notes), §18.3.5 and
§18.5.4 (launcher-look 1, 2). Left for §18: observation 3 (upper-case splash status lines).

## Check (independent, 2026-12-23)

Status: complete. Only `spec-work/04.md` and this section were edited; the ledger rows above are
the folder's and are left as they were.

### What was verified

- **All 56 applied and partly applied rows** (43 + 13), each re-derived from its erratum and the
  code, then read against the new text: `engine/run-engine.sh`; `config.py`, `lifecycle.py`,
  `__main__.py`, `wiring.py`, `scheduler.py`, `app.py`, `db.py`, `recovery.py`, `lease.py`,
  `interop.py`, `views.py`, `evidence.py`, `routes/admin.py`, `routes/gpu.py`;
  `launcher/VoxPop.cs`; `setup/install.ps1`, `setup/make_icon.py`; `ui/e2e/wsl-procs.sh`;
  `engine/tests/test_launcher_version.py`, `test_palette.py`. These hold as folded: run-engine
  (both), config-roots (fake library, OneDrive, Windows forms), engine-startup 1, 3, 4 (name and
  placeholder), 5, 6 and 8, lifecycle-identity (empty or relative mark; every match flagged),
  sweep 6 and 9, engine-wiring 8, 9, 11 and 18, engine-shutdown 3, 4, 5 and 7, launcher-start
  (port check, failure table, nonce, D19), launcher-window (status fields, alerts, nonces,
  session end, decision route), incident-notes (all three), suite-green 2, launcher-selftest
  (body, checks 12 and 14), launcher-quit (route, `TerminateProcess`, host label, receipt),
  launcher-look 1–4, m0-fake-exit 3, install-ps1 and skel-install (both). The rows corrected are
  listed below.
- **The 40 no-change rows and the 12 code follow-ups**: each call holds against the code. The
  follow-ups that break a rule §4 states now carry an as-built note where the rule is, as the
  other sections do (for example 06.md:51), so the spec doesn't claim more than M0 does.
- **Markers:** the 17 *Decided here:* markers, the 6 owner-review markers and the M1+ and M2+
  reservations are all still there (step 12's M2+ reservation kept, with a note).
- **Cross-section notes aimed at §4** in `fold-results.json` and the other ledgers: engine-startup
  3 (fold:s12, fold:s13, check:s12, check:s13), the §6.6 names and bodies (fold:s6-s7) and
  check:s6-s7's `tray` rule are in; check:s13's step 12 note was not, and is now (below);
  folded-s5.md's advice on the health token is now followed (below).

### Corrected in 04.md

1. **§4.3 Real mode, lease bullet** (config-roots `$HOME`). The fold wrote the as-built failure
   ("a real engine whose `$HOME` differs fails to start") as a rule. §9.2 and §10.2.1 and their
   ledgers treat it as the lease-files code follow-up. The bullet now gives the contract (the
   password database's directory; the client refuses any other) and the failure as an as-built
   note. The intro's `~` also falls back when `HOME` is empty (`config.py:96-100`).
2. **§4.3 The library at start-up:** an as-built note for engine-startup 4 (precedence). The stored
   setting is read only when none of `--library`, `VOXPOP_LIBRARY` and `--default-library` names
   a library, so with the launcher's `--default-library` a library chosen in Settings never takes
   effect yet.
3. **§4.4 rows 4–5** (lifecycle-identity; server-shim 10). The fold put the as-built
   `/proc/<pid>/exe` rule in the table as the contract. That contradicted server-shim 10's
   follow-up, which says the rule is wrong for venv Python servers, and §8.14 step 3 and §10.4.8,
   which kept "the marker together with an executable under `envs/<key>/`". The rows now state
   that contract. The Roles bullet gives the as-built rule and the follow-up. "neither of those
   two" became "none of those three": a `-m voxpop_engine` process of another home never matches
   (`lifecycle.py:248-250`).
4. **§4.4 Unmarked tools** (new bullet): helpers-nokill's as-built gap. `explorer.exe` and
   `powershell.exe` run without §3.4's marks, so the matcher can't see them.
5. **§4.5 step 7 and §4.7's `engine_running` row:** "lease-involved" became "holds the lease,
   itself or through a descendant". An engine that is only `waiting` is killed (§10.4.8 step 1;
   sweep erratum 3; `lifecycle.py:586-600`).
6. **§4.5 step 12** (check:s13's note): every `.part` file is swept, with no age limit, and
   `tmp/` is emptied. The M2+ reservation is kept, with a note that M0's recovery already holds
   any paid item it finds (`recovery.py:1-12`; §13.5.2 steps 2, 4 and 5).
7. **§4.6 step 2:** when a host is hung, the 10 s for the running items comes after step 3
   (`Drain.run`, `__main__.py:773-780`).
8. **§4.6, new As-built bullet:** three gaps. The event bus is closed at once (engine-shutdown 1).
   `Engine.stdin_eof` is never set, so stdin EOF never shortens a drain (engine-shutdown 2). The
   hung-choice route answers 503 while the engine is stopping (`app.py:246-249`, §6.2). §4.9's
   session-end paragraph points to it.
9. **§4.7:** `deadline_at` has an as-built note: only sections and hung hosts give one, so a
   `stopping_hosts` line carries null. In `VP_EXIT`, `left_running`'s `pid` can be null, and
   entries also come from step 4 (`__main__.py:642-644`, `:714-717`).
10. **§4.8 step 7** (launcher-start; auth-sessions; folded-s5.md's cross-section advice):
    `launch_token` is the contract. The `health_token` branch is now an as-built note with its
    code follow-up, and §4.9's health row reads `app` and `launch_token`.
11. **§4.8 Start failure** (launcher-quit, start-failure cleanup). As built this isn't the quit
    chain. No shutdown request is sent and stdin is closed at once; then step 4's watch runs,
    without dialogs (`StartAsync`, `VoxPop.cs:3010-3031`). Esc before the engine is ready takes
    the same path. The "could not start" dialog follows a failed start only. The self-test's
    chain runs steps 1 and 3–6. Step 6 now points to this paragraph, not to §4.10.
12. **§4.8 health-failure row:** the sentence goes on to say what failed (`VoxPop.cs:3001-3005`,
    `:3075-3101`).
13. **§4.9:** the queue row's When is now "a quit that pauses first". The decision row and §4.10
    step 4 now say that Keep waiting sends nothing (launcher-quit's follow-up) and that Stop it
    gets 503 while the engine is stopping. `gpu_wedged` matches by `kind` or by a key starting
    `gpu_wedged`, since the status route drops `kind`.
14. **§4.10:** step 5's `left_running` means the Job Object was closed at the backstop; session
    end takes §4.9's path and shows no receipt. Restart engine runs steps 1 and 3–6, shows no
    receipt, keeps the mutex and reuses the fake root (`RestartEngineAsync`,
    `VoxPop.cs:4249-4286`).
15. **§4.13:** "never touches the GPU" now points to §4.12's memory query (m0-fake-exit 3), and
    the WSL commands are named; the ffmpeg check is `command -v`, not a version query.

### Folded from the observations above

These are spec changes without an erratum: the code is the reference, and nothing shows it is
wrong.

- **Obs 1:** the splash badge is "Fake workers" (§18.5.4; `VoxPop.cs:3512-3514`) in §4.8 and
  §4.11. §4.8's claim that the tooltip says "(fake)" is dropped, since the tray tooltip doesn't
  change (`UpdateTray`). The owner may want the code to add it instead.
- **Obs 2:** the tray Quit prompt is now as built, and Yes pauses the queue first.
- **Obs 4:** Unload models has a 30 s timeout (§4.8's timer table).
- **Obs 5:** the pause is sent before `vram_before`. Step 2 now lists what triggers it:
  `pause_quit`, Pause and quit in the `ask` dialog, or tray Quit while `busy`.
- **Obs 6:** the backstop is now as built, in §4.10 step 4 and the timer table. It counts from the
  latest line's `deadline_at` (+30 s), or, when that line has none, from the line or step 3
  (+60 s). A line with the same `deadline_at` doesn't move it. After Keep waiting, it waits at
  least 30 s more.
- **Obs 7:** §4.12 row 15 describes the self-test's cleanup as built.
- **Obs 8:** §4.9 lists all of the launcher's own balloons.
- **Obs 9:** §4.5 step 12 (item 6 above).
- Also: §4.10 step 7 gives the no-engine receipt texts ("The engine did not start.", "The engine
  was not running."). §4.12 row 8 also requires a known `close_behaviour`.

### Kept as rules, with as-built notes (new code follow-ups)

13. **Obs 3:** the live splash upper-cases its status lines and the first-start hint
    (`VoxPop.cs:2959-2963`, `:3172`, `:3941`, `:4093`, `:4271`). §18.5.4, `SplashForm.SetStatus`'s
    own comment and `--render-splash` all use sentence case, so the code is the odd one out
    (§4.11's SplashForm row). Its words differ as well: "RESTARTING ENGINE" against "Restarting
    VoxPop's engine".
14. **Keep-awake during Restart engine:** `RestartEngineAsync` clears it before its drain
    (`VoxPop.cs:4269`). That breaks §4.9 and the reason `QuitAsync` itself gives (`:4347`). See
    §4.10, Restart engine.

The folder's 12 code follow-ups stand. Numbers 13 and 14 add to them.

### Left open (owner)

- **The backstop during teardowns.** `stopping_hosts` lines carry no `deadline_at` while the
  teardowns and settles run, which can take a teardown timeout plus 120 s (§10.4.7). The backstop
  therefore asks after 60 s, and with nobody to ask (a failed start, the self-test) it closes the
  Job Object. Decide whether `VP_STOPPING` should carry the teardown deadlines (code), or the
  backstop should allow for them.
- **The "(fake)" tooltip.** It was dropped to match the code (obs 1). If it is wanted, it becomes
  a code follow-up.
- **The fake lease directory** (from check:s13). Its default lies in `<app home>/tmp/`, which
  step 12 empties before step 13 makes it again. A leftover fake host holding the old
  `nvidia0.lock` then doesn't keep a new fake engine out (§4.3, §10.2.1).
- **The self-test's cleanup.** It removes its root after every run, even when the engine was left
  running (§4.12 row 15). §4.10 step 8 removes a root only after a graceful end.

### Cross-section (outside 04.md)

- **§10.4.7:** "The launcher's timers" isn't as built and contradicts §4.10's *Decided here:*.
  That list gives `drain_s + 20 s`, then stdin closed, then 130 s, then the Job Object, then a
  last-resort kill inside WSL. As built, the backstop follows the engine's deadlines, and nothing
  is ever killed (`VoxPop.cs:3150-3231`). Replace the list with a pointer to §4.10 step 4.
- **§18.5.4:** the matching as-built note on the upper-case splash, a code follow-up (§4.11).
- **§10.2.1:** the fake lease directory under `tmp/` (left open, above).
