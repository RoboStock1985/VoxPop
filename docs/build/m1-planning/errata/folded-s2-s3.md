# Errata folded into SPEC §2 and §3 (spec-work/02.md, 03.md)

Folder for §2 (Repository layout and ownership) and §3 (Processes and runtime layout). Started
2026-12-23. Only `docs/build/m1-planning/spec-work/02.md`, `03.md` and this ledger are edited.

Status: complete (2026-12-23). All 37 items have a row: 19 applied (in full, or the part that
falls in §2 or §3), 1 partly, 11 with no change (already in the spec, superseded, or nothing in
§2 or §3) and 6 code follow-ups. Three owner-review markers were added, all in §3 (worker-client).
All *Decided here:* markers (2 in §2, 4 in §3) and the M1+, M3 and M4 reservations are kept. Seven
findings with no item of their own are listed after the ledger.

Second pass (2026-12-23, after the first run was cut off before it reported): every row's code
citations re-read against the tree as it stands. Six corrections or completions, each noted in its
row ("Second pass"): gpu-readings 4 (WSL's `nvidia-smi` listed), notices 3 (fonts' texts aren't
de-duplicated), worker-client test technique (the marker contradicted Stop it), spec-module-map
(`docs/api/`), helpers-nokill §3.4 (wording), and finding 7 (thread and task names).

## Ledger

