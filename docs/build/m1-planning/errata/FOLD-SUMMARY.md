# The fold of M0's errata into SPEC v1.1: summary

Written 2026-12-23 by the fold's last step (workflow 2, `voxpop-spec-fold`, run `wf_bccbe317-0da`). For the owner,
and for the next planning step (workflow 3 writes M1's sections; workflow 4 splits M1 into units). `docs/SPEC.md`
is the master from the fold's assembly on; `spec-work/` is stale (`spec-work/STALE.txt`).

## 1. What the fold did

M0's 149 units recorded 150 errata files (`docs/build/spec-errata/`) of where their code had to differ from SPEC
draft 1, or where it was silent. The fold classified every item, folded it into the section it concerns, had each
section group's fold checked by an independent agent against the errata and the code, assembled `docs/SPEC.md`, ran
two reviews of the result (consistency between sections; the spec against the code as built) and fixed what they
found. SPEC is now v1.1: it describes M0 as built, and keeps its rule, with an inline "As built … a code
follow-up" note, wherever the code is the one to change.

### 1.1 Classification (`classified-1.json` to `classified-8.json`)

All 8 batches were classified; none came back empty (`[]`). 1,457 items from 149 of the 150 files: `ui-icons.md`
says only "None.". By kind:

| Kind | Items | Of them marked for the owner's review |
|---|---|---|
| spec gap (draft 1 silent; the section now says what the code does) | 774 | 361 |
| spec change (the code differs; the section now follows it) | 271 | 110 |
| already in the spec | 241 | 49 |
| code follow-up (the section stays; the code is to change) | 113 | 42 |
| superseded (a later unit changed it again) | 58 | 3 |
| **total** | **1,457** | **565** (from 61 units) |

### 1.2 The folds, per section group (the ledgers `folded-<group>.md`)

An item that touches several sections went to each section's fold, so the rows below count item-and-group pairs
(2,108 in all), not items. *Applied*: folded in full; *partly*: the group's part folded, the rest sent to the
owning group; *code follow-up*: the section keeps its rule; *rejected*: nothing to change in this group (mostly
already in the spec, or superseded); *no change*: the same, recorded as no change. *Checked* is the checker's
verified count, and *corrected* the fold rows it changed.

| Group | Items | Applied | Partly | Code follow-up | Rejected | No change | Checked | Corrected |
|---|---|---|---|---|---|---|---|---|
| §0–§1 Ground rules, conventions | 71 | 8 | 9 | 10 | 1 | 43 | 71 | 10 |
| §2–§3 Repository, processes | 37 | 20 | 0 | 6 | 11 | 0 | 37 | 10 |
| §4 Engine CLI, start-up, launcher | 108 | 43 | 13 | 12 | 40 | 0 | 108 | 17 |
| §5 Auth, secrets, paid calls | 46 | 13 | 15 | 6 | 0 | 12 | 46 | 11 |
| §6–§7 HTTP API, events | 156 | 55 | 21 | 16 | 64 | 0 | 156 | 18 |
| §8 Worker protocol | 264 | 131 | 35 | 18 | 0 | 80 | 166 | 23 |
| §9 Fakes, test tiers, e2e | 190 | 108 | 32 | 14 | 0 | 36 | 190 | 16 |
| §10–§11 GPU safety, LyreBird patch | 497 | 317 | 40 | 36 | 0 | 104 | 345 | 26 |
| §12 Database | 87 | 34 | 23 | 14 | 0 | 16 | 87 | 21 |
| §13 Storage | 41 | 23 | 8 | 2 | 0 | 8 | 41 | 12 |
| §14 Environments, model cache | 96 | 62 | 17 | 5 | 0 | 12 | 64 | 32 |
| §15–§16 Parity engine, NQ | 147 | 84 | 33 | 11 | 0 | 19 | 147 | 24 |
| §17 GPU windows | 235 | 160 | 13 | 20 | 0 | 42 | 235 | 17 |
| §18 Studio shell | 107 | 41 | 8 | 21 | 0 | 37 | 62 | 8 |
| §19, §20, the opening, PLAN §5.4 | 26 | 14 | 0 | 3 | 9 | 0 | 26 | 16 |
| **total** | **2,108** | **1,113** | **267** | **194** | **125** | **409** | | |

The meta group's check (§19, §20, the opening and PLAN §5.4) was cut off once, then ran in full on the resumed run:
it verified all 26 rows and corrected 16 places (the Check section of `folded-meta.md`), and the reviews below read
these sections too. A superseded item's section states the later rule, as §20.3's introduction says.

### 1.3 The reviews and their fixes (this step's ledger: `fix-ledger.md`)

Two reviewers read the assembled v1.1: one for consistency between sections (31 findings, `consistency:S1`–`S31`),
one against the code as built (21 findings, `as-built:B1`–`B21`). Each was checked against the spec, the errata and
the code before anything changed. All 52 held, at least in part, and were fixed in `docs/SPEC.md`; none was
rejected outright. Where a finding offered two fixes, the ledger says which was taken and why. In outline:

- **Contradictions settled:** the mirror item's `paid` and priority (S1/B2: `paid = 0`, background; the code is
  wrong); the launcher's drain timers (S2: §10.4.7 now points at §4.10's deadline-driven backstop, no kill);
  `lease_wait_long` alerts (S25); who shows M0's alerts (B10: §18.6.5 follows §7.7); notices' fields (S8/B15).
- **Contract gaps closed:** `safe_chars` on EngineView (S3); the built-in voice listed for every engine (S4);
  `ready`'s `adapter_version` and `patch_set` (S5) and `done`'s `engine` block (S6); the estimate's `eta_s` and
  `reason` (B1); the scheduler's dispatch depth (B3); what sets `last_user_action_at` (B20); §6.3's error details
  (B9); the recovery sweep's fake-lease exemption (S29).
