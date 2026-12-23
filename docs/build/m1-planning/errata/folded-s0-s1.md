# Fold ledger: SPEC §0 and §1 (spec-work/00.md, spec-work/01.md)

Started 2026-12-23. One row per item given to this fold (71: 27 primary, 44 secondary). "Where"
names the §0 rule or §1 subsection changed. Parts of items that fall outside §0 and §1 are listed
under **Cross-section** at the end for the owning fold. Code was read for every row; line numbers
are as of 2026-12-23.

Status: DONE. Both files are edited; every row below is on disk.

Results: 8 applied, 9 partly (only §0/§1's part, or the spec part of a code follow-up), 10 code
follow-ups with no spec change, 44 with no change (43 already in spec, superseded or with nothing
in §0/§1, and 1 rejected: env-control, which conflicts with §0 rule 3). Owner-review markers
added: 2 (§0 rule 1, lb-patch-diff; §1.2.3, arbiter-core and arbiter-hosts). Every "*Decided
here:*" marker and M1+ reservation is still in place (§1.5.1's now says "adds `details`", no
longer "the optional `details`").

## Items

| Errata file and item | Kind | Result | Where | Note |
|---|---|---|---|---|
| registry.md: §1.1.4 control and tools are environments, not hosts | spec_gap | applied | §1.1.4, new first bullet under the key table | `registry.py:339-361` (`EnvSpec.host`, `False` for `control` and `tools`), `:364-367` (`HOSTS`: `chatterbox` → `chatterbox-en`, `chatterbox-mtl-v2`; `nq` → the two Whisper models). The spike keys are `EnvSpec`s with no `HOSTS` entry. |
| library-paths.md 2: §1.8.8 200-character limit on both roots | spec_gap | applied | §1.8.8, new **Length** bullet (replaces the old last sentence of "Names in the library") | `library.py:29` (`MAX_REL_LEN = 200`), `:113-127` (`check_rel`), used by `make_stored` and `parse_stored` for both roots (`:129-143`). `.` + 8 hex + `.part` is 14 characters, built outside `check_rel` (`place`, `:263-286`). |
| library-paths.md 3: §1.8.8 Windows-legal names, exact list | spec_gap | applied | §1.8.8 "Names in the library" | `library.py:30` (`MAX_NAME_LEN = 255`), `:36-39` (`_BAD_CHARS`, `_RESERVED` with `¹²³`), `:65-82` (`check_name`: empty, over 255, `.`/`..`, bad characters, U+0000–U+001F and DEL, a trailing dot or space, the reserved stem `name.split(".", 1)[0].rstrip(" ").upper()`, non-NFC). Every segment of a stored path, either root, passes `check_name` (`check_rel`, `:122-125`), so the bullet now says "in either root". |
| app-core.md: §1.5.1 `details` | spec_change | applied | §1.5.1 `details` bullet and its *Decided here:* line | `app.py:138-144` (`error_response` always writes `_clean(details or {})`; `_clean`, `:107-115`, redacts every string). `test_app.py:99` asserts `"details" in body`. Not every 4xx goes through it: `AuthMiddleware._deny` (`auth.py:292-301`) sends `{"error", "message"}` only (and `application/json` without `charset=utf-8`). Stated inline as a code follow-up, since the erratum's reason is a stable shape. `ui/src/api/types.ts:14-18` keeps `details` optional, a tolerant reader. |
| arbiter-hosts.md: §8.7.3 the retry's `req_id` | spec_gap | applied | §1.2.3, new sub-bullet under Worker request ids | *Decided in the M0 build (arbiter-core, arbiter-hosts), owner to review* (one marker for this row and arbiter-core's). `arbiter.py:166` (`REQ_ID_MAX = 64`), `:1668-1678` (`_retry_id`: `<id>.r<n>` from 2, cut to fit, added to `_ids`), `:1907` (the `voice_unknown` retry); `worker_client.py:651-653` refuses an id already used with the process. Same wording as §8.4 (08.md:174-183). |
| lease-files.md: tests/test_hygiene.py exceptions | already_in_spec | applied | §1.1.1 Copy hygiene | Folded anyway: the spec didn't say that a stale or reasonless exception fails (`test_hygiene.py:95-98`, `test_exceptions_exist_and_have_reasons`). Exceptions listed with reasons at `:28-66`. `ui/src/lib/storage.ts:6` still names the sister app, and its exception says "reword it and drop this exception": a code tidy (below). |
| ui-api-state.md 5: §7.2 ordering by `updated_at` | already_in_spec, secondary | applied | §1.3 Instants | Made explicit what the UI relies on: fixed-width instants compare as strings in time order (`ui/src/state/booth.ts:103`). Every engine formatter writes the 24-character form (`ids.py:109-114`, `lease.py:328-331`, `backup.py:58`, `db.py:200`, `envcheck.py:30`). §7.2's rule (07.md:63) needs nothing. |
| launcher-start.md: §1.8.9 vs §4.8 root name | already_in_spec, secondary | applied | §1.8.9, first and second bullets | `<random>` became `<8 hex>`, as every engine root is built (`VoxPop.cs:1126-1150`, `tests/helpers/roots.py:26-30`, `engine/dev-engine.sh:21`, `ui/e2e/harness.ts:193`). Pointed to §9.8.1's table (09.md:700-712) and named its two exceptions, so the convention no longer contradicts it: the e2e `library/` under Windows' temp folder (`harness.ts:195`) and T2's root with only `library/`, under the real lease and model cache (§9.7.3). The first bullet ("never use the real … lease directory or model cache") now names T2 as the one exception. |
| library-paths.md 1: §1.8.6 six folders; `config.Paths` still makes `Library/` | code_followup | partly | §1.8.6, first bullet | Spec part: "the six folders" was ambiguous beside seven entries, so the bullet now says the root and `Projects\` to `Backups\` (`library.py:31`, `:163-168`, `Library.ensure_dirs`, called at start-up `__main__.py:475-480`), and that `_quarantine\` isn't made in advance (no M0 code moves a file there: `QUARANTINE_DIR` is used only inside `library.py`). Matches §4.3 (04.md:127). Code follow-up: `config.Paths.library_dir` is still `<root>/Library` and `Paths.ensure()` still makes it (`config.py:183-198`; called by `tests/conftest.py:248` and `tools/export_openapi.py:29`). |
| env-clone-tools.md: §14.6 step 1, `VOXPOP_CLONE_SOURCE` | spec_gap, secondary | partly | §1.8.10, first row | `setup/setup-engine.sh:825` (`CLONE_SOURCE="${VOXPOP_CLONE_SOURCE:-$HOME/orpheus-tts-setup/chatterbox-env}"`). The name follows §1.1.1's prefix and holds no key, so §1.1.1 needs nothing. No test sets it yet (grep). §14.6's part is cross-section. |
| env-python.md: uv's minor-version link inside `<app home>/python/` | spec_gap, secondary | partly | §1.8.2, the `python/` line | `setup/setup-engine.sh:49-50` (`cpython-<x.y.z>-linux-x86_64-gnu`), `:71` (the manifest covers `$pydir` only). §14.2's part is cross-section. |
| arbiter-core.md: the dispatch loop, a cold request's model loaded first | spec_change, secondary, owner_review | partly | §1.2.3 sub-bullet (shared with arbiter-hosts) | §1's part: the `arb:<kind>:<n>` ids and the refusal of request ids starting `arb:` (`arbiter.py:165`, `:317-318`, `:1659-1666`, `:2018`; one counter for every kind, `:1080`). The load-when-lacking rule is folded in §10.5.4 (10.md:776-782) and §8.7.1 (08.md:420). |
| library-paths.md 5: never overwrite: hard link, fallback, `-2` fitting | spec_gap, secondary | partly | §1.8.8 Atomic writes | §1's part: "never overwritten" now covers both roots and names the hard link and the two outcomes of a clash (a record-id or stamp name fails; any other takes `-2`, `-3`, … cut to fit), pointing to §13.4.1 (13.md:176), which s13 folded with the 200-character `room`. `library.py:300-333`; `takes.py:173-176`, `backup.py:96-97`, `nq.py:493-502` all refuse to overwrite. |
| ui-mock.md 1: §9.13 the mock's routes | spec_gap, secondary | partly | §1.7.1, 8696 row; §1.7.2, last bullet | 8696 row: the path is `ui/mock/server.ts`, run by `npm run mock` (`ui/package.json:17`), described in §9.13 (09.md:952). §1.7.2: §9.13 (folded from ui-mock 4) runs `--selfcheck` on port 0, which §1.7.2's "no connection to a local port outside its own block" forbade; the bullet now allows a test's or dev tool's own 127.0.0.1 listener on an OS-chosen port, which only that tool connects to. As built: `engine/tests/test_isolation.py:40-45`, `test_main.py:125-128`, `test_gpu_window_w2.py:348-351`, `ui/mock/server.ts:611`, `:718`, `ui/mock/shoot.ts:148`. |
| app-core.md: §6.2 405 | spec_gap, secondary | partly | §1.5.2, 405 row | The row had no "When". `app.py:535-542`: an `/api` path that another route matches by path (`Match.PARTIAL`) is 405, else 404 `not_found`; a static path with a method other than GET or HEAD is 405 too. §6.2's Methods row is already folded (06.md:44). |
| lb-patch-diff.md: §11.4 and D15, `apply-real` and `test-real` | spec_change, secondary, owner_review | partly | §0 rule 1 (lease-directory bullet), rule 2 (first bullet), rule 15 | *Decided in the M0 build (lb-patch-diff), owner to review* marker in rule 1. Rule 2's "writes only to" list gained one sentence: the applied patch is VoxPop's one write into another app's files. Wording matches §11's opening (11.md:3-10) and §11.4 (11.md:240-249), and M0-PLAN D15 (`docs/build/M0-PLAN.md:108`). `tools/lyrebird_patch.sh:64` (`BLOCKED=3`), `:580-596`, `:598-630` (`cmd_apply_real`), `:632-654` (`cmd_test_real`). STATUS.md:120 now says the owner has committed the patch (154858e); the rule describes the contract, not that state. |
| test-isolation.md: §9.7.1 the path check | spec_gap, secondary | partly | §1.8.9, third bullet | §1's part: "differs from the real one" became "is, or lies inside, a real root", with the three real roots, `~` from the password database, `RealRootError` (`tests/helpers/roots.py:12-23`, `:37-54`; `conftest.py:241-249`). §9.7.1's paragraph is folded (09.md:533-537) and points here for the roots. |
| skel-repo.md: §1.1.1/§2.2 item 4, exceptions for envcheck.py and requirements.in | code_followup | code follow-up | §1.1.1 (unchanged) | `test_hygiene.py:29-33` lists both. The `envcheck.py` exception (`FORBIDDEN_PATHS`) fits §1.1.1. Still open: `setup/envs/control/requirements.in:2` names the sister app; reword it and drop the exception (followups-open.md:113). |
| library-paths.md 7: record-id grammar in `library.check_id` | code_followup | code follow-up | §1.2.1 (unchanged) | `library.py:40` (`_ID_RE = ^[a-z][a-z0-9]{0,3}_([0-9a-f]{6,64})$`) is looser than §1.2.1's `^[a-z]_[0-9a-f]{16}$`, which `ids.py:18` already has. Use `ids.ID_RE` in `library.short_id`/`check_id`. |
| lb-patch-diff.md: a CRLF copy of the diff doesn't apply (`.gitattributes`) | code_followup, owner_review | code follow-up | §1.8.8 Text files (unchanged) | Still open: `.gitattributes` has no `*.diff` rule, so `* text=auto` with `core.autocrlf=true` (this checkout) gives a CRLF diff. Add `*.diff text eol=lf` (or `-text`); §1.8.8's LF list then gains `.diff`. Until then `check-diff` refuses a CR (`lyrebird_patch.sh:511`) and `apply-real` applies an LF copy (`:111`, `:604`). Owner to review. |
| w1-golden.md 2: golden_b reports the CPU judge `pass` with nothing transcribed | code_followup, secondary, owner_review | code follow-up | §1.5.4 (unchanged) | Still open: `tools/gpu_window.py:3562-3572` (`judge_one` records a non-fatal error but leaves the judge `pass`); the step reports `cpu_judge` from `judge.state` (`:4229-4234`). A judge that transcribed nothing should be `fail` or `not_measurable` with the reason. Owner to review. |
| w2-spike-voxcpm2.md 3: §17.5 cache listing capped at 200,000 entries | code_followup, secondary, owner_review | code follow-up | §0 rule 2 (unchanged) | Still open: `gpu_window.py:4628` (`CACHE_LIST_MAX`), `:4976` stops listing; `cache_leaks` compares the capped lists. Compare without the cap, or fall back to an mtime scan when truncated. Owner to review. |
| w2-spike-chatterbox-v3.md 2: §17.5 "loads weights offline", for chatterbox-v3 | code_followup, secondary, owner_review | code follow-up | §1.8.3 (unchanged) | For M4's adapter: at the pin `MTLTokenizer` always builds the Cangjie converter (an HF download into the snapshot) and `spacy_pkuseg` fetched 34.6 MB from GitHub into the spike's private `HOME`; `HF_HUB_OFFLINE` doesn't cover it. A pinned, hashed copy under the model cache, the Cangjie file from the snapshot, and hosts and spikes run with no network (§14.9). Owner to review. |
| library-paths.md 4: folder fsync failures ignored everywhere | code_followup, secondary | code follow-up | §1.8.8 (unchanged) | Still open: `library._fsync_dir` (`library.py:342-353`) and `nq._fsync_dir` (`nq.py:505-515`) swallow every failure, ext4 included; §13.4.1 ignores it on drvfs only. Same follow-up as s13's ledger. |
| db-schema.md: §12.9.1 `migrations.app_version` | code_followup, secondary | code follow-up | §1.6 (unchanged) | Still open: `db.py:26` (`APP_VERSION = "0.0.0"`), used at `:184` and `:201`, while §1.6's `config.VERSION` is `"0.0.1"` (`config.py:15`). Record `config.VERSION`. |
| arbiter-hosts.md: §10.7.5's `oom` retry re-sends the same `req_id` | code_followup, secondary | code follow-up | §1.2.3 (noted inline) | Still open: `arbiter.py:2114-2121` (`_oom_step` sets `entry.queued` without `entry.retry_id`), so `_step_for` (`:1663`) sends `r.id` again and the client refuses it (`worker_client.py:651-653`). Set `entry.retry_id = self._retry_id(r.id)` and update `tests/test_arbiter.py:1066`. The new §1.2.3 sub-bullet names it. |
| lb-patch-lease.md: §11.4 the throwaway environment in `~/.cache` | code_followup, secondary | code follow-up | §0 rule 2 (unchanged) | Still open: `tools/lyrebird_patch.sh:60` (`ENV_ROOT=${VP_LB_ENV_ROOT:-$HOME/.cache/vp-lyrebird-patch}`), and uv runs without `UV_CACHE_DIR`/`XDG_CACHE_HOME` (grep), so uv also uses `~/.cache/uv`. §0 rule 2 forbids both. Move them under VoxPop's places. |
| env-control.md: SPEC 14.7, `not_measurable` doesn't fail the environment | spec_change, secondary | rejected (§1.5.4 kept) | §1.5.4, §0 rule 3 (unchanged) | Conflicts with a ground rule: §0 rule 3 and §1.5.4 say `not_run` and `not_measurable` never count as passed, and §0's preamble says the ground rule wins. `envcheck.py:476` counts a `not_measurable` check (`no_cuda_context` when `/proc` can't be read, `:303`, `:314`) toward `pass`. T1's self-check already treats a `not_measurable` row as failing (09.md:638). See Cross-section. |
| sweep.md 11: sister-app fixture placeholders | already_in_spec | no change | §1.1.1 | `engine/tests/fixtures/sweep/sister.json` uses `{SISTER}`, `{SISTER_REPO}`, `{SB_}`; a test-side choice that meets the rule without an exception. |
| m0-fake-exit.md 4: the self-test and the e2e suite share 8694 | already_in_spec | no change | §1.7.1 | `VoxPop.cs:221`, `ui/e2e/harness.ts:31-36`; §1.7.1's 8694 row, §4.12 and §9.8.2 already say it. |
| ui-shell.md: stray cp1252 bytes in UI comments | already_in_spec | no change | §1.8.8 | Fixed in the five files; §1.8.8 already says text files are UTF-8. |
| env-clone-tools.md: hygiene failures in make_icon.py and fields.tsx | superseded | no change | §1.1.1 | grep finds no sister-app name in `setup/make_icon.py` or `ui/src/kit/fields.tsx` (suite-green reworded them). |
| lifecycle-identity.md: the `/proc` fixture is an exception | already_in_spec | no change | §1.1.1 | `test_hygiene.py:34-35`; the §1.1.1 example ("the fixtures that prove the sweep never matches LyreBird"). |
| events-coalesce.md: full-suite hygiene failures from other units | superseded | no change | §1.1.1 | Fixed by suite-green; the remaining names are listed exceptions (`test_hygiene.py:28-66`). |
| skel-engine-paths.md 1: library.py shape | superseded | no change | §1.8.8 | Replaced: `library.py:113-145` implements §1.8.8's grammar; no `write_sidecar` with a licence default remains. |
| skel-engine-paths.md 3: dropped LyreBird settings, added `work_dir` and `models_dir` | already_in_spec | no change | §1.8.2 | `config.py:164-170`; the dropped names occur nowhere. §1.8.2's layout already has `work/` and `models/`. |
| suite-green.md 1: hygiene hits reworded; chip.test.ts builds the name | already_in_spec | no change | §1.1.1 | The hygiene test is unchanged; the fixes are in the files named. |
| redact-logging.md 1: log-line instant format | already_in_spec | no change | §1.8.8 Log lines, §1.3 | `redact.py:76-84` writes §1.3's 24-character instant. Checked, not changed: the engine pads the level to 7 characters (`redact.py:19`) and the launcher writes `INFO`/`WARN` unpadded (`VoxPop.cs:481`); both fit `<instant> <LEVEL> <logger>: <message>`. |
| lease-locking.md: copy hygiene | already_in_spec | no change | §1.1.1 | `test_lease_locking.py` uses `lease.SISTER_APP` (`lease.py:55`). |
| hostenv.md: §1.8.3 per-env cache variables for the engine and tools | superseded | no change | §1.8.3 | The engine sets `cache_vars(paths, "control")` in its own environment at start-up (`__main__.py:427`), as §3.4 says; `tool_env` adds the shared ones on top (`hostenv.py:124-134`). §1.8.3's table matches `hostenv.cache_vars` (`hostenv.py:34-53`). |
| config-roots.md: `ConfigError` and `check_port` | already_in_spec | no change | §1.7.1 | `config.py:17-25`, `:76-89` match §1.7.1's map and refusal; the class is implementation. |
| lb-patch-diff.md: copy hygiene, new exceptions and the two old hits | already_in_spec | no change | §1.1.1 | `test_hygiene.py:56-64`; the two old hits are gone. |
| fault-cuda-incident.md 5: request ids | already_in_spec | no change | §1.2.3 | `scheduler.py:87-89` (`<id>:<dispatch_n>`); `attempt` is separate. |
| db-schema.md: line endings of schema_v1.sql | already_in_spec | no change | §1.8.8 | `*.sql` falls under `* text=auto`; the comparison normalises whitespace. |
| skel-ui-build.md: LyreBird's preview script removed | already_in_spec | no change | §1.7 | No `preview` script in `ui/package.json`; `ui/vite.config.ts:10`. |
| protocol-messages.md: framing, strict JSON in both directions | spec_gap, secondary | no change in §1.4.2 | §1.4.2 | Strict reading is the worker protocol's (`protocol.py:394-425`), folded in §8.4 (08.md:153-156). HTTP bodies are read with plain `json.loads` (`app.py:293-297`), which takes NaN, `1e999` and repeated fields, so a general claim in §1.4.2 would be false. §1.4.2's "no NaN" holds as built: M0's validators refuse non-finite numbers (`registry.py:117-127`; settings are ints and bools). |
| gpu-readings.md 1: shape of a failed reading | spec_gap, secondary | no change | §1.5.4 | §10.11.1's; `Unreadable` carries `state` `not_measurable` (`gpu.py:125-133`), which §1.5.4 already defines. |
| chip-engine.md 7: example app names | spec_gap, secondary | no change | §1.1.1 | §18.8.8's (invented names in `ui/src/gallery/chip-fixtures.json`); §1.1.1's rule is what they meet. |
| skel-engine-paths.md 2: no library fallback | already_in_spec, secondary | no change | §1.8.1, §1.8.6 | `config.py:270-281`; §4.3 says it. |
| worker-orphans.md 7: poison-pill request ids | already_in_spec, secondary | no change | §1.2.3 | §1.2.3's n counts dispatches; `test_fault_poison_pill.py:98-102` expects `<p>:1`, `<p>:2`. |
| dbcheck.md: which columns are stored paths | spec_gap, secondary | no change | §1.8.8 | §12.10.1's (`dbcheck.py:24`, `:221-233`); §1.8.8's grammar is what they check. |
| fault-vram-poison.md: request ids of the two dispatches | superseded, secondary | no change | §1.2.3 | Withdrawn by worker-orphans 7. |
| skel-ui-e2e-mock.md 1: harness copy rename-only | superseded, secondary | no change | §1.7.1 | Done by e2e-harness; ports 8691–8694 only (`harness.ts:31-36`). |
| skel-ui-e2e-mock.md 4: shoot.ts auth mock on 8697 | superseded, secondary | no change | §1.7.1 | `shoot.ts:24` uses 8696; nothing binds 8697 in M0. |
| skel-launcher.md 2: launcher port fallbacks 8681–8685 | already_in_spec, secondary | no change | §1.7.1 | `config.py:18-19`; the launcher's candidates (`VoxPop.cs:274-278`, `:1291-1304`). |
| skel-launcher.md 4: X-LB-Launcher became X-VP-Launcher | already_in_spec, secondary | no change | §1.1.1 | `auth.py:44`, `redact.py:25`. |
| window2-steps.md 14: §17.5 cache listings, which `~` | spec_gap, secondary, owner_review | no change | §0 rule 2 | §17.5's. Rule 2's `~/.cache` is the real user's home, which is what the tool lists (`Path.home()`), so rule 2 needs nothing. |
| window-runner.md 10: states in window.json | spec_gap, secondary | no change | §1.5.4 | §17.1's; `pending` and `running` are progress states, and §1.5.4 lets a section add states. |
| pipeline-flow.md: §0 rule 5 vs §9.5.1, fault tokens | spec_gap, secondary | no change | §0 rule 5 | §9.5.1's. Storing the typed text with its tokens (`scheduler.py:737-797`) is what rule 5 asks. |
| hostenv.md: hosts' per-env cache folders | spec_gap, secondary | no change | §1.8.3 | Folded in §5.4.5's `HOME` row (05.md:390); §1.8.3 names variables, not who creates the folders. |
| app-core.md: §1.5 / §5.4.4 item 4, library exceptions | already_in_spec, secondary | no change | §1.5.2 | `app.py:156-205`; §1.5.2's 500 row and §5.4.4 already say it. |
| routes-admin.md: `/admin/queue` without a scheduler part | superseded, secondary | no change | §1.5.2 | `wiring.py:241` always builds the part; 503 `unavailable` only in partial test wiring, which "starting" covers. |
| e2e-harness.md: §9.9.1 e2e ports | already_in_spec, secondary | no change | §1.7.1 | `harness.ts:31-36` (8691–8694, default 8694). |
| helpers-nokill.md: §3.3 sampler overlap | already_in_spec, secondary | no change | §1.5.4 | `helpers.py:76-121`; §3.3's. |
| backend-faster-whisper.md 2: `vad_parameters` in the call and the judge | spec_gap, secondary, owner_review | no change | §1.4.2 | §16.2's; §1.4.2 is cited for "JSON has no infinity", which stays true (`faster_whisper.py:211-225`). |
| w2-build-zonos3-ggml.md 7: what the command returns | spec_gap, secondary | no change | §1.5.4 | §17.5's (D14: a blocker is a result). |
| routes-booth.md: §6.9 params honesty | already_in_spec, secondary | no change | §0 rule 12 | `routes/booth.py:100-117`, `registry.py:470-471`: only `seed` or a probe with `effect: true` is offered; rule 12 holds. |
| routes-booth.md: §6.9 error order | spec_gap, secondary | no change | §1.5 | §6.9's (`routes/booth.py:251-275`). |
| window-rules.md 23: states of nq-probe.json | spec_gap, secondary, owner_review | no change | §1.5.4 | §16.8's; §1.5.4 lets a section add states. |
| chatterbox-patches.md: §0 rule 3, refused and never clamped | spec_gap, secondary, owner_review | no change | §0 rule 3 | §15.4's (`chatterbox_patches.py:585-609`); rule 3 needs no new words. |
| fixture-db.md 2: JSON summary rows vs the copy-hygiene test | spec_gap, secondary | no change | §1.1.1 | §12.10.2's (`tools/make_fixture_db.py:138-140`). |

## Changes made without an erratum of their own

1. **§1.1.1 Copy hygiene, scope** (with lease-files.md's row): "a tracked file" became "a text file
   git would track (tracked, or untracked and not ignored)", which is M0-PLAN D7 and what the test
   scans (`test_hygiene.py:69-77`, `git ls-files --cached --others --exclude-standard`); files with
   a NUL byte are skipped as binary (`:86-87`).
2. **§1.7.2, OS-chosen ports** (with ui-mock.md 1's row): reconciles §1.7.2 with §9.13's port-0
   self-check (folded by s9) and the tests and shooter that do the same.
3. **§1.8.9, T2** (with launcher-start.md's row): the first bullet now names the real-GPU tier as
   the exception §9.7.3 and §9.8.1 already describe. This inconsistency was already in SPEC v1
   draft 1.
4. **§1.5.2, the 403 row**: "the `Host` or `Origin` isn't allowed" now names `Sec-Fetch-Site` too,
   §5.2's third check (05.md:49; `auth.py:130-132`). Already so in SPEC v1 draft 1's §5.2.

## Code follow-ups

1. `auth.AuthMiddleware._deny` (`auth.py:292-301`): add `"details": {}` to the 401/403 body, so every
   error body has §1.5.1's shape (and send `application/json; charset=utf-8`, §6.2).
2. `config.Paths.library_dir` and the `Library/` folder in `Paths.ensure()` (`config.py:183-198`):
   drop them; `Library.ensure_dirs()` makes §1.8.6's folders.
3. `library._ID_RE` (`library.py:40`): use `ids.ID_RE` (§1.2.1) in `short_id`, `check_id` and the
   `work_*` builders.
4. `.gitattributes`: add `*.diff text eol=lf` (or `-text`); then name `.diff` in §1.8.8's LF list.
   Owner to review (lb-patch-diff).
5. `arbiter._oom_step` (`arbiter.py:2114-2121`): give the retry `entry.retry_id = self._retry_id(r.id)`
   and update `tests/test_arbiter.py:1066`.
6. `db.APP_VERSION` (`db.py:26`): record `config.VERSION` in `migrations.app_version`.
7. `tools/lyrebird_patch.sh:60`: move the throwaway environment and uv's cache out of `~/.cache`
   (§0 rule 2).
8. `tools/gpu_window.py:3562-3572`, `:4229-4234`: a CPU judge that transcribed nothing is `fail` or
   `not_measurable` with the reason. Owner to review (w1-golden).
9. `tools/gpu_window.py:4628`, `:4962-4990`: compare cache listings without the 200,000 cap, or scan
   by modification time when truncated. Owner to review (w2-spike-voxcpm2).
10. M4's `chatterbox-v3` adapter: no network fetch at load (a pinned, hashed segmenter copy; the
    Cangjie file from the snapshot; hosts and spikes run offline). Owner to review
    (w2-spike-chatterbox-v3).
11. `library._fsync_dir` (`library.py:342-353`) and `nq._fsync_dir`: ignore a folder-fsync failure
    only under `/mnt/<drive>`; on ext4 it is a write failure.
12. `setup/envs/control/requirements.in:2` and `ui/src/lib/storage.ts:6`: reword the comments that
    name the sister app, then drop their two hygiene exceptions.
13. Proposed, pending the §14 fold and the owner (env-control): `envcheck.py:476` should not give an
    environment `pass` while a check is `not_measurable` (§0 rule 3, §1.5.4).

## Cross-section

1. **§14.7, env-control.md (conflict).** The proposed fold ("an environment passes when every
   applicable check is `pass` or `not_measurable`") contradicts §0 rule 3 and §1.5.4, which this fold
   keeps; §0's preamble says the ground rule wins. Suggest: keep §14.7's "passes only if every
   applicable check passes" and list `envcheck.py:476` as a code follow-up (the overall state
   `not_measurable`, with the check's reason, when any check is), or ask the owner to amend §1.5.4.
   T1's self-check already fails a `not_measurable` row (09.md:638).
2. **§14.6, env-clone-tools.md.** §1.8.10 now names `VOXPOP_CLONE_SOURCE` (`setup-engine.sh:825`);
   §14.6 step 1 should say the same.
3. **§14.2, env-python.md.** §1.8.2 now says uv's minor-version link sits in `<app home>/python/`,
   unused and outside the interpreter manifest; §14.2's bullet should match.

## Check

Independent check, 2026-12-23. **Status: DONE.** Both files are edited and every change below is
on disk. Code and line numbers were read for every row; nothing was run.

### What was verified

All 71 rows. For the 17 applied or partly applied rows the as-built contract was re-derived from
the erratum and the code, then the new text was read against it:

- **True to the code, no correction needed:** registry (§1.1.4; `registry.py:339-367`; the cloud
  keys also sit in `ENVIRONMENTS` with `host` true, which §1.1.4 doesn't claim otherwise);
  library-paths 3 (`check_name`, `library.py:30-39`, `:65-82`, reserved stems through
  `split(".", 1)[0].rstrip(" ").upper()`); app-core `details` (`app.py:107-115`, `:138-144`; the
  only HTTP error body built elsewhere is `auth.py:296`); arbiter-hosts and arbiter-core
  (`arbiter.py:165-166`, `:317-318`, `:1078`, `:1145-1151`, `:1651-1678`, `:1907`, `:2018`,
  `:2114-2121`; `protocol.py:708-717`; `worker_client.py:651-653`; one lifecycle counter for every
  kind); lease-files (`test_hygiene.py:95-98`); launcher-start (`VoxPop.cs:1122-1150`,
  `roots.py:26-30`, `dev-engine.sh:21`, `harness.ts:193-195`, T2 `tests_gpu/conftest.py:100-105`);
  library-paths 1 (`library.py:31`, `:163-168`, `__main__.py:475-480`; `config.py:183-198` still
  makes `Library/`); env-clone-tools (`setup-engine.sh:825`, `:842`; no test sets it); env-python
  (`setup-engine.sh:40-71`); ui-mock 1 (`ui/package.json:17`); app-core 405
  (`app.py:535-542`; a static path with a method other than GET or HEAD is 405 too);
  lb-patch-diff (`lyrebird_patch.sh:47-64`, `:580-654`; M0-PLAN D15); test-isolation
  (`roots.py:12-54`, `conftest.py:228-249`); the four changes without an erratum (D7 and
  `test_hygiene.py:69-87`; `auth.py:263-272` for `Sec-Fetch-Site`; the port-0 listeners).
- **Instants (ui-api-state 5):** every engine formatter writes the 24-character form (`ids.py:114`,
  `views.py:91`, `lease.py:331`, `:345`, `backup.py:58`, `db.py:200`, `envcheck.py:30`,
  `__main__.py:80`, `redact.py:83`); SQL writes none. The string comparison is
  `ui/src/state/booth.ts:103`.
- **Every "*Decided here:*" marker and M1+ reservation** is still in place (25 in §1, none in §0,
  as in draft 1; milestone tags 3 and 31, the one new tag being §1.1.4's "(M4)").
- **The 10 code follow-ups hold:** each is still open in the code as stated (`auth.py:292-301`;
  `config.py:183-198`, called only by `conftest.py:248` and `export_openapi.py:29`;
  `library.py:40`; `.gitattributes`; `arbiter.py:2114-2121` and `test_arbiter.py:1066`; `db.py:26`;
  `lyrebird_patch.sh:60`; `gpu_window.py:3562-3572`, `:4229-4234`, `:4628`, `:4956-4991`;
  `library.py:342-353`, `nq.py:505-515`; `requirements.in:2`, `storage.ts:6`).
- **The rejection holds.** env-control: `envcheck.py:476` gives an environment `pass` while its only
  check that can be `not_measurable` (`no_cuda_context`, `:303`, `:314`) is unmeasured. That counts
  `not_measurable` as passed, which §0 rule 3 and §1.5.4 forbid, and §0's preamble makes the ground
  rule win; the erratum gives no reason beyond the choice. **But the §14 fold has since applied the
  change** (14.md §14.7 lead-in: "passes when every applicable check is `pass` or
  `not_measurable`"), so §14.7 now contradicts §0 rule 3 and §1.5.4: see Cross-section below.
- **The 43 other no-change calls hold** (each re-read against the code named in its row). Two
  rows need more than their note says: ui-shell (two files still hold cp1252 bytes, code
  follow-up 14) and db-schema (`db.APP_VERSION` also goes into the premigrate backup's sidecar,
  follow-up 6 below).
- Ledger nits, no spec effect: `config.VERSION` is `config.py:16` (not `:15`); the port fallbacks
  are `config.py:19-20`.

### What was corrected

1. **§0 rule 1, third bullet** (lb-patch-diff): the list of other apps' files VoxPop reads didn't
   name LyreBird's repository, which the patch tools clone (`git clone --no-hardlinks`) and read
   (HEAD, `git status`, `git apply --check`) before applying (§11.4; `lyrebird_patch.sh:47-51`,
   `:598-630`), and whose fake suite `test-real` runs on the applied tree. The fold's fourth bullet
   and rule 15 describe those reads and that run, so the third bullet now names them, for the lease
   patch only.
2. **§0 rule 2, first bullet:** its list of places left out the throwaway roots that §1.8.9,
   §9.8.1 and §11.4 prescribe (`/tmp/vp-*`, the e2e library under `%TEMP%`,
   `/var/tmp/vp-lyrebird-patch-*`; also `tempfile` roots in `tools/export_openapi.py:25`,
   `tools/lease_conformance.py:986`). One sentence names the system temp folders for tests and dev
   tools. (lb-patch-lease's follow-up suggests `/var/tmp` beside the clone, which this keeps legal.)
3. **§1.3:** "the UI orders `segments.delta` events that way" became "compares a
   `segments.delta`'s `updated_at` with its line's that way": the UI doesn't sort deltas, it drops
   one older than the line it holds (`booth.ts:103`).
4. **§1.5.4:** an as-built note in the style of §1.5.1's: `envcheck.py:476` gives `pass` with a
   `not_measurable` check, a code follow-up, not the contract.
5. **§1.7.1, model-server ports:** "bound only by servers that a real engine supervises"
   contradicted the table's own "M0 window 2 spike" rows and §17.5: in M0 only the window tool's
   ZONOS3 spikes bind 8686 and 8687 (`gpu_window.py:4621`), under the real lease (17.md:78, :470).
6. **§1.7.2:** the port-0 list gained `test_gpu_window_w2.py:348-351` and `server.ts:718` (the
   `--auth` instance). New bullet: LyreBird's own fake suite, which `lyrebird_patch.sh test`,
   `check-diff` and `test-real` run (§0 rule 15), binds LyreBird's test ports 8661–8664 (LyreBird
   `engine/tests/test_api.py:29`, `test_main.py:138`); the table says VoxPop never binds them, so
   the bullet says it is LyreBird's code under rule 15's exception.
7. **§1.8.8 Length:** "stays under 260" holds only for a short root (no root length is checked,
   §4.3), so it now says "under the default library root (28 characters)": 28 + 200 + 14 = 242.
8. **§1.8.8 Atomic writes:** added the no-hard-link fallback (a check, then `os.replace`;
   `library.py:318-333`, `nq.py:493-502`), so "fails if the name exists" isn't claimed as atomic
   everywhere.
9. **§1.8.9, first bullet:** "never use the real app home ...; T2 is the one exception" was
   contradicted by §9.8.1: tests and the dev engine run the installed environments from the real
   install home (`engine/py.sh`, `hostenv.py:107`). Now: they never write to the real app home and
   only run what is installed there, read-only; T2 is the one exception.
10. **§1.8.9, second bullet:** T2 also runs the real environments and takes the real app home's
    `engine.lock` (§9.7.3 item 4, and "the gate's machine is the real app home's"), not only the
    real lease and model cache.
11. **§1.8.9, third bullet:** `assert_not_real` resolves links on both sides (`roots.py:37-46`), and
    `<app home>/models` is a link to `E:\AI Models` (config-roots erratum, 2026-12-17; §4.3), so a
    test path into the real model cache isn't caught: stated inline as a code follow-up (15 below).
12. **§1.8.10:** a row for LyreBird's repository (cloned, read, the patch as its one write, and
    `test-real`'s run of its fake suite), and the intro's "writes to none of them" given that one
    exception; the uv row now says that `lyrebird_patch.sh` runs uv without §1.8.3's variables
    (lb-patch-lease; §11.4 already says so).

### Code follow-ups added by the check

- **Extends 6.** `db.APP_VERSION = "0.0.0"` is also passed to `premigrate_backup`
   (`db.py:184`), so a premigrate backup's sidecar `version` would be `0.0.0`, against §1.6's
   "appears in ... sidecars" (latent in M0: there is only schema v1).
- **Extends 4.** In `.gitattributes`, `*.diff -text` would only work after the
   `* text=auto` line, since later lines win; `*.diff text eol=lf` works anywhere. `*.svg text
   eol=lf` (icon-mark) is pending too; §1.8.8 names both as LF once added.
- **14.** `ui/e2e/harness.ts:31, 36, 122, 124, 203, 295, 308, 514` and
    `engine/tests/scenarios/test_fault_cuda_incident.py:233` hold lone cp1252 `§` bytes (0xA7),
    against §1.8.8's "Text files are UTF-8" (ui-shell fixed five other files). Transcode them;
    nothing checks UTF-8 today (`test_hygiene.py:88` decodes with `replace`).
- **15.** `engine/tests/helpers/roots.py:16-23`: add the real model cache
    (`<pw_dir>/.local/share/voxpop/models`, resolved) to `_real_roots`. The engine's fake mode
    already refuses it by resolved path (`config.py:255-256`); the test-side check doesn't.
- **16.** Owner's call: `setup/install.ps1:289` runs `npm ci` with npm's default cache
    (`%LOCALAPPDATA%\npm-cache`), a tool's default store under §0 rule 2's second bullet. Either
    set `npm_config_cache` under `%LOCALAPPDATA%\VoxPop`, or the rule names npm's cache as allowed.

### Left open

- **§14.7 vs §0 rule 3 and §1.5.4** (env-control): needs the consistency review or the owner (see
  Cross-section 4). Until then the spec contradicts itself.
- §0 rule 14's "No test can reach ... the real app home" reads as its data: tests run the installed
  environments from it (§9.8.1, §1.8.9 now says so). Left as is: a ground rule's words.
- §0 rule 1's marker attributes to the build what D15 (the owner's update) decided; what
  lb-patch-diff settled is the mechanism. It matches §11's opening word for word, so it is kept.
- `docs/STATUS.md:627-628` (session rules) still says the patch "is shown to the owner as a diff
  before it's applied", superseded by its own lines 51-56 (D15). Not a SPEC file.
- This Windows working tree has 55 `.py` files with CRLF (the index is LF, `.gitattributes` says
  LF): working tree only, no spec change; a fresh checkout writes LF.

### Cross-section (from the check)

4. **§14.7 (conflict, now live):** the §14 fold applied env-control ("passes when every applicable
   check is `pass` or `not_measurable`"), which contradicts §0 rule 3 and §1.5.4; §0's preamble
   makes the ground rule win. Revert to "passes only if every applicable check passes" and keep
   `envcheck.py:476` as a code follow-up (the environment `not_measurable`, with the check's
   reason, when a check is and none failed), unless the owner amends §0 rule 3 and §1.5.4.
   §1.5.4 now carries the as-built note.
5. **§20:** list the two owner-review markers this fold added, §0 rule 1 (lb-patch-diff, the same
   decision as §11's opening) and §1.2.3 (arbiter-core and arbiter-hosts, the same as §8.4's),
   since pre.md says §20 lists every one.
6. **§9.7.3:** §1.8.9 now says T2 takes the real app home's `engine.lock`; as built
   `tests_gpu/conftest.py:64-66` leaves `~` unexpanded, so the gate locks
   `engine/~/.local/share/voxpop/engine.lock` (already s2-s3's cross-section note).
7. Items 2 and 3 above are done: 14.md now names `$VOXPOP_CLONE_SOURCE` (§14.6 step 1) and uv's
   minor-version link in `<app home>/python/` (§14.2).
