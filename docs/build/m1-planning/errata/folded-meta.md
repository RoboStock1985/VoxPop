# Errata folded into SPEC §19, §20 and the opening (spec-work/19.md, 20.md, pre.md), and PLAN §5.4

Folder for the meta sections: §19 Module map, §20 Open questions and decisions, the opening
(`pre.md`: title, how to use the spec, contents), and PLAN §5.4 (lines 360–379 only). Started
2026-12-23 (UTC). Only `spec-work/19.md`, `spec-work/20.md`, `spec-work/pre.md`, PLAN §5.4 and this
ledger are edited.

**Status: complete (second run, 2026-12-23, 06:01–06:35Z).** All 26 items have a row: 14 applied,
3 code follow-ups, 9 rejected (already in spec, superseded, or nothing in these files); none partly.
The first run (cut off about 02:25Z) had edited `pre.md` (version line, citations, decisions
bullet), `19.md` (the whole module map) and PLAN §5.4; `20.md` was untouched. The second run checked
those edits against the code and `m0-units.json`, corrected them where needed, and wrote §20
(status, open questions, the draft-1 index regenerated, the M0 build's owner-review table).
Resume note: nothing is left to do here; if §0–§19 change again before assembly, regenerate §20.2
(below).

## Ledger

| Errata file and item | Kind | Outcome | Where | Note |
|---|---|---|---|---|
| m0-fake-exit.md 2 (PLAN §15 "Done when": the fake part) | already_in_spec (primary, owner review) | rejected (already in spec; listed in §20.3) | §20.3 (PLAN group) | Each part has its SPEC home: §9.10 (slice), §9.11 (fault tests), §9.7.2 (T1 self-checks without a CUDA context), §17.4/§17.5 (preflights re-run `envcheck --mode full`). PLAN §15 is outside these files, and there is no rule in §19/§20/pre to mark. |
| skel-engine-paths.md 1 (§1.1.1/§19: library.py shape) | superseded (secondary) | rejected (superseded) | §19.1 `library.py` row, unchanged | `library.py:113-145` (`check_rel`, `make_stored`, `parse_stored`) implement §1.8.8; `:289-292` `_work`; no licence-defaulting `write_sidecar` is left (the only one is `fake_tts.py:352`). |
| registry.md (§1.1.4: control and tools are environments, not hosts) | spec_gap (secondary) | applied (§19's part) | §19.1 `registry.py` row | `registry.py:363-367` (`HOSTS`). The §1.1.4 sentence is fold:s0-s1's. |
| registry.md (revisions are constants in registry.py, tested against setup/models.lock.json) | spec_gap (primary) | applied | §19.1 `registry.py` row | `registry.py:297-300`; `test_revisions_match_lock` (`engine/tests/test_registry.py:24-27`). §14.9's sentence: fold:s14 (applied there). |
| ui-keyboard.md 1 (Review key map guessed; Lab has none) | code_followup (secondary) | code follow-up | §19.7 `lib/keyboard.ts` row, unchanged | `ui/src/lib/keyboard.ts:41-51` (M1c, inactive in M0) guesses the Review keys; PLAN §4.3 (`PLAN.md:225-234`) lists them and §18.10.3 already defers to it. Rename the actions to PLAN's for M1c. No Lab bindings (M4a). |
| w2-env-voxcpm2.md 7 (sdist-only dependencies built at sync) | spec_gap (secondary, owner review) | rejected (nothing in these files; listed in §20.3) | — (§14.5, fold:s14) | Nothing in §19/§20/pre needs it: §19.4's `voxcpm2` row stays "resolved (a window 2 spike)". fold:s14 added the sdist paragraph to §14.5 (`14.md:334`). Row in §20.3. |
| admission.md (§10.7.4 against §12.4.6: RAM keyed by model or by engine) | spec_gap (secondary, owner review) | applied (§20's part) | §20.1 question 9 | The markers are in §10.7.4 (fold:s10-s11) and §12.4.6 (fold:s12). M0 stores neither figure (`wiring.py:391`, `admission.py:606-611`). |
| admission.md (gpu.vram_check superseded by admission) | code_followup (secondary) | code follow-up | — | `gpu.vram_check` and `VramCheck` (`gpu.py:696-731`) have no caller in `voxpop_engine`; only `tests/test_gpu.py:428-432` uses them. Delete both, leaving `admission.py` as §10.7's one implementation. |
| nq-worker-fake.md 11 (§8.3 step 8 and §19: the real NQ adapter contract) | spec_gap (secondary, owner review) | applied (§19's part) | §19.1 `nq_worker.py` row; §19.2 `backends/faster_whisper.py` row | `nq_worker.py:214` (`AsrAdapter`), `:289-304` (`load_adapter`), `:778-780`; `faster_whisper.py:585-600`. The contract and its marker: §8.15 (fold:s8) and §16.2 (fold:s15-s16). |
| lease-locking.md (§10.3.7 sections shorter than the 0.1 s check) | spec_gap (secondary, owner review) | applied (§20's part) | §20.1 question 8 | §10.3.7's *Limit* bullet and marker are fold:s10-s11's (`10.md:322-328`); `lease.py:1430-1463`; `followups-open.md` §7. |
| app-core.md (Engine) | already_in_spec (secondary) | rejected (already in spec) | §19.1 `app.py` row | `app.py:415` (`parts`), `:436`, `:462`, `:474-478`; the row already names them. |
| app-core.md (routes/) | already_in_spec (primary) | rejected (already in spec) | §19.1 `routes/__init__.py` row | `routes/__init__.py:16-31`; the row gives the order and the catch-all. |
| routes-state.md (no `app.py` change needed) | already_in_spec (secondary) | rejected (already in spec) | §19.1 `routes/state.py` row | `routes/__init__.py:16` `MODULES`. |
| spec-module-map.md (§19 "_Pending._" filled in; origin letters) | already_in_spec (primary) | applied (classifier overruled: checked and corrected) | §19 legend; origins in §19.1, §19.4, §19.5, §19.7 | Every row checked against `m0-units.json` and §2.1. Corrected: `setup/setup-engine.sh` R (§2.1); `setup/download-models.sh` E (§2.1: in the repo before M0, changed by env-resolved); `host_pool.py`, `sql/schema_v1.sql`, `kit/Icon.tsx` and `kit/icons.ts`, `setup/python.lock.json` and `setup/env_tools.py` R (their units mark the LyreBird source "replaced"); `tools/lease_conformance.py` and `tools/lyrebird_patch.sh` N (their units' LyreBird "sources" are the files they patch or test, not code copied into VoxPop). |
| spec-module-map.md (§2.1 / §19 extra folders) | already_in_spec (primary) | applied (classifier overruled) | §19.8 | fold:s2-s3 now draws `docs/build/`, `engine/tests_gpu/` and `patches/` in §2.1, so §19.8's list of undrawn folders drops them; `patches/lyrebird-gpu-lease-v1.diff` is named. |
| spec-module-map.md (unit owners follow `m0-units.json`) | already_in_spec (primary) | rejected (already in spec; checked) | §19 legend | The unit column of every row matches `m0-units.json` (checked by script). |
| spec-module-map.md (scope of the table) | already_in_spec (primary) | rejected (superseded by v1.1's map) | §19.6, §19.7 | v1.1 lists the launcher and UI modules too; tests stay summarised by folder (§19.8). |
| skel-engine-media.md (SPEC §9/§19 `test_auth` copied faithfully) | superseded (secondary) | rejected (superseded) | — | `engine/tests/test_auth.py` now holds only `AuthManager` unit tests; no `test_api` import is left. |
| backend-faster-whisper.md 14 (`python -m voxpop_engine.nq_worker` imports itself twice) | code_followup (secondary, owner review) | code follow-up (listed in §20.3) | — | Still the shim: `faster_whisper.py:61-73` (`_one_nq_worker_module`); `nq_worker.py:1033-1034` unchanged; `AsrAdapter` still in `nq_worker.py:214`. Fix it in `nq_worker.py` (or move `AsrAdapter` beside `TtsAdapter` in `backends/__init__.py`), drop the shim, add a real-mode subprocess test. |
| w1-decide.md 1b (capability manifest: location and format) | spec_gap (secondary, owner review) | applied (§19's part) | §19.1 `capabilities/chatterbox.json` row | `registry.py:411` `DEFAULT_CAPABILITIES_DIR` is `<repo>/capabilities/`, so the measured file isn't read (code follow-up, registry D6 and w1-decide 1a). Format: §8.6 (fold:s8, `08.md:280-297`); location: §15.8 (fold:s15-s16). |
| w2-build-zonos3-ggml.md 8 (the build files to review) | spec_gap (secondary) | applied (§19's part) | §19.4 `setup/envs/zonos3/` row | `setup-engine.sh:686-688`, `:761`. §14.4's `reviewed` row (fold:s14) and §17.5 item 3 (fold:s17) carry the rule. |
| arbiter-hosts.md (§19 where the wiring lives) | spec_gap (secondary) | applied | §19.1 `host_pool.py` and `wiring.py` rows | `host_pool.py:1741-1777` (`GpuStack`), `:1780` (`wire_gpu`); `wiring.py:702-707`. §8.13's bullet: fold:s8 (`08.md:1172`). |
| chatterbox-patches.md (§15.3, §15.12: where the module lives) | spec_change (secondary, owner review) | applied (§19's part) | §19.2 `backends/chatterbox_patches.py` row | The §15.3 path and its marker: fold:s15-s16 (`15.md:76`). No `hosts/` package exists. |
| machine-baseline.md 4 (PLAN §5.4 vs reality: CUDA 12.8) | spec_change (primary, owner review) | applied | PLAN §5.4, CUDA bullet | Checked read-only in WSL on 2026-12-23 06:07Z: `ls /usr/local` lists `cuda`, `cuda-12`, `cuda-12.8`, `cuda-13`, `cuda-13.3`; `readlink -f /usr/local/cuda` is `/usr/local/cuda-13.3`; nvcc 12.8.93 and 13.3.33. On 2026-12-10 12.8 had no nvcc (the note's "Reading"); the owner installed the toolchain on 2026-12-15 (`STATUS.md:169-170`, `:496-503`; w2-build-zonos3-ggml 1). PLAN isn't SPEC, so no inline marker; the row is in §20.3. |
| machine-baseline.md 5 (PLAN §5.4's reading of the LiveKernelEvent entries) | already_in_spec (primary, owner review) | applied (classifier overruled: citation and facts added) | PLAN §5.4, Windows GPU logs bullet | The note confirms PLAN's reading (its §3 and "Reading"); the bullet cites it and adds the `nvlddmkm` faults on record. |
| machine-baseline.md 8 (PLAN §5.4's disk figures give no unit) | spec_change (primary, owner review) | applied | PLAN §5.4, Disk bullet | The task's figure, "about 468 GB free of 2,047 GB (2026-12-22)", with 2026-12-10's 516.5 GB (481.1 GiB) and "GB means 10⁹ bytes". §17.2's Disk row already gives GiB and bytes (fold:s17). |

## The four owned tasks

| Task | State | Note |
|---|---|---|
| (a) `pre.md` version line and status words | done (first run; checked) | The version line is the given text; status: "M0 was built against it, and the owner still reviews it". Also: citations name VoxPop's own code as built; the decisions bullet explains the "*Decided in the M0 build*" marker and points to §20.1–§20.3 (its `<unit>` escaped so it renders). Nothing else changed. |
| (b) §19 module map | done (first run), checked and corrected (second run) | Every file under `engine/voxpop_engine/` (with `backends/`, `capabilities/`, `paid/`, `routes/`, `sql/`), `engine/`'s scripts, `setup/`, `tools/`, `launcher/` and `ui/src/` is listed; every § reference resolves to a heading; units match `m0-units.json`. |
| (c) §20 | done (second run; regenerated at the end, see below) | New status paragraph (v1.1; M0 finished 2026-12-16; the errata and ledgers). §20.1 Open questions: 17 rows, every "(§20)" pointer in §0–§19 plus the questions the folds sent here; 3 marked **Answered** (§9.8.1 e2e-harness; §10.4.4 helpers-nokill, by §3.3; §14.3 hostenv/env-python, `CUDA_CACHE_PATH`). §20.2: draft 1's "*Decided here:*" index regenerated from the folded section files (185 markers; draft 1's list of 184 quoted line fragments, several stale, as check:s12 and check:s13 noted). §20.3: the 565 owner-review items of ALL_OWNER_ITEMS (61 units), grouped by first section, with unit, sections, the classifier's kind and the decision. |
| (d) PLAN §5.4 | done (first run), refined (second run) | Cites the 2026-12-10 note; CUDA: 12.8 and 13.3 at `/usr/local`, `/usr/local/cuda` → 13.3 (checked 2026-12-23), the owner's 2026-12-15 install (all six packages), the 12.8 view and g++-14, ggml with 13.3; Disk: the given figure; GPU logs: confirmed, with the `nvlddmkm` faults; sysmem fallback: "only NVAPI's driver settings could read it" (machine-baseline 2). Only §5.4 changed (`git diff`). |

## How §20.2 and §20.3 are made

Both are generated, then joined with the hand-written status and §20.1 (scripts kept in the
session's scratchpad, not in the repo):
- §20.2: every `*Decided here:*` in `spec-work/00.md`–`19.md`, outside code blocks, with its
  subsection; the entry is the marker's sentence, preceded by the sentence before it when the
  marker starts a sentence, followed by the next one when the marker's own text is under 70
  characters; table rows give their first cell; entries over 480 characters are cut with "…";
  `<` and `~` outside code spans are escaped.
- §20.3: every item with `owner_review: true` in `errata/classified-1.json`…`-8.json` (565, the
  same list and order as the task's ALL_OWNER_ITEMS), grouped by the top-level section of its
  first target (PLAN targets last), sorted by that target; the decision is the classifier's
  one-line summary with `|` escaped, and `<`, `*` and `~` escaped outside code spans.
- If §0–§19 change after this fold (the §2–§3, §14 and §17 folds were still running), re-run the
  same extraction for §20.2; §20.3 depends only on the classified files.

## Code follow-ups (no spec change)

- admission: delete `gpu.vram_check` and `VramCheck` (`gpu.py:696-731`) and their test
  (`tests/test_gpu.py:428-432`); `admission.py` is §10.7's one implementation.
- ui-keyboard 1: M1c's Review actions in `ui/src/lib/keyboard.ts:41-51` follow PLAN §4.3
  (`nextFlag`/`prevFlag`, `markIssue`, `circle`, `abCompare`, `pickup`).
- backend-faster-whisper 14: fix `python -m voxpop_engine.nq_worker`'s second import in
  `nq_worker.py` (or move `AsrAdapter` to `backends/__init__.py`), drop the shim
  (`faster_whisper.py:61-73`), and add a real-mode subprocess test.
- registry D6 / w1-decide 1a (named in §19.1's capabilities row): `registry.DEFAULT_CAPABILITIES_DIR`
  (`registry.py:411`) points at `<repo>/capabilities/`; the manifest is in
  `engine/voxpop_engine/capabilities/`.
- §19's **W** note and §8.15 (check:s8): `code_sha256` doesn't cover `gpu.py`, `hostenv.py`,
  `config.py`, `credentials.py` (imported at module level by `fake_device.py` and `server_shim.py`)
  or `config.py`, `lifecycle.py`, `envcheck.py` (imported inside functions): list them, or leave
  them out on purpose.
- ui-shell (§19.7's `App.tsx` row): mount `SettingsDrawer` instead of the placeholder drawer
  (`App.tsx:75-77`).
- §20.1 question 4 (seen by fold:s2-s3): `backends/faster_whisper.py:261` reads `nvidia-smi` with
  `subprocess.run(…, timeout=10)`, which SIGKILLs on a timeout (§3.3).
- Seen here: a stray, untracked `engine/~/.local/share/voxpop/engine.lock` in the repo, from
  `tests_gpu/conftest.py`'s unexpanded `~` (w1-parity-smoke 6; fold:s2-s3's cross-section list).

## Cross-section (outside these files)

- §1.8.3 (fold:s0-s1): add the `CUDA_CACHE_PATH` row, `<app home>/cache/<env>/nv` (§20.1 question
  6; `hostenv.py:73-75`, `setup-engine.sh:27`).
- §10.4.4 (fold:s10-s11): its "CPU helpers are outside this section: open questions, §20" can now
  point at §3.3 (§20.1 question 4, answered).
- §1.2 (M1a's spec): `estimate_id` (§20.1 question 2).
- §10.9.6 (fold:s10-s11 or M1's spec): "Release the GPU lease anyway (§6)" has no route
  (§20.1 question 12).
- §5.4.5 and §14.8 (fold:s5, fold:s14): one rule for `PYTHONDONTWRITEBYTECODE` against
  `PYTHONPYCACHEPREFIX` (§20.1 question 13).
- PLAN §5.4's OS line still says Windows 11 Home 26200 (the 2026-12-10 baseline's 26200.9974);
  `ver` gave 10.0.26300.10251 on 2026-12-23. Not changed: the task named only the CUDA, disk and
  citation changes for PLAN §5.4.

## Check (independent, 2026-12-23)

**State: complete** (about 14:15–14:50Z). The four files as the fold left them are kept in the
session scratchpad (`chk19/*.before-check.md`), and `chk19/` holds the check scripts.

### Corrections made in the four files

- §20.2: regenerated with the folder's own generator (`gen/gen20.py`) from the section files as
  they stand now. Two entries were stale, because §3.3 and §14.4 changed after the fold generated
  §20.2 at 06:28Z (`03.md` at 06:31Z; `14.md` at 06:41Z and again at 14:24Z). Still 185 entries.
- §19.1 `registry.py`: `test_revisions_match_lock` is at `tests/test_registry.py:26-29`, not
  `:24-27`.
- §19 **W** note: `gpu.py` also imports `helpers.py` at module level (`gpu.py:40`), so `helpers.py`
  joins the unhashed modules (§8.15 needs the same, cross-section).
- §19.1 `hostenv.py`: it doesn't read the locks; `build` adds §14.8's per-host settings and the
  `extra` its caller passes, and `worker_client.py:855-868` passes the lock's `host_env`; the row
  also names `tool_env`.
- §19.1 `capabilities/chatterbox.json`: the engine offers no param but `seed`, and the Booth
  refuses any other with `param_not_supported` (`registry.py:470-471`, `routes/booth.py:100-116`).
  Reading the file wouldn't change that: its only probes, `exaggeration` and `cfg_weight`, show
  no effect.
- §19.1 `interop.py`: the PowerShell runner also serves the evidence trail's Windows events
  (`evidence.py:973-985`; §10.10.3 added). `wiring.py`: names `build` (step 13) and
  `host_pool.wire_gpu` (`wiring.py:702-707`), and cites §8.13.
- §19.3 `engine/selfcheck.sh`: it checks only `control`, `chatterbox` and `nq` (exit 2 for any
  other name), not every environment.
- §19.4 `setup/envs/voxcpm2/`: names its sdist-only dependencies built at sync and noted in
  `reviewed`, and cites §14.5 (w2-env-voxcpm2 7), as the `chatterbox-v3` and `zonos3` rows name
  theirs.
- §19.8: `engine/tests_gpu/` has no gpu marker; T2 runs only with `--gpu` behind the conftest's
  gate (`tests_gpu/conftest.py:42-48`, `:127-136`; check:s2-s3). `ui/mock/` is also §9.13's (the
  mock server). `docs/api/` is dropped from "Folders §2.1's tree doesn't draw": §2.1 now draws
  `docs/api/openapi-v1.json` (fold:s2-s3, check:s2-s3).
- `pre.md`: "M0 is built against it" now reads "M0 was built against it", as the status line says.
- PLAN §5.4, OS and GPU lines: the fold's new opening says "Lines that have changed since
  2026-12-04 give their own date", but both had changed without a date. Windows is now build
  26300 (26H2; `ver` gives 10.0.26300.10251 on 2026-12-23; GPU window 1's §17.2 baseline already
  read 26300.9974 on 2026-12-16), and the driver is 617.68 (that baseline and the guard's
  `idle_baseline`, `docs/research/2026-12-16-gpu-window-1.md:167`; WMI's 32.0.16.1768 on
  2026-12-23), where both lines said 26200 and 610.62. Both lines now give the new value with its
  date and the old one. This settles the folder's cross-section note on the OS line.
- PLAN §5.4, GPU logs: "a burst of Id 13 on 2026-07-11 and one Id 153 on 2026-09-25" left out the
  2026-07-01 burst. The note's raw output counts 584 `nvlddmkm` events (Id 13 ×511, Id 153 ×72,
  Id 14 ×1); read-only `Get-WinEvent` on 2026-12-23 dates them: 71 on 2026-07-01 (Id 153 ×69, Id 13
  and Id 14 once each), 512 on 2026-07-11 (Id 13 ×510, Id 153 ×2), one Id 153 on 2026-09-25, and
  none since. The line now says so.
- §20 status: "(v1.1, 2026-12-23)" contradicted `pre.md`'s version line (v1.1 · 2026-12-22); it
  now reads "(v1.1)".
- §20.1: question 5 had no status word; it is **Answered** by the spec's own layout (draft 1
  already had §8.17, §12.11, §13.13, §14.10 and §18.13), and the opening now says an answer can
  come from that layout as well as from an M0 unit. Question 4 cites `helpers.py:30`, `:172-191`
  (the SIGTERM, grace and abandon code), not only the exception classes at `:30-53`.
- §20.3's opening now says what **Decision** is: the classifier's summary as the unit recorded
  it, which the fold, a later unit or the machine may since have overtaken (the PLAN rows'
  "cuda-12.8 has no nvcc" is history now), with the section stating the current rule.
- §19 opening: "every module M0 built" → "every module and script in the tree at M0's exit",
  since §19.4 lists the four pre-M0 setup files.
- §19.8's paragraph is reflowed after these edits; nothing else in it changed.

### What I verified

- **§19, every row** (scripts in `chk19/`): every file under `engine/voxpop_engine/`, `engine/`'s
  scripts, `setup/` (top level and `envs/`), `tools/`, `launcher/` and `ui/src/` has a row, and no
  row names a missing file (`launcher/VoxPop.exe` is the **G** line under §19.6). Every unit cell
  matches `m0-units.json`'s `owns`, folder rows included. Every origin follows the legend (A, R
  or N from the unit's `lyrebird_sources`, with the stated K, E, N and G exceptions) and §2.1
  wherever §2.1 names the file. Every **W** mark equals `protocol.WORKER_MODULES` plus
  `backends/*.py` (`protocol.py:187-190`). Every § reference resolves to a heading. Every class or
  function a row names exists in its module, and each responsibility matches the module's
  docstring and code; the ones that didn't are corrected above.
- **Applied items:** registry §1.1.4 (`registry.py:363-367`) and the revision constants
  (`:297-300`; the test line fixed); nq-worker-fake 11 (`nq_worker.py:214`, `:289-304`,
  `:778-780`; `faster_whisper.py:585-600`); w1-decide 1b and registry D6 (`registry.py:411`,
  `:445`, `:456-472`; no `<repo>/capabilities/`, and nothing sets `parts["capabilities_dir"]`);
  w2-build-zonos3-ggml 8 (`ggml-build.json` has `reviewed` and `reviewed_commit`;
  `setup-engine.sh:686-688`, `:761`); arbiter-hosts (`host_pool.py:1741-1780`, `wiring.py:702-707`);
  chatterbox-patches (module level is the standard library and `voxpop_engine` only; torch and
  perth inside functions, `chatterbox_patches.py:495`, `:513`); the origin corrections (each
  against `m0-units.json` and §2.1); admission and lease-locking (§20.1 questions 9 and 8, against
  `wiring.py:391`, `admission.py:167-172`, `:606-611` and the lease-locking erratum, whose
  "doing only the first half" case question 8 states as one app alone); machine-baseline 4, 5 and
  8 (read-only: `ls /usr/local`, `readlink -f /usr/local/cuda` → `/usr/local/cuda-13.3`, both
  `bin/nvcc`, the six packages installed per `dpkg-query`, g++ 15.2.0, glibc 2.43; the disk
  figure is the main session's own reading at 2026-12-22 14:26Z, "C: free 468 GB of 2,047 GB",
  decimal like its total; C: read 482.4 GB, 449.2 GiB, free at 14:40Z on 2026-12-23).
- **§20.1:** every "(§20)" pointer in draft 1 (8, in §5, §6, §9, §10, §12, §13, §14, §15) and in
  the folded §0–§19 (11) has its question; each question's facts match its erratum and the code
  it cites; each owner question has its row in §20.3, as the opening says.
- **§20.2:** regenerated (above); 185 entries, as many as there are markers outside code blocks
  in `00.md`–`19.md` (one split over two lines in `04.md`).
- **§20.3:** all 565 rows match the 565 `owner_review` items of `errata/classified-*.json` by
  unit and summary, with the same sections and kind, under the group of their first target;
  each group's count is right. Each of the 292 inline "*Decided in the M0 build (…)*" markers in
  `00.md`–`19.md` names a unit with a row in §20.3 (the §8.4 one, arbiter-core and arbiter-hosts,
  under §1.2.3, where the same decision is), so `pre.md`'s "§20 lists every one" holds.
- **`pre.md`:** the contents table matches the 21 section headings; the decisions bullet's marker
  matches the form the folds used; `\<unit>` renders; nothing else needed a change.
- **PLAN §5.4:** `git diff` shows changes inside §5.4 only (lines 360–392 now); every line under
  100 characters.

### Verdicts on the fold's rejected items and code follow-ups

- All nine rejections hold. m0-fake-exit 2: §9.10, §9.11, §9.7.2 and the §17.4/§17.5 preflights
  exist and cover the parts; PLAN §15 isn't in these files. skel-engine-paths 1: `library.py:113-145`,
  `:289-292`; the only `write_sidecar` is `fake_tts.py:352`. app-core (Engine): `app.py:415`,
  `:436`, `:462`, `:474-478`, and §6.5's `stopping` (`app.py:515`). app-core (routes/),
  routes-state: `routes/__init__.py:16-31`. spec-module-map (owners, scope): checked by script;
  v1.1 lists the UI and launcher. skel-engine-media: `tests/test_auth.py` imports only
  `voxpop_engine.auth`. w2-env-voxcpm2 7: the rejection holds (no rule here needs it), but the
  check named the sdists in §19.4's `voxcpm2` row anyway, for parity with its neighbours.
- All eight code follow-ups hold (each re-read in the code): `gpu.vram_check` has no caller in
  `voxpop_engine` (admission's `_vram_check` is its own); `keyboard.ts:41-51` against PLAN §4.3
  (`PLAN.md:225-234`); the shim at `faster_whisper.py:61-73` with `nq_worker.py:1033-1034`
  unchanged; `registry.py:411`; `code_sha256` (plus `helpers.py`, above); `App.tsx:75-77`;
  `faster_whisper.py:258-265`; the stray lock file. Two of the fold's follow-up texts need
  correcting:
  - admission: `gpu.vram_check`'s tests are five, `tests/test_gpu.py:427-477`, not one at
    `:428-432`.
  - The stray `engine/~/.local/share/voxpop/engine.lock` is not untracked: it is committed (empty,
    in `661b16f`), so removing it is a change to commit, beside fixing `tests_gpu/conftest.py`'s
    unexpanded `~`.

### Left open

- §20.2 is current with `00.md`–`19.md` as of 14:45Z (`14.md` last changed at 14:24Z, perhaps by
  the §14 check, which may still be running). If any section file changes before assembly, rerun
  `python gen/gen20.py <m1-planning> <out>` (session scratchpad) and replace §20.2's body with
  `out/20-2.md`'s.
- §1.8.3 still lacks the `CUDA_CACHE_PATH` row (§20.1 question 6 says so); it belongs to the
  §0–§1 fold or the review.

### Cross-section (outside these files)

- §8.15: its list of unhashed package modules needs `helpers.py`, which `gpu.py` imports at
  module level (`gpu.py:40`).
- §12.11 and §13.13: "for the reuse-note errata (§20)" points at §20 for nothing now; §20.1
  question 5 says each section keeps its own, so the "(§20)" can go.
- The folder's other cross-section notes stand (§1.8.3 `CUDA_CACHE_PATH`; §10.4.4's CPU-helpers
  pointer to §3.3; §1.2 `estimate_id`; §10.9.6's lease release; §5.4.5 against §14.8), except the
  PLAN §5.4 OS line, which this check fixed.
