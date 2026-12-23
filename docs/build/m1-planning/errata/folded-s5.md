# Fold ledger: SPEC §5 (spec-work/05.md)

Started 2026-12-22. One row per item given to this fold (46). "Where" names the §5 subsection changed.
Parts of items that fall outside §5 are listed under **Cross-section** at the end for the owning fold.
Code was read for every row; line numbers are as of 2026-12-22.

Status: DONE (see the end of this file).

Re-checked 2026-12-23. The first run wrote this ledger and every §5 edit, but was cut off before
it returned its result, so fold-results.json has no `fold:s5` entry. The re-run read spec-work/05.md
against this ledger (`git diff`): every applied and partly row is on disk. It checked the code
behind each changed rule again (auth.py, app.py, credentials.py, __main__.py, hostenv.py,
worker_client.py, server_shim.py, paid/guard.py, evidence.py, protocol.py, tools/gpu_window.py,
launcher/VoxPop.cs), and made three precision edits, noted in their rows: the server-shim 2
WARNING wording, the `VOXPOP_LEASE_FD` wording and the `gpu_window.py` line range. It also added
observations 4 and 5 and the status of each cross-section note.

| Errata file and item | Kind | Result | Where | Note |
|---|---|---|---|---|
| auth-requests.md: `Sec-Fetch-Site` trimmed and lower-cased | spec_gap | applied | §5.2 check 3 | `auth.py:130-132` (`value.strip().lower() in FETCH_SITE_OK`; an empty value fails). §5.6 test 1 left as built: `test_auth_requests.py:96-110` has no mixed-case, padded or empty case (a possible test addition, not a spec change). |
| auth-requests.md: §5.2 refusal logging | spec_change | applied | §5.2 refusal-logging bullet | `auth.py:204-225`: the window runs from the line logged; the suppressed count is logged just before the next refusal for that (check, path) after the window; past 256 tracked pairs the table is cleared and the counts dropped (`:218-220`). Check names added from `auth.py:263-289` (`host`, `origin`, `sec-fetch-site`, `credential`). Checked by `test_auth_requests.py:207-230`. |
| app-core.md: §6.2 shutting down | spec_change (secondary) | partly | §5.2 opening paragraph | §5's part: the auth refusals come before the shutdown 503 (`AuthMiddleware` added last, so outermost, `app.py:508-510`; the 503 is `RequestRulesMiddleware`'s, `app.py:246-249`). §6.2's row is already folded in 06.md:51 ("after 5.2's auth checks"). |
| auth-requests.md: §5.2 dev mode keeps checks 1-3 and the headers | already_in_spec | no change | §5.2, §5.3.5 | Checked: `auth.py:263-274` returns before check 4 only when `disabled`; `send_secured` (`:247-255`) sets the headers in every mode. |
| auth-requests.md: headers: the middleware replaces route copies and strips `Access-Control-*` and `Server` | code_followup | code follow-up | §5.2 (unchanged) | The middleware half holds (`auth.py:247-255`), and §5.2's "every response carries" already implies the replacement. Still open: `uvicorn.Config(...)` at `__main__.py:813-814` sets neither `server_header=False` (so uvicorn adds `server: uvicorn` past the middleware, against §5.2) nor `ws="none"` (§6.2). `ws` is off in practice only because `control` installs no WebSocket library (`setup/envs/control/requirements.lock.txt` has `uvicorn` but neither `websockets` nor `wsproto`); a `websocket` scope would pass `AuthMiddleware` unchecked (`auth.py:243-245`). §6.2's Transport row already notes the follow-up (06.md:40). |
| launcher-start.md: nonce format | spec_change (secondary) | partly | §5.3.1 (hex sentence; Nonce row) | §5's part: the launcher's nonces are `Secrets.NewToken(16)`, 16 random bytes as 32 lowercase hex characters (`VoxPop.cs:4515`, `:5308`, `:589-600`), within 22–128; the hex sentence now names VoxPop's launcher, not LyreBird's. §4.9's nonce row (base64url, 22 characters) is cross-section. |
| auth-sessions.md: §5.3.1 redactor | spec_gap | applied | §5.3.1, redactor bullet | `auth.py:100-104` (secret and launch token), `:153-165` (a nonce on registering; the oldest unregistered when a 17th arrives), `:167-185` (spent nonce unregistered, session registered, the 65th's oldest unregistered), `:193-196` (expired nonces). |
| launcher-start.md: §4.8 step 7 vs §5.3.2/§6, the health token | spec_change (secondary) | partly | §5.3.2, "The launcher's check" bullet | §5's part: the probe is made by a client without the secret, and the client with `X-VP-Launcher` is built only after the check passes (`VoxPop.cs:2993`, `:3009`). Not folded here: "a `health_token` equal to `VP_READY`'s is also accepted" (`VoxPop.cs:2166-2171`). The engine's `/api/health` never returns `health_token` (`app.py:512-518`), so that branch can't pass, and dropping it is the code follow-up below (§5.3.2: `VP_READY` carries no token). The §4.7, §4.8, §4.9 and §4.12 parts are cross-section; see the note there. |
| auth-sessions.md: VP_READY's `health_token` vs `launch_token` (code) | code_followup | code follow-up | §5.3.2 (unchanged) | Still open: `__main__.py:504-508` mints a 43-character token, registers it with the redactor and passes it to `build_engine`; `ready_payload` puts it in `VP_READY` (`__main__.py:538`, emitted at `:824`). `/api/health` already serves only `launch_token` (`app.py:512-518`). The launcher accepts either (`VoxPop.cs:2166-2171`). Drop `health_token` from `VP_READY`, `engine.parts` and the launcher; §5.3.2 and §5.6 test 4 ("never on stdout") stay. |
| engine-startup.md 2: §4.7 `health_token` vs §5.3.2 `launch_token` | code_followup (secondary) | code follow-up | §5.3.2 (unchanged) | Same follow-up as the row above. The §4.7 `health_token` row, §4.9's health read and the main-cli test that asserts `health_token` (engine-startup's reason for keeping it) go with it. |
| auth-sessions.md: §5.3.4 Authorization header refused with 401 | spec_gap | applied | §5.3.4 table (Public and App rows), Authorization bullet; §5.6 test 2 | `auth.py:74-75` (`is_api_path`: `/api` and `/api/…`), `:273-278` (dev mode returns first; then any API path with `Authorization` is 401, before the launcher and cookie checks), `:279-289` (every other non-public API path is Admin or App class). `test_auth_sessions.py:137-143` checks public routes and the launcher header too. |
| auth-sessions.md: §5.3.3/§5.3.4 vs the code left by auth-requests | already_in_spec | no change | §5.3.1, §5.3.3, §5.3.4 | Checked `auth.py:43-56` (`/api/v1/session` public, `ADMIN_PREFIX` `/api/v1/admin/`, `_SECRET_RE` `{43,128}`, `_NONCE_RE` `{22,128}`) and `routes/admin.py:228` (`POST /api/v1/admin/nonces`). §4.9's `nonce` (singular) route name is cross-section. |
| skel-launcher.md 4: `X-LB-Launcher` became `X-VP-Launcher` | already_in_spec | no change | §5.3.2, §5.3.4 | Checked `auth.py:44`, `redact.py:25`; the launcher sends `X-VP-Launcher` (`VoxPop.cs` `EngineApi`). |
| main-cli.md: §4.1/§5.3.5 `--dev-no-auth` needs an explicit dev port | already_in_spec (secondary) | applied (wording) | §5.3.5, second bullet | The classifier is right that §5.3.5 already refuses 8680 and every `--ports` value (both are outside 8690–8694). Made it explicit, and added the `--fake` requirement §4.1 already decides, so §5.3.5 lists every condition `parse_args` checks (`__main__.py:158-166`: `--launcher-stdin`, `--bind-wsl-ip`, no `--fake`, `--ports` or a port outside `DEV_PORTS`). |
| ui-mock.md 3: `--auth` sign-in, any nonce, cookie `vp_mock_session` | spec_gap (secondary) | no change in §5 | — | `ui/mock/server.ts:43`, `:399-404`. This is the mock's contract (§9.13, §18.11.3), not the engine's: §5.3.3's cookie and nonce rules are the engine's and are unchanged. The §9.13 row is cross-section. |
| redact-logging.md 3: key-file state check order | spec_gap | applied | §5.4.1 (state table `insecure`, `unreadable`, `disabled` rows; order paragraph under it) | `credentials.py:51-78`: `disabled` returns before any file-system call (`test_credentials.py:39-42` and `test_auth_sessions.py:323-337` trap every access); `missing` on `FileNotFoundError` from `lstat`; `insecure` for the file (`:67`), then the folder (`:69`), each `mode & 0o077` or `st_uid != geteuid()`, so any group or other bit counts, not only read, and a symbolic link (mode 0777 under `lstat`) is `insecure`; `unreadable` for an `OSError` or `ValueError` while reading UTF-8 JSON (`:72-75`), then a non-object or `schema != 1` (`:76-77`). Added that M0 builds the check and nothing calls it yet (grep: only tests). |
| redact-logging.md 2: removed credential names are sorted | spec_gap | applied | §5.4.2 Environment bullet | `credentials.py:36` (`sorted`), `:40-41` (joined with ", "). |
| engine-startup.md 8: §4.5 step 2 logging order | spec_gap (secondary) | partly | §5.4.2 Environment bullet | §5's part: the WARNING is held until `engine.log` is open (`__main__.py:411-416` disables the logger during the scrub; `:428-433` logs it after `configure_logging(paths.log_dir)` and `install_log_redaction()`). §4.5 step 4's sentence is cross-section. |
| redact-logging.md 4: `__main__` not yet wired to the redactor and the scrub | superseded | no change | §5.4.2, §5.4.4 item 1 | Checked: wired since (`__main__.py:411-417` scrub and core dumps at step 2; `:428-430` `configure_logging` then `redact.install_log_redaction()`, `redact.py:90-97`). See observation 2 for the stderr lines before step 4. |
| main-cli.md: §4.5 step 2, remove credential variables | superseded (secondary) | no change | §5.4.2 | Checked: `__main__.py:411-417` calls `credentials.scrub_environment()` and `disable_core_dumps()` (`credentials.py:33-48`). |
| redact-logging.md 1: log-line instant format | already_in_spec (secondary) | no change | §5.4.4 item 1 | Checked: `redact.py:76-84` gives `YYYY-MM-DDTHH:MM:SS.mmmZ` in UTC, which is §1.3's instant; §5.4.4 item 1 cites §1.8.8, which cites §1.3. |
| incident-notes.md: §10.10.6 everything in a note is redacted | spec_gap (secondary, owner review) | partly | §5.4.4 item 2 (owner-review marker, shared with evidence-trail) | §5's part: item 2's "incident notes" now says every file of a note (every string in `incident.json`, the Windows events' messages), and the general rule that a string is redacted before it is cut. Code: `evidence.py:1313-1322` (`_redact_obj`), `:1304-1310` (`_plain`: redact, then cut), `protocol.py:210-227` (`clean_message`), `app.py:138-145` (`error_response`). §10.10.6's sentence is cross-section. |
| evidence-trail.md: §10.10.3 messages cut at 4,000 characters | spec_gap (secondary, owner review) | partly | §5.4.4 item 2 (same marker) | §5's part: the Windows events' messages are redacted before the cut (`evidence.py:1004-1012`; `WINDOWS_EVENT_MESSAGE_MAX` 4000 at `:98`). The 4,000-character cut and its "…" are §10.10.3's (cross-section). |
| window-baseline-kit.md 7: through §5's redaction filter | spec_gap (secondary, owner review) | partly | §5.4.4, new item 5 (owner-review marker, shared with machine-baseline) | §5's part: what the GPU window tools redact (`tools/gpu_window.py:2311-2338`; the re-check widened the cited range from `:2333` to take in the exit-code reason at `:2338`), and that they register credential variables' values as live secrets and keep them out of every probe's environment (`:2560-2574`, `real_shell`; it also sets `interop.set_tool_env`). The §17.2 sentence is cross-section. |
| machine-baseline.md 3: §17.2 raw output and the owner's privacy | spec_gap (secondary, owner review) | partly | §5.4.4 item 5 (same marker) | §5's part: redaction is for secrets only, so non-secret identifiers (GPU UUID and serial, user name in paths, process paths and names) are kept raw, and the owner may trim them before sharing. The §17.2 sentence is cross-section; the owner's trim step is still open (followups-open.md:144). |
| app-core.md: §1.5/§5.4.4 item 4, library exceptions | already_in_spec | no change | §5.4.4 items 3-4 | Checked: only `ApiError`, `RequestValidationError` and Starlette HTTP errors map to codes (`app.py:157-175`); anything else is `InternalErrorMiddleware`'s 500 with a ref (`app.py:178-203`, `redact.py:100-108`). Validation messages are "path: rule" (`app.py:147-154`), redacted by `error_response`. |
| hostenv.md: §5.4.5 `<env>/bin` | spec_change | applied | §5.4.5 `PATH` row | `hostenv.py:107` (`{paths.installs}/envs/{env}/bin`); `Paths.installs` is the install home, else the app home (`config.py:156-157`; §3.6). §14.8's first sentence and its `LD_LIBRARY_PATH` row (`hostenv.py:85-86`) are cross-section. |
| hostenv.md: §3.4/§5.4.5 tools' environment | spec_gap | applied | §5.4.5 Tools paragraph | `hostenv.py:124-134` (`tool_env`: the engine's environment, `cache_vars(paths, None)`, the identity marks; `EnvNotAllowed` on a credential name), reached through `helpers.tool_environment` (`helpers.py:104-106`). Also named §3.4's identity marks, which §3.4's table already requires for tools. Interop tools don't get it yet: see helpers-nokill below. |
| hostenv.md: hosts' per-environment cache folders | spec_gap | applied | §5.4.5 `HOME` row | `hostenv.py:102-104`: `mkdir(parents=True, exist_ok=True)` then `chmod 0o700` at every build; no other folder is made. |
| hostenv.md: §5.4.5/§14.8 torch hosts and host keys | spec_gap (secondary) | partly | §5.4.5 intro (the host key defaults to `<env>`); Per-environment settings row | `hostenv.py:22` (`NON_TORCH_HOSTS = {"nq"}`), `:76-78`, `:99`. §8.2's table (already folded, 08.md:90) cites §5.4.5 for "every host but `nq`", which now holds. §14.8's Hosts column is cross-section. |
| worker-client.md: §8.12.2 `env_not_allowed` | spec_gap (secondary, owner review) | partly | §5.4.5 refusal paragraph (owner-review marker) | `worker_client.py:868-870` (fatal `WorkerError`, `details.names`), `hostenv.py:25-32` (names sorted). §8.12.2's row is already folded (08.md:1035). |
| worker-client.md: §8.2/§5.4.5 how the environment is built | already_in_spec (owner review) | no change | §5.4.5 | Checked `worker_client.py:855-879`, `hostenv.py:90-121`: `extra` carries the lock's `host_env` (real mode), `VOXPOP_MODELS` and, with a lease, `VOXPOP_LEASE_FD`. §8.2 lists them (folded); §5.4.5's "those §8–§10 set" covers them. The two decisions in it that are new (the environment name, the lease fd and fake variables) carry their markers through the next two rows. |
| worker-client.md: §8.2 the environment name (fake: `control`) | spec_gap (owner review) | applied | §5.4.5 intro; owner-review bullet under the table | `worker_client.py:74` (`FAKE_ENV`), `:376`, `:868`, `:822`. Worded as §8.2's fold has it (08.md:79-82). |
| worker-client.md: §5.4.5 `VOXPOP_LEASE_FD` removed for a process with no lease | spec_change (owner review) | applied | §5.4.5 `VOXPOP_*` row; owner-review bullet under the table | `worker_client.py:874-878` (lease fd popped when there is none; `VOXPOP_FAKE_*` dropped in real mode), after `hostenv.py:114` copied every `VOXPOP_*`. Re-check: the row said the variable is "removed for every other process". It now says "a process given no lease fd gets none", because the code keys on the lease (`_lease_fd()` is None when `self.lease` is None, `:830-836`), not on the kind of process. |
| server-shim.md 1: §8.14 step 5, where the server's environment values come from | spec_gap (secondary) | partly | §5.4.5 intro (the shim builds a server's environment the same way, §8.14 step 5); identity-marks row | `server_shim.py:223-261`. §8.14 step 5 is already folded (08.md:1222-1230). |
| server-shim.md 1 (gap): an engine with `--home` but no `VOXPOP_HOME` gives its servers the wrong `PATH` | code_followup (secondary) | code follow-up | — | Still open: `server_shim.py:223-230` falls back to the app home when `VOXPOP_HOME` isn't inherited, so such a server's `PATH` starts `<app home>/envs/<key>/bin`. Hosts aren't affected: the client computes `PATH` from `paths.installs` (`hostenv.py:107`). Follow-up (done/server-shim.md; followups-open.md:64): export the engine's install home (for example `VOXPOP_HOME`) to every host. |
| server-shim.md 2: credentials the supervisor passes | spec_gap (secondary) | partly | §5.4.5 refusal paragraph | `server_shim.py:264-266` (`credential_names`), `:305-307` (`EnvNotAllowed` → exit 1, no WARNING), `:308-311` (the WARNING, then the server starts). §8.14 step 5 is already folded. Re-check: the sentence said "any other credential variable … with one WARNING naming it". It now says that every credential variable in the supervisor's environment is left out and that one WARNING names them all, sorted (`credential_names` sorts; one `log` call). |
| helpers-nokill.md: §3.4 identity marks for interop tools | code_followup (secondary) | code follow-up | §5.4.5 Tools paragraph (unchanged contract) | Still open: `interop.py:35-42` keeps `_tool_env` at None (the engine's own environment) because nothing in the engine calls `interop.set_tool_env` (grep; only `tools/gpu_window.py:717` and `:2573` do). So `powershell.exe`, `nvidia-smi.exe` and `explorer.exe` through interop lack §3.4's marks and the tool cache variables. The GPU readings pass `helpers.tool_environment` themselves, in real mode only (`wiring.py:625`, `:652`). Fix: call `interop.set_tool_env(helpers.tool_environment(paths))` at start-up. |
| test-isolation.md: `PaidCallBlocked` vs `PaidCallRefused` | spec_change (secondary) | partly | §5.5.2 first bullet | §5's part: one class, `PaidCallRefused`, a `RuntimeError` with `code` `refused_in_mode` (`paid/guard.py:18-28`); §5.5.2 already used the name. §9.7.1's paid-guard and socket-guard bullets (`NetworkBlocked` is an `OSError`, `netguard.py:19`) are cross-section. |
| test-isolation.md: §5.5.2 the guard replaces each `GUARDED` constructor | spec_gap | applied | §5.5.2, The guard bullet | `paid/guard.py:9-14` (`GUARDED` lists all four classes already), `:45-69` (`install` patches `cls.__init__` of each importable class), `:72-82` (`uninstall` restores it, or deletes the patch when the class had no `__init__` of its own); stubs in `test_isolation.py:97-125` and `scenarios/test_fault_isolation_guards.py:188-206`. The engine itself never installs the guard: see the fault-fork row. |
| fault-fork-cpu-isolation.md: §5.6 test 10, `paid_mode_*` can't be set to `live` | code_followup | code follow-up | §5.5.2, §5.6 test 10 (unchanged) | Still open (followups-open.md §2, for the M2 paid-guard unit): `settings.py:122` validates `paid_mode_<provider>` as `mock` or `live` with no mode or key check, so §5.5.2's 409 `refused_in_mode` and `key_missing` aren't built; and no engine code calls `paid.guard.install()` (only `tests/conftest.py:199` and tests), so a `--fake` or `--dev-no-auth` engine doesn't raise on a paid constructor as §5.5.2 and §5.3.5 say. With no VoxPop adapters in M0, the built test covers the four `GUARDED` constructors and `guard.check` for all four providers (`scenarios/test_fault_isolation_guards.py:188-206`). |
| routes-booth.md: §6.9 `confirm` | spec_gap (secondary) | partly | §5.5.4, new bullet after Confirming | §5's part: only paid runs are confirmed, so a free engine's Booth line refuses `confirm` with 400 (`routes/booth.py:265-267`). §6.9's row is already folded (06.md:315). |
| db-settings.md: §6.7 `llm_stages` default | spec_change (secondary) | partly | §5.5.7 Router bullet | §5's part: `llm_stages` is `{}` by default and an unlisted stage uses the router's defaults (`settings.py:101-110`, `:125`); "model and effort" became "provider, model and effort", as the value holds. §6.7's row is already folded (06.md:235). |
| auth-requests.md: inherited `test_auth.py` imported `test_api` | superseded | no change | §5.6 | Checked: `tests/test_auth.py` holds `AuthManager` unit tests; `test_auth_requests.py` and `test_auth_sessions.py` cover §5.6 tests 1-6 over the middleware. |
| skel-engine-media-partial-notes.md: PARTIAL (`test_auth` collection error) | superseded (secondary) | no change | §5.6 | Checked: `voxpop_engine/config.py` and `tests/test_auth.py` exist and the suites pass (M0 complete); nothing in §5 depends on the partial state. |
| auth-sessions.md: §5.6 test 5, a planted key file stays unopened | already_in_spec | no change | §5.6 test 5 | Checked `test_auth_sessions.py:323-337` (file access trapped at `credentials.key_file_state`). M0's engine never opens the key file in any mode, so test 5 holds as written. "Paid constructors raise" in dev mode is tested on the guard itself (`test_auth_sessions.py:338-353`), not on a dev engine: part of the fault-fork follow-up above. |

**Totals.** 46 rows: 13 applied (one of them wording only: main-cli's already_in_spec dev-port row), 15 partly
(secondary items: only §5's part), 6 code follow-ups, 12 no change (11 already in spec or superseded, each checked
against the code, and ui-mock 3, which has no §5 part). No item was refused on its merits. The 12 no-change
rows go in the structured result's `rejected` list, each with its reason, because they changed nothing.

**Also aligned while folding** (not errata items; the code is the reference, and each was already required
elsewhere in SPEC or sits in a row being edited):
1. §5.2 check 2: `Origin` is compared ASCII case-insensitively, like `Host` (`auth.py:124-128`).
2. §5.4.5 table: `PYTHONDONTWRITEBYTECODE=1` (`hostenv.py:111`) and a row for §3.4's identity marks
   (`hostenv.py:56-59`, `:117`), both required by §3.4's table (03.md:84) and listed in §8.2's (08.md:86, :92).
3. §5.3.5: the `--fake` requirement that §4.1 decides (`__main__.py:163-164`), so §5.3.5 lists every condition.
4. The intro's "What M0 builds" now names 5.4.1's state check (built, not yet called), matching the new §5.4.1 note.
5. §5.5.2: `GUARDED` already lists the four SDK classes in M0 (`paid/guard.py:9-14`); "from M2" was dropped.

**Observations** (code; not errata items; no spec change; for the review step):
1. `VP_ERROR` messages are never passed through `redact_text` (`__main__.py:868`, `:877`; `format_line`,
   `:83-91`, doesn't redact), though §5.4.4 item 2 names `VP_ERROR`. The messages are VoxPop's own text, so the
   risk is low; the fix is one call in `emit` or at the two call sites.
2. Until §4.5 step 4, stderr has `configure_logging(None)`'s plain `logging.Formatter` (`__main__.py:193-202`,
   called at `:410` and `:867`); the redacting formatter arrives with `install_log_redaction()` at `:430`. A line
   logged before then, such as `main()`'s "Unexpected start-up failure" traceback (`:880`) for an early failure,
   isn't redacted. No secret is registered yet at that point (the launcher secret is read at step 5), so only
   the patterns are missed. §5.4.4 item 1 ("a formatter on every handler") holds from step 4 on.
3. `AuthMiddleware`'s refusals answer `{"error", "message"}` with no `details` (`auth.py:296`), while every other
   error body carries `details`, `{}` when there are none (`app.py:143`, app-core's decision). §1.5.1 (01.md:314)
   still calls `details` optional; whichever way §1.5.1 is folded, the refusal body should match it.
4. (Re-check, 2026-12-23.) §5.3.5 says dev mode is "logged at start-up as 'running WITHOUT authentication (dev
   mode)'". No engine code logs that line: a grep of `voxpop_engine/` finds no such text and no dev-mode log
   call. The only sign is `mode dev` in §4.5 step 4's first log line (`__main__.py:434-436`). No erratum
   records this, so the spec stays, and it is a code follow-up: log the line once at start-up when
   `args.dev_no_auth`. Review step to confirm.
5. (Re-check, 2026-12-23.) `credentials.key_file_state` catches only `FileNotFoundError` from `keys.json`'s
   `lstat` (`credentials.py:58-61`). Suppose the engine's user can't search the `secrets/` folder, as with
   mode 0600 or 0640. That `lstat` then raises `PermissionError`, which escapes the function, so it gives none
   of §5.4.1's states. It should give `insecure` when the folder gives group or others a permission bit or
   belongs to another user, and `unreadable` otherwise (the file can't be read). Nothing calls the function in
   M0, so this is for the M2 keystore unit: catch `OSError` on that `lstat` too, check the folder, and
   otherwise answer `unreadable`.

**Code follow-ups** (the spec stays; listed for followups-open.md):
1. Drop `health_token` from `VP_READY` (`__main__.py:504-508`, `:538`), from `engine.parts`, from the launcher's
   health check (`VoxPop.cs:2166-2171`) and from the main-cli test that asserts it (auth-sessions;
   engine-startup 2).
2. Pass `server_header=False` and `ws="none"` to `uvicorn.Config` (`__main__.py:813-814`) (auth-requests headers).
3. Paid guard (M2 paid-guard unit; followups-open.md §2): install `paid.guard` in fake and dev mode before the
   first request (no engine code calls `install()`), and refuse `paid_mode_*` = `live` outside real mode (409
   `refused_in_mode`) and without a credential (409 `key_missing`) (`settings.py:122`) (fault-fork).
4. Call `interop.set_tool_env(helpers.tool_environment(paths))` at engine start-up, so interop tools carry §3.4's
   marks (helpers-nokill).
5. Export the engine's install home to every host (for example `VOXPOP_HOME`), so a model server of an engine
   started with `--home` alone gets `<install home>/envs/<key>/bin` on `PATH` (server-shim 1, gap;
   followups-open.md:64).
6. Optional test additions: a mixed-case, padded and empty `Sec-Fetch-Site` in `test_auth_requests.py:96-110`.

**Cross-section status, re-checked 2026-12-23** (read-only greps of the other spec-work files):
- Already folded by their sections: §4.5 step 4 (04.md:185), §4.7's `health_token` row, now "Vestigial" with
  the code follow-up (04.md:315), §4.9's nonce row and `nonces` route (04.md:481), §6.2, §6.7 and §6.9
  (06.md:51, :235, :315), §8.2, §8.12.2 and §8.14 step 5 (08.md:77, :1035, :1220-1230), and §9.7.1 (09.md:514,
  :523).
- Folded differently from this ledger's advice: §4.8 step 7 (04.md:422-427) keeps "a `health_token` equal to
  `VP_READY`'s is also accepted, though `/api/health` carries none (§4.7)". That describes the launcher as built,
  so it isn't wrong, but code follow-up 1 removes that branch. §4.9's health row (04.md:480) does the same.
- Still open: §4.12 check 5 (04.md:649) still says "with the right `health_token`", where launcher-start's fold
  asks for "the right launch token" (§5.3.2). §9.13: the mock's `--auth` sign-in isn't in 09.md, though 18.md:1086
  cites §9.13 for it. §10.10.3 (the 4,000-character cut) and §10.10.6 (every file redacted) aren't in 10.md.
  §14.8, §17.2 and §1.5.1 are unchanged (14.md, 17.md and 01.md have no fold yet).

**Cross-section** (parts of this fold's items that belong to other sections; for their folds):
- §4.5 step 4 (engine-startup 8): "The warning naming any credential variables step 2 removed (§5.4.2) is logged
  now, so it reaches `engine.log` as well as stderr."
- §4.7, §4.8 step 7, §4.9, §4.12 (launcher-start health token; engine-startup 2; auth-sessions): the
  launcher-start fold would write "a `health_token` equal to `VP_READY`'s is also accepted" into §4.8. That branch
  can never pass, because `/api/health` returns no `health_token` (`app.py:512-518`), and dropping it is code
  follow-up 1, so §4.8 step 7 should state only `launch_token` equal to the launcher's computation (as §5.3.2
  does), plus "`ok` isn't required" and "the probe carries no `X-VP-Launcher`". §4.7's `health_token` row should
  then go (or be marked as a code follow-up, not the contract), since §5.3.2 says `VP_READY` carries no token.
- §4.9 (launcher-start nonce format; auth-sessions): the nonce row is 16 random bytes as 32 lowercase hex
  characters (§5.3.1), and the route is `POST /api/v1/admin/nonces`, not `nonce`.
- §8.2, §8.12.2, §8.14 steps 3 and 5 (worker-client; hostenv; server-shim 1 and 2): already folded in 08.md
  (08.md:76-95, :1035, :1209-1230); §5.4.5 now matches them. No further change.
- §6.2, §6.7, §6.9 (app-core shutting down; db-settings; routes-booth): already folded in 06.md (:51, :235,
  :315). No further change.
- §9.7.1 (test-isolation): "raises `PaidCallBlocked`" becomes "raises `PaidCallRefused` (code `refused_in_mode`,
  §5.5.2)", and `NetworkBlocked` is an `OSError` (`netguard.py:19`).
- §9.13 (ui-mock 3): the mock's `--auth` sign-in (any non-empty `nonce`, cookie `vp_mock_session`; an empty or
  missing nonce is 401 `unauthorized`).
- §10.10.3 (evidence-trail): each event's message is redacted (§5.4.4) and cut at 4,000 characters, with "…"
  appended when cut (owner review).
- §10.10.6 (incident-notes): every file of a note is redacted, text first and cut afterwards (owner review); §5.4.4
  item 2 now says the same.
- §14.8 (hostenv): the torch hosts are every host but `nq`; a host's key defaults to its environment's name;
  `<install home>/envs/<env>/bin/python` in the first sentence and `<install home>/envs/nq` for `<nq>` in the
  `LD_LIBRARY_PATH` row.
- §17.2 (window-baseline-kit 7; machine-baseline 3): the redaction sentence and the kept identifiers, with the
  owner-review markers; §5.4.4 item 5 now carries the same decision.
- §1.5.1 (observation 3): whether `details` is always present; the refusal body follows it.

Status: DONE 2026-12-22. All 46 items have a row; spec-work/05.md holds every §5 change.
Re-checked and DONE 2026-12-23: three precision edits in 05.md (§5.4.4 item 5's line range; §5.4.5's
`VOXPOP_*` row and the shim's WARNING sentence), observations 4 and 5, and the cross-section status above.

## Check (independent review, 2026-12-23)

**Scope.** Every row above, against spec-work/05.md (`git diff` of the fold) and the code as built.
Code read for this check: `auth.py`, `app.py` (:100-260, :470-560), `credentials.py`,
`__main__.py` (:40-215, :405-440, :500-540, :805-890), `redact.py`, `hostenv.py`,
`worker_client.py` (:60-125, :355-385, :818-900, :1195-1215, :1325-1340), `server_shim.py`
(:200-320), `paid/guard.py`, `settings.py` (:18-30, :95-130), `routes/booth.py` (:250-270),
`routes/admin.py` (:222-235), `evidence.py` (:995-1045, :1295-1325, :1555-1575, :1715-1765),
`incidents.py` (:248-254), `protocol.py` (:200-230), `interop.py`, `helpers.py` (:95-125),
`config.py` (:140-180), `tools/gpu_window.py` (:700-725, :2300-2340, :2550-2600, :3885-3900,
:5035-5065, :6415-6445), `launcher/VoxPop.cs` (:555-605, :2135-2200, :2950-3075, :4505-4525,
:5300-5312), and the tests behind §5.6 (`test_auth_sessions.py`, `test_auth_requests.py`,
`test_auth.py`, `test_isolation.py`, `test_main.py`, `test_credentials.py`,
`scenarios/test_fault_isolation_guards.py`).

**Verified as folded (no change).** The rows for `Sec-Fetch-Site`, app-core's shutdown order,
the nonce format, the launcher's probe, the `Authorization` refusal, the dev-mode conditions in
§5.3.5, the key-file state table, the sorted WARNING and its timing, the `<install home>` `PATH`,
the tools' environment, torch hosts and host keys, `env_not_allowed`, the fake environment name,
`VOXPOP_LEASE_FD`, the shim's environment and its WARNING or exit 1, `PaidCallRefused`, the guard's
`__init__` patch, the free-engine `confirm` and `llm_stages`: each new sentence matches the code it
cites, and the line numbers hold. Every `*Decided here:*` marker and every M2, M4b and "later"
reservation is still there.

**Corrected in 05.md** (the code is the reference for each):
1. §5.2 opening: "before any other layer sees the request" became "before the request reaches
   VoxPop's other middleware or any route". Starlette's own `ServerErrorMiddleware` still wraps
   `AuthMiddleware`; `app.py:508-510` adds VoxPop's three.
2. §5.2 refusal logging: "At most one line per (check, path) per 10 s" was untrue once a count
   is logged, because the count line and the refusal line then come together
   (`test_auth_requests.py:207-230` expects 3 lines for 5 + 1 refusals). It now says one refusal
   line per window, counted from the last one logged, and a count line only when some refusals
   were suppressed (`auth.py:221`).
3. §5.3.1 redactor: an expired nonce isn't unregistered at the moment it expires. That happens the
   next time a nonce is registered or redeemed, since each purges expired nonces first
   (`auth.py:159`, `:176`, `:193-196`).
4. §5.3.4: route classes are keyed by method and path (`PUBLIC_ROUTES` holds pairs,
   `auth.py:51-52`, `:279`), so another method on a public path (`POST /api/health`) is App class.
   The App row now says so. The Public row cites `auth.py:74-75` rather than the bare function
   name. The `Authorization` bullet names `/api` itself, as `is_api_path` does.
5. Markers: the fold's rewrap had split §5.3.5's `*Decided here:*` across two lines. A grep then
   found 13 markers where there had been 14. The two new owner-review markers in §5.4.4 items 2
   and 5 were split the same way. Each is now on one line.
6. §5.4.1 order paragraph: "isn't JSON" became "isn't UTF-8 JSON", and "a `schema` it doesn't
   know" became "one that isn't an object with a `schema` it knows", matching the table and
   `credentials.py:72-77`.
7. §5.4.4 item 2: completed the list of what in a note is redacted, as the incident-notes erratum
   gives it: every kernel, record, lease and `host-stderr.txt` line, and the Windows events'
   failure reason (`evidence.py:1034`, `:1736-1762`). "Every file" became "every text file",
   because a note can also hold canary audio. Also cited `_plain` (`evidence.py:1304-1310`).
8. §5.4.4 item 5: "The GPU window tools" became "The machine baseline (§17.2: `machine-baseline`,
   and its re-run in window 1's preflight)". The redaction and credential handling it describes
   belong to the baseline: `run_probe`, `_sysmem_entry` and `real_shell`, with the re-run at
   `gpu_window.py:3891-3897`. Other window code isn't covered, and some of it cuts before it
   redacts (new finding A).
9. §5.4.5 `HOME` row: "The engine creates no other folder for a host" was untrue, because the
   client creates `<app home>/tmp` before each spawn (`worker_client.py:888-892`). It now says
   "`hostenv.build()` creates no other folder", which is what the erratum claims
   (`hostenv.py:102-104`).
10. §5.5.2: the T0 test of `PAID_PACKAGES` doesn't read `control`'s lock. It fails when a package
    in `PAID_PACKAGES` has no class in `GUARDED` (`test_isolation.py:133-135`), and the sentence
    now says that. The stub-module range is `:98-125`, because line 97 is blank.
11. §5.6 test 5: it now lists every dev-mode refusal §5.3.5 names (no `--fake`; no `--port` in
    8690–8694, so the default port and 8680–8685 too; `--ports`; `--launcher-stdin`;
    `--bind-wsl-ip`). `test_main.py:74-82` and `test_auth_sessions.py:308-321` test them all.

**Calls upheld.** The 6 code follow-ups are all still open in the code: `health_token` is still
in `VP_READY` (`__main__.py:504-508`, `:538`); `uvicorn.Config` has no `server_header` or `ws`
(`:813-814`); nothing in `voxpop_engine/` calls `paid.guard.install()`, and `settings.py:122`
accepts `live`; nothing in the engine calls `interop.set_tool_env`; and `server_shim.py:228-230`
falls back to the app home. The 12 no-change rows hold: each "already in the spec" text and each
superseding change is in the file or the code as cited. Observations 1 to 5 are confirmed. For
observation 4, no text "running WITHOUT authentication" exists in `engine/voxpop_engine/`, its
tests or any erratum, so the spec stays and it is a code follow-up.

**New findings** (code follow-ups; the spec stays):
- A. Some code cuts before it redacts, against §5.4.4 item 2's rule. `tools/gpu_window.py`
  `log_tail` (:5049-5053) takes `text[-600:]` and then redacts it, and `cuda_marker`
  (:5056-5063) takes `[:300]` and then redacts it. The incident note's `text_excerpt` is cut to
  80 characters (`incidents.py:248-254`, `evidence.py:1568-1569`) before `_save` redacts the
  record (`:1719`). The risk is low (spike logs and manuscript text), and the fix is to redact
  first.
- B. `credentials.key_file_state` takes `{"schema": true}` and `{"schema": 1.0}` as `ok`, because
  it tests `data.get("schema") != 1` (`credentials.py:76`). For the M2 keystore unit: require an
  integer.

**Left open.**
- Cross-section notes still unfolded in their files (read-only greps, 2026-12-23): §17.2 (17.md:88;
  it should cite §5.4.4 item 5's wording), §10.10.3 and §10.10.6 (10.md), §9.13 (09.md), §14.8
  (14.md:347, :360-361 and the `LD_LIBRARY_PATH` row) and §1.5.1 (01.md:314). §4.12 check 5 is
  now resolved: 04.md:661 reads "with the right `launch_token`".
- §5.6 test 1 still covers neither a mixed-case, padded or empty `Sec-Fetch-Site` nor a mixed-case
  `Origin`, and the suite doesn't either. That stays an optional test addition (code follow-up 6).

Status: Check DONE 2026-12-23.