| Errata file and item | Kind | Outcome | Where | Note |
|---|---|---|---|---|
| server-shim.md 1 (gap: `--home` without `VOXPOP_HOME` gives servers the wrong PATH) | code_followup (secondary) | code follow-up | — (§3.6 unchanged) | Still open: `server_shim.py:223-230` falls back to the app home when `VOXPOP_HOME` isn't inherited, so a server of an engine started with `--home` alone gets `<app home>/envs/<key>/bin` on `PATH`; only `PATH` lookups inside the server are affected (the shim resolves the program, `:273-285`). Hosts aren't: the client builds `PATH` from `paths.installs` (`hostenv.py:107`), so §3.6's *Decided here:* holds for them. Follow-up (done/server-shim.md; followups-open.md:64): export the engine's install home to every host. §8.14 step 5 (fold:s8) states the fallback. |
| server-shim.md 3 (a server's `VOXPOP_PARENT_PID` is its supervisor's pid) | spec_change (secondary) | applied (§3's part) | §3.4 table, hosts row | A model server's `VOXPOP_PARENT_PID` is its supervisor's pid (the shim's parent), so §4.4's orphan rule holds (`server_shim.py:301-303`; `lifecycle.py:230-235`); its shim adds `VOXPOP_OWNER_HOST`. §8.2 and §8.14 step 3 were folded by fold:s8, which sent this note here. |
| sweep.md 4 (helpers are swept like the other children) | spec_change (secondary) | applied (§3's part) | §3.3 CPU helpers bullet | §3.3 already sent abandoned helpers to the next start's sweep; its pointer is now §10.4.8 step 2, which fold:s10-s11 extended to every orphaned child role (`lifecycle.py:51`, `:557-559`). Interop tools lack the marks as built (§3.4's note), so the sweep can't find an abandoned one. |
| lifecycle-identity.md (§3.6: the engine lock's helper) | already_in_spec | rejected (no change) | §3.6 runtime table | Checked: `EngineLock` opens `<app home>/engine.lock` `O_RDWR\|O_CREAT\|O_CLOEXEC`, mode 0600, `flock(LOCK_EX\|LOCK_NB)`, never deleted (`lifecycle.py:58-111`); §3.6's row and §4.5 step 8 say so. The helper's name is code. |
| skel-repo.md (§1.1.1/§2.2 item 4: hygiene exceptions for envcheck.py and requirements.in) | code_followup (secondary) | code follow-up | §2.2 item 4 (as-built note) | Still open: `setup/envs/control/requirements.in:2-3` says which pins came from LyreBird's lock, listed in `EXCEPTIONS` (`engine/tests/test_hygiene.py:31-33`; followups-open.md:113). Rule kept; §2.2 item 4 now carries an "As built, …: a code follow-up" note (reword the comment, drop the exception). The `envcheck.py` exception (`:29-30`) is a legitimate guard, within §1.1.1's listed exceptions: no change. |
| skel-repo.md (§2.4: `.gitignore` keeps the fixture databases) | spec_change | applied | §2.4 `.gitignore` paragraph | `!engine/tests/fixtures/db/*.db` after `*.db` (`.gitignore:15`, `:21`), so §9.12's fixture databases are kept. Answers fold:s9's and check:s9's cross-section notes. |
| skel-repo.md (a hygiene test for `.gitignore`'s fixture-database rule) | spec_gap | applied | §2.6 new T0 row | `git check-ignore` doesn't ignore `engine/tests/fixtures/db/x.db` and does ignore `engine/other.db` (`engine/tests/test_hygiene.py:101-106`). |
| host-pool.md (no pidfd in the engine's Python) | spec_gap (secondary) | applied (§3's part) | §3.3 table, Engine row (Never) | The engine never signals a pid that may have been reused: a host through its pidfd or its unreaped `Popen` (`worker_client.py:1030-1047`), Stop it's SIGKILL through a pidfd or after a start-ticks check (`host_pool.py:1459-1469`), the sweep after `_same_process` (§4.4). The detail is §8.2's and §10.4.2 step 7's (both already folded). |
| gpu-readings.md 4 (timeout for `nvidia-smi.exe`) | spec_gap (secondary) | applied (§3's part) | §3.2 table, Interop tool row | 10 s per `nvidia-smi.exe` query (`gpu.py:55`), the WSL query 5 s (`gpu.py:49`), both through `run_helper` (§3.3's rule). §10.8.2 already has the fold (10.md:1211-1213). Same row: the rolling record's `nvidia-smi.exe -lms 3000` stream isn't "one call"; it runs until the engine closes its pipe and is never signalled (§10.10.2; `evidence.py:660-700`). Second pass: §3.1's tree and §3.2's CPU helper row now name WSL's `nvidia-smi` too (`/usr/lib/wsl/lib/nvidia-smi --query-gpu=…`, and bare for the version record; 5 s; real mode only), which M0 runs through `run_helper` (`gpu.py:49`, `:463-479`, `:741-744`) but §3 didn't list. |
| gpu-readings.md 8 (HelperRunner: back-to-back and concurrent readings) | spec_gap | applied | §3.3 CPU helpers bullet; §3.8 new row | `gpu.HelperRunner` serialises calls per tool and waits up to 0.2 s for the guard (`gpu.py:387-411`, `:69`); only a process still running makes a reading `not_measurable`, and it starts no process. §3.8's sampler row cites `test_helpers.py:85-103` and `test_gpu.py:168-176`. |
| run-engine.md (SPEC 2.6 "every environment built so far") | spec_change | applied | §2.6 row 2; §2.1 tree (`setup/`) and *Decided here:* bullet | The directories under `<install home>/envs/` (`VOXPOP_HOME`, else `~/.local/share/voxpop`, listed read-only) plus `control`, except `tools`, each need `setup/envs/<key>/env.lock.json`; `setup/envs/tools/` must exist (`engine/tests/test_setup_scripts.py:45-53`). The erratum says `<app home>/envs`, but the test reads the install home, as the fold says. Same change: §2.1 dropped the obsolete `setup/tools.in, tools.lock.txt` line and its *Decided here:* bullet (marker kept) now says the `tools` files moved to `setup/envs/tools/`, as §14.4 decides and as built (done/env-resolved.md:2). |
| notices.md 1 (§2.5 "each environment's lock or manifest") | spec_change | applied | §2.5 header bullet | The 19 inputs: `ui/package-lock.json`; every file in `setup/envs/<key>/` for `control`, `chatterbox`, `nq`, `tools`; `setup/models.lock.json`; `fonts.lock.json` and each font's licence file; `textnorm.py` (`make_notices.py:22`, `:75-84`; THIRD_PARTY_NOTICES.md:9-29). Rule kept: as of 2026-12-23 `setup/models.lock.json` hashes `5cf596de…` against the header's `90e94b50…` (`make_notices.py --check`: "changed"), so `test_notices_current` fails until the owner regenerates the file in WSL and commits it (followups-open.md:114). No spec text for that: it is the rule working. |
| notices.md 2 (§2.5 textnorm as an input) | spec_gap | applied | §2.5 sources list (new bullet); header bullet | Vendored code row read from `WHISPER_REPO`, `WHISPER_COMMIT`, `WHISPER_TAG` (`textnorm.py:79-81`, `make_notices.py:162-167`; THIRD_PARTY_NOTICES.md:308); its SHA-256 is an input. |
| notices.md 3 (generation needs WSL; the T0 test doesn't; licence texts de-duplicated) | spec_gap | applied | §2.5 paragraph after the sources | Each distinct text once, keyed by its content (`make_notices.py:154-155`, `:175-178`); generation needs WSL and the built envs, the T0 test only the header and inputs (`make_notices.py:4-5`, `test_notices.py:11-32`). Also found while folding: the generator appends no UI package's licence text (it reads only the lock's `license` field, `make_notices.py:99-110`), though §2.5 says texts a licence requires are appended; the UI packages are MIT. Rule kept, with an "As built, …: a code follow-up" note (new follow-up). Second pass: only the environments' texts are de-duplicated; each font's licence file follows, one per font (`make_notices.py:179-181`), so §2.5 now says so. |
| skel-launcher.md 2 (launcher port fallbacks 8681–8685) | already_in_spec | rejected (no change) | §2.3 (`config.py` and `LyreBird.cs` rows) | Checked: `PORT_FALLBACKS = tuple(range(8681, 8686))` (`config.py:20`); `DefaultPort = 8680` (`VoxPop.cs:218`); "Every VoxPop port (8680–8685) is in use." (`VoxPop.cs:1260`). §4.8 has the launcher's candidate list. |
| skel-launcher.md 3 (splash tagline and assembly description) | superseded | rejected (no change) | §2.3 `LyreBird.cs` row | Checked: the tagline is §18.5.4's ("Voice studio", `VoxPop.cs:3478`); the assembly description (`VoxPop.cs:51`) is covered by "assembly attributes" and "every user-facing string". |
| skel-launcher.md 4 (`X-LB-Launcher` became `X-VP-Launcher`) | already_in_spec | rejected (no change) | §2.3 `LyreBird.cs` row | Checked: `LAUNCHER_HEADER = "X-VP-Launcher"` (`auth.py:44`); §2.3 maps `X-LB-Launcher` to §1.1.1's names. |
| e2e-slice-status.md 9 (untracked-files check filters source extensions) | code_followup | code follow-up | §2.6 last row (rule kept) and the as-built note under the table | `slice.e2e.ts:148` and `status.e2e.ts:81` drop new `.ts`, `.tsx`, `.py`, `.json`, `.sh`, `.md`, `.tsbuildinfo` files; `auth.e2e.ts:163`, `:172` compares exactly. §2.6 keeps "the lists match" and names the filter as a code follow-up (compare exactly now M0's parallel build is over; allow only `.tsbuildinfo` if needed). |
| engine-wiring.md 6 (the guard's lock and the event loop) | already_in_spec (secondary) | rejected (no change) | §3.5 | Checked: `wiring.GuardPort` keeps the last `lyrebird_sharing` (`wiring.py:99-128`), so building the GPU status never waits on the guard's lock. §3.5's "blocking work runs in worker threads" and §10.8.7's "at engine start and at every guard run" cover it; the cache is code. |
| hostenv.md (§5.4.5: `<env>/bin`) | spec_change (secondary) | rejected (nothing in §3) | §3.2, §3.6 | §3.2 already gives `<install home>/envs/<env>/bin/python` and §3.6 puts `envs/` in the install home (`hostenv.py:85-86`, `:106-108`). §5.4.5 is folded (05.md); §14.8's two paths are cross-section. |
| hostenv.md (§3.4/§5.4.5: tools' environment) | spec_gap (secondary) | applied (§3's part) | §3.4 table, tools row | `hostenv.tool_env()`, through `helpers.tool_environment()`: the engine's environment, the cache variables, the marks, and a refusal of credential names (`hostenv.py:124-134`). §5.4.5's Tools paragraph is folded (05.md). |
| hostenv.md (§1.8.3: per-env cache variables for the engine and tools) | superseded (secondary) | rejected (no change) | §3.4 Engine row | Checked: the engine sets `cache_vars(paths, "control")` in its own environment at start-up (`__main__.py:427`), as §3.4 says; `tool_env` adds the `<env>`-free ones on top (`hostenv.py:129`). |
| worker-client.md (§8.13, §3.2: how the host is spawned, no hidden kill) | spec_gap (secondary, owner review) | applied (§3's part), owner-review marker | §3.2 "Spawned from the loop thread" bullet; §3.8 new row | `subprocess.Popen`, never `asyncio.create_subprocess_exec`; only SIGTERM and SIGUSR1 (`worker_client.py:81`, `:895-898`). Marker: "*Decided in the M0 build (worker-client), owner to review:* hosts are started with `subprocess.Popen` on the loop thread, and the client has no way to send any signal but SIGTERM and SIGUSR1." §8.2's Spawn list holds the detail (fold:s8). §3.8's row: `test_worker_client.py:1092-1106`. |
| worker-client.md (§8.2: the environment name, fake: `control`) | spec_gap (secondary, owner review) | applied (§3's part), owner-review marker | §3.2 Fake mode bullet | A fake host's environment is built for `control`, so it gets `control`'s `PATH`, `HOME` and caches (`worker_client.py:74`, `:376`). Marker: "*Decided in the M0 build (worker-client), owner to review:* a fake host's environment is built for `control`, the interpreter that runs it, not for its host key." §5.4.5 and §8.2 are folded. Also labelled the old cite "LyreBird `worker_client.py:329-337`", since VoxPop has a file of that name now. |
| worker-client.md (§8.12.2 `not_installed`) | already_in_spec (secondary, owner review) | rejected (no change) | §3.2 GPU host row | Checked: §3.2 gives `<install home>/envs/<env>/bin/python` (`worker_client.py:104-107`, `:819-828`); the code and its message are §8.12.2's and §14.5's. No marker in §3: nothing here changes. |
| worker-client.md (test technique: stand-in host, fake section lock, who signals hosts) | already_in_spec (secondary, owner review) | applied (classifier overruled), owner-review marker | §3.3 table, tests row; new bullet under the table | §3.3 defines "stop" as `shutdown`, stdin EOF or SIGTERM, yet tests SIGKILL processes they started, in tests as well as in clean-up (`test_worker_client.py:163`, `:574`, `:780`, `:1083`), and §3.8 itself SIGKILLs an engine. The row now says tests may SIGKILL the home's fake and stand-in processes, in a test or while cleaning up (§9.1 rule 6). Marker: "*Decided in the M0 build (worker-client), owner to review:* the engine's host client never sends SIGKILL; beside §10's two kills (Stop it and the sweep), only tests send it, and only to processes they started." The stand-in host and the OFD release are test technique (§9.7.1): no text. Second pass: the first wording ("only tests send SIGKILL to a host") contradicted the Engine row, since the host pool SIGKILLs a hung host at the owner's Stop it (`host_pool.py:1428-1469`); the erratum (2026-12-09) predates the pool. |
| config-roots.md (§3.6 vs the skeleton: `Paths.models_dir`) | spec_change (secondary) | rejected (nothing in §3) | §3.6 | `Paths.models_dir` = `VOXPOP_MODELS`, else `<app home>/models` (`config.py:168-169`), which §3.6's "the default model cache `models/`" already says. The §9.2 rows are fold:s9's. |
| e2e-harness.md (§2.6 check: nothing writes into the repo) | spec_gap | applied | §2.6 last row | `untrackedInRepo()`: `git -C <repo> ls-files --others --exclude-standard -- engine ui` through WSL (`harness.ts:518-522`), before and after the dev-mode auth suite, the slice suite and the status suite. Ignored files aren't counted. Departs from the classifier's fold on one point: the fold's "the slice suite disregards new source files" isn't written as the rule, because e2e-slice-status 9 makes that filter a code follow-up (see that row). |
| spec-module-map.md (§2.1/§19 extra folders) | already_in_spec | applied (classifier overruled), partly | §2.1 tree | §19:102 lists these folders "by §2.1", and §11.4 places the diff "in VoxPop's repository (§2)", but §2.1 drew none of them. Added `docs/build/` (N), `engine/tests_gpu/` (N, §9.7.3) and `patches/lyrebird-gpu-lease-v1.diff` (N, §11.4). The subpackages `backends/`, `paid/`, `routes/`, `sql/` stay §19's, under `voxpop_engine/` (§1.1.2, §19). Cross-section: §19:104's "Extra folders beyond §2.1's tree" should drop `engine/tests_gpu/` and `docs/build/`. Second pass: also added `docs/api/openapi-v1.json` (G, §6.1) to the tree and a §2.4 ownership row (`tools/export_openapi.py`; `engine/tests/test_openapi.py:26-29` fails on any difference), since §19.8 lists it "By §2.1". §19.8 now reads "Folders beyond §2.1's tree: `engine/tests_gpu/`, `docs/api/`, `docs/build/`, …" (19.md:210): drop those three. Left to §19: `engine/dev-engine.sh`, `engine/selfcheck.sh`, `setup/env_tools.py`, `setup/python.lock.json` (§19.3, §19.4). |
| helpers-nokill.md (§3.3 "waits 10 s" / "its work item fails with that reason") | spec_gap | applied | §3.3 CPU helpers bullet; §3.8 helpers row | A process that ends within the 10 s still fails the call (`HelperTimeout`, `HelperCancelled`); one still running is `HelperAbandoned` (pid, argv); all are `HelperError`s whose message is the work item's reason (`helpers.py:30-53`). §3.8's row now covers both outcomes and the no-kill scan (`test_helpers.py:49-82`, `:126-129`). |
| helpers-nokill.md (§3.3 sampler overlap) | already_in_spec | rejected (no change to the rule) | §3.3 CPU helpers bullet | Checked: the `SamplerGuard` stays busy until the process really exits (`helpers.py:76-90`, `:134-137`), as §3.3 says. Its test is in §3.8's new sampler row (with gpu-readings 8). |
| helpers-nokill.md (§3.4 identity marks for interop tools) | code_followup | code follow-up | §3.4 (rule kept; as-built note) | Still open: nothing calls `interop.set_tool_env` (`interop.py:35-42`, `:120`; followups-open.md:63), so `powershell.exe` (the guard's scan, `guard.py:355-357`; the Windows events, `evidence.py:982`; the clipboard) and `explorer.exe` (`routes/gpu.py:213`) run without the marks. Only the GPU readings pass `helpers.tool_environment` (`wiring.py:624-625`, `:651-652`). §3.4 carries an "As built, …: a code follow-up" note, matching §4.4's "Unmarked tools" bullet. (`tools/gpu_window.py:717` does call it, for the window tool only.) Second pass: the note says "the engine never calls" (not "nothing calls"), names `tools/gpu_window.py`, and no longer lists the clipboard: `interop.copy_file_to_clipboard` has no caller in M0. |
| lb-patch-diff.md (a CRLF copy of the diff doesn't apply, `.gitattributes`) | code_followup (secondary, owner review) | code follow-up | — (§2.1 `.gitattributes` line, §2.2 item 5: unchanged) | Still open: `.gitattributes` has `* text=auto` and no `*.diff` rule; `tools/lyrebird_patch.sh` refuses a CR in `check-diff` and applies an LF copy (followups-open.md:112). Line endings are §1.8.8's; no §2 text changes. No owner-review marker, since the spec doesn't change. |
| skel-ui-build.md (SPEC 1.7: LyreBird's preview script removed) | already_in_spec | rejected (no change) | §2.3 `ui/` row | Checked: no `preview` script in `ui/package.json`; `ui/vite.config.ts:10` says there is no `vite preview`. |
| launcher-quit.md (§3.3/start-failure clean-up) | spec_gap (secondary) | applied (§3's part) | §3.3 table, Launcher row (May) | The Job Object is closed only at the quit chain's backstop (§4.10 step 4: the owner's choice, or with nobody to ask after a failed start and in the self-test), at session end (§4.9), or when starting `wsl.exe` fails once it is in the job (`VoxPop.cs:1645`, `:3210`, `:3311`). Was "the quit chain's last step". §4.8's Start failure paragraph is folded (fold:s4). |
| launcher-quit.md (`TerminateProcess` in the spawn-failure path) | spec_gap (secondary) | applied (§3's part) | §3.3 table, Launcher row (Never); §3.8 new row | §4.8 step 4 (fold:s4) already cites §3.3 for "never calls `TerminateProcess`", which §3.3 didn't say. Now it does, with the left-suspended case (`VoxPop.cs:1592-1612`, `:1645`). §3.8's launcher row: `test_launcher_source.py:67-95` (no `TerminateProcess` and no other kill path; `CloseJob(` twice). |
| icon-mark.md (§18.5.2 `--check` and CRLF: `.gitattributes`) | code_followup (secondary) | code follow-up | — (§2.4 SVG row: unchanged) | Still open: no `*.svg text eol=lf` in `.gitattributes` (followups-open.md:112); `make_icon.py --check` compares after CRLF→LF meanwhile (§18.5.2). |

## Found while folding (no item of their own)

1. **§3.3, a host's `subprocess.run(…, timeout=…)`.** The GPU NQ worker reads WSL's `nvidia-smi`
   with `subprocess.run(…, timeout=10)` (`backends/faster_whisper.py:258-265`), for the judge's GPU
   name before `ready` (`:399-413`) and the device memory around a load (`:461-473`); GPU placement
   only. On a timeout that SIGKILLs `nvidia-smi`, against §3.3 ("never used for a child") and §0
   rule 11. Rule kept; §3.3 carries an "As built, …: a code follow-up" note. New follow-up: run it
   the no-kill way (SIGTERM, 10 s, abandoned), as `helpers.run_helper` does.
2. **§2.5, the UI packages' licence texts.** The generator appends no UI package's text: it reads
   only `package-lock.json`'s `license` field (`make_notices.py:99-110`). The bundled packages
   (react, react-dom, scheduler, zustand and two type packages) are MIT, whose notice must go with
   copies. Rule kept, with an as-built note. New follow-up.
3. **§2.1, the `tools` environment's files.** §2.1 still drew `setup/tools.in, tools.lock.txt` and
   decided they stay, against §14.4's decision and the tree (moved by env-resolved,
   `docs/build/done/env-resolved.md:2`). Fixed with the run-engine row.
4. **§3.2, the Interop tool row.** "One call, with a timeout" missed the rolling record's
   long-running `nvidia-smi.exe -lms 3000` stream (`evidence.py:660-700`; §10.10.2). Fixed with the
   gpu-readings 4 row.
5. **A stray engine lock in the repo.** `engine/~/.local/share/voxpop/engine.lock` (empty,
   2026-12-16 15:08:57 UTC) is tracked since commit 661b16f. It came from GPU window 1's T2 session:
   `engine/tests_gpu/conftest.py:96` passes `real_app_home()` unexpanded (`~/.local/share/voxpop`,
   w1-parity-smoke errata 6), and `tools/gpu_window.py:721` took `lifecycle.EngineLock` under
   `engine/` (also `docs/build/m1-planning/inputs/baseline-engine.md:964-968`). §2.4's "nobody writes
   into the repo" stands, and §2.6's e2e check can't see a committed file. No spec change: the owner
   removes the file (`git rm`), and the conftest expands `~` (w1-parity-smoke errata 6's follow-up).
6. **M0 starts no ffmpeg or ffprobe.** Only `admission.py`'s `oom_score_adj` table and a comment
   in `audio.py` name ffmpeg. §3.1's and §3.2's CPU helper rows describe the helpers §13's later work
   uses (with M3's DeepFilterNet3). Left as written. The one Linux helper M0 does run, WSL's
   `nvidia-smi`, is now in both (second pass, with gpu-readings 4).
7. **§3.5 and §2.3, thread and task names** (second pass). §3.5 says every thread and task name
   starts with `vp-`, and §2.3 renames LyreBird's `lb-http`, `lb-shutdown-request` and
   `lb-maintenance` to `vp-…`. As built, the helpers' threads are `helper-out`, `helper-err` and
   `helper-guard-<pid>` (`helpers.py:136-137`, `:147`), the `nvidia-smi.exe` stream's reader is
   `gpu-stream-<pid>` (`gpu.py:585`), the HTTP server's, maintenance loop's and shutdown wait's
   tasks have no name (`__main__.py:816`, `:825-826`; asyncio's `Task-<n>`), as have the
   scheduler's (`scheduler.py:508`, `:582`), and `asyncio.to_thread` runs on asyncio's default
   pool (`asyncio_<n>`; no `set_default_executor` anywhere). Everything else is `vp-…`
   (`vp-lifeline`, `vp-lease`, `vp-kmsg`, `vp-record`, `vp-host-…`, `vp-pool-…`, `vp-arbiter`,
   `vp-incident`, `vp-sleep-…`, `vp-publish`, `vp-leftovers`, `vp-selfcheck`). Rule kept; §3.5
   carries an "As built, …: a code follow-up" note, and §2.3's task-name row points to it. New
   follow-up.

## Code follow-ups from this folder

| Follow-up | From | Where the spec notes it |
|---|---|---|
| Reword `setup/envs/control/requirements.in`'s header comment and drop its hygiene exception | skel-repo | §2.2 item 4 |
| Compare the untracked-file lists exactly in the slice and status suites (allow only `.tsbuildinfo` if needed) | e2e-slice-status 9 | §2.6, note under the table |
| Call `interop.set_tool_env(helpers.tool_environment(paths))` at engine start-up, so PowerShell and Explorer carry §3.4's marks | helpers-nokill (followups-open.md:63) | §3.4 note; §4.4 "Unmarked tools" |
| Export the engine's install home (for example `VOXPOP_HOME`) to every host, so a server of an engine started with `--home` alone gets the right `PATH` | server-shim 1 (followups-open.md:64) | §8.14 step 5 (fold:s8) |
| `.gitattributes`: `*.diff text eol=lf` (or `-text`) and `*.svg text eol=lf` | lb-patch-diff, icon-mark (followups-open.md:112) | §1.8.8 (cross-section) |
| Read the GPU judge's `nvidia-smi` without `subprocess.run(…, timeout=…)` | found here (1) | §3.3 note |
| Append the UI packages' licence texts to `THIRD_PARTY_NOTICES.md` | found here (2) | §2.5 note |
| Remove the committed `engine/~/.local/share/voxpop/engine.lock`; expand `~` in `tests_gpu/conftest.py` | found here (5); w1-parity-smoke 6 | none (repo state) |
| Owner: regenerate `THIRD_PARTY_NOTICES.md` in WSL and commit it: `setup/models.lock.json` changed (`5cf596de…` against the header's `90e94b50…`), so `test_notices_current` fails | notices (followups-open.md:114) | none: §2.5's rule at work |
| Name every engine thread and task `vp-…`: the helpers' `helper-out`, `helper-err`, `helper-guard-<pid>`; `gpu-stream-<pid>`; the unnamed tasks (LyreBird's `lb-http`, `lb-maintenance`, `lb-shutdown-request` among them, and the scheduler's); a named default executor for `asyncio.to_thread` | found here (7) | §3.5 note |

## Owner-review markers added

- §3.2 Fake mode: a fake host's environment is built for `control`, not for its host key
  (worker-client).
- §3.2 Spawned from the loop thread: hosts are started with `subprocess.Popen` on the loop thread,
  and the client can send no signal but SIGTERM and SIGUSR1 (worker-client).
- §3.3, under the table: the engine's host client never sends SIGKILL; beside §10's two kills
  (Stop it and the sweep), only tests send it, and only to processes they started (worker-client,
  test technique; reworded in the second pass).

## Cross-section (outside 02.md and 03.md)

- **§19.8 (19.md:210):** "Folders beyond §2.1's tree" should drop `engine/tests_gpu/`, `docs/api/`
  and `docs/build/`, which §2.1 now draws (with `patches/`).
- **§9.1 rule 6:** tests SIGKILL processes they started as part of a test too, not only while
  cleaning up: stand-in hosts (`test_worker_client.py:574`, `:780`), and the engine in the
  engine-death checks (§3.8). §3.3 now says "in a test or while cleaning up".
- **§1.8.8:** name `.diff` and `.svg` as LF once `.gitattributes` has the rules (lb-patch-diff,
  icon-mark).
- **§14.8:** `<app home>/envs/<env>/bin/python` should read `<install home>/envs/<env>/bin/python`,
  and the `LD_LIBRARY_PATH` row's `<nq>` is `<install home>/envs/nq` (`hostenv.py:85-86`,
  `:106-108`; the hostenv §5.4.5 item's §14.8 part). Second pass: already done by fold:s14
  (14.md:561, :579); nothing left to send. Likewise config-roots' §9.2 rows (09.md:44-45).
- **§9.7.3 / §17:** the stray engine lock (found here, 5): `tests_gpu/conftest.py:96` leaves `~`
  unexpanded, so the T2 session's `EngineGate` locks `engine/~/.local/share/voxpop/engine.lock`.
- **§16 (GPU placement):** the judge's `nvidia-smi` reads use `subprocess.run(…, timeout=10)`,
  which SIGKILLs on a timeout (found here, 1; §3.3's note).
- **§1.1.1:** the hygiene test also scans untracked files that aren't ignored
  (`git ls-files --cached --others --exclude-standard`, `engine/tests/test_hygiene.py:68-77`), where
  §1.1.1 says "a tracked file". Second pass: already done by fold:s0-s1 (01.md:39-40, "tracked, or
  untracked and not ignored"); nothing left to send.

## Check (independent, 2026-12-23)

Status: complete. Checker for §2 and §3. Each applied or partly applied row was re-derived from its
erratum and the code, and the new text in `02.md` and `03.md` was read against both. Each rejected
and code-follow-up row was judged again. Only `02.md`, `03.md` and this section were edited.

### Verified: the 20 applied rows are true to the code

| Row | Verdict and evidence |
|---|---|
| server-shim 3 | True: `server_shim.py:244-261` (`supervisor_pid` becomes `engine_pid`; `VOXPOP_OWNER_HOST` is set), `:301-303`; `lifecycle.py:230-235`. Agrees with §8.2's table, §8.14 step 3 and §5.4.5 (`05.md:398`). |
| sweep 4 | True: §10.4.8 step 2 (`10.md`) now covers every orphaned child role (`lifecycle.py:51`). |
| skel-repo, `.gitignore` | True: `.gitignore:15`, `:21`. The exception comes after `.env`, so "after `*.db`" holds. |
| skel-repo, hygiene test | True: `test_hygiene.py:101-106`. |
| host-pool, no pidfd | True: `worker_client.py:1030-1060` (pidfd, else `Popen.send_signal` and a `vp-host-<pid>-wait` thread); `host_pool.py:1428-1469`. |
| gpu-readings 4 | True: `gpu.py:49`, `:55`, `:463-479`, `:491-517`; `config.py:32`. Agrees with §10.8.2 (`10.md:1211-1213`) and §10.12. |
| gpu-readings 8 | True: `gpu.py:387-411`, `:69`; `test_gpu.py:168-176`; `test_helpers.py:85-103`. |
| run-engine | True: `test_setup_scripts.py:45-53` reads the install home. `setup/tools.in` and `setup/tools.lock.txt` are gone. `setup/envs/tools/` holds `requirements.in`, `requirements.lock.txt` and `env.lock.json`, and `download-models.sh:3-19` uses it. |
| notices 1, 2, 3 | True: `make_notices.py:22`, `:49-56`, `:75-84`, `:99-110`, `:146-181`; 19 inputs (`THIRD_PARTY_NOTICES.md:9-29`); `test_notices.py:11-32`. Two precision fixes (corrections 3 and 4). |
| hostenv, tools' environment | True: `hostenv.py:124-134`; `helpers.py:104-106`. |
| worker-client, spawn | True: `worker_client.py:81`, `:895-898`, `:909-929`, `:935-951`. Agrees with §8.2's Spawn list (`08.md:56-71`). |
| worker-client, fake env | True: `worker_client.py:74`, `:376`, `:868`; `hostenv.py:101-113`. Agrees with §5.4.5 (`05.md:381`) and §8.2. |
| worker-client, test technique | Holds: `test_worker_client.py:163`, `:574`, `:780`, `:1075-1083`. The marker's "beside §10's two kills" agrees with the Engine row. Other SIGKILLs found: the fakes' own `crash` faults and crash points (`fake_tts.py:580-585`, `faults.py:202-203`; §9.5, §9.6.6), and `tools/lease_conformance.py:637`, which kills its own agent 10 s after an unanswered `exit`. Both are test machinery, so the marker's "only tests" covers them. |
| e2e-harness | True: `harness.ts:518-522`; `auth.e2e.ts:163`, `:172`; `slice.e2e.ts:118`, `:148`; `status.e2e.ts:59`, `:81`. The slice and status suites check only for added files. |
| spec-module-map (partly) | The new tree entries exist and are tracked (`git ls-files`). The `tests_gpu/` wording was corrected (correction 2). |
| helpers-nokill, 10 s | True: `helpers.py:30-53`, `:172-190`; `test_helpers.py:49-82`. |
| launcher-quit, 2 rows | True: `VoxPop.cs:1592-1612`, `:1645`, `:2822-2826`, `:3192-3215`, `:3306-3313`. The file has no `TerminateProcess` (`test_launcher_source.py:67-95`). |

### The other calls hold

- **All 11 rejected rows hold.** Each was re-checked: `lifecycle.py:58-111` and §4.5 step 8;
  `config.py:19-20` and `VoxPop.cs:218`, `:1260`; `VoxPop.cs:51`, `:3478`; `auth.py:44`;
  `wiring.py:99-128`; `hostenv.py:85-86`, `:106-108` and 14.md §14.8; `__main__.py:427`;
  `worker_client.py:104-111`, `:819-828`; `config.py:168-169`; `helpers.py:76-90`, `:134-137`;
  `ui/vite.config.ts:10`.
- **All 6 code follow-ups hold.** Each is still open in the tree: `server_shim.py:223-230`;
  `setup/envs/control/requirements.in:2-3`; `slice.e2e.ts:148` and `status.e2e.ts:81`; no
  engine caller of `interop.set_tool_env`; `.gitattributes` has no `*.diff` or `*.svg` rule.
- **Findings 1 to 7 hold**, except that finding 6 is no longer "left as written" (correction 6).

### Corrections made here

1. **§2.3, the `lifecycle.py:38-45` row.** It mapped `_BACKUP_RE` to `voxpop-(\d{8})\.db`, which
   contradicts §13.8.1 (`voxpop-<YYYYMMDD-HHMMSSZ>-<reason>.db`) and the code. `lifecycle.py` has
   no backup pattern; `backup._NAME_RE` (`backup.py:32-33`) matches the names. This error was
   already in draft 1. The row now says the pattern is dropped, and it names the two child-module
   constants.
2. **§2.1's tree, `engine/tests_gpu/`.** It said "gpu-marked tests", but no `gpu` marker exists.
   The tests run only with `--gpu`, behind the conftest gate (`tests_gpu/conftest.py:42-48`,
   `:127-136`).
3. **§2.5, vendored code.** Only the tag, commit and source come from textnorm's constants. The
   component name and MIT are fixed in the generator (`make_notices.py:162-167`). `textnorm.py`
   carries upstream's MIT notice itself (`:44-66`), which is why no Whisper text is appended.
4. **§2.5, licence texts.** The as-built note mixed a description (which files count as an
   environment's texts) with the follow-up. It is now split, so only the missing UI texts are the
   follow-up. All six bundled packages are MIT (`THIRD_PARTY_NOTICES.md:35-40`).
5. **§3.2, "Nothing starts at engine start-up".** This contradicted the fold's own Interop row. In
   real mode the rolling record's `nvidia-smi.exe -lms 3000` stream starts at §4.5 step 16
   (`__main__.py:812`, `wiring.py:284`, `evidence.py:720-760`) and runs for the engine's life. The
   bullet now names it as the exception.
6. **§3.1's tree and §3.2's CPU helper row.** ffmpeg and ffprobe are now marked "none in M0". The
   engine runs neither: §13.4.5 writes takes with `soundfile`, and `engine/voxpop_engine` names
   ffmpeg only in `admission.py:853`'s `oom_score_adj` table. The row's "(§13)" pointed at a
   section that never mentions ffmpeg.
7. **§3.2's Interop tool row.** It now gives the other interop timeouts as well: 30 s for a
   PowerShell call, the guard's scan included; 60 s for the Windows event query (§10.10.3); 15 s
   for Explorer (`interop.py:24-25`, `evidence.py:97`).
8. **§3.3's CPU helpers bullet.** The inserted as-built note sat between the rule and its
   *Decided here:* ("this keeps …"), so "this" read as the follow-up. The note is now after the
   marker, with its call sites (`faster_whisper.py:403`, `:467`).
9. **§3.3's Engine row.** "May" now includes SIGTERM to an earlier run's leftovers in the sweep
   (§10.4.8). Before, it named only "its own children".
10. **§3.8's three no-kill rows** now match their tests:
    - the helpers and interop scan also forbids `kill … -9` and `-KILL`, and gpu.py has its own
      scan (`test_gpu.py:179-181`);
    - the client's scan also forbids `SIGINT` and the lock calls (`test_worker_client.py:1096-1097`);
    - the launcher's scan is given with its exact patterns: `"-t"`, `KILL_ON_JOB_CLOSE` as the only
      word holding "kill", and `.CloseJob(` exactly twice.

Markers: all *Decided here:* markers (2 in §2, 4 in §3), the 3 owner-review markers and the M1+, M3
and M4 reservations are unchanged.

### Left open

- §2.1's tree is an overview. It doesn't draw `ui/gallery.html`, `engine/dev-engine.sh`,
  `engine/selfcheck.sh`, `setup/env_tools.py` or `setup/python.lock.json`; §19 lists them. No
  change.
- §2.5's UI source: the generator lists every lock package not marked `dev`. So two `devOptional`
  type packages (`@types/react`, `csstype`) are listed although they aren't bundled. This
  over-includes, which is harmless, so no change.
- `ui/tsconfig.tsbuildinfo`, a TypeScript build output, is tracked. §2.4 has no row for it. Owner's
  call: untrack it and ignore `*.tsbuildinfo`, or keep it.

### Cross-section (sent with this check)

- **§19.8:** in "Folders §2.1's tree doesn't draw", drop `docs/api/`: §2.1 now draws
  `docs/api/openapi-v1.json`, and §19.8's "By §2.1" list already names it. "T2's gpu-marked tests"
  should read as §2.1 now does: no `gpu` marker exists.
- **§9.1 rule 6, §1.8.8, §9.7.3 and §17, §16:** the folder's notes above still stand. §9.1 rule 6
  still says "while cleaning up" (09.md:23-25).
- **§4.4, "Unmarked tools":** "nothing calls `interop.set_tool_env`" should be "the engine never
  calls it": `tools/gpu_window.py:717` and `:2573` do (§3.4's note).