- **As-built notes added** where M0 doesn't do what a section says: the T2 gate's unexpanded lock path (S7), the
  disk monitor that is never wired (B5), StateView's work summary (B7), the event catalogue (B8), the chip's unfed
  rows (S24/B6), the CPU NQ worker's missing idle exit (B11), the database open's properties and the Booth (B13),
  the recipe's runtime (B14), GpuStatus's lane (B16), paid live mode (B18), the code hash's timing (B19), the
  shutdown test (B21), and more (each finding's row in `fix-ledger.md`).
- **Cross-references and wording:** S9–S23, S26–S28, S30, S31, B17.
- **New §20.4,** "Where M0 falls short of this spec": one row per inline as-built note (130 rows), so the contract
  and M0's behaviour can be told apart from §20 alone (B12). It carries no due dates: M1's plan places the work.
- **Markers:** every "*Decided in the M0 build (<unit>), owner to review:*" marker now has its §20.3 row listing
  its section, and every *change* or *gap* row has its marker (checked by script: 299 markers, none non-standard).
  The review's own choices carry a new marker, "*Decided in the fold's review (<finding>), owner to review:*",
  defined in the spec's opening.

## 2. Where the owner's review items are

All in `docs/SPEC.md` §20; every decision was taken while the owner was away.

- **§20.1 Open questions:** 18 rows. Answered: 3, 4, 5 and 6 (each names what settled it). Open: 1, 2, 7–18;
  question 18 is new from the review (should a real engine list its built-in voice, so the M0 Booth can perform
  with real hosts?). Questions 8, 10, 11, 14, 15, 16 and 18 wait for the owner; 1 is M2's, 2 M1a's, 7 the port
  ledger's (PLAN §16), 9 the unit that records host RAM, 12 a route or dropping the offer, 13 one bytecode rule
  for three sections, 17 M1's take path.
- **§20.2 Decisions taken in draft 1:** each *Decided here* of draft 1, copied with its section.
- **§20.3 Decisions taken during the M0 build (owner to review):** one row per erratum item the classifiers marked
  for review, 565 items from 61 units, grouped by section; *Kind* says whether the section now follows the code
  (*change*, *gap*), already said it (*in spec*), keeps its rule (*code follow-up*, 42 rows) or was overtaken
  (*superseded*). Its last table, **Decided in the fold's review (8)**, lists the review's own choices: S1, S3, S4,
  S8, S29, B9, B13 and B20.
- **§20.4:** where M0 falls short of the spec, for information; the follow-ups below are the work.

## 3. The code follow-ups, for M1's plan

Every place the code is to change to meet SPEC v1.1. Three sources, listed in full and not merged, so nothing is
lost; the same follow-up can appear in more than one (a section group's ledger and a review finding, say), and the
planning step should merge them as it places them.

1. **The fold ledgers** (3.1): each section group's consolidated list, which includes every erratum item the
   classifiers marked as a code follow-up (113 items; each one's unit is named in these lists) and what the
   fold found besides. Text as the fold recorded it, evidence included.
2. **The checkers** (3.2): new follow-ups an independent check found after the fold.
3. **The reviews** (3.3): follow-ups this step's reviews found or sharpened, with the section that now carries the
   as-built note.

**Suggested home** is a first placement for the planning step to confirm, not a decision: *M1 maintenance* (an
engine, launcher or test unit early in M1, before the slices build on the part), *M1 shell* (the UI shell),
*M1a* (the Booth, voices, estimates), *M1b* (renders, the `io` lane, mirroring, disk, reconcile), *M1c* (review and
approval), *M1 exit*, *M2* (paid calls and keys), *M4* (engine spikes' adapters), *before the next GPU window*
(the window tools and the T2 gate), or *owner* (an operational task). It was set by the section and the subject.

### 3.1 From the fold ledgers

#### §0–§1 Ground rules, conventions (13; `folded-s0-s1.md`)

| # | Follow-up, with its evidence | Suggested home |
|---|---|---|
| s0-s1#1 | auth.AuthMiddleware._deny (auth.py:292-301): add "details": {} to the 401/403 body, so every error body has §1.5.1's shape (and send application/json; charset=utf-8, §6.2). | M1 maintenance |
| s0-s1#2 | config.Paths.library_dir and the Library/ mkdir in Paths.ensure() (config.py:183-198): drop them, since Library.ensure_dirs() makes §1.8.6's folders (library-paths 1). | M1 maintenance |
| s0-s1#3 | library._ID_RE (library.py:40) accepts <1-4 chars>_<6-64 hex>: use ids.ID_RE (§1.2.1, ids.py:18) in short_id, check_id and the work_* builders (library-paths 7). | M1 maintenance |
| s0-s1#4 | .gitattributes: add *.diff text eol=lf (or -text), then name .diff in §1.8.8's LF list. Owner to review (lb-patch-diff). | M1 maintenance |
| s0-s1#5 | arbiter._oom_step (arbiter.py:2114-2121): set entry.retry_id = self._retry_id(r.id) so the oom retry doesn't resend a used req_id, and update tests/test_arbiter.py:1066 (arbiter-hosts). | M1 maintenance |
| s0-s1#6 | db.APP_VERSION = "0.0.0" (db.py:26, used at :184, :201): record config.VERSION in migrations.app_version (db-schema). | M1 maintenance |
| s0-s1#7 | tools/lyrebird_patch.sh:60: move the throwaway environment (~/.cache/vp-lyrebird-patch) and uv's cache (~/.cache/uv) under VoxPop's own places (§0 rule 2; lb-patch-lease). | M1 maintenance |
| s0-s1#8 | tools/gpu_window.py:3562-3572 and :4229-4234: a CPU judge that transcribed nothing must be fail or not_measurable with the reason, not pass. Owner to review (w1-golden 2). | before the next GPU window (window tools) |
| s0-s1#9 | tools/gpu_window.py:4628, :4962-4990: compare cache listings without the 200,000-entry cap, or fall back to a modification-time scan when truncated. Owner to review (w2-spike-voxcpm2 3). | before the next GPU window (window tools) |
| s0-s1#10 | M4 chatterbox-v3 adapter: no network fetch at load (a pinned, hashed segmenter copy; Cangjie5_TC.json from the snapshot; hosts and spikes run offline, §14.9). Owner to review (w2-spike-chatterbox-v3 2). | M4 (engine spikes and their adapters) |
| s0-s1#11 | library._fsync_dir (library.py:342-353) and nq._fsync_dir (nq.py:505-515): ignore a folder-fsync failure only under /mnt/<drive>; on ext4 treat it as a write failure (library-paths 4). | M1 maintenance |
| s0-s1#12 | setup/envs/control/requirements.in:2 and ui/src/lib/storage.ts:6: reword the comments that name the sister app, then drop their two copy-hygiene exceptions (skel-repo, lease-files). | M1 maintenance |
| s0-s1#13 | Proposed, pending the §14 fold and the owner (env-control): envcheck.py:476 should not give an environment pass while any check is not_measurable (§0 rule 3, §1.5.4). | M1 maintenance |

#### §2–§3 Repository, processes (10; `folded-s2-s3.md`)

| # | Follow-up, with its evidence | Suggested home |
|---|---|---|
| s2-s3#1 | server-shim 1: export the engine's install home (for example VOXPOP_HOME) to every host. Today server_shim.py:223-230 falls back to the app home, so a model server of an engine started with --home alone gets <app home>/envs/<key>/bin on PATH (followups-open.md:64; §8.14 step 5 states the fallback). | M1 maintenance |
| s2-s3#2 | skel-repo: reword setup/envs/control/requirements.in's header comment, which names the sister app, and drop its hygiene exception (engine/tests/test_hygiene.py:31-33; followups-open.md:113). Noted in §2.2 item 4. | M1 maintenance |
| s2-s3#3 | e2e-slice-status 9: compare the untracked-file lists exactly in the slice and status suites too. They ignore new .ts/.tsx/.py/.json/.sh/.md/.tsbuildinfo files (ui/e2e/slice.e2e.ts:148, status.e2e.ts:81), so a .json written at run time would pass. Allow only .tsbuildinfo if needed. Noted under §2.6's table. | M1 maintenance (tests) |
| s2-s3#4 | helpers-nokill §3.4: call interop.set_tool_env(helpers.tool_environment(paths)) at engine start-up. Today powershell.exe (the guard scan, the Windows events query) and explorer.exe run without §3.4's identity marks, so §4.4's matcher can't see them (interop.py:35-42; followups-open.md:63). Noted in §3.4. | M1 maintenance |
| s2-s3#5 | lb-patch-diff and icon-mark: add '*.diff text eol=lf' (or -text) and '*.svg text eol=lf' to .gitattributes (followups-open.md:112). Then §1.8.8 can name them. | M1 maintenance |
| s2-s3#6 | Found while folding: the GPU NQ worker reads WSL's nvidia-smi with subprocess.run(..., timeout=10) (backends/faster_whisper.py:258-265), which SIGKILLs on a timeout, against §3.3 and §0 rule 11. Run it the no-kill way instead (SIGTERM, 10 s, then abandoned). Noted in §3.3. | M1 maintenance |
| s2-s3#7 | Found while folding: tools/make_notices.py appends no UI package's licence text, because it reads only package-lock.json's license field (make_notices.py:99-110), although the bundled MIT packages require their notice. Noted in §2.5. | M1 maintenance |
| s2-s3#8 | Found while folding: name every engine thread and task vp-…. Covers helper-out, helper-err and helper-guard-<pid> (helpers.py:136-137, :147), gpu-stream-<pid> (gpu.py:585), the unnamed HTTP, maintenance and shutdown-wait tasks (__main__.py:816, :825-826; LyreBird named them lb-http, lb-maintenance, lb-shutdown-request), the scheduler's tasks (scheduler.py:508, :582), and asyncio.to_thread's default pool. Noted in §3.5 and §2.3. | M1 maintenance |
| s2-s3#9 | Found while folding: remove the committed stray lock engine/~/.local/share/voxpop/engine.lock (git rm), and expand ~ in engine/tests_gpu/conftest.py:64-66 real_app_home(). It builds Path(config.DEFAULT_APP_HOME) unexpanded, so the T2 gate locks a file under engine/ (w1-parity-smoke errata 6). | before the next GPU window (window tools) |
| s2-s3#10 | Owner: regenerate THIRD_PARTY_NOTICES.md in WSL and commit it. setup/models.lock.json now hashes 5cf596de… against the header's 90e94b50…, so test_notices_current fails until then (followups-open.md:114). This is §2.5's rule working; no spec change. | owner (operational) |

#### §4 Engine CLI, start-up, launcher (12; `folded-s4.md`)

| # | Follow-up, with its evidence | Suggested home |
|---|---|---|
| s4#1 | engine-startup 4 (owner to review): read the stored library_root_win setting before falling back to --default-library (__main__.py:419-426). The launcher always passes --default-library, so a library chosen in Settings never takes effect. Do it together with engine-startup 3's raw read-only read before the database opens, which is needed before the first schema change. | M1 maintenance (launcher) |
| s4#2 | worker-client (owner to review): call engine_code_sha256() at start-up (worker_client.py:94-101). Today only _await_ready calls it, so a host started after the code was edited isn't refused. | M1 maintenance |
| s4#3 | engine-shutdown 1: Engine.request_shutdown closes the event bus at once (app.py:436-447), but §4.6 keeps the streams open until step 5. Fix tests/test_events_stream.py:250-265 at the same time. | M1 maintenance |
| s4#4 | engine-shutdown 2: nothing sets Engine.stdin_eof (app.py:420, :436-454; the lifeline is at __main__.py:803-805), so stdin EOF never shortens a drain. tests/test_shutdown.py sets the event by hand. | M1 maintenance |
| s4#5 | engine-shutdown 6: optionally add GpuStack.close(abandon_inflight=True), instead of Drain._close_stack copying its steps (__main__.py:763-771). | M1 maintenance |
| s4#6 | auth-sessions / engine-startup 2: drop health_token from VP_READY (__main__.py:503-508, :538), from the launcher's health check and log mask (VoxPop.cs:1738-1744, :2166-2171) and from the self-test's log scan (:5349). | M1 maintenance (launcher) |
| s4#7 | server-shim 10: classify a model server by the VOXPOP_OWNER_HOME marker plus argv[0] under <install home>/envs/<key>/ (lifecycle.py:260-266). Today a venv Python server is labelled helper. | M1 maintenance |
| s4#8 | launcher-quit: Keep waiting sends nothing (VoxPop.cs:3182-3190). It should send {"decision": "keep_waiting"} so the engine extends the bound. Related to §6.2's follow-up: while the engine is stopping, app.py:246-249 answers 503 on the hung-choice route. | M1 maintenance (launcher) |
| s4#9 | helpers-nokill: call interop.set_tool_env(helpers.tool_environment(paths)) at start-up. Until then interop tools run without §3.4's identity marks, and §4.4's matcher can't see them. | M1 maintenance |
| s4#10 | library-paths 1: drop config.Paths.library_dir (<root>/Library) and its mkdir in Paths.ensure() (config.py:183-198). | M1 maintenance |
| s4#11 | ui-shooter 4: record each missing voxpop-<size>.png in the manifest (ui/mock/shoot.ts:456-463), and run make_icon.py --frames. | M1 shell |
| s4#12 | incident-notes: the status route drops kind and tray (views.py:43, :497-502; routes/admin.py:153). The launcher still decides balloons from its own ui_clients poll (VoxPop.cs:4810-4818) when it should use tray. | M1 maintenance (launcher) |

#### §5 Auth, secrets, paid calls (10; `folded-s5.md`)

| # | Follow-up, with its evidence | Suggested home |
|---|---|---|
| s5#1 | auth-sessions + engine-startup 2: drop health_token from VP_READY (__main__.py:504-508, :538), from engine.parts, from the launcher's health check (VoxPop.cs:2166-2171) and from the main-cli test that asserts it. /api/health already serves only launch_token (app.py:512-518). §5.3.2 (no token on stdout) and §5.6 test 4 stay. | M1 maintenance (launcher) |
| s5#2 | auth-requests headers: pass server_header=False and ws="none" to uvicorn.Config (__main__.py:813-814). Until then uvicorn adds 'server: uvicorn' after AuthMiddleware has run, against §5.2, and WebSocket support follows uvicorn's auto setting, against §6.2. | M1 maintenance |
| s5#3 | fault-fork-cpu-isolation (M2 paid-guard unit; followups-open.md §2): no engine code calls paid.guard.install(), so fake and dev engines don't make paid constructors raise (§5.5.2, §5.3.5). Also, settings.py:122 accepts paid_mode_<p>=live with no mode or key check: it should answer 409 refused_in_mode outside real mode and 409 key_missing without a credential. | M2 (paid guard and keys) |
| s5#4 | helpers-nokill: call interop.set_tool_env(helpers.tool_environment(paths)) at engine start-up, so powershell.exe, nvidia-smi.exe and explorer.exe run through interop carry §3.4's identity marks and the tool cache variables (interop.py:35-42; only tools/gpu_window.py calls it today). | M1 maintenance |
| s5#5 | server-shim 1 (gap; followups-open.md:64): export the engine's install home (for example VOXPOP_HOME) to every host. Otherwise the model server of an engine started with --home alone gets <app home>/envs/<key>/bin on PATH (server_shim.py:223-230). | M1 maintenance |
| s5#6 | Not an erratum (found while re-checking): §5.3.5 says dev mode is logged at start-up as 'running WITHOUT authentication (dev mode)', but no engine code logs that line; only 'mode dev' appears in the first log line (__main__.py:434-436). Log it once when args.dev_no_auth. The review step should confirm. | M1 maintenance |
| s5#7 | Not an erratum: VP_ERROR messages never go through redact_text (__main__.py:868, :877; format_line :83-91 doesn't redact), though §5.4.4 item 2 names VP_ERROR. The risk is low (VoxPop's own text); the fix is one call in emit or at the two call sites. | M1 maintenance |
| s5#8 | Not an erratum: lines logged before §4.5 step 4 (for example main()'s 'Unexpected start-up failure' traceback for an early failure, __main__.py:880) use configure_logging(None)'s plain formatter, not the redacting one, which arrives at :430. No secret is registered by then, so only the patterns are missed. | M1 maintenance |
| s5#9 | Not an erratum (M2 keystore unit): credentials.key_file_state catches only FileNotFoundError from keys.json's lstat (credentials.py:58-61). If the engine's user can't search secrets/ (mode 0600 or 0640), PermissionError escapes. It should answer insecure when the folder's mode or owner is wrong, and unreadable otherwise. | M2 (paid guard and keys) |
| s5#10 | Optional test addition: a mixed-case, padded and empty Sec-Fetch-Site in test_auth_requests.py:96-110 (§5.2 check 3). | M1 maintenance |

#### §6–§7 HTTP API, events (21; `folded-s6-s7.md`)

| # | Follow-up, with its evidence | Suggested home |
|---|---|---|
| s6-s7#1 | Shutdown 503 covers the hung-choice route: app.py:246-249 refuses POST /api/v1/hosts/{host_key}/decision once stopping, so the launcher's quit-chain 'Stop it' (VoxPop.cs:3186-3189, :3253-3258) is refused; §4.6 step 1 and now §6.2 keep it working until step 5. | M1 maintenance (launcher) |
| s6-s7#2 | Engine.request_shutdown closes the event bus at once (app.py:439; test_events_stream.py:250-265 expects that); §4.6 step 1, §6.2, §7.1 and §7.3 keep streams open until step 5, where serve already closes them (__main__.py:840). | M1 maintenance |
| s6-s7#3 | views.alert_view (views.py:43, :497-502) drops kind and tray, so GET /api/v1/admin/status (routes/admin.py:153) never serves them; the launcher ignores tray and decides by its own poll (VoxPop.cs:4798-4831); the UI never raises a Chrome notification (notifyDesktop in ui/src/lib/notify.ts has no caller). | M1 maintenance (launcher) |
| s6-s7#4 | Nothing raises a card_shared:<req id> alert after 15 minutes: the key exists (evidence.py:1338) but no notifier escalates the arbiter's card_shared notice (arbiter.py:819-823). | M1 maintenance |
| s6-s7#5 | GpuStatus wiring: routes/gpu.py:76-81 passes only fake per host and a fixed NQ object, so hosts' env_key and bound_s, device.name and nq.judge_id are always null and nq.host_state always 'absent'. | M1 maintenance |
| s6-s7#6 | StateView.work (routes/state.py:86) is built without the queue pause or GPU lane, so GET /api/v1/state and every hello say paused:false while the queue is paused (GET /api/v1/queue is right). | M1 maintenance |
| s6-s7#7 | Notices raised before VP_READY reach no client: recovery's restart_recovery notice (recovery.py:354-361, at start-up step 12) and the start-up gpu_paused notices (wiring.py:308-311); §13.5.2 step 7 expects the recovery notice to be seen. | M1 maintenance |
| s6-s7#8 | Booth UI limit is the model's max_chars, 1,000 (BoothPreview.tsx:183), but the engine refuses over 350; EngineView exposes no safe call length (capabilities is null in M0). | M1a |
| s6-s7#9 | TakeView.audio_state reads 'present' for file_state 'purging' (views.py:279) while the audio route answers 404 for it. | M1b (with the purge) |
| s6-s7#10 | An M0 Booth take's recipe records no voice (scheduler.py:878-887 passes no provider_voice_id), so TakeView.voice is null; record the 'default' preset. | M1a |
| s6-s7#11 | §6.17 test 1 says every route; test_openapi.py:45-66 samples 7 GET routes and 4 errors. | M1 maintenance |
| s6-s7#12 | Views are built from the database per change (wiring.py:405-440, :535-547) against §7.4's rule; an in-memory path is needed before M1b's chapter renders (owner review flagged). | M1b |
| s6-s7#13 | last_user_action is never recorded or passed to wire_gpu (wiring.py:707-717), so a live engine always counts as unattended and B2 trips at the second incident (engine-wiring 14, fault-cuda-incident 3). | M1 maintenance |
| s6-s7#14 | guard/decisions accepts and stores app 'unknown' (routes/gpu.py:143), which §10.8.6 never remembers, and no route reaches arbiter.proceed_once. | M1 maintenance |
| s6-s7#15 | The chip and tooltip inputs cover only stopping, pause, lines waiting, lease wait and rendering (routes/admin.py:146-156, routes/state.py:45-78); hung, wedged, incident, breaker and the other rows never show. | M1 shell |
| s6-s7#16 | uvicorn.Config (__main__.py:813-814) sets neither ws='none' nor server_header=False, against §6.2 and §5.2. | M1 maintenance |
| s6-s7#17 | Drop health_token from VP_READY (__main__.py:538): GET /api/health serves only launch_token. | M1 maintenance |
| s6-s7#18 | Register vram_headroom_mb and ram_headroom_mb (raise-only) and reduce_motion in settings.py; the engine should also report paths, schema_version, weights and the lease directory (admission, db-settings, ui-settings). | M1 maintenance |
| s6-s7#19 | paid_mode_*: live is accepted (settings.py:122) and paid.guard.install() is never called (fault-fork-cpu-isolation). | M2 (paid guard and keys) |
| s6-s7#20 | Delete the dead LyreBird qc() and its local types from ui/mock/audio.ts. | M1 shell |
| s6-s7#21 | Mismatches no erratum records, for the owner to settle (spec or code): §6.3 details of param_not_supported (built {field, param}), engine_unavailable (built {engine_key} only) and too_many_streams (built {}); work_item events are also published for changes that aren't state changes (wiring.py:405-413). | M1 maintenance |

#### §8 Worker protocol (16; `folded-s8.md`)

| # | Follow-up, with its evidence | Suggested home |
|---|---|---|
| s8#1 | gpu_worker: put the adapter's `engine` block into tts.generate's `done` (TtsHost._generate, gpu_worker.py:615-655, and protocol.DONE_FIELDS); §8.9.3 then gains an `engine` row (object or null). Covers backend-chatterbox 1b, window1-steps 16, w1-golden 4 and w1-parity-smoke 2. | M1 maintenance (before M1b's renders) |
| s8#2 | gpu_worker.build_ready: copy the adapter's `patch_set` and `adapter_version` into `ready` (gpu_worker.py:719-737); real takes record patch_set null until then (backend-chatterbox 2b). §8.5 then gains both rows. | M1 maintenance |
| s8#3 | gpu_worker TtsHost._load: clear the failed load's `__context__` and traceback frames so free_memory can free the tensors after an oom (gpu_worker.py:549-559; backend-chatterbox 8). | M1 maintenance |
| s8#4 | Optional: gpu_worker could report device memory after the CUDA context in `load` (w1-parity-smoke 1). | M1 maintenance |
| s8#5 | registry: point DEFAULT_CAPABILITIES_DIR at Path(__file__).resolve().parent / 'capabilities' and ship the JSON with the package (registry.py:411). Until then the engine serves §15.8's provisional facts (registry D6, w1-decide 1a). | M1 maintenance |
| s8#6 | registry: ModelInfo.progress holds call names. SPEC now states that meaning, so switching to command names is optional (protocol-messages). chatterbox-mtl-v2 still declares progress `synthesize` and cancel `step`, though V2 reports no progress and cancels only between calls (backend-chatterbox 14). | M1 maintenance |
| s8#7 | nq_worker: register __main__ as voxpop_engine.nq_worker, or move AsrAdapter into backends/__init__.py; drop the shim at faster_whisper.py:61-73; add a real-mode subprocess test (backend-faster-whisper 14). | M1 maintenance |
| s8#8 | worker_client.engine_code_sha256() should be called at engine start-up, so code edited after start is refused (worker-client; followups-open.md:63). | M1 maintenance |
| s8#9 | server_shim/hostenv: export the engine's install home (VOXPOP_HOME) to every host; a server of an engine started with only --home gets <app home>/envs/<key>/bin on PATH (server-shim 1 gap). | M1 maintenance |
| s8#10 | lifecycle._classify: identify model servers by the VOXPOP_OWNER_HOST marker plus argv[0] under envs/<key>/, not /proc/<pid>/exe (server-shim 10). | M1 maintenance |
| s8#11 | code_sha256 doesn't cover server_shim's own imports (hostenv.py, config.py, credentials.py): add them to WORKER_MODULES and §8.15, or exclude them on purpose (followups-open.md:64). | M1 maintenance |
| s8#12 | arbiter/worker_client: when a host had to wait (`lease waiting` before `acquired`), adopt its section and release after the terminal event; today the lease stays held until that OFD's next engine section (protocol-loop follow-up; reached only by tests playing the engine). | M1 maintenance |
| s8#13 | scheduler: pass the worker's done['rtf'] to the NQ check (scheduler.py:945-979). nq.py now stores wall time over duration, model load included (nq-gate 16). | M1 maintenance |
| s8#14 | db.py: record config.VERSION in migrations.app_version instead of the constant '0.0.0' (db-schema). | M1 maintenance |
| s8#15 | fake_tts._hang still leaves SIGTERM at SIG_IGN. The adapter restores it (gpu_worker.py:348-361), so this is only a tidy-up (fake-tts-faults). | M1 maintenance |
| s8#16 | Consider: the arbiter now sends `load` only when the pool's loaded set lacks the model, and there is no not_loaded recovery, so a stale loaded set fails the request (arbiter-core; owner to review). | M1 maintenance |

#### §9 Fakes, test tiers, e2e (16; `folded-s9.md`)

| # | Follow-up, with its evidence | Suggested home |
|---|---|---|
| s9#1 | lease-files / config-roots: config.real_roots builds the real lease from $HOME (config.py:92-108) while the real-mode LeaseClient accepts only the password database's directory (lease.py:138-142, 918-922), so a $HOME unlike pw_dir fails start-up; take the real lease root from the password database. | M1 maintenance (tests) |
| s9#2 | pipeline-flow §9.5.2 and fake-tts-faults oom: build_request puts load faults on tts.generate (scheduler.py:810-814) and drops prepare faults, while the fake TTS's generate fires only at: generate faults (fake_tts.py:570, 590), so cuda@load and oom@load never fire through the engine (followups-open.md §2). | M1 maintenance (tests) |
| s9#3 | fake-tts-faults hang: fake_tts._hang sets SIGTERM to SIG_IGN and never restores it (fake_tts.py:469-477); the host restores it (gpu_worker.py:348-361), but the fake's own restore is still open. | M1 maintenance (tests) |
| s9#4 | worker-orphans 6: a bare {{fault:asr_hang}} writes hang_s null (fake_tts.py:291), which fake_asr.py:65-66 reads as no hang; add a hang flag, or treat a recorded bare asr_hang as for ever. | M1 maintenance (tests) |
| s9#5 | fake-device §9.6.5: fake hosts refuse an invalid VOXPOP_FAKE_TIME_SCALE (bad_environment), but the engine and worker client fall back to 1.0 (wiring.py:603-607, host_pool.py:438-442, worker_client.py:133-139); possibly refuse there too. | M1 maintenance (tests) |
| s9#6 | test-isolation: the engine never installs the paid guard in fake or dev mode (followups-open.md:47), though §5.5.2 says it is installed before the first request. | M2 (paid guard and keys) |
| s9#7 | w1-nq-probe 1b: no T1 check decodes a real FLAC through backends/faster_whisper.judge_audio; add an nq self-check row, and §9.7.2 gains it then. | M1 maintenance (tests) |
| s9#8 | w1-parity-smoke 6 (owner to review): tests_gpu/conftest.py:64-66 real_app_home() lacks .expanduser(), so without VOXPOP_HOME the T2 smoke tests are not_run. | before the next GPU window (window tools) |
| s9#9 | gpu-readings 10: engine/tests/fixtures/gpu/*.json are written in nvidia-smi's formats, not recorded; add real recordings from a GPU window (T2). | before the next GPU window (window tools) |
| s9#10 | fault-foreign-holder flake: engine/tests/test_host_pool.py:144, 147 (Sampler.scan) index past an argv ending in --home or --host; add a bounds check. | M1 maintenance (tests) |
| s9#11 | lease-files C10: neither engine/tests/conftest.py nor the engine arms lease.forbid_real_lease_dir(); arm it for every test and first thing in a fake engine, then update §9.2 and §11.3. | M1 maintenance (tests) |
| s9#12 | e2e-slice-status 9: slice.e2e.ts:148 and status.e2e.ts:81 drop source extensions from the untracked-files check; compare exactly, as §2.6 and auth.e2e.ts do. | M1 maintenance (tests) |
| s9#13 | fault-vram-poison §9.11 #3 (owner to review): the settle's guard runs with voxpop_mb=0 (wiring.py:699), and a shared verdict ends settled with vram_unexplained (incidents.py:836-837, 918), so settle:false alone doesn't wedge (test 3 uses a 6000 MiB fake baseline); discount the reaped host's memory, or don't let an unknown-only shared verdict explain it. | M1 maintenance (tests) |
| s9#14 | ui-mock 6: ui/mock/server.ts:189-192 and 470-478 mark a cancelled line failed with last_error cancelled; §12.6.1 and the engine leave it pending with last_error null. | M1 shell |
| s9#15 | skel-ui-e2e-mock 3: delete the dead LyreBird qc() and its local QcFlag/QcReport types in ui/mock/audio.ts:7-16, 175. | M1 shell |
| s9#16 | Observed, no erratum: §9.8.3 says a failing pytest keeps its root and prints the path; the vp_root fixture keeps it but prints nothing (engine/tests/conftest.py:229-237). Either print it or drop the clause. | M1 maintenance (tests) |

#### §10–§11 GPU safety, LyreBird patch (36; `folded-s10-s11.md`)

| # | Follow-up, with its evidence | Suggested home |
|---|---|---|
| s10-s11#1 | lease-files: config.py:90-108 takes the real lease root from $HOME, while LeaseClient (lease.py:918-922) accepts only the password-database path, so a real engine whose $HOME differs fails to start. Use lease.resolve_lease_dir / pw_dir. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#2 | lease-locking: the first holder identification in a new process costs about 150 ms because lifecycle is imported lazily (lease.py:769-773). Import it up front. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#3 | engine-shutdown 2: request_shutdown (app.py:436-454) never sets Engine.stdin_eof, so stdin EOF never shortens a drain. Set it, and test through the real lifeline. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#4 | launcher-quit: VoxPop.cs:3182-3190 posts only 'stop'. Also send {decision: keep_waiting}. | M1 maintenance (launcher) |
| s10-s11#5 | server-shim 10: lifecycle.py:260-266 labels a uv-venv Python server 'helper'. Classify by VOXPOP_OWNER_HOST plus argv[0] under <install home>/envs/<key>/. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#6 | arbiter-lane: the served GPU status never reads /proc for the lease (wiring.py:342-347, routes/gpu.py:76). Pass LeaseClient.read_state(), run in a thread. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#7 | arbiter-hosts: the oom retry re-sends the same req_id, which the host refuses (arbiter.py:2114-2122). Set entry.retry_id and fix tests/test_arbiter.py:1066; followups-open.md:169 wrongly says this is closed. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#8 | admission: delete the unused gpu.vram_check (gpu.py:696-731) and its test. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#9 | protocol-loop: a lease a host took by itself stays held until that OFD's next engine section (arbiter.py:1789-1799). Treat the host's acquired as a section and release it after the terminal event. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#10 | guard: nothing pauses the lane on lyrebird_sharing == mismatch (only the notice goes out). The arbiter should pause it with lease_problem. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#11 | w1-golden 7: the guard could read Windows' per-PID GPU counters for an allowed foreign process. This is a design proposal for the guard's owner. | before the next GPU window (window tools) |
| s10-s11#12 | window runner (w2-spike-zonos3-cuda 8, w2-spike-chatterbox-v3 1, w2-wrapup 1): window_key compares only (date, part), so a same-day window's baseline is skipped (tools/gpu_window.py:356-360, 530-545); and the D11 fallback ignores unlisted compute apps. Compare (date, n, part) and refuse the fallback when a non-VoxPop compute app is listed. | before the next GPU window (window tools) |
| s10-s11#13 | routes-gpu: guard/decisions accepts and stores 'unknown' (routes/gpu.py:143), no route reaches arbiter.proceed_once, and wiring.notice drops the card notice's buttons and req_id (wiring.py:503-521). | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#14 | w1-preflight-baseline 1: treating an unlisted compute-only context as 'unknown' (at least before a baseline exists) would need a new §10.8.4 rule; the owner's call. | before the next GPU window (window tools) |
| s10-s11#15 | w1-preflight-baseline 7: extending chapterstream-whisper to match 'uvicorn main:app' needs the working folder or the port-8000 listener; the owner's call. | before the next GPU window (window tools) |
| s10-s11#16 | w1-preflight-baseline 9: measure the idle baseline again on a truly idle card (run --only idle_baseline). | owner (operational) |
| s10-s11#17 | arbiter-lane: remove the unwired covers() hook, or keep it test-only (arbiter.py:1048, 1948-1950). | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#18 | w1-nq-probe 5b: whether a configuration fault such as 'no CUDA-capable device is detected' should be a start-up failure rather than a device incident; the owner's call. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#19 | fault-vram-poison: the settle's guard runs with voxpop_mb=0, so leaked VRAM reads as foreign and settles as vram_unexplained instead of wedging (wiring.py:699). Discount the stopped hosts' host_mb. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#20 | engine-wiring 14 / fault-cuda-incident 3: last_user_action_at is never recorded (wiring.py:707-717), so B2 always counts as unattended. Record it for state-changing routes. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#21 | incidents-settle: incident and sleep settles never reach the lease log (no on_result at wiring.py:698-700). Wire VramSettle(on_result=...). | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#22 | engine-wiring 7 / evidence-trail / incidents-settle: nothing stores gpu.versions, so versions_changed never fires and the baseline's stale mark is never written; gpu.idle_baseline, gpu.versions and gpu.wedged_at aren't registered keys. Register them as internal read-only keys and store the version record at start. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#23 | evidence-trail: trail.versions() is called without envs or sysmem_fallback (wiring.py:658). Pass each environment's self-check versions and the baseline's sysmem reading. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#24 | fault-cuda-incident 4: a requeued request loses its place because it is resubmitted without its original enqueued_at (arbiter.py:1148-1150). Resubmit with the original enqueued_at. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#25 | take-writer: the recipe's runtime is never passed the version record (scheduler.py:878-887), so a take's cuda, cudnn, driver and gpu are always null. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#26 | gpu-readings 10: replace the hand-written nvidia-smi fixtures with real recordings from a GPU window. | before the next GPU window (window tools) |
| s10-s11#27 | db-settings: register vram_headroom_mb and ram_headroom_mb with a raise-only check, and build Admission from them. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#28 | lease-files C2: replace fixtures/lease/sister_*.json with bytes written by the patched gpu_lease.py. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#29 | lease-files C10: arm lease.forbid_real_lease_dir() in conftest for every test and first thing in a fake engine. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#30 | lb-patch-diff: add '*.diff text eol=lf' to .gitattributes, then list .diff as LF in §1.8.8. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#31 | lb-patch-lease: the patch tool's throwaway environment and uv's cache live in ~/.cache (tools/lyrebird_patch.sh:60). Move them under VoxPop's own places. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#32 | Seen while folding: LeaseClient.run_checks() runs only at start (wiring.py:616), so a lease_problem pause lasts until restart. Re-run the checks on resume. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#33 | Seen while folding: SpillWatch is never built, so M0 raises no possible_vram_spill. Wire it to each generation's RTF. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#34 | Seen while folding: long waits are checked only on waiting/holder lease events (wiring.py:447-464), so a wait behind one unchanged holder raises no lease_wait_long. Check on a timer. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#35 | Seen while folding: the oom pause's gpu_paused goes out as a plain notice, not an alert (arbiter.py:2126-2127 into wiring.notice). Raise it through board.notify. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s10-s11#36 | Seen while folding: nothing raises the card_shared:<req id> alert at 15 minutes. Raise it from the arbiter's waiting_card episode. | M1 maintenance (GPU safety, before M1b's unattended renders) |

#### §12 Database (13; `folded-s12.md`)

| # | Follow-up, with its evidence | Suggested home |
|---|---|---|
| s12#1 | backend-chatterbox 2b: gpu_worker.build_ready (gpu_worker.py:719-737) drops the adapter's patch_set and adapter_version, so real takes record patch_set null. Pass both through, and list them in §8.5's ready table. | M1 maintenance (database; with M1's first migration) |
| s12#2 | take-writer runtime: the scheduler's take-writer context (scheduler.py:878-887) passes no runtime record, so recipe runtime cuda/cudnn/driver/gpu are always null and a driver change starts no new recipe. Pass §10's version record (evidence.version_record). | M1 maintenance (database; with M1's first migration) |
| s12#3 | e2e-slice-status 1d: the Booth preset {"preset": "default"} isn't recorded in the recipe's provider_voice_id, so TakeView.voice is null. Pass the preset name to the take writer. | M1a |
| s12#4 | db-records judges: records.check_judge (records.py:28, 128-133) checks only model_key, model_rev, compute_type and device. Apply §16.3's rules there, as nq.judge_record already does. | M1 maintenance (database; with M1's first migration) |
| s12#5 | ui-mock 6: ui/mock/server.ts:189-197 and 470-478 set a cancelled line to failed with last_error cancelled. Per §12.6.1 it should stay pending with last_error null. | M1 shell |
| s12#6 | ui-booth: BoothPreview.tsx:36-50 statusOf should map §12.6.2's dispatched (Performing, or Checking for a check item) and quarantined (Failed with its reason). | M1a |
| s12#7 | recovery step 1: add `adopted` to states.TAKE_COLUMNS (states.py:194) and drop the recovery._adopted_column shim (recovery.py:156-167). | M1 maintenance (database; with M1's first migration) |
| s12#8 | engine-wiring 7, evidence-trail and incidents-settle: settings.get_settings logs 'unknown key' for every gpu.* row (settings.py:157-159). Skip them silently, or move them to properties (owner's choice). Also store the gpu.versions record at start: nothing writes it, so versions_changed never fires. | M1 maintenance (database; with M1's first migration) |
| s12#9 | db-schema app_version: migrations.app_version records db.APP_VERSION "0.0.0" (db.py:26). It should record config.VERSION. | M1 maintenance (database; with M1's first migration) |
| s12#10 | db-core step 9: nothing writes the last_open or created_version properties, so SQLite's version isn't recorded at each open, and the Booth is created at the first Perform (scheduler.py:782), not at open. §12.2 step 9 and §12.10.1's Booth test require both. | M1 maintenance (database; with M1's first migration) |
| s12#11 | fixture-db 1: dbcheck's ids_times reports perf_stats.voice_id '' (the 'any voice' sentinel) as a bad id. Skip it in dbcheck.py, then drop the filter in tests/test_db_upgrade.py:29-34. | M1 exit (with tools/db_upgrade_check.py) |
| s12#12 | ui-settings: register reduce_motion (bool, default false) in settings.py's registry, as §18.9.3 defines it. | M1 maintenance (database; with M1's first migration) |
| s12#13 | admission spill (from the §10.7.6 item): admission.possible_spill and SpillWatch have no caller, so M0 never raises the 'possible VRAM spill' flag even though rtf is recorded. Wire them in. | M1 maintenance (database; with M1's first migration) |

#### §13 Storage (9; `folded-s13.md`)

| # | Follow-up, with its evidence | Suggested home |
|---|---|---|
| s13#1 | Wire disk.DiskMonitor into the engine. Nothing outside disk.py builds one, so the scheduler never calls DiskStatus.admits, the stop level never holds an item back, and Flow builds the TakeWriter with disk=None (scheduler.py:708-709), so the floor wait never happens. There is also no 60 s reading, no low notice and no chip figure. Backups and the NQ word-rows writer don't check the floor either. This isn't in followups-open.md. | M1b |
| s13#2 | library-paths 4: library._fsync_dir (library.py:342-353) and nq._fsync_dir (nq.py:505-515) ignore every fsync failure, ext4 included. Ignore them only under /mnt/<drive>, and treat them as write failures on ext4. | M1b |
| s13#3 | recovery: add `adopted` to states.TAKE_COLUMNS (states.py:194-198) and drop the recovery._adopted_column shim (recovery.py:156-167). Already open. | M1b |
| s13#4 | Make library._fsync_file, _link_no_clobber and _fsync_dir public, and have nq.py use them instead of its own copies (nq.py:486-515). Already open. | M1b |
| s13#5 | engine-startup 3: read the stored library before the database opens. A library known only from the stored setting means the database opens with no backups folder (__main__.py:461-462), so the first schema change's premigrate backup would fail with db. Already open. | M1 maintenance (database; before M1's first migration) |
| s13#6 | db-states 6, for the M1b mirror unit: states._queue_item gives the mirror item paid = 1 and copies the generate item's priority (states.py:217-227, 275-277). §13.5.2 step 2 would then hold an interrupted mirror item as check_before_resend, which is meant for paid sends, and §13.6 wants the item below everything you're waiting on. | M1b (before the io runner) |
| s13#7 | Minor: a premigrate backup's temporary copy left in <app home>/db/ by a crash is never removed, because start-up empties only tmp/. | M1 maintenance (database; with M1's first migration) |
| s13#8 | Minor: a database error while registering a take intent (takes.py:171, 354-363) isn't caught by the writer. The scheduler fails the item with internal_error, and the .part stays until the next start-up's sweep. | M1b |
| s13#9 | Minor: audio.encode_take keeps the host WAV's channel count (audio.py:284-292), but §13.4.5 says takes are mono. | M1b |

#### §14 Environments, model cache (10; `folded-s14.md`)

| # | Follow-up, with its evidence | Suggested home |
|---|---|---|
| s14#1 | env-nq 4 / w1-preflight-baseline 10: WEIGHT_MODELS (envcheck.py:361-366) lists only nq, so chatterbox's weights (chatterbox-en, chatterbox-mtl-v2) are never verified, though §14.7's weights row covers every host env. Add chatterbox's row. | before the next GPU window (window tools) |
| s14#2 | w2-env-zonos3 16: cmd_build, cmd_build_uv and cmd_clone delete only the .old-* copy they moved aside (setup-engine.sh:290-292, :507-509, :850-852). A build should warn about, or remove, an earlier envs/<env>.old-*, as build-ggml does for its own (:765-769). | M1 maintenance (environments) |
| s14#3 | env-control: envcheck.py:477-480 writes cuda_archs [] even for torch environments. Fill it from what check_cuda_arch reads. | M1 maintenance (environments) |
| s14#4 | w2-spike-chatterbox-v3 2 (owner to review): at ab55923 the V3 tokenizer always builds ChineseCangjieConverter. Its hf_hub_download(cache_dir=<snapshot>) of Cangjie5_TC.json fails offline, and spacy_pkuseg downloaded a 34.6 MB model into the spike's private HOME. For M4's adapter: a pinned, hashed segmenter copy (or a zh-only segmenter), Cangjie5_TC.json passed from the snapshot, and no network for spikes and hosts. | M4 (engine spikes and their adapters) |
| s14#5 | evidence-trail (owner to review): w.trail.versions() (wiring.py:658) is called without envs or sysmem_fallback, so a change in an environment's torch or CUDA goes unseen. The stamp would first need to record torch, torch_cuda and cudnn. | M1 maintenance (environments) |
| s14#6 | voxcpm2's env.lock.json reviewed entries are {what, result} notes, not §14.4's {path, at} form. Rewriting them changes env_lock_sha256, so voxcpm2 would rebuild. | M1 maintenance (environments) |
| s14#7 | The clone lock's clone.source is the absolute /home/david/... path. setup-engine.sh:882 passes "${CLONE_SOURCE/#$HOME/~}", and bash expands that ~ back to $HOME (checked with bash 5.3; \~ would keep it). Fixing it changes the committed parity lock, so the owner decides. | M1 maintenance (environments) |
| s14#8 | The engine's quick check (envs.py:64-70, :130-146) reads only name==version lines from requirements.lock.txt. voxcpm2 (torch by URL) and chatterbox-v3 (its no_deps source) would therefore read as differing from the lock, and zonos3 skips the comparison. Latent in M0. Give it envcheck's rules. | M4 (engine spikes and their adapters) |
| s14#9 | Found while folding, no erratum: setup-engine.sh reads JSON and checks sources with the system's python3 (setup-engine.sh:86-87 and about ten other places), where §14.2 says VoxPop runs only its own CPython builds. The owner decides whether to keep it (and say so in §14.2) or switch to "$PY" -I. | M1 maintenance (environments) |
| s14#10 | Found while folding, no erratum: §14.1 rule 6 and §14.5 step 1 say setup checks C:'s free space against the size estimate plus 20 GB. As built, a resolved build needs 5 GB free on $APP_HOME (setup-engine.sh:282-283), a uv_project 35 GB, build-ggml 10 GB, and a clone nothing. df on $APP_HOME measures WSL's virtual disk, not C:. The spec rule is kept. | M1 maintenance (environments) |

#### §15–§16 Parity engine, NQ (10; `folded-s15-s16.md`)

| # | Follow-up, with its evidence | Suggested home |
|---|---|---|
| s15-s16#1 | gpu_worker drops the Chatterbox adapter's engine block from tts.generate's done (gpu_worker.py:615-655; protocol DONE_FIELDS has no engine), so speech_tokens, hit_token_cap, max_token_run and the patch telemetry reach only hosts.log (backend-chatterbox 1b, window1-steps 16, w1-golden 4, w1-parity-smoke 2; followups-open.md:43,45). SPEC §15.4 stays the contract; §8.9.3 then gains an engine field. | M1 maintenance (before M1b's renders) |
| s15-s16#2 | ready doesn't carry patch_set/adapter_version (gpu_worker.build_ready ignores ready_fields() extras), so recipes' patch_set (takes.py:315) is null although §15.3 says every take records the patch version (related to backend-chatterbox 17). | M1 maintenance (NQ and parity) |
| s15-s16#3 | registry.py:305-313 declares progress ['synthesize'] and cancel 'step' for chatterbox-mtl-v2 too, but V2 has no P5 hook (no progress within a call, cancel only between calls, §15.4); SPEC §15.8 states [] and 'call' (backend-chatterbox 14). | M1 maintenance (NQ and parity) |
| s15-s16#4 | registry.DEFAULT_CAPABILITIES_DIR (registry.py:411) points at <repo>/capabilities/; D6's file is engine/voxpop_engine/capabilities/chatterbox.json, so the engine still serves 120 s / 180 s / not_run. Use Path(__file__).resolve().parent / 'capabilities' and ship the JSON with the package (registry D6, w1-decide 1a). | M1 maintenance (NQ and parity) |
| s15-s16#5 | No T1 check in the nq env decodes a real FLAC through judge_audio (w1-nq-probe 1b). | M1 maintenance (NQ and parity) |
| s15-s16#6 | A GPU-placement NQ check that errors fails its item instead of recording a not_run check; recovery re-queues checks at lane cpu (recovery.py:180-181) and a leftover cpu check isn't re-laned under gpu (pipeline-flow §16.1; followups-open.md §2). | M1 maintenance (NQ and parity) |
| s15-s16#7 | records.py:28 checks only model_key, model_rev, compute_type, device for a judge; §12.5.3 asks for §16.3's full list (db-records). | M1 maintenance (NQ and parity) |
| s15-s16#8 | The check's rtf is wall time (clock started before load) ÷ duration (nq.py:613-615, scheduler.py:945-980); pass the worker's done['rtf'] and keep wall time as a fallback (nq-gate 16). | M1 maintenance (NQ and parity) |
| s15-s16#9 | Unverified: whether ctranslate2.set_random_seed(0) makes a temperature-fallback transcript repeat within one worker process; needs a T2 check (backend-faster-whisper 15). | before the next GPU window (window tools) |
| s15-s16#10 | Nothing writes label_checked into kit.json yet; the owner's after-window label check needs it (window1-steps 34). | before the next GPU window (window tools) |

#### §17 GPU windows (17; `folded-s17.md`)

| # | Follow-up, with its evidence | Suggested home |
|---|---|---|
| s17#1 | tools/gpu_window.py:356-360 window_key returns (date, part), dropping the plan number, so find_baseline (:530-545) skips a same-day earlier window's idle baseline (20261216-w2 skipped w1's); Machine.baseline isn't wired to gpu.idle_baseline (w2-spike-chatterbox-v3 1, w2-wrapup 1). | before the next GPU window (window tools) |
| s17#2 | tools/gpu_window.py:759-795 check_card's D11 fallback counts only apps from §10.8.5's table, so an unknown compute-only context (RoboStock's pytest) passes; guard.py:551/:601 collect unmatched_compute that judge never uses. A stricter fallback needs a §10.8.4 rule, the owner's call (w2-spike-zonos3-cuda 8, w1-preflight-baseline 1). | before the next GPU window (window tools) |
| s17#3 | tools/gpu_window.py:4483-4490 wrap_up drafts note-draft.md while its own state is running, so the note says '1 running' (w1-nq-probe 9). | before the next GPU window (window tools) |
| s17#4 | tools/gpu_window.py:3562-3572 and :4229-4234: golden_b's cpu_judge reports pass with nothing transcribed (w1-golden 2); it should be fail or not_measurable with the reason. | before the next GPU window (window tools) |
| s17#5 | tools/gpu_window.py:4148/:4162: golden_a records the end-of-run VmHWM as rss_hwm_mb (the last call's peak), not the load reply's rss_peak_mb (w1-golden 6). | before the next GPU window (window tools) |
| s17#6 | tools/gpu_window.py:4628, :4956-5007: cache listings stop at 200,000 entries, so a leak past the cap isn't seen; compare without the cap or fall back to an mtime scan when truncated (w2-spike-voxcpm2 3). | before the next GPU window (window tools) |
| s17#7 | tools/gpu_window.py:6235-6258: judge finalises only spikes/<record>.json, not <step>/spike.json or step.json's measurements, so report printed provisional: True (w2-wrapup 2a). | before the next GPU window (window tools) |
| s17#8 | engine/voxpop_engine/gpu_worker.py:644-655 drops the adapter's engine block from tts.generate's done (protocol.py:142-145 DONE_FIELDS lacks engine), so patch telemetry, hit_token_cap and speech_tokens are null (window1-steps 16, w1-parity-smoke 2, w1-golden 4). | M1 maintenance (before M1b's renders) |
| s17#9 | gpu_worker's load reports no device reading after the CUDA context, so parity_smoke's device_after_context_mb is null (w1-parity-smoke 1). | before the next GPU window (window tools) |
| s17#10 | engine/voxpop_engine/registry.py:411 DEFAULT_CAPABILITIES_DIR points at <repo>/capabilities/ (missing); should be Path(__file__).resolve().parent / 'capabilities', with the JSON shipped in the package, so the engine reads window 1's measured manifest (registry D6, w1-decide 1a). | M1 maintenance (before M1a offers params) |
| s17#11 | engine/voxpop_engine/envcheck.py:362-366 WEIGHT_MODELS lists only nq, so chatterbox's full check re-hashes no weights (w1-preflight-baseline 10). | before the next GPU window (window tools) |
| s17#12 | engine/voxpop_engine/evidence.py:1904-1907 EvidenceTrail.versions is called without envs and sysmem_fallback (wiring.py:658); feed it the stamps' check records and the newest machine baseline's sysmem token (evidence-trail). | M1 maintenance (GPU safety, before M1b's unattended renders) |
| s17#13 | Nothing writes label_checked into kit.json yet; the owner's H label check needs a writer (window1-steps 34). | before the next GPU window (window tools) |
| s17#14 | tools/gpu_window.py:952-964 makes any cuda error a DeviceIncident(cuda_error), even 'no CUDA-capable device' before a context exists; changes only if the owner adopts 'a host start-up failure', together with §10.9.1 (w1-nq-probe 5b). | before the next GPU window (window tools) |
| s17#15 | M4 chatterbox-v3 adapter: at the pin MTLTokenizer fetches Cangjie5_TC.json and a spacy_pkuseg model into the private HOME; pin a hashed segmenter copy, pass Cangjie5_TC.json from the snapshot, run spike/host processes with no network (w2-spike-chatterbox-v3 2). | M4 (engine spikes and their adapters) |
| s17#16 | M4: tools/spike/spike_qwen3tts.py:208-216 context_mb can floor at 0 because memory_reserved() is read after generation; measure with mem_get_info deltas or use device_delta_mb (w2-spike-qwen3tts 4). | M4 (engine spikes and their adapters) |
| s17#17 | Operational: re-measure the idle baseline on a truly idle card (--only idle_baseline in a window whose preflight passed) (w1-preflight-baseline 9, w1-nq-probe 4); link docs/research/2026-12-16-gpu-window-2-request.md from STATUS.md (w2-spike-chatterbox-v3 5). | owner (operational) |

#### §18 Studio shell (18; `folded-s18.md`)

| # | Follow-up, with its evidence | Suggested home |
|---|---|---|
| s18#1 | Mount shell/SettingsDrawer.tsx in App.tsx in place of the placeholder Drawer (App.tsx:75-77). Until it is mounted, the app never applies the stored reduce_motion (ui-shell; owner review). | M1 shell |
| s18#2 | Feed every M0 row of §18.8.3 in routes/state.py chip_view and in the admin tooltip (routes/admin.py:146-156). The missing rows are wedged, hung, incident, breaker, checker_down, sleep, after_sleep, foreign, memory, loading, unloading and checking, plus row 11 for restart_recovery and <check>_failed. Today only rows 1, 10, 11, 12, 17 and 20 can show. Row 14 should then carry admission's message and detail: chip.py:285-291 has only the start sentence and rounds the shortfall half up (e2e-slice-status 2, routes-admin; owner review). | M1 shell |
| s18#3 | Mirror reduced motion (the OS prefers-reduced-motion or the setting) onto <html data-motion="reduce"\|"full"> from the app shell at start-up. Today state/ui.ts:27-33 applyMotion removes the attribute instead of setting "full", and nothing reads the OS preference. Also register reduce_motion (bool, default false) in settings.py (skel-ui-state, ui-tokens, ui-settings). | M1 shell |
| s18#4 | The engine should report paths, schema_version, weights_missing and the lease directory in the state and engine views. Also add Settings › About's "Third-party notices" Modal with the bundled THIRD_PARTY_NOTICES text (ui-settings). | M1 shell |
| s18#5 | BoothPreview.statusOf (BoothPreview.tsx:36-50) should map §12.6.2's states: dispatched → Performing (Checking for a check item), quarantined → Failed with its reason. The gallery's fixture work items (running, checking; gallery/fixtures.ts:280-290) should change to match (ui-booth). | M1a |
| s18#6 | ui/mock/shoot.ts: after Perform, wait for [data-take-id]:not([data-take-id=""]) instead of [data-take-card], [data-take-row] (shoot.ts:369); today that step times out. Record each absent §4.13 icon frame size as missing, and run make_icon.py --frames first (shoot.ts:456-463) (ui-shooter 2, 4). | M1 shell |
| s18#7 | ui/tests/chip.test.ts should run every kind in format_vectors.json; today it runs only about, eta and for. The UI's gb() (lib/chip.ts, which rounds with toFixed) and its {app} labels (no 24-character cut) must then match the engine (chip-engine 2, found while folding). | M1 shell |
| s18#8 | Review keys for M1c: rename KEY_MAP's review actions (lib/keyboard.ts:41-51) to PLAN §4.3's: J/K next/previous flag, X mark an issue at the playhead, C circle, A A/B, P pickup (ui-keyboard 1). | M1c |
| s18#9 | Kit tidy-ups: Button should import Progress's Spinner and drop its own copy (Button.tsx:60-61). Slider's reset button should use the reset icon (Slider.tsx:50). ChipDot's vp-chip-pulse keyframes should move into index.css's component layer (ChipPopover.tsx:39-50). Drop the undefined vp-btn class (LoadFailed.tsx:18, MessageLog.tsx:26) and the unused useUi.logOpen (kit-buttons-fields 2, kit-choices-overlays, ui-chip 4, skel-ui-state, ui-shell). | M1 shell |
| s18#10 | Gallery: section 04 should show the chip's real dot instead of the g-dot demo (Gallery.tsx:48-53). The spend Meter needs a unit or format prop, because Meter always writes GB, and §18.8.6's fills (ink-2, amber from 80%, fail at 100%; never teal). Mounting BoothPreview installs its global shortcuts on the gallery page (ui-gallery, ui-gallery-shell). | M1 shell |
| s18#11 | make_icon.py --frames writes and reports voxpop-256.png twice (make_icon.py:428-431). Add '*.svg text eol=lf' to .gitattributes (icon-mark). | M1 shell |
| s18#12 | The chip popover's Last incident block shows the time and the incident's id, not the engine and kind (ChipPopover.tsx:274-296; IncidentView has engine_key and summary) (ui-chip 3, found while folding). | M1 shell |
| s18#13 | Noticed (no erratum): the e2e suites don't check that the fonts load, Esc and focus return, that typing never triggers Space or J/K, data-motion, one primary button per screen, or the host_hung and gpu_wedged chips (§18.4 Tests, §18.12). | M1 shell |
| s18#14 | Noticed (no erratum): ui/mock/server.ts sends no chip at all, so the app under the mock always shows "Ready". §18.8.8 says the mock reads chip-fixtures.json. | M1 shell |
| s18#15 | Noticed (no erratum): gallery overlays (§18.11.1). Section 13 has only the buttons, section 16 only the laid-out panels, and section 20's Details opens only from its button, so the pack shows no Modal, ConfirmDialog, popover menu or Details panel. | M1 shell |
| s18#16 | Noticed (no erratum): shoot.ts runs VoxPop.exe --render-splash <out>\splash (shoot.ts:468-473), so the splash PNGs land in splash\ rather than <out> as §18.11.3 step 6 says. | M1 maintenance (launcher) |
| s18#17 | Noticed (no erratum): the stop_hung confirmation's title is "Stop {host_key}?" (ChipPopover.tsx:119), not the engine's display name (§18.8.5). | M1 shell |
| s18#18 | Noticed (no erratum): there is no openSettings(section). The popover's "GPU settings" calls setSettingsOpen(true) (ChipPopover.tsx:349), so the drawer opens at the top with Advanced closed (§18.8.6, §18.9.1). The drawer already shows the M1 "Not yet piloted" badge (SettingsDrawer.tsx:95), Health reads "Checking…" while a check runs, and "The checker runs on" lacks "set by the probe on {date}" (:258). | M1 shell |

#### §19, §20, the opening, PLAN §5.4 (8; `folded-meta.md`)

| # | Follow-up, with its evidence | Suggested home |
|---|---|---|
| meta#1 | admission: delete gpu.vram_check and VramCheck (engine/voxpop_engine/gpu.py:696-731) and their test (tests/test_gpu.py:428-432). Nothing calls them, and admission.py is §10.7's one implementation. | M1 maintenance |
| meta#2 | ui-keyboard 1: rename M1c's Review actions in ui/src/lib/keyboard.ts:41-51 to PLAN §4.3's keys (nextFlag/prevFlag, markIssue, circle, abCompare, pickup). | M1c |
| meta#3 | backend-faster-whisper 14: fix the second import of `python -m voxpop_engine.nq_worker` in nq_worker.py, or move AsrAdapter to backends/__init__.py. Then drop the shim in faster_whisper.py:61-73 and add a real-mode subprocess test. | M1 maintenance |
| meta#4 | registry D6 / w1-decide 1a (named in §19.1's capabilities row): registry.DEFAULT_CAPABILITIES_DIR (registry.py:411) points at <repo>/capabilities/, but the measured manifest is in engine/voxpop_engine/capabilities/, so the engine never reads it. | M1 maintenance |
| meta#5 | code_sha256 (§8.15, §19's W note): it doesn't hash gpu.py, hostenv.py, config.py or credentials.py, which fake_device.py and server_shim.py import at module level. Nor does it hash config.py, lifecycle.py or envcheck.py, imported inside functions. List them, or leave them out on purpose. | M1 maintenance |
| meta#6 | ui-shell: mount SettingsDrawer in App.tsx in place of the placeholder drawer (App.tsx:75-77). As built it is mounted only in the gallery. | M1 shell |
| meta#7 | backends/faster_whisper.py:261 reads nvidia-smi with subprocess.run(..., timeout=10), which SIGKILLs on a timeout and breaks §3.3 (§20.1 question 4; found by fold:s2-s3). | M1 maintenance |
| meta#8 | A stray, untracked engine/~/.local/share/voxpop/engine.lock sits in the repo, left by tests_gpu/conftest.py not expanding '~' (w1-parity-smoke 6). | before the next GPU window (window tools) |

### 3.2 Found by the checkers (32)

| # | Follow-up, with its evidence | Suggested home |
|---|---|---|
| check:s13:open#2 | New code follow-up: the restart_recovery notice is published at start-up step 12, before any event loop has served a stream, so EventBus.publish drops it (events.py:152-154; __main__.py:484-486). Nothing reads engine.parts['recovery_report'], so only the queue's paused_reason shows restart_recovery. The daily_backup_failed notice is published just after VP_READY and probably reaches no stream either. | M1 maintenance |
| check:s13:open#3 | New code follow-up: if nq.record_check's apply transaction raises (nq.py:574-575), it leaves the placed word-rows file and its intent. The check item fails with internal_error, and only the next start-up's recovery removes the file and intent. §13.4.4's failure rule, which I kept as the contract, says they are deleted at once, as the take writer does in step 7. This and the folder's follow-up 8 (a database error while registering the take intent leaves the .part) are the two places the code breaks that rule. | M1 maintenance (NQ and parity) |
| check:s13:open#4 | New code follow-up (minor): after a name clash in take-writer step 6, _cleanup deletes the file that already held the name (takes.py:173-174, 180-181, 365-371). That breaks §13.4.1's never-overwrite rule. Fresh 64-bit take ids make it unreachable, but the writer should delete only what it placed. | M1 maintenance |
| check:s12:open#2 | New code follow-up: every recipe's `params` includes `seed`. takes._recipe takes the host's params_resolved, which §8.6 fills with the seed (takes.py:309-311). §12.5.2 says params never hold the seed, and PLAN §5.2 item 1 says recipes are shared, but the M0 fixture has 4 takes and 4 recipes, each with its own seed in params. Fix: drop the seed (and any fault) from params in the take writer. | M1 maintenance (database; with M1's first migration) |
| check:s12:open#3 | New code follow-up: §12.2 says {backups} in the open-sequence messages is a Windows path. The engine never passes backups_display, so the WSL path is shown (db.py:108, __main__.py:460-461). | M1 maintenance (database; with M1's first migration) |
| check:s15-s16:open#2 | New code follow-up 11: nothing produces the not_run reason `unreadable`. The engine should check the take file before dispatching the check and record `unreadable` (nq-gate 6). | M1 maintenance (NQ and parity) |
| check:s6-s7:cross_section#1 | New code follow-up: long-wait notices — 10.10.4, 10.11 — check_wait runs only on the lease wait's 'waiting' and 'holder' events (wiring.py:457-462). Those come at the wait's start and when the holder changes (lease.py:1480-1499), so behind one holder no lease_wait_long notice or alert comes. Add a test of a long wait behind one holder. | M1 maintenance |
| check:s8:open#1 | Code follow-up found by the check: arbiter._oom_step should send the retry as self._retry_id(r.id), as the voice retry does, and test_arbiter.py:1066 must be updated. followups-open.md:169 lists this as closed, but it isn't. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| check:s8:open#2 | Code follow-up: code_sha256 coverage. Either add gpu.py, hostenv.py, config.py, credentials.py, lifecycle.py and envcheck.py to WORKER_MODULES and §8.15, or exclude them on purpose. This widens the folder's server_shim row. | M1 maintenance |
| check:s5:open#1 | New code follow-up A (low risk): some code cuts text before redacting it, against §5.4.4 item 2. tools/gpu_window.py log_tail (:5049-5053, text[-600:] then redact_text) and cuda_marker (:5056-5063, [:300] then redact_text) do this, and so does the incident note's text_excerpt, cut to 80 characters (incidents.py:248-254, evidence.py:1568-1569) before _save redacts the record (:1719). The fix is to redact first. | before the next GPU window (window tools) |
| check:s5:open#2 | New code follow-up B (M2 keystore unit): credentials.key_file_state accepts {"schema": true} and {"schema": 1.0} as ok, because it tests data.get('schema') != 1 (credentials.py:76). It should require an integer. | M2 (paid guard and keys) |
| check:s18:open#2 | New code follow-up: the Booth should count against the safe call length the engine enforces. ui/mock/data.ts:51 and gallery/fixtures.ts:125 give chatterbox-en a max_chars of 350, which differs from the real engine. | M1a |
| check:s18:open#3 | New code follow-up: chip_view should pass the snapshot's time as now_at. Row 12's since_at should be when VoxPop began waiting (the lane's since), not the holder's since. | M1 shell |
| check:s18:open#4 | New code follow-up: row 12's {app} is the holder note's raw app value (routes/state.py:66, views.py:401), not §10.8.5's label, which the lane's own message uses (arbiter.holder_label, arbiter.py:793-808). | M1 shell |
| check:s4:open#5 | Two new code follow-ups for followups-open.md: (13) use sentence case for the live splash status lines and hint, as §18.5.4 and --render-splash do; (14) keep keep-awake on during Restart engine's drain. The folder's 12 code follow-ups also stand, notably engine-shutdown 2 (stdin EOF never shortens a drain) and the 503 on the hung-choice route while stopping, which together mean a hung host during a quit can never be resolved from the launcher. | M1 maintenance (launcher) |
| check:s9:open#1 | Code follow-up 5 corrected: the engine doesn't fall back to 1.0 on an invalid VOXPOP_FAKE_TIME_SCALE; it fails to start through evidence_for's unguarded read, with a generic message. Fix: refuse it explicitly with a message naming the variable, and drop the fallbacks that never take effect (wiring.py:603-607, host_pool.py:438-442, worker_client.py:133-139). | M1 maintenance (tests) |
| check:s9:open#2 | Code follow-up 6 extended: the engine never calls netguard.install_from_env(); only protocol.start_host and the hosts' self-checks do (protocol.py:2512-2513, gpu_worker.py:1029-1030, nq_worker.py:988-989). §9.7.1 says the engine honours VOXPOP_NETGUARD=1 first thing, so §9.7.1 stays. | M1 maintenance (tests) |
| check:s9:open#3 | New code follow-up 16 (it replaces the folder's 'Observed' note): the vp_root fixture keeps a failed test's root but prints nothing (conftest.py:228-237). §9.8.3 ('prints the path') stays; print the path. | M1 maintenance (tests) |
| check:s9:open#4 | New code follow-up 17: LiveEngine never removes its /tmp/vp-live-<8 hex>/ root (live_engine.py:83, 231-232). Only test_startup.py and test_fault_isolation_guards.py remove theirs, so test_slice.py, test_worker_orphans.py, test_fault_engine_killed.py and others leave roots in /tmp. §9.8.3 ('Temporary roots are removed after a run') stays. | M1 maintenance (tests) |
| check:s10-s11:open#1 | New code follow-up: start-up check 4 at a host's spawn (host_pool.py:1005 open_ofd) is caught by the arbiter as a failed ensure_ready. The request ends host_unavailable (arbiter.py:1609-1624), with no lease_problem pause and no replaced-file notice. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| check:s10-s11:open#2 | New code follow-up: after a failed start-up lease check and the owner's resume, every spawn fails host_unavailable, because no lease identity was fixed (lease.py:940-945). This extends the 're-run the checks on resume' gap. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| check:s10-s11:open#3 | New code follow-up: the arbiter's lifecycle `load` names no `evict` (arbiter.py:1651-1660), while admission counts the host's idle models as evictable_mb (wiring.py:387-392). A load admitted only by counting them gets no room made. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| check:s10-s11:open#4 | New code follow-up: context_mb is never measured; admission.host_vram_mb is always called without it (host_pool.py:524-536). | M1 maintenance (GPU safety, before M1b's unattended renders) |
| check:s10-s11:open#5 | New code follow-up: a not_measurable Windows admission check reaches only the lease log line, not the GPU status that §10.7.3 names. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| check:s10-s11:open#6 | New code follow-up: the holder note never says guard_check while the guard runs (arbiter.py:1705-1707, 1844-1858). | M1 maintenance (GPU safety, before M1b's unattended renders) |
| check:s10-s11:open#7 | New code follow-up: POST /api/v1/gpu/guard/check runs the guard without the lease, with voxpop_mb 0 and outside the arbiter, so the answer's guard status doesn't change (routes/gpu.py:132-139). | M1 maintenance (GPU safety, before M1b's unattended renders) |
| check:s10-s11:open#8 | New code follow-up: the incident note's `lease` comes from arbiter.lease_status() without a /proc reading (host_pool.py:1953). One fix with the existing arbiter-lane lease-object follow-up. | M1 maintenance (GPU safety, before M1b's unattended renders) |
| check:s0-s1:open#2 | New code follow-up: ui/e2e/harness.ts (lines 31, 36, 122, 124, 203, 295, 308, 514) and engine/tests/scenarios/test_fault_cuda_incident.py:233 hold Windows-1252 § bytes (0xA7), against §1.8.8's 'Text files are UTF-8'. ui-shell fixed five other files; nothing checks UTF-8 today. | M1 maintenance (tests) |
| check:s0-s1:open#3 | New code follow-up: engine/tests/helpers/roots.py:16-23 should list the real model cache (<pw_dir>/.local/share/voxpop/models, resolved). It is a link to E:\AI Models, so a test path into it isn't caught. The engine's fake mode already refuses it (config.py:255-256). | M1 maintenance |
| check:s17:open#1 | New code follow-up (the VoxCPM2 spike script, M4): tools/spike/spike_voxcpm2.py:42-43 lists 'cuda out of memory' in CUDA_FATAL, so error_kind (:110-114) reports an out-of-memory error as cuda_fatal and classify_end makes it a cuda_error device incident. §8.12.3 and §17.5 say an out-of-memory error isn't one. spike_zonos3.py already leaves such lines out, and window 2's VoxCPM2 spike never hit the case. | M4 (engine spikes and their adapters) |
| check:s14:corrected#17 | §14.4 torch/cuda_arch row (found while checking) — Added an as-built note: voxcpm2's lock has torch but a null cuda_arch, so its check never looks for sm_120. New code follow-up. | M1 maintenance (environments) |
| check:s14:corrected#28 | §14.9 download-models.sh bullet (an unrecorded first-run edit) — The script itself exports only PATH and VOXPOP_HOME. download_models.py sets the HF caches and clears the offline variables (download_models.py:35-51), and ignores VOXPOP_MODELS: new code follow-up. | M1 maintenance (environments) |

### 3.3 Found or sharpened by the reviews (21)

| Finding | Follow-up, with its evidence | SPEC section | Also in | Suggested home |
|---|---|---|---|---|
| S1, B2 | Queue the paid take's mirror item with paid = 0 and the background priority (1): states.py:275-277 gives it paid = 1, and _queue_item (states.py:217-227) copies the generate item's priority (interactive 3 for a Booth line), so an interrupted copy would be held as check_before_resend (recovery.py:245-255). | §12.7 item 3 | s13 ledger (db-states 6); check:s13 | M1b (before the io runner) |
| S3 | Serve EngineView.models[].safe_chars (registry.capability_facts' safe_chars, else null; envs.py:224-228), then have the Booth count against it instead of max_chars (BoothPreview.tsx:182-183); the mock and gallery fixtures give chatterbox-en max_chars 350 (ui/mock/data.ts:51, gallery/fixtures.ts:125). | §6.8, §18.6.6 | s6-s7#8; check:s18:open#2 | M1a |
| S4 | List the built-in voice {"key": "default", "label": "Built-in voice"} for every engine whose default model declares default_voice true, real ones included (envs.py:229 lists it only in fake mode), so the Booth can perform with real hosts. Owner decision pending: §20.1 question 18. | §6.8, §18.6.6 | — | M1a (or M1 maintenance, if the owner wants it in the M0 Booth) |
| S7 | Expand ~ in tests_gpu/conftest.py:64-66 real_app_home() (Path(...).expanduser()); without VOXPOP_HOME the T2 gate locks engine/~/.local/share/voxpop/engine.lock and can't see a running engine. Remove that committed stray file (git rm). | §9.7.3 item 4, §1.8.9 | s9#8; s2-s3#9 | before the next GPU window; the git rm is the owner's |
| S8, B15 | Publish recovery's restart_recovery notice (recovery.py:70-86) and the daily backup's daily_backup_failed notice (__main__.py:552-554) through NoticeBoard.notice (evidence.py:1396-1404), so they carry ref, alert_key and at. | §7.3, §13.5.2 step 7 | s6-s7#7 (delivery before VP_READY); check:s13:open#2 | M1 maintenance |
| S24, B6 | Feed every M0 chip row: routes/state.py:72-77 and routes/admin.py:146-152 fill only rows 1, 10, 11, 12 (not in the tooltip) and 17; rows 2-8, 13-16 and 18's ChipInputs (chip.py:121-163) are never filled. Row 11 fires only for 'restart' (routes/state.py:75-76, admin.py:150-151), not restart_recovery or <check>_failed. | §18.8.1, §18.8.3 | s18#2; s6-s7#15; §20.3 e2e-slice-status | M1 shell (the engine's chip inputs) |
| S25 | Raise lease_wait_long as an alert only for a non-interactive request (evidence.py:1147-1174 raises it for any request whose check comes at 15 min or later), and raise the oom pause's gpu_paused as an alert (arbiter.py:2126-2127; admission.py:770-777 builds it without an alert_key). | §7.7, §10.10.4, §10.7.5 | s10-s11#34, #35; check:s10-s11 cross-section 6 | M1 maintenance (GPU safety) |
| S26 | Run POST /api/v1/gpu/guard/check through the arbiter under the lease (routes/gpu.py:132-139 runs a requested guard without the lease, with voxpop_mb 0, outside the arbiter), so the GpuStatus it returns carries the verdict. | §6.11, §10.8.1 | check:s10-s11:open#7 | M1 maintenance (GPU safety) |
| S29 | Leave the default fake lease directory <app home>/tmp/fake-gpu-lease/ in place in start-up recovery's tmp/ sweep (recovery.py:323-334), so a leftover fake host's lock still keeps a new fake engine out. | §13.5.2 step 5, §10.2.1 | s4 ledger (open item) | M1 maintenance |
| B4 | Make dbcheck's ids_times skip perf_stats.voice_id's '' sentinel (dbcheck.py:23), then drop the filter in test_db_upgrade.py:29-34; build tools/db_upgrade_check.py (§12.10.2) and a Settings trigger for the consistency checks. | §12.10.1, §12.10.2 | s12 ledger (dbcheck, fixture-db 1) | M1 exit (the tool); M1 shell (the trigger) |
| B5 | Make and wire a DiskMonitor (disk.py:102): pass it to the take writer (scheduler.py:708-709, wiring.py:722-723) and call DiskStatus.admits at admission, so readings, the low notice, disk_low waits and the floor wait happen. | §13.1, §13.10, §13.5.1 step 4 | s13 ledger (code follow-up 1) | M1b (before renders) |
| B7 | Build StateView.work as routes/admin._work does (routes/admin.py:191-199), with the queue's pause and the GPU lane; routes/state.py:86 calls views.work_summary(engine.db) alone, so /state and every hello read unpaused. | §6.7 | s6-s7#6 | M1 maintenance |
| B8 | Publish the incident event (no publisher in engine/voxpop_engine/); send a take event when the audio route marks a take missing (routes/booth.py:195-200); send work_item only on a status change (wiring.py:405-413, scheduler.py:290-301); supply admin_eta so AdminStatus.work.eta_s isn't always null (routes/admin.py:142, wiring.py:239-247). | §7.3, §6.6 | check:s6-s7:open#5 (incident) | M1 maintenance (the incident event with the shell that listens) |
| B11 | Give the CPU NQ worker an idle exit like §10.6.1's: HostPool.cpu_nq (host_pool.py:838-844) is outside the hosts the idle unload walks (:1603-1615, :1653), so it holds the judge's RAM until quit (:903-908). | §16.1 | — | M1 maintenance (before M1b's long renders) |
| B13 | At the database open, record created_version, last_open (with the SQLite version, also logged) and, at a clean close, last_clean_shutdown_at; make the Booth at the open, not the first Perform (records.ensure_booth, scheduler.py:782); record config.VERSION in migrations.app_version (db.APP_VERSION '0.0.0', db.py:26). | §12.2, §12.5.1, §12.8, §12.9.1 | s0-s1#6, s8#14, s12#9 (app_version) | M1 maintenance (with M1's first migration) |
| B14, S5, S6 | Pass §10's version record to the take writer (scheduler.py:878-887), copy the adapter's patch_set and adapter_version into ready (gpu_worker.py:719-737), and the adapter's engine block into done (gpu_worker.py:615-655, protocol DONE_FIELDS). | §12.5.2, §8.5, §8.9.3 | s12#1, #2; s8#1, #2; s17#8 | M1 maintenance (before M1b's renders record recipes) |
| B16 | Pass the GPU lane's queued count and eta_s to views.gpu_status_view (routes/gpu.py:77-81), so GpuStatus.lane matches WorkSummary's GPU lane. | §6.16 | s6-s7#5 (GpuStatus wiring) | M1 shell (chip popover) |
| B18 | Refuse paid_mode_* = live in fake and dev mode (409 refused_in_mode) and without a credential (409 key_missing); settings.py:116-122, :174-208 accept it in every mode. | §5.5.2, §5.6 test 10 | s5#3; s6-s7#19 | M2 (paid guard) |
| B19 | Compute engine_code_sha256() during §4.5's start-up (worker_client.py:94-101; today first used at :980, the first host's ready check). | §8.5 | s4#2; s8#8 | M1 maintenance |
| B20 | Set last_user_action_at on every state-changing app-session request (§6.2's new row) and pass it to host_pool.wire_gpu (wiring.py:707-718). | §6.2, §10.9.4 | s6-s7#13; s10-s11#20 | M1 maintenance (GPU safety) |
| B21 | Keep the hung-choice route answering and the event streams open until §4.6 step 5 (app.py:246-249 answers 503; app.py:439 ends the streams at once), and test both. | §6.2, §6.17 test 6 | s6-s7#1, #2; s4#3 | M1 maintenance |

In all: 219 ledger entries, 32 from the checkers and 21 from the reviews.

## 4. Loose ends

- **Batches:** all 8 classified; no batch returned `[]`. `ui-icons.md` has no items ("None.").
- **The meta group's check** ran on the resumed run (26 verified, 16 corrected); the 3 items it left open are in
  the Check section of `folded-meta.md`. (Corrected 2026-12-23 20:20: this summary first said it never ran, because
  it read a snapshot taken before that check finished.)
- **Workflow 3** (M1's sections) was written against `spec-work/` while the fold finished. Its Integrate step starts
  once this file and `spec-work/STALE.txt` exist; it should take `docs/SPEC.md` as v1.1, since the reviews' fixes are
  only there.
- **The committed stray lock** `engine/~/.local/share/voxpop/engine.lock` (S7) needs a `git rm`, which is the owner's
  to commit.
- Nothing was committed, and no code, errata, done file, ChapterStream, LyreBird or WSL file was changed.
