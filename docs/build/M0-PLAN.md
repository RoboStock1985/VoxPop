# VoxPop — M0 build plan

Written 2026-12-09 by Claude, for the owner's review. The owner was away and said "make sensible decisions without asking - we can always fix later", so this plan decides wherever it had to and lists each decision below.

- **Contract:** `docs/SPEC.md` v1 draft 1. **Plan:** `docs/PLAN.md` v0.3, §15 (M0). **Status:** `docs/STATUS.md`.
- **Machine-readable copy:** `docs/build/m0-units.json`, the same units in the same order; the runner reads it.
- **Size:** 146 units in 17 phases, about 2022 minutes (34 hours) of focused work, plus build and GPU wall time. 11 units are gpu units; they come last.
- **Restarts:** every unit leaves a marker in `docs/build/`; a new session reads the markers and carries on ("Running the units and restarting" below).

## Contents

- How to read a unit
- Rules for every unit
- Running the units and restarting
- GPU units: rules G1–G5
- Decisions taken in this plan (owner to review)
- Spec errata found while planning
- Inputs saved for the build
- What the owner will be asked for
- Phases at a glance
- The units, phase by phase
- Appendix A: module map (the draft of SPEC §19)

## How to read a unit

Each unit is about 10–15 minutes of focused work: one module, or a small cohesive set of files, with its tests.

| Field | Meaning |
|---|---|
| id | a stable name; never reused or renumbered |
| deps | units that must be done first. They always appear earlier in the list |
| owns | files only this unit creates or rewrites. A path ending in `/` owns that folder's contents. `<YYYY-MM-DD>` is the date the unit runs |
| also edits | files owned by an earlier unit that this unit changes. The unit always depends on that owner. `docs/SPEC.md` has no owner: units that fix it list it here |
| spec | the SPEC sections it implements, with the points and decisions that matter most. These are pointers: the unit reads the sections themselves, for example `python docs/build/spec_excerpt.py 14.2 14.3`, which prints only those sections |
| from LyreBird | files copied or adapted, read only through `git -C c:\repos\MusicPrompter show b9f631f:<path>` (SPEC §2.2) |
| tests | the exact commands that must pass, run from Git Bash on Windows. Engine tests run in WSL in `control` (SPEC §9.13); UI tests run with npm on Windows |
| done when | the acceptance criterion |
| gpu | true only for a unit that may load a real model or take the real GPU lease |

## Rules for every unit

1. **Fakes only.** Tests and development use fake workers (SPEC §9). Nothing loads a real model, touches the real GPU lease or calls a paid API, except a gpu unit. T1 self-checks import libraries but create no CUDA context and open no weights.
2. **No paid API calls**, ever, in M0 (cloud accounts, PLAN §19.5, are still open).
3. **No commits.** The owner commits. Units leave their changes in the working tree.
4. **ChapterStream is never modified.** Its Chatterbox environment is only read, once, by `env-parity`.
5. **LyreBird is modified only by `lb-apply`**, and only with the patch's files. Every other unit reads LyreBird through `git show b9f631f:<path>` or works in a throwaway clone under `/tmp`.
6. **Never** `wsl --shutdown` or `wsl --terminate`, and never kill a process VoxPop didn't start (SPEC §0 rule 11).
7. **Decide and record.** Where the SPEC is silent or contradicts itself, the unit picks the option that keeps the SPEC's intent, records it in its done marker, and logs a mismatch in `docs/build/spec-errata/<unit id>.md`.
8. **Green tree.** An engine unit is done only when its own tests and then the whole T0 suite pass (`engine/py.sh -m pytest -q`); a UI unit, when `npm test && npm run build` pass.

## Running the units and restarting

All state lives in files under `docs/build/`, so any session, or a workflow resumed after a usage limit, can pick up where the last one stopped.

| Path | Written | Holds |
|---|---|---|
| `m0-units.json` | by this plan | the units, in order |
| `running/<id>.json` | when a unit starts | its start time, session and attempt number |
| `done/<id>.json` | when its acceptance holds | finish time; each test command with its exit code and last lines; the files it changed, with SHA-256; the decisions, errata and owner-pending items it recorded |
| `blocked/<id>.json` | when it can't go on for an outside reason | the reason, the readings or evidence, and what clears it |
| `spec-errata/<id>.md` | by the unit | each SPEC mismatch it found and how it settled it |

Markers are written atomically (`.part`, then rename). The runner:

1. **Reads the state.** A unit is done only if `done/<id>.json` exists. A `running/` marker with no `done/` marker is an interrupted unit: it is run again from the start.
2. **Picks units in list order:** the next unit whose deps are all done, that isn't done or blocked, and whose owns and also-edits don't overlap those of a running unit. At most three run at once. A gpu unit starts only when nothing else runs, and nothing else starts while it runs.
3. **Runs test commands one at a time across units**, under one lock: live engines bind fixed ports (8690–8694), `npm run build` writes `ui/dist`, and the launcher's self-test shares 8694 with the e2e suites.
4. **Marks a unit done** only when every one of its test commands passes and its acceptance holds.
5. **Retries blocked units** at the start of each session; a gpu unit repeats its idle check first.
6. **Updates STATUS.md's M0 row** at the end of each phase (done, blocked and next units). Units never edit STATUS.md.

Every unit can be run again from the start:

- it rewrites the files it owns from scratch, and checks each also-edit before making it, so a second run changes nothing twice;
- steps with outside effects check first: `setup-engine.sh` skips an environment whose stamp matches its lock; `lyrebird_patch.sh prepare` makes a fresh clone and re-applies the saved part diffs; `apply-real` finds an applied patch with `git apply --check -R`; `gpu_window.py run --from <step>` resumes a window from `window.json` and moves an unfinished step's folder aside rather than deleting it;
- nothing is deleted outside the unit's own files and its temporary roots.

If a session or the usage allowance ends mid-unit, nothing needs saving by hand: the markers are the resume point. A unit that finds it must change a file outside its owns and also-edits stops, records the conflict in its `running/` marker, and the runner adds a small follow-up unit (a new id, placed after the file's owner) rather than widening the unit.

## GPU units: rules G1–G5

- **G1, the idle check**, first in every gpu unit and before anything touches the card:
  - Windows `nvidia-smi.exe` through WSL interop: `--query-gpu=utilization.gpu,memory.used,memory.total --format=csv,noheader,nounits` five times, 1 s apart, and `--query-compute-apps=pid,process_name,used_memory --format=csv,noheader`;
  - a read-only process scan on both sides (WSL `/proc/*/cmdline`; Windows `Get-CimInstance Win32_Process`) against SPEC §10.8.5's table: ChapterStream's GPU servers, backend and Qwen service; LyreBird's engine, workers and `LyreBird.exe`; ComfyUI; and any other compute app;
  - idle means no such process, no compute app but the desktop's, utilisation at most 10 % (after window 1: within the baseline's p95 plus 10 points), and memory.used at most 4,096 MiB (after window 1: the guard reports `clear`);
  - busy: check again every 30 s for up to 10 minutes. Still busy: stop, write `blocked/<id>.json` with the readings and the processes found, and start nothing.
- **G2, the go-ahead.** The owner's standing permission of 2026-12-08 (STATUS.md: "you can run GPU tests") stands in for each window's go-ahead. Only after G1 passes does the unit set `VOXPOP_GPU_WINDOW` to the UTC date. The window's request note quotes the permission.
- **G3, one GPU process at a time.** The window runner holds the real lease for every GPU-heavy step; one host process at a time (Tier 1). The CPU judge runs beside a TTS host only where SPEC §17.4 says so (`golden_b`), with no CUDA device visible.
- **G4, never:** `wsl --shutdown` or `--terminate`; killing a process VoxPop didn't start; killing a host inside a GPU section; a paid call; touching ChapterStream.
- **G5, incidents.** A fatal CUDA error stops the window's GPU steps (SPEC §10.9). If VRAM doesn't settle, the GPU is wedged: the unit stops as blocked ("the owner must restart WSL") with the lease left held. A hung host is never killed: the unit waits until its cap, then is blocked with the host left running for the owner's choice.

## Decisions taken in this plan (owner to review)

- **D1.** **Phase order** follows the brief, with three refinements. GPU safety is split into its core (lease, fake device, guard, evidence, admission, arbiter, incidents, sweep: tested with stubs) before schema v1, and its wiring to fake hosts (`arbiter-hosts`) after the worker protocol, because the arbiter can't run end to end before hosts exist. The take pipeline (scheduler, take writer, NQ gate v0, recovery) sits between the worker protocol and API v1. Window tooling, tested on fakes, sits between the environments and the LyreBird patch, because the machine baseline runs through `gpu_window.py machine-baseline`.
- **D2.** **The skeleton copy** covers only files that work after a rename: config, interop, library, gpu, audio, auth and events with their tests; the launcher, `build.ps1`, `make_icon.py` and `install.ps1`; and the UI files LyreBird's reuse map keeps. Modules that import dropped code (`db`, `lifecycle`, `gpu_worker`, `worker_client`, `scheduler`, `app`, `__main__`) are salvaged inside the units that adapt or replace them, citing LyreBird's line ranges. The tree then passes its tests after every unit, and nothing is copied "for later" (SPEC §2.2 rule 2).
- **D3.** **Module map.** SPEC §19 was pending; Appendix A is the map. New module names decided here: `credentials.py` (the start-up scrub and key-file state; no module named `secrets`, which would read as the standard library's), `helpers.py`, `ids.py`, `records.py`, `states.py`, `settings.py`, `backup.py`, `disk.py`, `takes.py`, `recovery.py`, `scheduler.py`, `seeds.py`, `nq.py`, `views.py`, the `routes/` package (admin, state, booth, gpu, events) and `capabilities/<engine key>.json`.
- **D4.** **Real adapters live in `voxpop_engine/backends/`**, as SPEC §8.15 says: `chatterbox.py`, `chatterbox_patches.py` and `faster_whisper.py`, not `hosts/` (§15.3, §15.12). The T1 self-test is `python -m voxpop_engine.backends.chatterbox --selftest`.
- **D5.** **`ids.py`** (record ids, derived ids and canonical JSON; standard library only) joins §8.15's worker-side modules and `code_sha256`, so the fakes share canonical JSON with the engine. `audio_key()` lives in `fake_tts.py`, where the fake ASR and the tests import it.
- **D6.** **Capability manifests are committed data**: `voxpop_engine/capabilities/<engine key>.json` (schema 1). Before any probe there is no file, the API serves `capabilities: null`, and every parameter stays gated off (§0 rule 12). Window 1 writes the parity one.
- **D7.** **The copy-hygiene test** scans every file git would track (tracked, plus untracked and not ignored) outside `docs/`, because the owner commits later; it runs git with `-c safe.directory=/mnt/c/repos/VoxPop`.
- **D8.** **`.gitignore` adds `!engine/tests/fixtures/db/*.db`**, so the committed fixture databases (§9.12) survive the `*.db` rule.
- **D9.** **Test files.** Where the SPEC names one file for a large inventory, a later unit may own a sibling file (`test_gpu_worker_faults.py`, `test_fake_tts_faults.py`, `test_events_coalesce.py`, `test_incident_notes.py`, `test_arbiter_lane.py`, `test_incidents_settle.py`, `test_lease_files.py` and `test_lease_locking.py`), which keeps units small and their files apart. The T0 tests of `tools/` scripts load them by path through `tests/helpers/tools.py`.
- **D10.** **Windows and dates.** A window's id is `<UTC date>-w<n>`. A window that can't finish within its UTC day is closed at `wrap_up`, and the rest runs as `<date>-w<n>b` with its own preflight. CPU-only steps after a window (`known_bad`, `judge`, `report`, `nq_probe.py decide`) may run on a later day under the window's go-ahead, as §17.4 allows. `--window last-w1` and `last-w2` name the newest window of a plan.
- **D11.** **Idle before the baseline exists.** Until window 1 has measured the idle baseline, the guard can't say `clear` (§10.8.3). Window 1's preflight therefore uses §17.4's test (Windows `memory.used` at most 4,096 MiB and no foreign app) plus G1, and with the owner away anything above 4,096 MiB counts as busy rather than a question.
- **D12.** **Where window results land.** `gpu.idle_baseline` and `nq_placement` are written to the real app home's database by the window tooling through the engine's own db code, only while no engine runs; `window.json` keeps the same values.
- **D13.** **Window 1 without the owner kit.** The owner can't record `r01`, `g01`–`g10` and `p01` while away. The parity steps then use the model's built-in conditionals: the golden set is recorded as `parity-v1-builtin` (provisional; `parity-v1` follows the kit), the H-set measurements are `not_run` so rule R1 keeps `nq_placement` at `cpu_int8` provisionally, the style capability test waits for the owner's blind picks, and an `r01-builtin` reference (r01's text on the built-in voice) is rendered for window 2's clones. Nobody else's voice is ever used.
- **D14.** **Blocked versus failed.** A unit is `blocked` only for an outside reason: the card busy past 10 minutes, a wedged GPU waiting for the owner's WSL restart, LyreBird running when the patch would be applied, or owner input with no fallback. A spike that fails is a result: the unit finishes with the verdict `blocked` and its blocker recorded. That includes a missing CUDA 12.8 toolkit for ZONOS3's ggml build, because VoxPop never installs system CUDA.
- **D15.** **The LyreBird patch** is prepared in three units on throwaway clones (`tools/lyrebird_patch.sh`, with part diffs in `docs/build/lyrebird-patch/`). Only `lb-apply` touches `c:\repos\MusicPrompter`, under the owner's 2026-12-08 update, which supersedes "diff shown first": it applies the diff uncommitted, and only when LyreBird isn't running and its tree is clean at `b9f631f`; then it runs LyreBird's fake suite on the applied tree with a throwaway environment and `-p no:cacheprovider`, so nothing else in LyreBird's tree changes. The owner reads, commits or reverts it.
- **D16.** **Green tree and one test lock.** Engine units end with their own tests and the whole T0 suite; UI units with `npm test && npm run build`. Test commands run one at a time across units; a gpu unit runs with no other unit running.
- **D17.** **M0's fake exit** runs `install.ps1 -Fake`, which points the desktop shortcut at `VoxPop.exe --fake` (SPEC §4.13 decided this). The double-click check is left to the owner; the e2e slice is the automated proof.
- **D18.** **Spec errata** are logged one file per unit in `docs/build/spec-errata/<unit id>.md` (STATUS.md's folder; SPEC §20 names a single file). A unit fixes SPEC.md itself only where its test compares code with SPEC text (§12.4's SQL) or this plan says so (§19, §2.1).
- **D19.** **Where §4 (launcher) and §6–§7 (API, events) disagree, §6–§7 win:** `POST /api/v1/admin/nonces`; §6.6's shutdown body; the launcher reads `tooltip`, `work` and `alerts` from admin status and shows each alert once per key (§7.7).
- **D20.** **Fault test 6 circles A's take through the engine's own code** inside the test, because the circle route is M1a (§6.4).
- **D21.** **ZONOS3's two spike records** are `spikes/zonos3-cuda_server.json` and `spikes/zonos3-ggml_cuda.json` (§17.6 has one file per engine; ZONOS3 has two paths).
- **D22.** **Window 2 runs after window 1**, and its spikes run in §17.5's order; each spike environment is built beforehand by a unit that isn't gpu, with the upstream install scripts read first and listed in `reviewed`.

## Spec errata found while planning

Each is settled as stated; the unit named logs it in `docs/build/spec-errata/` when it reaches it.

- **E1.** **§12.4's SQL is missing.** The eight blocks are `<<SQL 1>>`…`<<SQL 8>>` placeholders, in the SPEC and in the author's draft. The validated SQL survived only in a session scratchpad and is now saved as `docs/build/inputs/schema_v1.sql`. `db-schema` puts the blocks into §12.4, because its T0 test compares the two.
- **E2.** **`backends/` or `hosts/`.** §8.15 names real adapters `backends/<engine>.py`; §15.3 and §15.12 say `voxpop_engine/hosts/chatterbox_patches.py` and `python -m voxpop_engine.hosts.chatterbox`. The plan uses `backends/` (D4).
- **E3.** **Fault test 6 against recovery.** §9.11 #6 expects a placed FLAC with no row (`take.file_placed`, `take.in_transaction`) in `work/_quarantine/`; §13.5.2 adopts a file whose write intent is ready (`adopted = 'crash'`). §10.11.2 gives test 6 to §12–§13, so the test follows §13.5.2 (`fault-engine-killed`).
- **E4.** **Circling in M0.** §9.11 #6 circles A's take "as §6 provides in M0", but §6.4 builds the circle route in M1a (D20).
- **E5.** **Launcher against API.** §4.9 and §4.10 say `POST /api/v1/admin/nonce`, a shutdown body `{"reason": …}`, and status fields `summary`, `queue.*` and `notifications`; §5.3, §6.4, §6.6 and §7.7 say `nonces`, `{"mode": …}`, `tooltip`, `work.*` and `alerts`. §6–§7 win (D19).
- **E6.** **Idle baseline samples.** §10.8.3 measures the idle baseline with 60 samples; §17.4's step takes 120. The window takes 120, and the guard's baseline uses all of them.
- **E7.** **Upgrade-check tool name.** §9.12 says `tools/check_upgrade.py`, §12.10.2 `tools/db_upgrade_check.py`. Both are M1+, so M0 builds neither; M1 picks one name.
- **E8.** **§2.1's tree** has no `patches/` (where §11.4 delivers the LyreBird diff), `docs/api/`, `docs/build/`, `engine/dev-engine.sh`, `engine/selfcheck.sh` or `engine/tests_gpu/`. `spec-module-map` adds them.
- **E9.** **§19 is pending.** Appendix A is the consolidated module map; `spec-module-map` writes it into §19.
- **E10.** **Where errata go.** STATUS.md says `docs/build/spec-errata/` (a folder); §20 says `docs/build/spec-errata.md`. The plan uses the folder (D18).
- **E11.** **The go-ahead flag.** §17.1 says `run` needs the flag to name the window's id; §9.7.3 compares it with today's UTC date. The plan treats the flag as the date, and the window id as `<that date>-w<n>` (D10).
- **E12.** **Fault-test numbering.** §10.11.2 numbers 1–14; §9.11 has nine tests. §9.11 governs the file names, and §10.11.2's pass conditions are folded into the matching units (`sweep`, `arbiter-hosts` and the fault-test units).

## Inputs saved for the build

- `docs/build/inputs/schema_v1.sql`: migration 1, written and validated by the SPEC's §12 author on SQLite 3.51 on 2026-12-08 and found only in a session scratchpad, which a reboot can clear. It builds 112 statements: 40 tables, the search index, 29 triggers and 41 indexes, exactly as SPEC §12.4 describes (re-checked on 2026-12-09). Its eight `-- ===== n. … =====` sections are SPEC §12.4's `<<SQL 1>>`…`<<SQL 8>>`.
- `docs/build/inputs/validate.py` and `validate2.py`: the author's checks that every trigger and CHECK refuses its bad write. `db-schema` turns them into T0 tests.

## What the owner will be asked for

- **Review SPEC v1 draft 1 and this plan's decisions** (D1–D22).
- **Record the owner kit** (`r01`, `g01`–`g10`, `p01`; about 10 minutes of reading; SPEC §17.3) into `Music\VoxPop\Lab\m0-owner-kit\`. It turns `parity-v1-builtin` into `parity-v1`, gives NQ's probe its human-read set, and gives window 2 a real reference.
- **Sign off the gallery pack** made by `ui-shooter` (SPEC §18.11.4; under an hour with the LyreBird diff).
- **The LyreBird diff:** read `patches/lyrebird-gpu-lease-v1.diff`. If `lb-apply` applied it, commit it in LyreBird, or revert it with `git apply -R`.
- **After window 1:** verdicts on run A's renders, the capability A/B picks and any label checks (about 30 minutes).
- **Read NVIDIA Control Panel's "CUDA - Sysmem Fallback Policy"** (a machine-baseline item no command can read).
- **Double-click the fake desktop icon** and perform a line; later run `install.ps1` without `-Fake`.
- **Restart WSL** if a window leaves the GPU wedged (VoxPop never does it).
- **Commit the work.** Cloud accounts (PLAN §19.5) stay open; M0 needs none.

## Phases at a glance

| Phase | Units | Minutes | What |
|---|---|---|---|
| 1. Control environment | 3 | 45 | VoxPop's own interpreter, the setup script and the torch-free `control` environment, so every later test runs in it. |
| 2. Skeleton copy-and-rename | 9 | 103 | LyreBird's files that have a VoxPop place, copied from `b9f631f` and renamed, area by area, each area passing its own copied tests. |
| 3. Adapted modules | 16 | 211 | The copied engine, launcher and test modules changed to the SPEC: roots, CLI, identity, auth, redaction, child environments, isolation, storage paths, audio, helpers, GPU readings and the launcher's start, tray and quit. |
| 4. New: GPU safety core | 12 | 174 | Lease v1, the fake device, the foreign-GPU guard, the evidence trail, admission, the arbiter, incidents and the sweep, each tested with stubs and fakes. |
| 5. New: schema v1 | 7 | 96 | The database file, migration 1, records, states, settings, consistency checks and backups. |
| 6. New: worker protocol and fakes | 13 | 186 | Protocol v1, the registry, fault injection, the fake TTS and ASR, both workers, the engine-side client and host pool, and the arbiter wired to real fake hosts. |
| 7. New: the take pipeline | 6 | 87 | Seeds, WER and CER, NQ gate v0, work items, the take writer, the perform-check flow and start-up recovery. |
| 8. New: API v1 | 7 | 96 | The app core, views, the status chip's composition, and the admin, state, Booth and GPU routes. |
| 9. New: events and engine assembly | 5 | 70 | Server-sent events, the start-up and shutdown sequences, and the OpenAPI contract. |
| 10. New: studio shell | 18 | 253 | Tokens, fonts, icons, primitives, the shell, the status chip, the Settings drawer, the Booth preview, the gallery, the launcher's look and the sign-off pack. |
| 11. End-to-end fake slice and M0 fault tests | 14 | 198 | Dev scripts, the slice in T0 and e2e, the launcher self-test, install.ps1, the nine fault tests, the exit fixture and the fake exit. |
| 12. Environments | 7 | 102 | The NQ judge's adapter and `nq`; the parity patches, adapter and the `chatterbox` clone (read-only on ChapterStream's side); third-party notices. |
| 13. Window tooling, on fakes | 7 | 96 | The server shim, `tools/gpu_window.py`, the T2 guards, the probe rules and both window plans, all tested on fakes. |
| 14. LyreBird lease patch | 4 | 55 | Prepared on throwaway clones, then applied by the one LyreBird-patch unit. |
| 15. Machine baseline | 2 | 22 | The read-only machine-baseline research note, and SPEC §19's module map. |
| 16. GPU window 1 | 5 | 75 | Idle baseline, parity smoke test and RAM, golden set, NQ placement probe, then decisions and fixtures. Every unit here is gpu. |
| 17. GPU window 2 | 11 | 153 | For each engine: its environment from pinned sources with install scripts read first (not gpu), then its spike (gpu); then the verdicts. |

## The units, phase by phase

### Phase 1: Control environment

VoxPop's own interpreter, the setup script and the torch-free `control` environment, so every later test runs in it.

| # | id | title | deps | min | gpu |
|---|---|---|---|---|---|
| 1 | `env-python` | VoxPop's Python 3.12.13 and the setup script's core | — | 15 |  |
| 2 | `env-resolved` | Build, lock and stamp `resolved` environments; re-home `tools` | `env-python` | 15 |  |
| 3 | `env-control` | The torch-free `control` environment and the standard check | `env-resolved`, `env-python` | 15 |  |

#### 1. `env-python` — VoxPop's Python 3.12.13 and the setup script's core

15 min · deps: none

- **Owns:** `setup/setup-engine.sh`, `setup/python.lock.json`, `setup/env_tools.py`
- **Spec:**
  - §14.2: `setup-engine.sh python 3.12.13` runs `uv python install --no-bin` into `<app home>/python/` with `~/.local/bin` unchanged; `python.lock.json` pins uv 0.11.21 and records `sys_version` and `manifest_sha256`
  - §1.8.3, §14.3: the variables for every setup process; never `pip install`, `uv add` or `uv lock`; §14.4 `env_tools.py manifest`; §14.5 setup logs
- **From LyreBird (`b9f631f`):** `setup/setup-env.sh` (patterns only; its interpreter copy is replaced)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash -n /mnt/c/repos/VoxPop/setup/setup-engine.sh
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh python 3.12.13
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh python 3.12.13  # second run: verifies and changes nothing
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /home/david/.local/share/voxpop/python/cpython-3.12.13-linux-x86_64-gnu/bin/python3.12 -I -c 'import sys; print(sys.version)'
  ```

- **Done when:** VoxPop's own CPython 3.12.13 is installed under `~/.local/share/voxpop/python/`, `setup/python.lock.json` records its `sys_version` and manifest hash, and a second run changes nothing.

#### 2. `env-resolved` — Build, lock and stamp `resolved` environments; re-home `tools`

15 min · deps: `env-python`

- **Owns:** `setup/envs/tools/requirements.in`, `setup/envs/tools/requirements.lock.txt`, `setup/envs/tools/env.lock.json`, `setup/download-models.sh`, `setup/tools.in`, `setup/tools.lock.txt`
- **Also edits:** `setup/setup-engine.sh`, `setup/env_tools.py`
- **Spec:**
  - §14.4: `setup/tools.in` and `tools.lock.txt` move to `setup/envs/tools/` (old files deleted); `<env> lock` runs `uv pip compile --generate-hashes` and writes `env.lock.json` (sorted keys, LF)
  - §14.5 build steps 1–7 (old env moved aside, `uv pip sync --require-hashes`, stamp, rollback) and `env_stale`; §14.9: `download-models.sh` builds `tools` through `setup-engine.sh`
- **From LyreBird (`b9f631f`):** `setup/setup-env.sh:40-97` (venv build and freeze patterns)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh tools lock
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh tools
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/download-models.sh --check
  ```

- **Done when:** `tools` is rebuilt from `setup/envs/tools/` on VoxPop's own interpreter with a matching stamp, and `download-models.sh --check` still reports all nine models present.

#### 3. `env-control` — The torch-free `control` environment and the standard check

15 min · deps: `env-resolved`, `env-python`

- **Owns:** `setup/envs/control/requirements.in`, `setup/envs/control/requirements.lock.txt`, `setup/envs/control/env.lock.json`, `engine/voxpop_engine/__init__.py`, `engine/voxpop_engine/envcheck.py`
- **Also edits:** `setup/setup-engine.sh`, `setup/env_tools.py`
- **Spec:**
  - §14.1 `control` (fastapi, uvicorn, pydantic, httpx, python-multipart, numpy, soundfile, jiwer, regex, more-itertools, pytest; `forbid: [torch]`), pinned to LyreBird's `engine/lock.txt` versions where shared
  - §14.7 `python -m voxpop_engine.envcheck --env <key> [--mode full]`: stamp, python, distributions, files, sys_path, imports, no_cuda_context, no_torch; standard library only; `__init__.py` holds only the docstring (decided)
- **From LyreBird (`b9f631f`):** `engine/lock.txt` (versions of shared packages); `engine/lyrebird_engine/__init__.py`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh control lock
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh control
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh control --full-check
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh tools --check
  ```

- **Done when:** `control` builds from its hashed lock, its standard and full checks pass (including `no_torch` and `no_cuda_context`), and `tools` passes the standard check too.

### Phase 2: Skeleton copy-and-rename

LyreBird's files that have a VoxPop place, copied from `b9f631f` and renamed, area by area, each area passing its own copied tests.

| # | id | title | deps | min | gpu |
|---|---|---|---|---|---|
| 4 | `skel-repo` | Repo files, dev helpers and the copy-hygiene test | `env-control` | 12 |  |
| 5 | `skel-engine-paths` | Copy and rename config, interop, library and gpu, with their tests | `skel-repo` | 12 |  |
| 6 | `skel-engine-media` | Copy and rename audio, auth and events, with their tests | `skel-repo` | 10 |  |
| 7 | `skel-launcher` | Copy and rename the launcher, its build script and the icon maker | `skel-repo` | 15 |  |
| 8 | `skel-install` | Copy and rename install.ps1 | `skel-launcher` | 8 |  |
| 9 | `skel-ui-build` | Copy the UI build setup: package, Vite, TypeScript and entry | `skel-repo` | 12 |  |
| 10 | `skel-ui-lib` | Copy the UI libraries and the API client, with their tests | `skel-ui-build` | 12 |  |
| 11 | `skel-ui-state` | Copy the kept stores, the player, and the session, toast and load-failed parts | `skel-ui-lib` | 12 |  |
| 12 | `skel-ui-e2e-mock` | Copy the e2e harness, the process lister and the shooter | `skel-ui-state` | 10 |  |

#### 4. `skel-repo` — Repo files, dev helpers and the copy-hygiene test

12 min · deps: `env-control`

- **Owns:** `.gitignore`, `README.md`, `LICENSE`, `engine/py.sh`, `engine/pytest.ini`, `engine/tests/conftest.py`, `engine/tests/test_hygiene.py`
- **Spec:**
  - §2.2–§2.3: copy only through `git show b9f631f:<path>`, renamed in the same change; §2.4 `.gitignore` plus `!engine/tests/fixtures/db/*.db` (D8); §2.5 LICENSE; README
  - §9.13 `py.sh` and `pytest.ini` (`testpaths = tests`); conftest's temporary-root fixtures renamed
  - §1.1.1 copy hygiene over every file git would track outside `docs/`, untracked-not-ignored included (D7), with listed exceptions
- **From LyreBird (`b9f631f`):** `.gitignore`; `README.md`; `engine/py.sh`; `engine/pytest.ini`; `engine/tests/conftest.py`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_hygiene.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** `engine/py.sh -m pytest -q` runs in `control` from `engine/`, and the copy-hygiene test passes over the whole tree.

#### 5. `skel-engine-paths` — Copy and rename config, interop, library and gpu, with their tests

12 min · deps: `skel-repo`

- **Owns:** `engine/voxpop_engine/config.py`, `engine/voxpop_engine/interop.py`, `engine/voxpop_engine/library.py`, `engine/voxpop_engine/gpu.py`, `engine/tests/test_interop.py`, `engine/tests/test_library.py`, `engine/tests/test_gpu.py`
- **Spec:**
  - §2.2–§2.3 (`config.py:15-21`: VoxPop, 8680, 8681–8685) and §1.1.1's variable map; config's music catalogue (`config.py:150-337`) is not copied
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/config.py:1-147,` 338-376; `engine/lyrebird_engine/interop.py`; `engine/lyrebird_engine/library.py`; `engine/lyrebird_engine/gpu.py`; `engine/tests/test_interop.py`; `engine/tests/test_library.py`; `engine/tests/test_gpu.py`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_interop.py tests/test_library.py tests/test_gpu.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_hygiene.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** The four modules import as `voxpop_engine.*` with VoxPop names, and their copied tests pass.

#### 6. `skel-engine-media` — Copy and rename audio, auth and events, with their tests

10 min · deps: `skel-repo`

- **Owns:** `engine/voxpop_engine/audio.py`, `engine/voxpop_engine/auth.py`, `engine/voxpop_engine/events.py`, `engine/tests/test_audio.py`, `engine/tests/test_auth.py`, `engine/tests/test_events.py`
- **Spec:**
  - §2.2, §1.1.1: `vp_session`, `X-VP-Launcher`, `vp-*` thread names; behaviour unchanged until adapted
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/audio.py`; `engine/lyrebird_engine/auth.py`; `engine/lyrebird_engine/events.py`; `engine/tests/test_audio.py`; `engine/tests/test_auth.py`; `engine/tests/test_events.py`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_audio.py tests/test_auth.py tests/test_events.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_hygiene.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** audio, auth and events import as `voxpop_engine.*` with VoxPop names, and their copied tests pass.

#### 7. `skel-launcher` — Copy and rename the launcher, its build script and the icon maker

15 min · deps: `skel-repo`

- **Owns:** `launcher/VoxPop.cs`, `launcher/build.ps1`, `setup/make_icon.py`
- **Spec:**
  - §2.3 LyreBird.cs and build.ps1 rows: every name, mutex, header, `VP_*` tag, resource, port, folder and user-facing string; C# 5 only (§4.8)
  - `make_icon.py` writes `voxpop.ico` and `voxpop-256.png` (art replaced in `icon-mark`); build.ps1 runs it through `engine/py.sh`
- **From LyreBird (`b9f631f`):** `launcher/LyreBird.cs`; `launcher/build.ps1`; `setup/make_icon.py`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../setup/make_icon.py
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:/repos/VoxPop/launcher/build.ps1
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_hygiene.py
  ```

- **Done when:** `launcher\build.ps1` compiles `VoxPop.exe` with the embedded `VoxPop.voxpop.ico`, and no LyreBird name is left in the three files.

#### 8. `skel-install` — Copy and rename install.ps1

8 min · deps: `skel-launcher`

- **Owns:** `setup/install.ps1`
- **Spec:**
  - §2.3 install.ps1 row; CRLF; §4.13: dot-sourcing only defines its functions
- **From LyreBird (`b9f631f`):** `setup/install.ps1`
- **Tests:**

  ```bash
  powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ". C:/repos/VoxPop/setup/install.ps1; exit 0"
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_hygiene.py
  ```

- **Done when:** `install.ps1` parses and dot-sources with VoxPop names, defining its functions without running anything.

#### 9. `skel-ui-build` — Copy the UI build setup: package, Vite, TypeScript and entry

12 min · deps: `skel-repo`

- **Owns:** `ui/package.json`, `ui/package-lock.json`, `ui/vite.config.ts`, `ui/tsconfig.json`, `ui/tsconfig.node.json`, `ui/tsconfig.test.json`, `ui/tsconfig.e2e.json`, `ui/index.html`, `ui/README.md`, `ui/src/main.tsx`, `ui/src/App.tsx`, `ui/src/index.css`, `ui/tests/setup.ts`
- **Spec:**
  - §18.2 stack at LyreBird's pins with `@fontsource/*` dropped; `voxpop-ui`, Node ≥22.12, §9.13 scripts; §1.7.1 Vite on 8695 (strictPort) proxying to `VOXPOP_ENGINE_URL` (default :8690); no `vite preview`; target chrome129
  - §18.13 erratum 7: `lang="en-GB"` and a dark color-scheme; App.tsx a placeholder until `ui-shell`; the lock regenerated once, then `npm ci`
- **From LyreBird (`b9f631f`):** `ui/package.json`; `ui/package-lock.json`; `ui/vite.config.ts`; `ui/tsconfig.json`; `ui/tsconfig.node.json`; `ui/tsconfig.test.json`; `ui/tsconfig.e2e.json`; `ui/index.html`; `ui/README.md`; `ui/src/main.tsx`; `ui/src/App.tsx`; `ui/src/index.css:1-16`; `ui/tests/setup.ts`
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm ci && npm run typecheck && npm run build
  ```

- **Done when:** `npm run build` produces `ui/dist/index.html` from a `voxpop-ui` package with no font packages.

#### 10. `skel-ui-lib` — Copy the UI libraries and the API client, with their tests

12 min · deps: `skel-ui-build`

- **Owns:** `ui/src/lib/format.ts`, `ui/src/lib/motion.ts`, `ui/src/lib/useAction.ts`, `ui/src/lib/storage.ts`, `ui/src/lib/notify.ts`, `ui/src/lib/keyboard.ts`, `ui/src/api/client.ts`, `ui/src/api/types.ts`, `ui/tests/format.test.ts`, `ui/tests/storage.test.ts`, `ui/tests/client.test.ts`
- **Spec:**
  - §18.2: `voxpop.*` storage keys with no legacy migration; notify without the jingle or pixel favicon; the client keeps request, ApiError, helpers, timeouts, the 401 handler and SSE decoding, with routes under `/api/v1/` (§1.6); music types dropped
- **From LyreBird (`b9f631f`):** `ui/src/lib/format.ts`; `ui/src/lib/motion.ts`; `ui/src/lib/useAction.ts`; `ui/src/lib/storage.ts`; `ui/src/lib/notify.ts`; `ui/src/lib/keyboard.ts`; `ui/src/api/client.ts:1-172,` 369-430; `ui/src/api/types.ts`; `ui/tests/format.test.ts`; `ui/tests/storage.test.ts`; `ui/tests/client.test.ts`
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm test && npm run build
  ```

- **Done when:** The libraries and client typecheck under VoxPop names with no music types, and the copied format, storage and client tests pass.

#### 11. `skel-ui-state` — Copy the kept stores, the player, and the session, toast and load-failed parts

12 min · deps: `skel-ui-lib`

- **Owns:** `ui/src/state/bootstrap.ts`, `ui/src/state/session.ts`, `ui/src/state/toasts.ts`, `ui/src/state/live.ts`, `ui/src/state/server.ts`, `ui/src/state/ui.ts`, `ui/src/audio/player.ts`, `ui/src/shell/LoadFailed.tsx`, `ui/src/shell/SessionScreen.tsx`, `ui/src/shell/Toasts.tsx`, `ui/tests/stores.test.ts`
- **Spec:**
  - §18.2: the kept `components/` parts move to `src/shell/`; the job, take, studio and library stores are dropped; live.ts's watchdog, ui.ts's motion mirror and the shared `<audio>` player are kept
- **From LyreBird (`b9f631f`):** `ui/src/state/bootstrap.ts`; `ui/src/state/session.ts`; `ui/src/state/toasts.ts`; `ui/src/state/live.ts:1-115`; `ui/src/state/server.ts`; `ui/src/state/ui.ts`; `ui/src/audio/player.ts`; `ui/src/components/LoadFailed.tsx`; `ui/src/components/SessionScreen.tsx`; `ui/src/components/Toasts.tsx`; `ui/tests/stores.test.ts`
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm test && npm run build
  ```

- **Done when:** The stores, player and shell parts typecheck and build, and the kept store tests pass.

#### 12. `skel-ui-e2e-mock` — Copy the e2e harness, the process lister and the shooter

10 min · deps: `skel-ui-state`

- **Owns:** `ui/e2e/harness.ts`, `ui/e2e/auth.e2e.ts`, `ui/e2e/wsl-procs.sh`, `ui/mock/audio.ts`, `ui/mock/shoot.ts`
- **Spec:**
  - §2.3 ui row (`VOXPOP_E2E_*`, `pgrep -f voxpop_engine`, port 8694); `mock/server.ts`, `data.ts`, `prompting.ts`, `e2e/app.e2e.ts` and `shots.ts` are not copied (§9.9.2)
- **From LyreBird (`b9f631f`):** `ui/e2e/harness.ts`; `ui/e2e/auth.e2e.ts`; `ui/e2e/wsl-procs.sh`; `ui/mock/audio.ts`; `ui/mock/shoot.ts`
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm run typecheck
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_hygiene.py
  ```

- **Done when:** The harness, auth suite, process lister and shooter typecheck under VoxPop names.

### Phase 3: Adapted modules

The copied engine, launcher and test modules changed to the SPEC: roots, CLI, identity, auth, redaction, child environments, isolation, storage paths, audio, helpers, GPU readings and the launcher's start, tray and quit.

| # | id | title | deps | min | gpu |
|---|---|---|---|---|---|
| 13 | `config-roots` | config: version, ports, paths and roots | `skel-engine-paths` | 15 |  |
| 14 | `run-engine` | run-engine.sh with its environment checks and exact allowlist | `config-roots` | 12 |  |
| 15 | `main-cli` | Engine CLI, port binding and the VP_* stdout protocol | `config-roots` | 15 |  |
| 16 | `lifecycle-identity` | Process identity, the pid file and engine.lock | `config-roots`, `skel-repo` | 15 |  |
| 17 | `auth-requests` | Request checks and response headers | `skel-engine-media`, `config-roots` | 12 |  |
| 18 | `auth-sessions` | Launcher secret, launch token, nonces, sessions and route classes | `auth-requests`, `skel-engine-media` | 12 |  |
| 19 | `redact-logging` | Redaction, log lines and credential hygiene at start-up | `config-roots` | 12 |  |
| 20 | `hostenv` | Child-process environments | `redact-logging` | 12 |  |
| 21 | `test-isolation` | Test isolation: socket guard, paid guard, path check and test roots | `redact-logging`, `skel-repo` | 15 |  |
| 22 | `library-paths` | Stored paths, library names and atomic placement | `config-roots`, `skel-engine-paths` | 12 |  |
| 23 | `audio-flac` | Host-output checks and 24-bit FLAC takes | `skel-engine-media` | 12 |  |
| 24 | `helpers-nokill` | CPU helpers and interop calls that are never killed on a timeout | `hostenv`, `skel-engine-paths` | 12 |  |
| 25 | `gpu-readings` | GPU readings behind injectable interfaces | `helpers-nokill`, `skel-engine-paths` | 10 |  |
| 26 | `launcher-start` | Launcher: options, paths, port pre-check and the engine start | `skel-launcher` | 15 |  |
| 27 | `launcher-window` | Launcher: window, tray, alerts, keep-awake and power | `launcher-start`, `skel-launcher` | 15 |  |
| 28 | `launcher-quit` | Launcher: the quit chain, with no kills | `launcher-window`, `skel-launcher` | 15 |  |

#### 13. `config-roots` — config: version, ports, paths and roots

15 min · deps: `skel-engine-paths`

- **Owns:** `engine/tests/test_config.py`
- **Also edits:** `engine/voxpop_engine/config.py`
- **Spec:**
  - §1.6 `VERSION = "0.0.1"`; §1.7.1 ports; §1.8, §3.6, §4.3: one `Paths`/`default_paths()` with the precedence and every refusal (relative, `/mnt/` home or models, OneDrive, the fake-mode rules); `wsl_to_win`
  - §9.2: the real paths come from `$HOME`, so tests use a temporary HOME; §13.13: no silent library fallback
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/config.py:30-147,` 338-376
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_config.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Every root resolves by §4.3's precedence, and each refusal of §4.3 and §9.2 has a passing test on a temporary HOME.

#### 14. `run-engine` — run-engine.sh with its environment checks and exact allowlist

12 min · deps: `config-roots`

- **Owns:** `engine/run-engine.sh`, `engine/tests/test_run_engine.py`, `engine/tests/test_setup_scripts.py`
- **Spec:**
  - §4.2 steps 1–6 (`no_env`/`env_mismatch` exit 3; `exec env -i <allowlist> python -s -m voxpop_engine`); §3.8 row 1 and §4.14 row 4 with a stub engine
  - §14.3: a T0 scan of `setup/` for forbidden installs; §2.6: every built env has `setup/envs/<key>/`
- **From LyreBird (`b9f631f`):** `engine/run-engine.sh`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_run_engine.py tests/test_setup_scripts.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Against a temporary install home, run-engine.sh prints `no_env` or `env_mismatch` with exit 3, a stub engine sees only the allowlist, and the setup scan passes.

#### 15. `main-cli` — Engine CLI, port binding and the VP_* stdout protocol

15 min · deps: `config-roots`

- **Owns:** `engine/voxpop_engine/__main__.py`, `engine/tests/test_main.py`
- **Spec:**
  - §4.1 options, refused combinations, `--version`, port candidates, eth0 only inside 172.16.0.0/12; §4.7 `VP_*` lines (format, order, fields, 64 KiB; a failed write logged once)
  - §4.5 step 5: the secret read byte by byte; start-up and shutdown are stubs until `engine-startup` and `engine-shutdown`
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/__main__.py:1-200` (parser, secret read, bind_sockets, serve); `engine/tests/test_main.py`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_main.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Each option rule of §4.1 and the line format of §4.7 has a passing test, and `python -m voxpop_engine --version` prints `voxpop 0.0.1`.

#### 16. `lifecycle-identity` — Process identity, the pid file and engine.lock

15 min · deps: `config-roots`, `skel-repo`

- **Owns:** `engine/voxpop_engine/lifecycle.py`, `engine/tests/test_lifecycle.py`, `engine/tests/fixtures/proc/`
- **Also edits:** `engine/tests/test_hygiene.py`
- **Spec:**
  - §4.4 identity (module, app home, `VOXPOP_OWNER_HOME`), `python_module`, realpath, orphans, start ticks; LyreBird and ChapterStream `/proc` fixtures never match (a hygiene exception); §3.6 `engine.lock` and `engine.pid`; the sweep's actions are `sweep`'s
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/lifecycle.py:38-235` (python_module, matching, pid file); `engine/tests/test_lifecycle.py`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_lifecycle.py tests/test_hygiene.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** The matcher finds only this app home's processes in the /proc fixtures, never LyreBird's or ChapterStream's, and the pid file and lock behave as §3.6 says.

#### 17. `auth-requests` — Request checks and response headers

12 min · deps: `skel-engine-media`, `config-roots`

- **Owns:** `engine/tests/test_auth_requests.py`
- **Also edits:** `engine/voxpop_engine/auth.py`, `engine/tests/test_auth.py`
- **Spec:**
  - §5.1–§5.2: Host and Origin allowlists kept in dev mode; `Origin: null` and cross-site `Sec-Fetch-Site` refused; the port-unscoped cookie check; response headers and CSP; no `Access-Control-*`; §5.6 tests 1 and 6
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/auth.py`; `engine/tests/test_auth.py`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_auth.py tests/test_auth_requests.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** §5.6 tests 1 and 6 pass in real and dev mode.

#### 18. `auth-sessions` — Launcher secret, launch token, nonces, sessions and route classes

12 min · deps: `auth-requests`, `skel-engine-media`

- **Owns:** `engine/tests/test_auth_sessions.py`
- **Also edits:** `engine/voxpop_engine/auth.py`, `engine/tests/test_auth.py`
- **Spec:**
  - §5.3.1–§5.3.6: the secret and launch token; nonce → `vp_session` (single use, 120 s, 16 nonces, 64 sessions); route classes; dev mode; §5.6 tests 2–5 with a fake clock
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/auth.py`; `engine/tests/test_auth.py`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_auth.py tests/test_auth_sessions.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** §5.6 tests 2–5 pass.

#### 19. `redact-logging` — Redaction, log lines and credential hygiene at start-up

12 min · deps: `config-roots`

- **Owns:** `engine/voxpop_engine/redact.py`, `engine/voxpop_engine/credentials.py`, `engine/tests/test_redact.py`, `engine/tests/test_credentials.py`
- **Spec:**
  - §5.4.4: the secret registry and PATTERNS, `redact_text()`, a formatter on every handler, noisy loggers at WARNING, 500s with a ref; §1.8.8 UTC log lines
  - §5.4.2: the credential scrub with one WARNING, core dumps off; §5.4.1 M0 key-file states (never opened in fake or dev mode); the module is `credentials.py` (D3)
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/__main__.py:95-110` (logging set-up)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_redact.py tests/test_credentials.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Every sample line of §5.4.4 redacts as specified, and the start-up scrub removes four planted credentials with one WARNING (§5.6 test 8, engine part).

#### 20. `hostenv` — Child-process environments

12 min · deps: `redact-logging`

- **Owns:** `engine/voxpop_engine/hostenv.py`, `engine/tests/test_hostenv.py`
- **Spec:**
  - §5.4.5: environments built from nothing (credential names refused); §3.4 identity marks; §1.8.3 and §14.8 per-env variables, `nq` on CPU and GPU, and each env's `host_env`
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/config.py:356-366` (WORKER_ENV)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_hostenv.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** `hostenv.build()` returns only allowlisted names for every host kind, carries the identity marks, and refuses a credential name (§5.6 test 8).

#### 21. `test-isolation` — Test isolation: socket guard, paid guard, path check and test roots

15 min · deps: `redact-logging`, `skel-repo`

- **Owns:** `engine/voxpop_engine/netguard.py`, `engine/voxpop_engine/paid/__init__.py`, `engine/voxpop_engine/paid/guard.py`, `engine/tests/test_isolation.py`, `engine/tests/helpers/__init__.py`, `engine/tests/helpers/roots.py`, `engine/tests/helpers/tools.py`
- **Also edits:** `engine/tests/conftest.py`
- **Spec:**
  - §9.7.1 autouse guards (socket guard with `own_addresses`, `VOXPOP_NETGUARD=1`, paid guard, path check); §9.8.1 `/tmp/vp-test-<8 hex>/` roots, kept on failure
  - §5.5.2 paid modes and the guard (`PaidCallRefused`), §5.6 test 10; `import torch` fails in `control`; `helpers/tools.py` loads `tools/*.py` by path (D9)
- **From LyreBird (`b9f631f`):** `engine/tests/conftest.py`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_isolation.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** A test that connects off the machine, builds a paid SDK client or resolves a real root fails with the right error, and every existing test still passes under the guards.

#### 22. `library-paths` — Stored paths, library names and atomic placement

12 min · deps: `config-roots`, `skel-engine-paths`

- **Owns:** nothing new
- **Also edits:** `engine/voxpop_engine/library.py`, `engine/tests/test_library.py`
- **Spec:**
  - §1.8.8 stored paths, slugs, Windows-legal names of at most 200 characters, `.part` + fsync + rename + folder fsync, never overwrite (`-2`, `-3`); §1.8.6 the six folders; §13.2.2 the `work:` layout; §13.13
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/library.py:117-245` (slugify, unique_path, _place, store_file)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_library.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Stored-path resolution refuses every escape, names are Windows-legal, and placement never leaves a partial file or overwrites one.

#### 23. `audio-flac` — Host-output checks and 24-bit FLAC takes

12 min · deps: `skel-engine-media`

- **Owns:** nothing new
- **Also edits:** `engine/voxpop_engine/audio.py`, `engine/tests/test_audio.py`
- **Spec:**
  - §13.4.5: float32 WAV checks (`bad_audio`), 24-bit FLAC at the native rate, an overshoot recorded as `encode_gain`, never a clip; §1.4.1 dBFS; LyreBird's QC kept
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/audio.py`; `engine/tests/test_audio.py`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_audio.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** A float32 WAV round-trips to a 24-bit FLAC with the same frames, and NaN, infinite or empty audio is refused with `bad_audio`.

#### 24. `helpers-nokill` — CPU helpers and interop calls that are never killed on a timeout

12 min · deps: `hostenv`, `skel-engine-paths`

- **Owns:** `engine/voxpop_engine/helpers.py`, `engine/tests/test_helpers.py`
- **Also edits:** `engine/voxpop_engine/interop.py`, `engine/tests/test_interop.py`
- **Spec:**
  - §3.3: on a timeout or cancel, SIGTERM, 10 s, then abandon and log; never SIGKILL or `subprocess.run(timeout=)`; samplers never overlap (`not_measurable`); §3.4 helper environment; §3.8 row 5
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/interop.py`; `engine/tests/test_interop.py`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_helpers.py tests/test_interop.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** A fake helper that ignores SIGTERM is abandoned and logged and its job fails with the reason, and no code path sends SIGKILL.

#### 25. `gpu-readings` — GPU readings behind injectable interfaces

10 min · deps: `helpers-nokill`, `skel-engine-paths`

- **Owns:** `engine/tests/fixtures/gpu/`
- **Also edits:** `engine/voxpop_engine/gpu.py`, `engine/tests/test_gpu.py`
- **Spec:**
  - §10.11.1 `DeviceMemory`, `WindowsGpu` and `Clock`; §10.7.1: a failed reading is `not_measurable`; §10.8.2: utilisation only from Windows; fakes wired in `fake-device`
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/gpu.py`; `engine/tests/test_gpu.py`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_gpu.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Each interface parses recorded nvidia-smi outputs, and a failing query yields `not_measurable`.

#### 26. `launcher-start` — Launcher: options, paths, port pre-check and the engine start

15 min · deps: `skel-launcher`

- **Owns:** nothing new
- **Also edits:** `launcher/VoxPop.cs`
- **Spec:**
  - §4.8 options, exit codes, paths, single instance, UTC logs without secrets; start steps 1–7 (listener pre-check, secret, `wsl.exe` suspended in a Job Object, exact `WSLENV`, 180 s inactivity, `VP_READY` checks, health then relay); the failure dialog
  - §6.6's route names win over §4.9's (`/api/v1/admin/nonces`; D19)
- **From LyreBird (`b9f631f`):** `launcher/LyreBird.cs:60-360` (Program, SingleInstance, AppPaths); `launcher/LyreBird.cs:1180-1560` (EngineProcess); `launcher/LyreBird.cs` (TcpRelay, EngineApi)
- **Tests:**

  ```bash
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:/repos/VoxPop/launcher/build.ps1
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_hygiene.py
  ```

- **Done when:** The launcher compiles with §4.8's start sequence; its behaviour is proven by the self-test in `launcher-selftest`.

#### 27. `launcher-window` — Launcher: window, tray, alerts, keep-awake and power

15 min · deps: `launcher-start`, `skel-launcher`

- **Owns:** nothing new
- **Also edits:** `launcher/VoxPop.cs`
- **Spec:**
  - §4.9: admin calls, Chrome (never Edge) opened with a nonce, the window-closed rules, the tray, alerts once per key while no UI client (§7.7; D19), keep-awake on `busy`, power forwarding, session end
- **From LyreBird (`b9f631f`):** `launcher/LyreBird.cs` (Chrome, TrayApp, SetKeepAwake, power and session handlers)
- **Tests:**

  ```bash
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:/repos/VoxPop/launcher/build.ps1
  ```

- **Done when:** The launcher compiles with §4.9's window, tray and power behaviour.

#### 28. `launcher-quit` — Launcher: the quit chain, with no kills

15 min · deps: `launcher-window`, `skel-launcher`

- **Owns:** `engine/tests/test_launcher_source.py`
- **Also edits:** `launcher/VoxPop.cs`
- **Spec:**
  - §4.10 steps 1–8 with deadline-driven waits, the hung and backstop dialogs, the receipt and fake-root removal by pattern; §3.3: no Linux signal, helpers abandoned; a T0 scan forbids kill calls in VoxPop.cs
- **From LyreBird (`b9f631f`):** `launcher/LyreBird.cs:2488-2568` (escalation, replaced); `launcher/LyreBird.cs` (Vram.ReadUsedMb, Vram.ReadSettledMb)
- **Tests:**

  ```bash
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:/repos/VoxPop/launcher/build.ps1
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_launcher_source.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** The launcher compiles with §4.10's quit chain, and the source scan finds no kill path.

### Phase 4: New: GPU safety core

Lease v1, the fake device, the foreign-GPU guard, the evidence trail, admission, the arbiter, incidents and the sweep, each tested with stubs and fakes.

| # | id | title | deps | min | gpu |
|---|---|---|---|---|---|
| 29 | `lease-files` | Lease v1: directory, lock-file identity, notes and the holder | `config-roots`, `test-isolation`, `skel-repo` | 15 |  |
| 30 | `lease-locking` | Lease v1: acquire, waits, turn-taking and release | `lease-files` | 15 |  |
| 31 | `fake-device` | The fake device, the section ledger and fake time | `gpu-readings`, `lease-files`, `skel-engine-paths` | 15 |  |
| 32 | `guard` | The foreign-GPU guard and the other-apps table | `fake-device`, `helpers-nokill`, `skel-repo` | 15 |  |
| 33 | `evidence-trail` | Evidence trail: kernel log, rolling record, Windows events, lease log and versions | `fake-device`, `helpers-nokill` | 15 |  |
| 34 | `incident-notes` | Incident notes and alerts | `evidence-trail`, `redact-logging` | 12 |  |
| 35 | `admission` | VRAM and RAM budgets and admission | `fake-device` | 15 |  |
| 36 | `arbiter-core` | The GPU arbiter: requests, priorities, order and the dispatch loop | `lease-locking`, `admission`, `guard` | 15 |  |
| 37 | `arbiter-lane` | GPU lane states, switch costs and the guard's verdicts | `arbiter-core` | 15 |  |
| 38 | `incidents-procedure` | Device incidents: records, procedure, quarantine, breakers and the canary | `arbiter-lane`, `incident-notes` | 15 |  |
| 39 | `incidents-settle` | Settle, the wedged GPU, sleep and resume, and incidents at start | `incidents-procedure` | 12 |  |
| 40 | `sweep` | The start-up sweep | `lifecycle-identity`, `lease-files`, `helpers-nokill` | 15 |  |

#### 29. `lease-files` — Lease v1: directory, lock-file identity, notes and the holder

15 min · deps: `config-roots`, `test-isolation`, `skel-repo`

- **Owns:** `engine/voxpop_engine/lease.py`, `engine/tests/test_lease_files.py`, `engine/tests/fixtures/lease/`
- **Also edits:** `engine/tests/test_hygiene.py`
- **Spec:**
  - §10.2.1–§10.2.4: the real directory from the password database, the fake-directory rules and refusals, start-up checks 1–4 and the lease identity, holder and waiter notes; §10.3.8 the holder from `/proc/locks`; standard library only; §11.3 C1, C2 (a LyreBird note fixture), C4, C10
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_lease_files.py tests/test_hygiene.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** C1, C2, C4 and C10 pass, and the holder is identified from `/proc/locks` on a temporary lease directory.

#### 30. `lease-locking` — Lease v1: acquire, waits, turn-taking and release

15 min · deps: `lease-files`

- **Owns:** `engine/tests/test_lease_locking.py`
- **Also edits:** `engine/voxpop_engine/lease.py`
- **Spec:**
  - §10.3.1–§10.3.7: one open file description per host, acquire by polling with the waiter note, cancel within 1.1 s, sections, release order, 2.0 s turn-taking; §10.12; §11.3 C3, C5, C6
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_lease_locking.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** C3, C5 and C6 pass across processes on a temporary lease directory.

#### 31. `fake-device` — The fake device, the section ledger and fake time

15 min · deps: `gpu-readings`, `lease-files`, `skel-engine-paths`

- **Owns:** `engine/voxpop_engine/fake_device.py`, `engine/tests/test_fake_device.py`
- **Also edits:** `engine/voxpop_engine/gpu.py`
- **Spec:**
  - §9.6.1–§9.6.5: `fake/device.json`, fake VRAM and settle, the other seams, the section ledger and its replay, fake time; `gpu.py` returns these under `--fake`; a worker-side module
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_fake_device.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** A scripted device.json drives every seam, fake VRAM settles or never settles as set, and the ledger replay catches two overlapping sections.

#### 32. `guard` — The foreign-GPU guard and the other-apps table

15 min · deps: `fake-device`, `helpers-nokill`, `skel-repo`

- **Owns:** `engine/voxpop_engine/guard.py`, `engine/voxpop_engine/foreign_apps.py`, `engine/tests/test_guard.py`, `engine/tests/fixtures/guard/`
- **Also edits:** `engine/tests/test_hygiene.py`
- **Spec:**
  - §10.8.1–§10.8.5, §10.8.7: when it runs, its read-only samples, the baseline from `gpu.idle_baseline`, the verdict (1,536 MiB, 10 points), the apps table in `foreign_apps.py` (a hygiene exception), `lyrebird_sharing`; fixture `ProcessScan` (§10.11.1)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_guard.py tests/test_hygiene.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Fixture process tables and scripted samples give `clear`, `shared` (naming the app, or `unknown`) and `not_measurable` exactly as §10.8.4 says.

#### 33. `evidence-trail` — Evidence trail: kernel log, rolling record, Windows events, lease log and versions

15 min · deps: `fake-device`, `helpers-nokill`

- **Owns:** `engine/voxpop_engine/evidence.py`, `engine/tests/test_evidence.py`
- **Spec:**
  - §10.10.1–§10.10.5: the kmsg stream (100 lines/s cap), the rolling record (3 s; 60 min; 24 hourly files), Windows events, the lease log, the version record; §10.11.1 fakes; nothing real opened in fake mode
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_evidence.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** On fakes the kernel log, rolling record and lease log capture scripted lines and samples at their intervals and caps, and fake mode never opens a real source.

#### 34. `incident-notes` — Incident notes and alerts

12 min · deps: `evidence-trail`, `redact-logging`

- **Owns:** `engine/tests/test_incident_notes.py`
- **Also edits:** `engine/voxpop_engine/evidence.py`
- **Spec:**
  - §10.10.6 notes in `logs/incidents/<id>/`, redacted; §10.10.7 and §7.7 alerts with stable keys and one surface each; `gpu_wedged` always shows
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_incident_notes.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** An incident note written from scripted evidence has every §10.10.6 field and no planted key, and its alert is emitted once.

#### 35. `admission` — VRAM and RAM budgets and admission

15 min · deps: `fake-device`

- **Owns:** `engine/voxpop_engine/admission.py`, `engine/tests/test_admission.py`
- **Spec:**
  - §10.7.1–§10.7.6: readings; VRAM per host and model (1.10 margin, 600 MiB context, 1,024 MiB increment); admission (3,072 / 4,096 / 2,048 MiB, 10 s re-check); RAM; three `oom` pause the lane; spill and pressure
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_admission.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Admission admits or refuses each scripted reading exactly as §10.7.3 says, with its reason.

#### 36. `arbiter-core` — The GPU arbiter: requests, priorities, order and the dispatch loop

15 min · deps: `lease-locking`, `admission`, `guard`

- **Owns:** `engine/voxpop_engine/arbiter.py`, `engine/tests/test_arbiter.py`
- **Spec:**
  - §10.5.1–§10.5.4: requests, priority classes, order and fairness, the dispatch loop (lease → guard → admission → send); one GPU-heavy command at a time; stub clients until `arbiter-hosts`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_arbiter.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** With stub clients at most one GPU-heavy command is ever in flight, and priorities and fairness hold.

#### 37. `arbiter-lane` — GPU lane states, switch costs and the guard's verdicts

15 min · deps: `arbiter-core`

- **Owns:** `engine/tests/test_arbiter_lane.py`
- **Also edits:** `engine/voxpop_engine/arbiter.py`
- **Spec:**
  - §10.5.5–§10.5.6 switch costs, announced waits, lane states and the GPU status; §10.8.6 verdict actions (remembered proceed, `unknown` once, activity always waits, re-check every 30 s)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_arbiter_lane.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Every lane state of §10.5.6 is reachable with its reason, and each verdict of §10.8.6 leads to its action.

#### 38. `incidents-procedure` — Device incidents: records, procedure, quarantine, breakers and the canary

15 min · deps: `arbiter-lane`, `incident-notes`

- **Owns:** `engine/voxpop_engine/incidents.py`, `engine/tests/test_incidents.py`
- **Spec:**
  - §10.9.1–§10.9.4, §10.9.7: records, the ordered procedure with back-off 30 s × 2^(k−1) up to 900 s, quarantine at two incidents, breakers B1–B3, the canary; a state machine wired in `arbiter-hosts`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_incidents.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Scripted incidents walk §10.9.2's steps in order, quarantine an item at its second incident, and trip each breaker at its threshold.

#### 39. `incidents-settle` — Settle, the wedged GPU, sleep and resume, and incidents at start

12 min · deps: `incidents-procedure`

- **Owns:** `engine/tests/test_incidents_settle.py`
- **Also edits:** `engine/voxpop_engine/incidents.py`
- **Spec:**
  - §10.9.5 settle (0.5 s; 4 flat within 16 MiB; ≥2 s; ≥50% back; 120 s); §10.9.6 wedged (lease kept; the next start paused); §10.9.8 sleep and resume; §10.9.9 at start
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_incidents_settle.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** A settle that never comes marks the GPU wedged with the lease kept, and resume runs the canary before any work.

#### 40. `sweep` — The start-up sweep

15 min · deps: `lifecycle-identity`, `lease-files`, `helpers-nokill`

- **Owns:** `engine/tests/test_sweep.py`, `engine/tests/fixtures/sweep/`
- **Also edits:** `engine/voxpop_engine/lifecycle.py`
- **Spec:**
  - §10.4.8: a stale engine waited for 90 s, never killed; lease holders get SIGTERM only; lease-free orphans killed after 10 s and logged; state D limit 60 s; §4.5 step 7; §10.11.2 tests 10–11
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/lifecycle.py:236-290` (the sweep; its SIGKILL path is replaced)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_sweep.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** §10.11.2 tests 10 and 11 pass: a lease holder gets SIGTERM only, a lease-free orphan is killed after its grace and logged, and LyreBird's processes never match.

### Phase 5: New: schema v1

The database file, migration 1, records, states, settings, consistency checks and backups.

| # | id | title | deps | min | gpu |
|---|---|---|---|---|---|
| 41 | `db-core` | Database file, connection, ids and canonical JSON | `config-roots` | 15 |  |
| 42 | `db-schema` | Schema v1 and the migration runner | `db-core` | 15 |  |
| 43 | `db-records` | Records with structure: the Booth, recipes, judges and the fixture voice | `db-schema` | 12 |  |
| 44 | `db-states` | States, completion transactions and measurements | `db-records` | 15 |  |
| 45 | `db-settings` | Settings and properties | `db-records` | 12 |  |
| 46 | `dbcheck` | Consistency checks and search | `db-states` | 12 |  |
| 47 | `backup-disk` | Backups, daily and before migrations, and disk readings | `db-schema`, `library-paths`, `db-core` | 15 |  |

#### 41. `db-core` — Database file, connection, ids and canonical JSON

15 min · deps: `config-roots`

- **Owns:** `engine/voxpop_engine/db.py`, `engine/voxpop_engine/ids.py`, `engine/tests/test_db.py`, `engine/tests/test_ids.py`
- **Spec:**
  - §12.2 the file, connection, pragmas, refusals and a read-only second connection; §12.3; §1.2.1 ids and derived ids, §1.3 times and §1.4.3 canonical JSON in `ids.py` (standard library; joins §8.15's worker-side list: D5)
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/db.py:60-150` (ids, times, fts_query); `engine/lyrebird_engine/db.py:542-670` (connection, RLock, WAL, BEGIN IMMEDIATE, migrations); `engine/tests/test_db.py` (plumbing cases only)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_db.py tests/test_ids.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Every refusal of §12.2 happens with its message on a temporary database, the pragmas are set, and canonical JSON matches §1.4.3.

#### 42. `db-schema` — Schema v1 and the migration runner

15 min · deps: `db-core`

- **Owns:** `engine/voxpop_engine/sql/schema_v1.sql`, `engine/tests/test_db_schema.py`, `docs/build/spec-errata/db-schema.md`
- **Also edits:** `engine/voxpop_engine/db.py`, `docs/SPEC.md`
- **Spec:**
  - §12.4: migration 1 from `docs/build/inputs/schema_v1.sql` (112 statements; checked by validate.py and validate2.py); puts the eight blocks into SPEC §12.4 and logs erratum E1
  - §12.9 the runner (`complete_statement`, one transaction, a `migrations` row, a newer schema refused); §12.10.1's Schema and Rules rows
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/db.py:156-222` (migration 1 as strings; replaced)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_db_schema.py tests/test_db.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Migration 1 builds a database equal to running `schema_v1.sql` alone, the SQL equals SPEC §12.4's blocks, and every guard refuses its bad write.

#### 43. `db-records` — Records with structure: the Booth, recipes, judges and the fixture voice

12 min · deps: `db-schema`

- **Owns:** `engine/voxpop_engine/records.py`, `engine/tests/test_records.py`
- **Spec:**
  - §12.5.1 the Booth and Lab projects, once, with `base_seed`, and one fixture voice (§12.1); §12.5.2 recipes and §12.5.3 judges as derived ids; `id_collision`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_records.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Identical definitions share one recipe or judge row, a different one raises `id_collision`, and the Booth exists exactly once after any number of opens.

#### 44. `db-states` — States, completion transactions and measurements

15 min · deps: `db-records`

- **Owns:** `engine/voxpop_engine/states.py`, `engine/tests/test_states.py`
- **Spec:**
  - §12.6 states and their recomputation; §12.7 items 3–4: completion compare-and-set (late, stale, duplicate); §12.4.6 `perf_stats` rules
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_states.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** §12.10.1's Completion, States and Measurements rows pass.

#### 45. `db-settings` — Settings and properties

12 min · deps: `db-records`

- **Owns:** `engine/voxpop_engine/settings.py`, `engine/tests/test_settings.py`
- **Spec:**
  - §12.8: the settings registry (types, defaults, validation; read-only and raise-only keys; no secret-like key) and properties; §6.17 test 9
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_settings.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** A patch with one bad key changes nothing, invalid stored values read as their defaults, and no secret-like key can exist.

#### 46. `dbcheck` — Consistency checks and search

12 min · deps: `db-states`

- **Owns:** `engine/voxpop_engine/dbcheck.py`, `engine/tests/test_dbcheck.py`
- **Spec:**
  - §12.10.1's consistency checks on the read-only connection, and its Search row (accents folded, hostile FTS input harmless)
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/db.py` (fts_query); `engine/tests/test_db.py` (search cases)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_dbcheck.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Each consistency check catches its seeded fault and passes on a clean database.

#### 47. `backup-disk` — Backups, daily and before migrations, and disk readings

15 min · deps: `db-schema`, `library-paths`, `db-core`

- **Owns:** `engine/voxpop_engine/backup.py`, `engine/voxpop_engine/disk.py`, `engine/tests/test_backup.py`, `engine/tests/test_disk.py`
- **Also edits:** `engine/voxpop_engine/db.py`
- **Spec:**
  - §13.8.1–§13.8.2 `daily` and `premigrate` backups (read-only `VACUUM INTO` a `.part`, quick_check, sidecar, kept per reason; a failed premigrate stops start-up); §13.10's M0 disk readings and the `stop` level
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/lifecycle.py:294-334` (daily backup); `engine/lyrebird_engine/db.py:600-620` (VACUUM INTO)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_backup.py tests/test_disk.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** A write commits while a backup runs, every backup passes `quick_check` with its sidecar, pruning keeps the right number per reason, and a failed `premigrate` stops the migration.

### Phase 6: New: worker protocol and fakes

Protocol v1, the registry, fault injection, the fake TTS and ASR, both workers, the engine-side client and host pool, and the arbiter wired to real fake hosts.

| # | id | title | deps | min | gpu |
|---|---|---|---|---|---|
| 48 | `registry` | Registry: engines, hosts, models, ParamSpec v1 and capability manifests | `config-roots` | 15 |  |
| 49 | `protocol-messages` | Protocol v1: framing, commands, events, errors and exit codes | `registry` | 15 |  |
| 50 | `protocol-loop` | Protocol v1: the host loop, cancel, ping, drain, signals and the lease fd | `protocol-messages`, `lease-locking` | 15 |  |
| 51 | `faults` | Fault tokens, the fault field and crash points | `registry` | 12 |  |
| 52 | `fake-tts-audio` | The fake TTS: speech-like audio, timing and its sidecar | `faults`, `protocol-messages`, `db-core` | 15 |  |
| 53 | `fake-tts-faults` | The fake TTS: generate, load and prepare faults | `fake-tts-audio`, `fake-device` | 15 |  |
| 54 | `fake-asr` | The fake ASR | `fake-tts-faults` | 12 |  |
| 55 | `gpu-worker-host` | The TTS host entry point on the fake backend | `protocol-loop`, `fake-tts-faults` | 15 |  |
| 56 | `gpu-worker-faults` | The TTS host under faults, lease waits and drains | `gpu-worker-host` | 15 |  |
| 57 | `nq-worker-fake` | The NQ worker on the fake ASR | `gpu-worker-host`, `fake-asr` | 12 |  |
| 58 | `worker-client` | The engine-side worker client | `gpu-worker-faults`, `nq-worker-fake`, `hostenv` | 15 |  |
| 59 | `host-pool` | Host pool: Tier 1 residency, idle unload and hung hosts | `worker-client`, `arbiter-lane` | 15 |  |
| 60 | `arbiter-hosts` | Wire the arbiter, the host pool and incidents together | `host-pool`, `incidents-settle`, `arbiter-core`, `incidents-procedure` | 15 |  |

#### 48. `registry` — Registry: engines, hosts, models, ParamSpec v1 and capability manifests

15 min · deps: `config-roots`

- **Owns:** `engine/voxpop_engine/registry.py`, `engine/tests/test_registry.py`
- **Spec:**
  - §1.1.4 keys; §8.6 ModelInfo and ParamSpec v1 with validation (never clamped); §15.7–§15.8 the parity models; §16.2 the Whisper models; capability manifests from `capabilities/<engine>.json` (D6); `registry_sha256`; standard library only
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/config.py:150-322` (ParamSpec, ModelSpec and BackendSpec patterns)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_registry.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** The registry describes `chatterbox` and `nq` with §15.7's ParamSpecs, and validates or refuses parameter sets exactly as §8.6 says.

#### 49. `protocol-messages` — Protocol v1: framing, commands, events, errors and exit codes

15 min · deps: `registry`

- **Owns:** `engine/voxpop_engine/protocol.py`, `engine/tests/test_protocol.py`
- **Spec:**
  - §8.4 framing and the 1 MiB limit; §8.5 `ready` with `code_sha256` and `registry_sha256`; §8.7 commands validated (unknown fields and real-mode `fault` refused); §8.8–§8.9; §8.11.3, §8.12.1, §8.12.3; §8.17
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/gpu_worker.py:1106-1160` (read_lines, ProtocolWriter); `engine/tests/test_worker_fake.py` (framing cases)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_protocol.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** The test_protocol.py inventory passes: framing, the 1 MiB limit, parsing and refusals, ParamSpec validation, `fault` refused in real mode, event shapes and exit codes.

#### 50. `protocol-loop` — Protocol v1: the host loop, cancel, ping, drain, signals and the lease fd

15 min · deps: `protocol-messages`, `lease-locking`

- **Owns:** `engine/tests/test_protocol_loop.py`
- **Also edits:** `engine/voxpop_engine/protocol.py`
- **Spec:**
  - §8.3 hardening; §8.11.1 every cancel case; `ping` within 1 s mid-command; §8.10 and §10.3.3 lease-fd rules and a synchronise point before terminal events; §8.11.4–§8.11.5, §10.4.5–§10.4.6 drains (exit 4, 3) with `LOCK_EX`, never `LOCK_UN`
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/gpu_worker.py:1158-1464` (Worker loop, cancel thread, main)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_protocol_loop.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** An in-process loop with a dummy backend answers `ping` within 1 s mid-command, cancels at a step, and drains on stdin EOF and SIGTERM without unlocking the lease fd.

#### 51. `faults` — Fault tokens, the fault field and crash points

12 min · deps: `registry`

- **Owns:** `engine/voxpop_engine/faults.py`, `engine/tests/test_faults.py`
- **Spec:**
  - §9.5.1 the token grammar, removal before anything reads the text, refusals; §9.5.2 placement by stage; §9.5.3 the catalogue; §9.6.6 crash points (an unknown one stops start-up)
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/gpu_worker.py:85-100` (prompt tokens)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_faults.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Every catalogue entry parses with its defaults, tokens are removed with their faults placed by stage, and a crash point fires on its n-th reach.

#### 52. `fake-tts-audio` — The fake TTS: speech-like audio, timing and its sidecar

15 min · deps: `faults`, `protocol-messages`, `db-core`

- **Owns:** `engine/voxpop_engine/fake_tts.py`, `engine/tests/test_fake_tts.py`
- **Spec:**
  - §9.3.1–§9.3.4: the real host's keys and ParamSpecs with a 40-zero `model_rev`; deterministic speech-like audio on the 2⁻¹² grid with the param effects; 20 ms cancel steps and stray prints; the sidecar, with `audio_key()` defined here (D5)
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/gpu_worker.py:700-800` (FakeBackend, _simulate_steps)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_fake_tts.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** §9.3.2's properties pass: byte-identical repeats, duration within ±15%, the 2⁻¹² grid, exact-zero pauses and sidecar intervals within 1 ms.

#### 53. `fake-tts-faults` — The fake TTS: generate, load and prepare faults

15 min · deps: `fake-tts-audio`, `fake-device`

- **Owns:** `engine/tests/test_fake_tts_faults.py`
- **Also edits:** `engine/voxpop_engine/fake_tts.py`
- **Spec:**
  - §9.5.3's generate, load and prepare faults as the fake TTS applies them (cuda exit 2 and crash inside the section; hang ignoring all but SIGUSR1; fork); §9.6.2 VRAM registration; §9.6.4 ledger lines
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_fake_tts_faults.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Every generate, load and prepare fault shows up as §9.5.3's table says.

#### 54. `fake-asr` — The fake ASR

12 min · deps: `fake-tts-faults`

- **Owns:** `engine/voxpop_engine/fake_asr.py`, `engine/tests/test_fake_asr.py`
- **Spec:**
  - §9.4 steps 1–8 (sidecar by audio key, words, segments, VAD, ASR faults, timing, the fake judge, never a GPU); §8.9.2 the result document
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_fake_asr.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** For a fake take's FLAC the fake ASR returns exactly the sidecar's words, applies each ASR fault, and refuses audio it has no sidecar for.

#### 55. `gpu-worker-host` — The TTS host entry point on the fake backend

15 min · deps: `protocol-loop`, `fake-tts-faults`

- **Owns:** `engine/voxpop_engine/gpu_worker.py`, `engine/voxpop_engine/backends/__init__.py`, `engine/tests/test_gpu_worker_fake.py`
- **Spec:**
  - §8.1–§8.2 options; the backend chosen for `--host` (real backends imported only inside a leased `load`); §8.5 `ready`; §8.7 on the fake (several models, evict, voice cache, the `voice_unknown` retry); §8.9; §9.7.2 `--selfcheck`; §9.2 the real lease fd refused
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/gpu_worker.py:1300-1464` (main; PDEATHSIG becomes SIGTERM); `engine/tests/test_worker_fake.py:1-1000`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_gpu_worker_fake.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** The host-basics part of §9.7.1's test_gpu_worker_fake.py inventory passes against real subprocess hosts on a test lease, and `--selfcheck` passes in `control`.

#### 56. `gpu-worker-faults` — The TTS host under faults, lease waits and drains

15 min · deps: `gpu-worker-host`

- **Owns:** `engine/tests/test_gpu_worker_faults.py`
- **Spec:**
  - §9.7.1 row 2's fault and drain cases (cancel, oom, cuda, crash, hang, lease waits, stdin EOF, parent gone, PDEATHSIG, engine SIGKILL), in a sibling test file (D9)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_gpu_worker_faults.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Every fault and drain case of §9.7.1 row 2 passes, and no host is ever killed except by itself or the test's own clean-up.

#### 57. `nq-worker-fake` — The NQ worker on the fake ASR

12 min · deps: `gpu-worker-host`, `fake-asr`

- **Owns:** `engine/voxpop_engine/nq_worker.py`, `engine/tests/test_nq_worker_fake.py`
- **Spec:**
  - §8.1–§8.2 `--device`; §8.7.5 the result written to a file; §16.1; §9.11 test 8's CPU refusals; `nice` 10 (§16.4); `--selfcheck`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_nq_worker_fake.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** The test_nq_worker_fake.py inventory passes, including the CPU-placement refusals.

#### 58. `worker-client` — The engine-side worker client

15 min · deps: `gpu-worker-faults`, `nq-worker-fake`, `hostenv`

- **Owns:** `engine/voxpop_engine/worker_client.py`, `engine/tests/test_worker_client.py`
- **Spec:**
  - §8.13 `WorkerClient` (FIFO, cancel bypass, non-blocking sends, stderr tail, respawn, the lease handle at spawn, no kill method), spawned from the loop thread (§3.2); §8.11.2 clocks and bounds, `on_late`; §8.12.2 codes
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/worker_client.py:141-655` (WorkerClient); `engine/tests/test_worker_fake.py:1001-1165`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_worker_client.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** The test_worker_client.py inventory passes against fake hosts, and the client has no code path that kills a host.

#### 59. `host-pool` — Host pool: Tier 1 residency, idle unload and hung hosts

15 min · deps: `worker-client`, `arbiter-lane`

- **Owns:** `engine/voxpop_engine/host_pool.py`, `engine/tests/test_host_pool.py`
- **Spec:**
  - §8.13 one client per host; §10.6.1 Tier 1; §10.6.2 refused before a probe; idle unload at 10 min; §10.3.3, §10.3.5 the engine's hold through start, teardown and settle; §10.4.1–§10.4.3 timeouts, hung hosts, cancel; never a kill on a timeout
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/worker_client.py:658-750` (WorkerPool; replaced)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_host_pool.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** On fakes at most one GPU host is ever alive, an idle host unloads after the scaled idle time, and a hung host gets no signal but SIGUSR1.

#### 60. `arbiter-hosts` — Wire the arbiter, the host pool and incidents together

15 min · deps: `host-pool`, `incidents-settle`, `arbiter-core`, `incidents-procedure`

- **Owns:** `engine/tests/scenarios/test_arbiter_hosts.py`
- **Also edits:** `engine/voxpop_engine/arbiter.py`, `engine/voxpop_engine/host_pool.py`, `engine/voxpop_engine/incidents.py`
- **Spec:**
  - §10.5.4 end to end with fake hosts; §10.9.2 wired to the pool (shutdown under the engine's hold, settle, restart, canary first); §10.11.2 tests 13–14
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/scenarios/test_arbiter_hosts.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** With fake hosts the ledger never shows two processes in a section, a `cuda` fault walks the incident procedure, and §10.11.2 tests 13 and 14 pass.

### Phase 7: New: the take pipeline

Seeds, WER and CER, NQ gate v0, work items, the take writer, the perform-check flow and start-up recovery.

| # | id | title | deps | min | gpu |
|---|---|---|---|---|---|
| 61 | `seeds-nq-text` | Seed schedule, text normaliser, WER and CER | `skel-repo` | 15 |  |
| 62 | `nq-gate` | NQ gate v0, judge records and NQ check rows | `seeds-nq-text`, `db-records` | 12 |  |
| 63 | `scheduler-items` | Scheduler: work items, lanes, pause, cancel and quarantine | `db-states`, `db-settings`, `arbiter-hosts` | 15 |  |
| 64 | `take-writer` | The take writer and provenance | `scheduler-items`, `library-paths`, `audio-flac`, `backup-disk` | 15 |  |
| 65 | `pipeline-flow` | Perform, take, check and verdict | `take-writer`, `nq-gate`, `worker-client`, `faults`, `scheduler-items` | 15 |  |
| 66 | `recovery` | Start-up recovery | `pipeline-flow` | 15 |  |

#### 61. `seeds-nq-text` — Seed schedule, text normaliser, WER and CER

15 min · deps: `skel-repo`

- **Owns:** `engine/voxpop_engine/seeds.py`, `engine/voxpop_engine/textnorm.py`, `engine/tests/test_seeds.py`, `engine/tests/test_textnorm.py`
- **Spec:**
  - §17.7, §15.5 the seed schedule; §16.6 Whisper's EnglishTextNormalizer vendored as `textnorm.py` from a pinned commit (MIT); WER and CER from jiwer; §17.7's skip and hallucination classes
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_seeds.py tests/test_textnorm.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Seeds match hand-computed vectors, and WER and CER match hand-worked cases after normalisation.

#### 62. `nq-gate` — NQ gate v0, judge records and NQ check rows

12 min · deps: `seeds-nq-text`, `db-records`

- **Owns:** `engine/voxpop_engine/nq.py`, `engine/tests/test_nq.py`
- **Spec:**
  - §16.3 the judge's fields and id (fake: `asr: fake`); §16.5 gate v0 (`not_run`, `pass`, `listen` with reasons; never `retry`) and its fields; §16.12's T0 rows
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_nq.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Gate v0 gives `pass`, `listen` (with each reason) and `not_run` exactly as §16.5 says on fixture word rows.

#### 63. `scheduler-items` — Scheduler: work items, lanes, pause, cancel and quarantine

15 min · deps: `db-states`, `db-settings`, `arbiter-hosts`

- **Owns:** `engine/voxpop_engine/scheduler.py`, `engine/tests/test_scheduler.py`
- **Spec:**
  - §12.6.2 transitions; priorities (§10.5.2); the GPU lane through the arbiter and a CPU lane for CPU NQ (§16.4); §6.9 pause, resume and cancel; §10.9.3 quarantine; §4.6 step 1; no cancel watchdog (§8.17)
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/scheduler.py:293-315` (pause, resume, stop now)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_scheduler.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Items move only through §12.6.2's transitions, pause, resume and cancel behave as §6.9 says, and an item that crashes its host twice is quarantined.

#### 64. `take-writer` — The take writer and provenance

15 min · deps: `scheduler-items`, `library-paths`, `audio-flac`, `backup-disk`

- **Owns:** `engine/voxpop_engine/takes.py`, `engine/tests/test_takes.py`
- **Spec:**
  - §13.5.1 steps 1–8; §13.3 and §0 rule 7: every provenance field; §13.4.2–§13.4.4 file first, row second, write intents; §13.10 `stop`; §9.6.6's four take crash points; `perf_stats`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_takes.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** §13.12's take-writer row passes: a 24-bit FLAC at the native rate whose hash, size and frames match its row, committed after the rename, and nothing stored for bad or mismatched results.

#### 65. `pipeline-flow` — Perform, take, check and verdict

15 min · deps: `take-writer`, `nq-gate`, `worker-client`, `faults`, `scheduler-items`

- **Owns:** `engine/tests/scenarios/test_pipeline.py`
- **Also edits:** `engine/voxpop_engine/scheduler.py`
- **Spec:**
  - §6.9's flow (line and item in one transaction; tokens removed and placed by stage; the scheduled seed; `<item>:<n>` req ids; the take event before done); §16.1 the check item by `nq_placement`; the 350-character limit and `lab_only` refusal (§15.8–§15.9)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/scenarios/test_pipeline.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** In-process with fake hosts, one line yields exactly one take with full provenance and one gate-v0 check, and `{{fault:garble}}` yields `listen` with a mismatch.

#### 66. `recovery` — Start-up recovery

15 min · deps: `pipeline-flow`

- **Owns:** `engine/voxpop_engine/recovery.py`, `engine/tests/test_recovery.py`
- **Spec:**
  - §13.5.2 steps 1–7 (intents adopted or requeued; interrupted items requeued keeping `dispatch_n`; `.part` and `tmp/` sweeps; recompute; start paused with `restart_recovery`); §12.11; §4.5 step 12
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/db.py:1034-1048` (recover_interrupted); `engine/lyrebird_engine/lifecycle.py:391-429` (.part sweep)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_recovery.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Leftovers from each crash point resolve as §13.5.2 says (adopted or requeued, never two takes, no `.part` left), and the queue comes back paused.

### Phase 8: New: API v1

The app core, views, the status chip's composition, and the admin, state, Booth and GPU routes.

| # | id | title | deps | min | gpu |
|---|---|---|---|---|---|
| 67 | `app-core` | API core: the Engine, errors, request rules, static UI, health and session | `auth-sessions`, `redact-logging`, `db-core`, `test-isolation` | 15 |  |
| 68 | `views` | API views | `app-core`, `pipeline-flow`, `arbiter-hosts` | 12 |  |
| 69 | `chip-engine` | The status chip, composed by the engine | `views` | 15 |  |
| 70 | `routes-admin` | Admin routes for the launcher | `chip-engine`, `scheduler-items`, `admission`, `incidents-settle`, `app-core` | 12 |  |
| 71 | `routes-state` | State, settings and engine routes, and environment health | `views`, `db-settings`, `registry`, `app-core` | 15 |  |
| 72 | `routes-booth` | Booth, segment, take, audio, queue and work-item routes | `routes-state`, `pipeline-flow`, `app-core` | 15 |  |
| 73 | `routes-gpu` | GPU, host, guard and incident routes | `views`, `arbiter-hosts`, `app-core` | 12 |  |

#### 67. `app-core` — API core: the Engine, errors, request rules, static UI, health and session

15 min · deps: `auth-sessions`, `redact-logging`, `db-core`, `test-isolation`

- **Owns:** `engine/voxpop_engine/app.py`, `engine/voxpop_engine/routes/__init__.py`, `engine/tests/test_app.py`
- **Spec:**
  - §6.1–§6.3 and §1.5 errors; §6.2 request rules (415, 413, 400 for unknown fields and params, 404 for malformed ids, objects only, cursors, 503 while stopping); §6.5 health within 100 ms without the database, and the session route; §6.15 static UI; §5.4.4 item 3
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/app.py:90-187` (errors, middleware, _Body); `engine/lyrebird_engine/app.py:560-720` (Engine, build_engine, static files, health, session); `engine/tests/test_api.py` (kept cases)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_app.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** §6.17 tests 2, 6 (its 503 part) and 7 pass.

#### 68. `views` — API views

12 min · deps: `app-core`, `pipeline-flow`, `arbiter-hosts`

- **Owns:** `engine/voxpop_engine/views.py`, `engine/tests/test_views.py`
- **Spec:**
  - §6.16's views with every documented field (null when empty), in §1.3–§1.4's formats
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_views.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Each view serialises a fixture record with every documented field and passes §1.4.2's rules.

#### 69. `chip-engine` — The status chip, composed by the engine

15 min · deps: `views`

- **Owns:** `engine/voxpop_engine/chip.py`, `engine/tests/test_chip.py`, `engine/tests/fixtures/format_vectors.json`, `ui/src/gallery/chip-fixtures.json`
- **Spec:**
  - §18.8.1–§18.8.5 the chip object, §18.8.3's states and priorities, §18.8.4's vectors shared through `fixtures/format_vectors.json`; §18.8.8 `python -m voxpop_engine.chip --fixtures` with an up-to-date test; the launcher's 63-character tooltip
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_chip.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Each row of §18.8.3 has a passing case with its priority, and chip-fixtures.json regenerates byte for byte.

#### 70. `routes-admin` — Admin routes for the launcher

12 min · deps: `chip-engine`, `scheduler-items`, `admission`, `incidents-settle`, `app-core`

- **Owns:** `engine/voxpop_engine/routes/admin.py`, `engine/tests/test_routes_admin.py`
- **Also edits:** `engine/voxpop_engine/app.py`
- **Spec:**
  - §6.6 the launcher routes, with status built from memory only; the admin class (§5.3.4); §6.17 test 8
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_routes_admin.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Every admin route answers only with the launcher header, and status answers within 50 ms with 10,000 items queued without touching the database.

#### 71. `routes-state` — State, settings and engine routes, and environment health

15 min · deps: `views`, `db-settings`, `registry`, `app-core`

- **Owns:** `engine/voxpop_engine/routes/state.py`, `engine/voxpop_engine/envs.py`, `engine/tests/test_routes_state.py`, `engine/tests/test_envs.py`
- **Also edits:** `engine/voxpop_engine/app.py`
- **Spec:**
  - §6.7 state and settings; §6.8 the engine catalogue and its checks; §14.7's quick and health checks in `envs.py` (no subprocess); fakes report installed (§9.3.1)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_routes_state.py tests/test_envs.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** The catalogue reports each environment's health from its stamp without a subprocess, and a settings patch with one bad key changes nothing.

#### 72. `routes-booth` — Booth, segment, take, audio, queue and work-item routes

15 min · deps: `routes-state`, `pipeline-flow`, `app-core`

- **Owns:** `engine/voxpop_engine/routes/booth.py`, `engine/tests/test_routes_booth.py`
- **Also edits:** `engine/voxpop_engine/app.py`
- **Spec:**
  - §6.9 perform-line with every field rule and error, the lists, the queue and work items; §6.10 audio from its file (Range, ETag, If-Range, 304, `file_missing`); §6.17 tests 3–5
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/app.py:495-519` (Range handling)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_routes_booth.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** §6.17 tests 4 and 5 and the route part of test 3 pass: Range answers, honest-capability refusals and cursor walking.

#### 73. `routes-gpu` — GPU, host, guard and incident routes

12 min · deps: `views`, `arbiter-hosts`, `app-core`

- **Owns:** `engine/voxpop_engine/routes/gpu.py`, `engine/tests/test_routes_gpu.py`
- **Also edits:** `engine/voxpop_engine/app.py`
- **Spec:**
  - §6.11's routes and their 409 refusals
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_routes_gpu.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Each §6.11 route answers its documented shape and refuses the states it must with 409 `conflict`.

### Phase 9: New: events and engine assembly

Server-sent events, the start-up and shutdown sequences, and the OpenAPI contract.

| # | id | title | deps | min | gpu |
|---|---|---|---|---|---|
| 74 | `events-stream` | Events: the stream, topics and catalogue | `app-core`, `views`, `skel-engine-media` | 15 |  |
| 75 | `events-coalesce` | Events: coalescing, throttling, slow clients, alerts and notices | `events-stream`, `incident-notes`, `skel-engine-media` | 15 |  |
| 76 | `engine-startup` | Engine assembly: the start-up sequence | `main-cli`, `sweep`, `backup-disk`, `recovery`, `routes-admin`, `routes-booth`, `routes-gpu`, `events-coalesce`, `evidence-trail`, `app-core` | 15 |  |
| 77 | `engine-shutdown` | Engine assembly: the shutdown sequence and the drain | `engine-startup`, `main-cli`, `app-core` | 15 |  |
| 78 | `openapi` | The OpenAPI document and the contract test | `engine-shutdown`, `routes-state`, `events-stream` | 10 |  |

#### 74. `events-stream` — Events: the stream, topics and catalogue

15 min · deps: `app-core`, `views`, `skel-engine-media`

- **Owns:** `engine/voxpop_engine/routes/events.py`, `engine/tests/test_events_stream.py`
- **Also edits:** `engine/voxpop_engine/events.py`, `engine/tests/test_events.py`, `engine/voxpop_engine/app.py`
- **Spec:**
  - §7.1 the stream (`hello`, keepalive at 15 s, `gpu` every 10 s, `bye`, 16 streams); §7.2 topics; §7.3 the M0 catalogue; §7.6; §7.8 tests 4, 6, 7
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/events.py`; `engine/lyrebird_engine/app.py` (SSE route); `engine/tests/test_events.py`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_events.py tests/test_events_stream.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** §7.8 tests 4, 6 and 7 pass.

#### 75. `events-coalesce` — Events: coalescing, throttling, slow clients, alerts and notices

15 min · deps: `events-stream`, `incident-notes`, `skel-engine-media`

- **Owns:** `engine/tests/test_events_coalesce.py`
- **Also edits:** `engine/voxpop_engine/events.py`
- **Spec:**
  - §7.4 coalescing and ordering; §7.5 overflow resync; §7.7 alerts and notice dedupe; §7.8 tests 1–3, 5, 8, 9
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_events.py tests/test_events_stream.py tests/test_events_coalesce.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** §7.8 tests 1, 2, 3, 5, 8 and 9 pass with a fake clock.

#### 76. `engine-startup` — Engine assembly: the start-up sequence

15 min · deps: `main-cli`, `sweep`, `backup-disk`, `recovery`, `routes-admin`, `routes-booth`, `routes-gpu`, `events-coalesce`, `evidence-trail`, `app-core`

- **Owns:** `engine/tests/helpers/live_engine.py`, `engine/tests/test_startup.py`
- **Also edits:** `engine/voxpop_engine/__main__.py`, `engine/voxpop_engine/app.py`, `engine/tests/test_main.py`
- **Spec:**
  - §4.5 steps 1–18 in order, its failures and the 5 s budget; §9.2's fake-mode refusals before any write; real mode refuses `VOXPOP_FAKE_*`; live test engines on 8691–8693 (`helpers/live_engine.py`)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_startup.py tests/test_main.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** A live fake engine on 8691 prints its `VP_STARTING` lines and `VP_READY` within 5 s, and each start-up error code of §4.7 is produced by its fixture.

#### 77. `engine-shutdown` — Engine assembly: the shutdown sequence and the drain

15 min · deps: `engine-startup`, `main-cli`, `app-core`

- **Owns:** `engine/tests/test_shutdown.py`
- **Also edits:** `engine/voxpop_engine/__main__.py`, `engine/voxpop_engine/app.py`
- **Spec:**
  - §4.6 steps 1–6 (drain, the hung phase, hosts stopped under the engine's hold, close, `VP_EXIT`), stdin EOF and `left_running`; §10.4.7; §3.8 rows 3–4; §4.14's rows
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_shutdown.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Shutdowns by the admin route, stdin EOF and SIGTERM each end in `VP_EXIT` with exit 0, a slow fake host is never killed, and Keep waiting extends a hung host's deadline.

#### 78. `openapi` — The OpenAPI document and the contract test

10 min · deps: `engine-shutdown`, `routes-state`, `events-stream`

- **Owns:** `tools/export_openapi.py`, `docs/api/openapi-v1.json`, `engine/tests/test_openapi.py`
- **Spec:**
  - §6.1 `tools/export_openapi.py` → `docs/api/openapi-v1.json`, regenerated and compared in T0; §6.17 test 1
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/export_openapi.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_openapi.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** The regenerated document equals `docs/api/openapi-v1.json`, and §6.17 test 1 passes.

### Phase 10: New: studio shell

Tokens, fonts, icons, primitives, the shell, the status chip, the Settings drawer, the Booth preview, the gallery, the launcher's look and the sign-off pack.

| # | id | title | deps | min | gpu |
|---|---|---|---|---|---|
| 79 | `ui-tokens` | Design tokens, base styles and motion | `skel-ui-state`, `skel-ui-build`, `skel-ui-lib` | 15 |  |
| 80 | `ui-fonts` | Vendored fonts | `ui-tokens`, `skel-ui-build` | 12 |  |
| 81 | `icon-mark` | The app icon: the mark, ICO, PNG and SVG, and the favicon | `ui-tokens`, `skel-launcher`, `skel-ui-build` | 15 |  |
| 82 | `ui-icons` | UI icons and the Icon primitive | `ui-tokens` | 10 |  |
| 83 | `kit-buttons-fields` | Primitives: buttons and fields | `ui-icons`, `ui-fonts`, `skel-ui-build` | 15 |  |
| 84 | `kit-choices-overlays` | Primitives: choices, overlays and the drawer | `kit-buttons-fields`, `skel-ui-build` | 15 |  |
| 85 | `kit-status` | Primitives: badges, progress, meter, timecode, empty state and ON AIR | `kit-buttons-fields`, `skel-ui-lib`, `skel-ui-build` | 12 |  |
| 86 | `ui-keyboard` | Keyboard handling | `kit-choices-overlays`, `skel-ui-lib` | 12 |  |
| 87 | `ui-api-state` | UI: API v1 types, client and stores | `skel-ui-state`, `openapi`, `skel-ui-lib` | 15 |  |
| 88 | `ui-shell` | The shell: top bar, routing, title, session screens, toasts and message log | `ui-api-state`, `kit-choices-overlays`, `kit-status`, `ui-keyboard`, `skel-ui-build`, `skel-ui-state`, `skel-ui-lib` | 15 |  |
| 89 | `ui-chip` | The status chip and its popover | `ui-shell`, `chip-engine` | 15 |  |
| 90 | `ui-settings` | The Settings drawer | `ui-shell` | 15 |  |
| 91 | `ui-booth` | The M0 Booth preview | `ui-shell`, `skel-ui-state` | 15 |  |
| 92 | `ui-mock` | The UI mock engine | `ui-api-state`, `skel-ui-e2e-mock` | 15 |  |
| 93 | `ui-gallery` | The gallery page, sections 01–12 | `kit-status`, `kit-choices-overlays`, `icon-mark`, `ui-fonts`, `skel-ui-build` | 15 |  |
| 94 | `ui-gallery-shell` | The gallery page, sections 13–20 | `ui-gallery`, `ui-chip`, `ui-settings`, `ui-booth` | 12 |  |
| 95 | `launcher-look` | Launcher look: tokens, the new splash and dialogs | `launcher-quit`, `ui-tokens`, `icon-mark`, `skel-launcher` | 15 |  |
| 96 | `ui-shooter` | The shooter and the sign-off pack | `ui-gallery-shell`, `ui-mock`, `launcher-look`, `skel-ui-e2e-mock` | 15 |  |

#### 79. `ui-tokens` — Design tokens, base styles and motion

15 min · deps: `skel-ui-state`, `skel-ui-build`, `skel-ui-lib`

- **Owns:** `ui/src/lib/tokens.ts`, `ui/tests/tokens.test.ts`
- **Also edits:** `ui/src/index.css`, `ui/src/lib/motion.ts`
- **Spec:**
  - §18.3.1–§18.3.4 tokens, contrast pairs, type, space, motion and reduced motion in `@theme static`; §18.2 `vp-`, `--vp-`, `cssVar()`, no hex in TypeScript
- **From LyreBird (`b9f631f`):** `ui/src/index.css:15-67` (theme block, reduced-motion variant)
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm test && npm run build
  ```

- **Done when:** tokens.test.ts passes: every contrast pair meets its ratio, there is no stray colour token, and no TypeScript file holds a hex colour.

#### 80. `ui-fonts` — Vendored fonts

12 min · deps: `ui-tokens`, `skel-ui-build`

- **Owns:** `ui/src/assets/fonts/`, `ui/tests/fonts.test.ts`
- **Also edits:** `ui/src/index.css`
- **Spec:**
  - §18.4 Inter and JetBrains Mono WOFF2 from official releases, `fonts.lock.json` with hashes, OFL files, local `@font-face` only; §2.5
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm test && npm run build
  ```

- **Done when:** fonts.test.ts passes: sizes and hashes match the lock, the licences are present, and no font URL is remote.

#### 81. `icon-mark` — The app icon: the mark, ICO, PNG and SVG, and the favicon

15 min · deps: `ui-tokens`, `skel-launcher`, `skel-ui-build`

- **Owns:** `ui/public/voxpop.svg`, `ui/public/voxpop-small.svg`, `ui/src/lib/appIcon.ts`, `engine/tests/test_make_icon.py`
- **Also edits:** `setup/make_icon.py`, `ui/index.html`
- **Spec:**
  - §18.5.1 the pop-filter mark; §18.5.2 vector drawing, 4×4 supersampling, nine frames, deterministic output, `--check`, `--frames`, `--svg-dir`; §18.5.3 the favicon and `appIcon.ts`; §18.13 erratum 3
- **From LyreBird (`b9f631f`):** `setup/make_icon.py:289-363` (PNG and ICO encoders, atomic write)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../setup/make_icon.py --check --svg-dir ../ui/public
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_make_icon.py
  cd /c/repos/VoxPop/ui && npm test && npm run build
  ```

- **Done when:** make_icon.py writes the same bytes twice, `--check` passes on the committed SVGs, and the ICO holds its nine frames.

#### 82. `ui-icons` — UI icons and the Icon primitive

10 min · deps: `ui-tokens`

- **Owns:** `ui/src/kit/icons.ts`, `ui/src/kit/Icon.tsx`, `ui/tests/icons.test.ts`
- **Spec:**
  - §18.5.5 the M0 icon set and its path rule; §18.7.1 Icon
- **From LyreBird (`b9f631f`):** `ui/src/pixel/Icon.tsx` (replaced); `ui/src/pixel/icons.ts` (replaced)
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm test && npm run build
  ```

- **Done when:** icons.test.ts passes the path rule for every M0 icon.

#### 83. `kit-buttons-fields` — Primitives: buttons and fields

15 min · deps: `ui-icons`, `ui-fonts`, `skel-ui-build`

- **Owns:** `ui/src/kit/Button.tsx`, `ui/src/kit/PlayButton.tsx`, `ui/src/kit/Field.tsx`, `ui/src/kit/fields.tsx`
- **Also edits:** `ui/src/index.css`
- **Spec:**
  - §18.7.1 Button, IconButton, PlayButton, Field and the field family; §18.7.2 variants, sizes, states, one primary per screen, `note` and `shortcut`
- **From LyreBird (`b9f631f`):** `ui/src/pixel/Button.tsx` (behaviour kept); `ui/src/pixel/controls.tsx:26-40,` 208-253
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm test && npm run build
  ```

- **Done when:** The primitives typecheck and build with every variant and state of §18.7.1–§18.7.2.

#### 84. `kit-choices-overlays` — Primitives: choices, overlays and the drawer

15 min · deps: `kit-buttons-fields`, `skel-ui-build`

- **Owns:** `ui/src/kit/Segmented.tsx`, `ui/src/kit/Slider.tsx`, `ui/src/kit/Switch.tsx`, `ui/src/kit/Checkbox.tsx`, `ui/src/kit/Overlay.tsx`, `ui/src/kit/Drawer.tsx`
- **Also edits:** `ui/src/index.css`
- **Spec:**
  - §18.7.1 Segmented (arrow keys; §18.13 erratum 4), Slider, Switch, Checkbox, Modal, ConfirmDialog, Popover and Drawer; §18.10.1–§18.10.2
- **From LyreBird (`b9f631f`):** `ui/src/pixel/controls.tsx:83-190`; `ui/src/pixel/Overlay.tsx:1-110`; `ui/src/index.css:544-556,` 604-643
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm test && npm run build
  ```

- **Done when:** The primitives typecheck and build; their keyboard behaviour is asserted by keyboard.test.ts and the e2e suites.

#### 85. `kit-status` — Primitives: badges, progress, meter, timecode, empty state and ON AIR

12 min · deps: `kit-buttons-fields`, `skel-ui-lib`, `skel-ui-build`

- **Owns:** `ui/src/kit/Badge.tsx`, `ui/src/kit/Progress.tsx`, `ui/src/kit/Meter.tsx`, `ui/src/kit/Timecode.tsx`, `ui/src/kit/EmptyState.tsx`, `ui/src/kit/OnAirTally.tsx`
- **Also edits:** `ui/src/lib/format.ts`, `ui/tests/format.test.ts`, `ui/src/index.css`
- **Spec:**
  - §18.7.1 badges, progress, meter, timecode, empty state and ON AIR (unwired); §18.7.3's words (`not_run` reads "Not checked")
- **From LyreBird (`b9f631f`):** `ui/src/components/StatusBar.tsx:63-123` (meter); `ui/src/pixel/Panel.tsx:100`
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm test && npm run build
  ```

- **Done when:** The timecode vectors pass in format.test.ts, and the primitives build.

#### 86. `ui-keyboard` — Keyboard handling

12 min · deps: `kit-choices-overlays`, `skel-ui-lib`

- **Owns:** `ui/tests/keyboard.test.ts`
- **Also edits:** `ui/src/lib/keyboard.ts`
- **Spec:**
  - §18.10.1–§18.10.3 `resolveKey` over keys × contexts, no clash within a scope, typing never triggers Space or J/K
- **From LyreBird (`b9f631f`):** `ui/src/lib/keyboard.ts`
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm test && npm run build
  ```

- **Done when:** keyboard.test.ts passes over every key and context and finds no clash within a scope.

#### 87. `ui-api-state` — UI: API v1 types, client and stores

15 min · deps: `skel-ui-state`, `openapi`, `skel-ui-lib`

- **Owns:** `ui/src/state/booth.ts`
- **Also edits:** `ui/src/api/client.ts`, `ui/src/api/types.ts`, `ui/src/state/live.ts`, `ui/src/state/server.ts`, `ui/src/state/bootstrap.ts`, `ui/tests/client.test.ts`, `ui/tests/stores.test.ts`
- **Spec:**
  - §6's M0 views as TypeScript types (checked against the OpenAPI file) and client calls; §7.6 SSE topics, resync and watchdog; the booth store with LyreBird's `liveMark` guard
- **From LyreBird (`b9f631f`):** `ui/src/state/jobs.ts:7-32` (liveMark and fromReply pattern)
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm test && npm run build
  ```

- **Done when:** client.test.ts and stores.test.ts pass against recorded responses for every M0 route the UI uses.

#### 88. `ui-shell` — The shell: top bar, routing, title, session screens, toasts and message log

15 min · deps: `ui-api-state`, `kit-choices-overlays`, `kit-status`, `ui-keyboard`, `skel-ui-build`, `skel-ui-state`, `skel-ui-lib`

- **Owns:** `ui/src/shell/TopBar.tsx`, `ui/src/shell/MessageLog.tsx`, `ui/src/shell/title.ts`
- **Also edits:** `ui/src/App.tsx`, `ui/src/main.tsx`, `ui/src/shell/SessionScreen.tsx`, `ui/src/shell/Toasts.tsx`, `ui/src/shell/LoadFailed.tsx`, `ui/src/state/ui.ts`, `ui/src/state/toasts.ts`, `ui/src/lib/notify.ts`
- **Spec:**
  - §18.6.1–§18.6.5 the top bar, hash routing (the nonce removed first), the title from the chip, four session screens, toasts, the message log and in-app alerts
- **From LyreBird (`b9f631f`):** `ui/src/components/Header.tsx:35-43` (tabs); `ui/src/App.tsx:32-52`
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm test && npm run build
  ```

- **Done when:** The app builds with the shell and its four session screens, and the window title follows §18.6.3.

#### 89. `ui-chip` — The status chip and its popover

15 min · deps: `ui-shell`, `chip-engine`

- **Owns:** `ui/src/shell/StatusChip.tsx`, `ui/src/shell/ChipPopover.tsx`, `ui/src/lib/chip.ts`, `ui/tests/chip.test.ts`
- **Spec:**
  - §18.8.1 render the engine's chip (`connecting` up to 10 s, then `offline`); §18.8.6 popover blocks; §18.8.7 look, accessibility, hooks and throttled announcements
- **From LyreBird (`b9f631f`):** `ui/src/components/StatusBar.tsx` (VRAM split, link LED)
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm test && npm run build
  ```

- **Done when:** chip.test.ts passes: connecting then offline, window titles, throttled announcements, and unknown reasons and actions.

#### 90. `ui-settings` — The Settings drawer

15 min · deps: `ui-shell`

- **Owns:** `ui/src/shell/SettingsDrawer.tsx`
- **Spec:**
  - §18.9.1–§18.9.3 the drawer and M0's sections (Engines, Paths, General, Advanced › GPU, About with a gallery link); only `pass` reads "Ready"
- **From LyreBird (`b9f631f`):** `ui/src/screens/settings/SettingsScreen.tsx` (salvaged)
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm test && npm run build
  ```

- **Done when:** The drawer builds with M0's sections reading `/api/v1/state`, `/api/v1/settings` and `/api/v1/engines`, and only `pass` reads "Ready".

#### 91. `ui-booth` — The M0 Booth preview

15 min · deps: `ui-shell`, `skel-ui-state`

- **Owns:** `ui/src/screens/booth/BoothPreview.tsx`
- **Also edits:** `ui/src/audio/player.ts`
- **Spec:**
  - §18.6.6 the M0 Booth preview (text, engine and voice, Perform, take rows by state and verdict, Details, `/audio` played as "take (unmastered)", §6.10)
- **From LyreBird (`b9f631f`):** `ui/src/audio/player.ts`
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm test && npm run build
  ```

- **Done when:** The Booth preview builds and drives the client's perform, event and audio calls.

#### 92. `ui-mock` — The UI mock engine

15 min · deps: `ui-api-state`, `skel-ui-e2e-mock`

- **Owns:** `ui/mock/server.ts`, `ui/mock/data.ts`
- **Also edits:** `ui/mock/audio.ts`
- **Spec:**
  - §9.13 the mock on 8696 with `VP_MOCK_READY`, M0's routes and events, `--auth` and the expiry route (§18.11.3 step 5); a `--selfcheck` that starts it, calls each route once and stops it (decided)
- **From LyreBird (`b9f631f`):** `ui/mock/server.ts` (replaced); `ui/mock/data.ts` (replaced); `ui/mock/audio.ts` (WAV helpers)
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm run typecheck && node mock/server.ts --selfcheck
  ```

- **Done when:** The mock serves every M0 route and event the UI uses on 8696, prints `VP_MOCK_READY`, and its `--selfcheck` (start, call each route once, stop) exits 0.

#### 93. `ui-gallery` — The gallery page, sections 01–12

15 min · deps: `kit-status`, `kit-choices-overlays`, `icon-mark`, `ui-fonts`, `skel-ui-build`

- **Owns:** `ui/gallery.html`, `ui/src/gallery/main.tsx`, `ui/src/gallery/Gallery.tsx`, `ui/src/gallery/fixtures.ts`
- **Also edits:** `ui/vite.config.ts`
- **Spec:**
  - §18.11.1 a second Vite entry, fixtures only, `?motion=reduce`, `data-gallery-ready`, `data-demo-state`; §18.11.2 sections 01–12
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm test && npm run build
  ```

- **Done when:** `npm run build` emits `dist/gallery.html` with sections 01–12, and the page sets `data-gallery-ready` once its fonts load.

#### 94. `ui-gallery-shell` — The gallery page, sections 13–20

12 min · deps: `ui-gallery`, `ui-chip`, `ui-settings`, `ui-booth`

- **Owns:** nothing new
- **Also edits:** `ui/src/gallery/Gallery.tsx`, `ui/src/gallery/fixtures.ts`
- **Spec:**
  - §18.11.2 sections 13–20 from fixtures (the chip grid from `chip-fixtures.json`)
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm test && npm run build
  ```

- **Done when:** All 20 sections render from fixtures with no API call.

#### 95. `launcher-look` — Launcher look: tokens, the new splash and dialogs

15 min · deps: `launcher-quit`, `ui-tokens`, `icon-mark`, `skel-launcher`

- **Owns:** `engine/tests/test_palette.py`, `engine/tests/test_launcher_version.py`
- **Also edits:** `launcher/VoxPop.cs`, `launcher/build.ps1`
- **Spec:**
  - §4.11 Tokens, Segoe UI, the new splash and the restyled and new dialogs; §18.5.4 `--render-splash`; §4.13 build.ps1's rules and version; §18.3.5 shared colours (test_palette.py)
- **From LyreBird (`b9f631f`):** `launcher/LyreBird.cs:2599-2986` (Palette, PixelFont, IconResource, SplashForm, AskCloseForm)
- **Tests:**

  ```bash
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:/repos/VoxPop/launcher/build.ps1
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_palette.py tests/test_launcher_version.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** The launcher builds with the new splash (`--render-splash` writes its PNGs), and the palette and version tests pass.

#### 96. `ui-shooter` — The shooter and the sign-off pack

15 min · deps: `ui-gallery-shell`, `ui-mock`, `launcher-look`, `skel-ui-e2e-mock`

- **Owns:** nothing new
- **Also edits:** `ui/mock/shoot.ts`
- **Spec:**
  - §18.11.3 steps 1–8 (the mock on 8696, the installed Chrome only, the gallery in both motions, app and session shots, icons and splash, the manifest, clean-up by pid and profile); §18.13 erratum 5; §18.11.4 sign-off pending
- **From LyreBird (`b9f631f`):** `ui/mock/shoot.ts`
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm run build && npm run shots
  ```

- **Done when:** `npm run shots` exits 0 with a complete pack and its manifest under `%LOCALAPPDATA%\VoxPop\shots\`.

### Phase 11: End-to-end fake slice and M0 fault tests

Dev scripts, the slice in T0 and e2e, the launcher self-test, install.ps1, the nine fault tests, the exit fixture and the fake exit.

| # | id | title | deps | min | gpu |
|---|---|---|---|---|---|
| 97 | `dev-scripts` | dev-engine.sh, selfcheck.sh, and the process and lease-holder helpers | `engine-shutdown`, `gpu-worker-faults`, `nq-worker-fake` | 15 |  |
| 98 | `slice-t0` | The M0 slice test (T0) | `dev-scripts` | 15 |  |
| 99 | `e2e-harness` | The e2e harness, process lister and auth suite on VoxPop | `dev-scripts`, `skel-ui-e2e-mock`, `ui-shell` | 15 |  |
| 100 | `launcher-selftest` | The launcher's self-test | `launcher-look`, `e2e-harness`, `skel-launcher` | 15 |  |
| 101 | `install-ps1` | install.ps1 adapted | `skel-install`, `launcher-selftest` | 12 |  |
| 102 | `e2e-slice-status` | e2e: the slice and status-chip suites | `e2e-harness`, `ui-booth`, `ui-chip`, `slice-t0` | 15 |  |
| 103 | `fault-foreign-holder` | Fault test 1: another app holds the lease | `slice-t0` | 12 |  |
| 104 | `fault-cuda-incident` | Fault test 2: a CUDA incident and the breaker | `slice-t0` | 15 |  |
| 105 | `fault-vram-poison` | Fault tests 3 and 4: VRAM never settles; a line crashes its host twice | `slice-t0` | 15 |  |
| 106 | `fault-hung-host` | Fault test 5: a hung host is never killed | `slice-t0` | 15 |  |
| 107 | `fault-engine-killed` | Fault test 6: the engine killed at each crash point | `slice-t0`, `recovery` | 15 |  |
| 108 | `fault-fork-cpu-isolation` | Fault tests 7, 8 and 9: a forked child, CPU NQ without CUDA, isolation guards | `slice-t0` | 15 |  |
| 109 | `fixture-db` | The M0 exit fixture database | `fault-cuda-incident`, `slice-t0` | 12 |  |
| 110 | `m0-fake-exit` | M0's fake exit: install with the fake desktop icon and prove the slice | `install-ps1`, `e2e-slice-status`, `fault-foreign-holder`, `fault-cuda-incident`, `fault-vram-poison`, `fault-hung-host`, `fault-engine-killed`, `fault-fork-cpu-isolation`, `fixture-db`, `ui-shooter` | 12 |  |

#### 97. `dev-scripts` — dev-engine.sh, selfcheck.sh, and the process and lease-holder helpers

15 min · deps: `engine-shutdown`, `gpu-worker-faults`, `nq-worker-fake`

- **Owns:** `engine/dev-engine.sh`, `engine/selfcheck.sh`, `engine/tests/helpers/procs.py`, `engine/tests/helpers/lease_holder.py`, `engine/tests/test_dev_scripts.py`
- **Spec:**
  - §9.13 `dev-engine.sh`; §9.7.2 `selfcheck.sh` (fake loop, real imports, `control` without torch, JSON lines); §9.8.3 `helpers/procs.py`; §9.11 `helpers/lease_holder.py`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_dev_scripts.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/selfcheck.sh control
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** `selfcheck.sh control` passes, the dev engine starts on 8690 on a fresh root and stops cleanly, and the lease holder plays another app on a test lease.

#### 98. `slice-t0` — The M0 slice test (T0)

15 min · deps: `dev-scripts`

- **Owns:** `engine/tests/scenarios/test_slice.py`
- **Spec:**
  - §9.10 steps 1–9 on a live fake engine on 8691, with the garble variant
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/scenarios/test_slice.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** test_slice.py passes: one line runs from the API to a played FLAC take with its provenance and NQ verdict.

#### 99. `e2e-harness` — The e2e harness, process lister and auth suite on VoxPop

15 min · deps: `dev-scripts`, `skel-ui-e2e-mock`, `ui-shell`

- **Owns:** nothing new
- **Also edits:** `ui/e2e/harness.ts`, `ui/e2e/auth.e2e.ts`, `ui/e2e/wsl-procs.sh`
- **Spec:**
  - §9.9.1 the harness (Engine.start, device, ledger, api, stop; the installed Chrome only; `VOXPOP_E2E_*`; guarded clean-up); §9.8.3 `wsl-procs.sh`; §2.6 nothing written into the repo
- **From LyreBird (`b9f631f`):** `ui/e2e/harness.ts:170-346`; `ui/e2e/auth.e2e.ts`; `ui/e2e/wsl-procs.sh`
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm run typecheck && node --test --test-concurrency=1 e2e/auth.e2e.ts
  ```

- **Done when:** auth.e2e.ts passes against a fake engine on 8694, with the Host and Origin checks kept in dev mode.

#### 100. `launcher-selftest` — The launcher's self-test

15 min · deps: `launcher-look`, `e2e-harness`, `skel-launcher`

- **Owns:** nothing new
- **Also edits:** `launcher/VoxPop.cs`
- **Spec:**
  - §4.12 checks 1–15 on `/tmp/vp-selftest-<8 hex>/` and port 8694; §9.9.3's additions
- **From LyreBird (`b9f631f`):** `launcher/LyreBird.cs:4064-4353` (SelfTest)
- **Tests:**

  ```bash
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:/repos/VoxPop/launcher/build.ps1
  powershell.exe -NoProfile -Command '$p = Start-Process -FilePath C:/repos/VoxPop/launcher/VoxPop.exe -ArgumentList "--selftest" -NoNewWindow -Wait -PassThru; exit $p.ExitCode'
  ```

- **Done when:** `VoxPop.exe --selftest` exits 0 with all 15 checks PASS.

#### 101. `install-ps1` — install.ps1 adapted

12 min · deps: `skel-install`, `launcher-selftest`

- **Owns:** nothing new
- **Also edits:** `setup/install.ps1`
- **Spec:**
  - §4.13 steps 1–5 and its switches; every missing prerequisite listed before any change; never builds envs, downloads models, touches the GPU or changes settings; idempotent
- **From LyreBird (`b9f631f`):** `setup/install.ps1`
- **Tests:**

  ```bash
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:/repos/VoxPop/setup/install.ps1 -SkipShortcut
  ```

- **Done when:** `install.ps1 -SkipShortcut` succeeds (UI built, launcher built, self-test passed), and a second run changes nothing.

#### 102. `e2e-slice-status` — e2e: the slice and status-chip suites

15 min · deps: `e2e-harness`, `ui-booth`, `ui-chip`, `slice-t0`

- **Owns:** `ui/e2e/slice.e2e.ts`, `ui/e2e/status.e2e.ts`
- **Spec:**
  - §9.9.2 `slice.e2e.ts` and `status.e2e.ts`; §18.12's e2e row; §7.8 test 10
- **Tests:**

  ```bash
  cd /c/repos/VoxPop/ui && npm run e2e
  ```

- **Done when:** `npm run e2e` passes the auth, slice and status suites, one at a time.

#### 103. `fault-foreign-holder` — Fault test 1: another app holds the lease

12 min · deps: `slice-t0`

- **Owns:** `engine/tests/scenarios/test_fault_foreign_holder.py`
- **Spec:**
  - §9.11 #1 with §10.11.2 #1
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/scenarios/test_fault_foreign_holder.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Another app holding the lease delays VoxPop's lines without overlap, every line completes, and a waiting line cancels cleanly.

#### 104. `fault-cuda-incident` — Fault test 2: a CUDA incident and the breaker

15 min · deps: `slice-t0`

- **Owns:** `engine/tests/scenarios/test_fault_cuda_incident.py`
- **Spec:**
  - §9.11 #2 with §10.11.2 #2
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/scenarios/test_fault_cuda_incident.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** A CUDA fault walks the incident procedure in order, and a third within the window trips the breaker.

#### 105. `fault-vram-poison` — Fault tests 3 and 4: VRAM never settles; a line crashes its host twice

15 min · deps: `slice-t0`

- **Owns:** `engine/tests/scenarios/test_fault_vram_never_settles.py`, `engine/tests/scenarios/test_fault_poison_pill.py`
- **Spec:**
  - §9.11 #3–#4 with §10.11.2 #3–#4
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/scenarios/test_fault_vram_never_settles.py tests/scenarios/test_fault_poison_pill.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** A never-settling card leaves the GPU wedged with the lease held while CPU work completes, and a poison-pill line is quarantined after exactly two dispatches.

#### 106. `fault-hung-host` — Fault test 5: a hung host is never killed

15 min · deps: `slice-t0`

- **Owns:** `engine/tests/scenarios/test_fault_hung_host.py`
- **Spec:**
  - §9.11 #5 with §10.11.2 #5, including the `hang=2` variant through `on_late`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/scenarios/test_fault_hung_host.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** A hung host is never signalled except with SIGUSR1, keeps the lease, and its late answer becomes the take.

#### 107. `fault-engine-killed` — Fault test 6: the engine killed at each crash point

15 min · deps: `slice-t0`, `recovery`

- **Owns:** `engine/tests/scenarios/test_fault_engine_killed.py`, `docs/build/spec-errata/fault-engine-killed.md`
- **Spec:**
  - §9.11 #6 once per crash point (§9.6.6), following §13.5.2's adoption rule (erratum E3, logged here); A's take circled through the engine's code, since the route is M1a (E4, D20)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/scenarios/test_fault_engine_killed.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** At every crash point the next engine recovers to exactly one take per attempt, nothing half-written, and a paused queue.

#### 108. `fault-fork-cpu-isolation` — Fault tests 7, 8 and 9: a forked child, CPU NQ without CUDA, isolation guards

15 min · deps: `slice-t0`

- **Owns:** `engine/tests/scenarios/test_fault_forked_child.py`, `engine/tests/scenarios/test_fault_cpu_nq_no_cuda.py`, `engine/tests/scenarios/test_fault_isolation_guards.py`
- **Spec:**
  - §9.11 #7–#9 with §10.11.2 #7 and #9, and §5.6 test 10
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/scenarios/test_fault_forked_child.py tests/scenarios/test_fault_cpu_nq_no_cuda.py tests/scenarios/test_fault_isolation_guards.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Fault tests 7, 8 and 9 pass.

#### 109. `fixture-db` — The M0 exit fixture database

12 min · deps: `fault-cuda-incident`, `slice-t0`

- **Owns:** `tools/make_fixture_db.py`, `engine/tests/fixtures/db/m0-exit.db`, `engine/tests/fixtures/db/m0-exit.json`, `engine/tests/test_db_upgrade.py`
- **Spec:**
  - §9.12, §12.10.2 `make_fixture_db.py --milestone m0` (the slice plus fault test 2; `VACUUM INTO` at most 5 MB; a JSON summary); a newer schema refused (§1.6)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/make_fixture_db.py --milestone m0
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_db_upgrade.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** m0-exit.db is at most 5 MB and passes `quick_check` and dbcheck, and a newer schema is refused with `db`.

#### 110. `m0-fake-exit` — M0's fake exit: install with the fake desktop icon and prove the slice

12 min · deps: `install-ps1`, `e2e-slice-status`, `fault-foreign-holder`, `fault-cuda-incident`, `fault-vram-poison`, `fault-hung-host`, `fault-engine-killed`, `fault-fork-cpu-isolation`, `fixture-db`, `ui-shooter`

- **Owns:** `docs/build/m0-fake-exit.md`
- **Spec:**
  - PLAN §15 M0 "Done when", fake part; §4.13 `install.ps1 -Fake` (the shortcut to `--fake`, the self-test); the owner's double-click left pending (D17); the record lists each check
- **Tests:**

  ```bash
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:/repos/VoxPop/setup/install.ps1 -Fake
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  cd /c/repos/VoxPop/ui && npm run e2e
  ```

- **Done when:** `install.ps1 -Fake` succeeds with the fake shortcut and a passing self-test, the T0 and e2e suites pass, and the record lists the owner's pending check.

### Phase 12: Environments

The NQ judge's adapter and `nq`; the parity patches, adapter and the `chatterbox` clone (read-only on ChapterStream's side); third-party notices.

| # | id | title | deps | min | gpu |
|---|---|---|---|---|---|
| 111 | `backend-faster-whisper` | The faster-whisper adapter (the NQ judge), against stubs | `nq-worker-fake`, `nq-gate` | 15 |  |
| 112 | `env-nq` | The `nq` environment and its self-checks | `backend-faster-whisper`, `dev-scripts`, `env-control` | 15 |  |
| 113 | `chatterbox-patches` | Parity patches P1–P7 and S1–S3, against stubs | `registry`, `protocol-loop`, `gpu-worker-host` | 15 |  |
| 114 | `backend-chatterbox` | The parity adapter: load, prepare, generate, telemetry and its self-test | `chatterbox-patches` | 15 |  |
| 115 | `env-clone-tools` | Clone tooling for the parity environment | `env-control`, `run-engine`, `env-python` | 15 |  |
| 116 | `env-parity` | The parity environment, cloned from ChapterStream's (read-only) | `env-clone-tools`, `backend-chatterbox`, `dev-scripts` | 15 |  |
| 117 | `notices` | Third-party notices | `env-parity`, `env-nq`, `ui-fonts`, `seeds-nq-text` | 12 |  |

#### 111. `backend-faster-whisper` — The faster-whisper adapter (the NQ judge), against stubs

15 min · deps: `nq-worker-fake`, `nq-gate`

- **Owns:** `engine/voxpop_engine/backends/faster_whisper.py`, `engine/tests/test_backend_faster_whisper.py`
- **Spec:**
  - §16.2 construction per placement, every transcribe argument explicit, seed 0, the whole generator, raw word rows, no fallback; §16.3 fields at `ready`; imports only inside `load`; §14.9's missing-file error
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_backend_faster_whisper.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Against stub faster_whisper and ctranslate2 modules the adapter makes exactly §16.2's calls in order and imports neither at module level.

#### 112. `env-nq` — The `nq` environment and its self-checks

15 min · deps: `backend-faster-whisper`, `dev-scripts`, `env-control`

- **Owns:** `setup/envs/nq/requirements.in`, `setup/envs/nq/requirements.lock.txt`, `setup/envs/nq/env.lock.json`
- **Also edits:** `engine/voxpop_engine/envcheck.py`
- **Spec:**
  - §14.1 `nq` (faster-whisper 1.2.1, ctranslate2 4.9.2, librosa, the cuBLAS and cuDNN wheels; no torch); §14.7 `ctranslate2`, `no_cuda_context` and `weights`; §9.7.2 and §16.12's T1 row
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh nq lock
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh nq
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh nq --full-check
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/selfcheck.sh nq
  ```

- **Done when:** `nq` matches its lock, its full check passes with the weights re-hashed, and `selfcheck.sh nq` passes with no CUDA context.

#### 113. `chatterbox-patches` — Parity patches P1–P7 and S1–S3, against stubs

15 min · deps: `registry`, `protocol-loop`, `gpu-worker-host`

- **Owns:** `engine/voxpop_engine/backends/chatterbox_patches.py`, `engine/tests/test_chatterbox_patches.py`
- **Spec:**
  - §15.3 P1–P7 and S1–S3 with `PATCH_VERSION = "chatterbox-parity-1"`, idempotent and at class level; §15.12's T0 row against stubs; `backends/`, not `hosts/` (E2, D4)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_chatterbox_patches.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** §15.12's T0 row passes against stub modules, and applying the patches twice wraps once.

#### 114. `backend-chatterbox` — The parity adapter: load, prepare, generate, telemetry and its self-test

15 min · deps: `chatterbox-patches`

- **Owns:** `engine/voxpop_engine/backends/chatterbox.py`, `engine/tests/test_backend_chatterbox.py`
- **Spec:**
  - §15.2 `from_local` only and no VC model; §15.4 the generation call and its telemetry; §15.5–§15.6, §15.9; the T1 `--selftest` (patch targets present, no CUDA)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_backend_chatterbox.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Against stubs, `manual_seed` is the call immediately before `generate`, the host refuses text over 1,000 characters, and every §15.4 telemetry field is reported.

#### 115. `env-clone-tools` — Clone tooling for the parity environment

15 min · deps: `env-control`, `run-engine`, `env-python`

- **Owns:** `engine/tests/test_env_clone.py`
- **Also edits:** `setup/setup-engine.sh`, `setup/env_tools.py`, `engine/voxpop_engine/envcheck.py`
- **Spec:**
  - §14.6 clone steps 1–9 (venv without pip, `cp -R` without hard links, manifest, freeze, pin violations, byte-identical re-clones, path scan, stamp, archive); `lock` refused for clones; §14.7 clone checks
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_env_clone.py tests/test_setup_scripts.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** On a small fake source venv in a temporary directory, the clone writes its manifest, freeze and pin violations deterministically and refuses hard links and escaping symlinks.

#### 116. `env-parity` — The parity environment, cloned from ChapterStream's (read-only)

15 min · deps: `env-clone-tools`, `backend-chatterbox`, `dev-scripts`

- **Owns:** `setup/envs/chatterbox/env.lock.json`, `setup/envs/chatterbox/site-packages.sha256`, `setup/envs/chatterbox/pip-freeze.txt`, `setup/envs/chatterbox/pin-violations.json`
- **Spec:**
  - §14.6: the source facts re-checked (else stop for the owner); the C: space check; `host_env`; ChapterStream's env only read, its listing identical before and after (§0 rule 1); §15.12's T1 row
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh chatterbox
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh chatterbox --full-check
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/selfcheck.sh chatterbox
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash -c 'cd /mnt/c/repos/VoxPop/engine && ~/.local/share/voxpop/envs/chatterbox/bin/python -s -m voxpop_engine.backends.chatterbox --selftest'
  ```

- **Done when:** `chatterbox` is a hard-link-free copy matching its committed manifest, its full check and T1 self-tests pass with no CUDA context, the archive is in `Library\Backups\envs\`, and ChapterStream's environment is unchanged.

#### 117. `notices` — Third-party notices

12 min · deps: `env-parity`, `env-nq`, `ui-fonts`, `seeds-nq-text`

- **Owns:** `tools/make_notices.py`, `THIRD_PARTY_NOTICES.md`, `engine/tests/test_notices.py`
- **Spec:**
  - §2.5 inputs (the UI lock, each env's distributions via `-I` importlib.metadata, fonts, textnorm, models.lock.json) with their hashes in the header; §2.6 the input-hash test
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/make_notices.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_notices.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** THIRD_PARTY_NOTICES.md is generated with every input's hash, and the test fails when an input changes.

### Phase 13: Window tooling, on fakes

The server shim, `tools/gpu_window.py`, the T2 guards, the probe rules and both window plans, all tested on fakes.

| # | id | title | deps | min | gpu |
|---|---|---|---|---|---|
| 118 | `server-shim` | The server shim for supervised model servers | `protocol-loop`, `hostenv`, `lease-locking`, `sweep` | 12 |  |
| 119 | `window-runner` | gpu_window.py: the run framework, refusals and the evidence tree | `engine-shutdown`, `guard`, `evidence-trail`, `dev-scripts` | 15 |  |
| 120 | `window-baseline-kit` | gpu_window.py: machine-baseline, kit-check and the fixed texts | `window-runner` | 12 |  |
| 121 | `tests-gpu` | The T2 tier: guards and smoke tests | `window-runner` | 12 |  |
| 122 | `window-rules` | Probe rules: golden tolerances, determinism, safe length, capability and the NQ decision | `seeds-nq-text`, `nq-gate`, `test-isolation` | 15 |  |
| 123 | `window1-steps` | Window 1's plan, on fakes | `window-baseline-kit`, `tests-gpu`, `window-rules`, `pipeline-flow`, `window-runner` | 15 |  |
| 124 | `window2-steps` | Window 2's plan, on fakes | `window-runner`, `server-shim`, `window-rules` | 15 |  |

#### 118. `server-shim` — The server shim for supervised model servers

12 min · deps: `protocol-loop`, `hostenv`, `lease-locking`, `sweep`

- **Owns:** `engine/voxpop_engine/server_shim.py`, `engine/tests/test_server_shim.py`
- **Spec:**
  - §8.14 steps 1–6 (setsid, PDEATHSIG SIGTERM, the ownership marker, the lease fd across exec, an allowlisted env, exec or exit 1); §10.3.9; §10.4.8
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_server_shim.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** A fake server started through the shim leads its own process group, carries the marker, shares the lease description and gets SIGTERM when its supervisor dies.

#### 119. `window-runner` — gpu_window.py: the run framework, refusals and the evidence tree

15 min · deps: `engine-shutdown`, `guard`, `evidence-trail`, `dev-scripts`

- **Owns:** `tools/gpu_window.py`, `engine/tests/test_gpu_window.py`
- **Spec:**
  - §17.1 `run`'s refusals, the real lease with purpose `gpu_window:<id>:<step>`, the guard before contexts, stop rules, the evidence tree, unfinished step folders moved aside on re-run, `report`; `--window last-w1|last-w2` and later CPU-only steps (D10); §9.7.3; §17.8
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_gpu_window.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** On fakes `run` refuses each forbidden case, and a fake plan writes the evidence tree with `not_run` reasons after a `cuda` fault.

#### 120. `window-baseline-kit` — gpu_window.py: machine-baseline, kit-check and the fixed texts

12 min · deps: `window-runner`

- **Owns:** `engine/tests/test_gpu_window_baseline.py`, `engine/tests/fixtures/golden/texts-v1.json`
- **Also edits:** `tools/gpu_window.py`
- **Spec:**
  - §17.2 `machine-baseline` (read-only, redacted, no CUDA); §17.3 `kit-check` and `kit.json`; the fixed texts in `fixtures/golden/texts-v1.json`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_gpu_window_baseline.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** On fixtures, machine-baseline renders every §17.2 section, and kit-check accepts a good kit and reports each defect of a bad one.

#### 121. `tests-gpu` — The T2 tier: guards and smoke tests

12 min · deps: `window-runner`

- **Owns:** `engine/tests_gpu/conftest.py`, `engine/tests_gpu/test_smoke.py`
- **Spec:**
  - §9.7.3 T2 guards (`--gpu`, today's date, a real-lease preflight in 60 s, the guard idle, no other engine), otherwise `not_run`; a fresh `/tmp/vp-gpu-<8 hex>/` home; parity and NQ smoke tests
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests_gpu
  ```

- **Done when:** Without the go-ahead every T2 test is reported `not_run` with its reason, and nothing touches the real lease or a model.

#### 122. `window-rules` — Probe rules: golden tolerances, determinism, safe length, capability and the NQ decision

15 min · deps: `seeds-nq-text`, `nq-gate`, `test-isolation`

- **Owns:** `tools/nq_probe.py`, `tools/probe_rules.py`, `engine/tests/test_probe_rules.py`
- **Spec:**
  - §15.10 tolerances and the regression rule; §17.7 determinism classes and the safe-length and capability rules; §16.7–§16.9 measurements, R1–R6 with the paired bootstrap, the disagreement step and the turbo rule; `nq_probe.py decide`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_probe_rules.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** Every rule is tested on synthetic data with a case for each outcome, including R1–R6 and the disagreement step.

#### 123. `window1-steps` — Window 1's plan, on fakes

15 min · deps: `window-baseline-kit`, `tests-gpu`, `window-rules`, `pipeline-flow`, `window-runner`

- **Owns:** `engine/tests/test_gpu_window_w1.py`
- **Also edits:** `tools/gpu_window.py`
- **Spec:**
  - §17.4 plan w1 and the deterministic K set; results to window.json and, with no engine running, the real database (D12); the no-kit fallback (D13)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_gpu_window_w1.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** The w1 plan runs end to end on fake hosts with every step's record, and the planted-defect generator gives the same bytes for the same input.

#### 124. `window2-steps` — Window 2's plan, on fakes

15 min · deps: `window-runner`, `server-shim`, `window-rules`

- **Owns:** `engine/tests/test_gpu_window_w2.py`
- **Also edits:** `tools/gpu_window.py`
- **Spec:**
  - §17.5 plan w2 (preflight, five spikes in order, `judge`, wrap_up); spike scripts with `--result`; servers through the shim, stopped by process-group SIGTERM; cache listings; caps as `timebox`; §17.6 records (D21)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_gpu_window_w2.py
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** On fakes a spike step writes a schema-1 record and verdict, a fake server is stopped by its process group with SIGTERM only, and a reached cap ends the step with `timebox`.

### Phase 14: LyreBird lease patch

Prepared on throwaway clones, then applied by the one LyreBird-patch unit.

| # | id | title | deps | min | gpu |
|---|---|---|---|---|---|
| 125 | `lb-patch-lease` | LyreBird patch, part 1: gpu_lease.py, paths and C1–C6, C10 (throwaway clone) | `lease-locking`, `skel-repo` | 15 |  |
| 126 | `lb-patch-worker` | LyreBird patch, part 2: engine-held locking, worker rules and C7–C9 (throwaway clone) | `lb-patch-lease` | 15 |  |
| 127 | `lb-patch-diff` | LyreBird patch, part 3: its SPEC text, cross-implementation conformance and the owner's diff | `lb-patch-worker`, `lb-patch-lease`, `skel-repo` | 15 |  |
| 128 | `lb-apply` | The LyreBird-patch unit: apply the diff to c:\repos\MusicPrompter and run LyreBird's fake tests | `lb-patch-diff` | 10 |  |

#### 125. `lb-patch-lease` — LyreBird patch, part 1: gpu_lease.py, paths and C1–C6, C10 (throwaway clone)

15 min · deps: `lease-locking`, `skel-repo`

- **Owns:** `tools/lyrebird_patch.sh`, `docs/build/lyrebird-patch/part-1.diff`
- **Also edits:** `engine/tests/test_hygiene.py`
- **Spec:**
  - §11.4 `tools/lyrebird_patch.sh`: `prepare` (a fresh `--no-hardlinks` clone at b9f631f and a throwaway uv env from its `engine/lock.txt`), `test` (temporary lease and home, `-p no:cacheprovider`), `save-part <n>`; a hygiene exception
  - §11.1 items 1, 5 and 7; §11.2 rows gpu_lease.py, config.py, __main__.py, conftest.py and test_gpu_lease.py (C1–C6, C10)
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/config.py` (in the clone); `engine/lyrebird_engine/__main__.py` (in the clone); `engine/tests/conftest.py` (in the clone)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh prepare
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh test
  ```

- **Done when:** In a throwaway clone LyreBird's whole fake suite passes with the new `gpu_lease.py` and C1–C6 and C10, and part-1.diff is saved.

#### 126. `lb-patch-worker` — LyreBird patch, part 2: engine-held locking, worker rules and C7–C9 (throwaway clone)

15 min · deps: `lb-patch-lease`

- **Owns:** `docs/build/lyrebird-patch/part-2.diff`
- **Spec:**
  - §11.1 items 2–4 and 6; §11.2 rows worker_client.py, gpu_worker.py, scheduler.py and test_worker_fake.py (C7–C9); LyreBird's kill paths untouched
- **From LyreBird (`b9f631f`):** `engine/lyrebird_engine/worker_client.py` (in the clone); `engine/lyrebird_engine/gpu_worker.py` (in the clone); `engine/lyrebird_engine/scheduler.py` (in the clone); `engine/tests/test_worker_fake.py` (in the clone)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh prepare
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh test
  ```

- **Done when:** In a fresh clone with part 1 applied, LyreBird's whole fake suite passes with C7–C9, and part-2.diff is saved.

#### 127. `lb-patch-diff` — LyreBird patch, part 3: its SPEC text, cross-implementation conformance and the owner's diff

15 min · deps: `lb-patch-worker`, `lb-patch-lease`, `skel-repo`

- **Owns:** `patches/lyrebird-gpu-lease-v1.diff`, `tools/lease_conformance.py`, `docs/build/lyrebird-patch/part-3.diff`
- **Also edits:** `tools/lyrebird_patch.sh`, `engine/tests/test_hygiene.py`
- **Spec:**
  - §11.2 LyreBird's SPEC text; §11.3 `tools/lease_conformance.py` (C3, C5, C7 across both implementations); §11.4 `make-diff` with its cover text, `check-diff`, and `apply-real` and `test-real` for `lb-apply`; hygiene exceptions
- **From LyreBird (`b9f631f`):** `docs/SPEC.md` (LyreBird's, in the clone)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh prepare
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh test
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/lease_conformance.py --clone /tmp/vp-lyrebird-patch-current
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh make-diff
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh check-diff
  ```

- **Done when:** The combined diff applies with `git apply --check` to a fresh clone at `b9f631f`, LyreBird's fake suite passes on it, and C3, C5 and C7 pass across the two implementations.

#### 128. `lb-apply` — The LyreBird-patch unit: apply the diff to c:\repos\MusicPrompter and run LyreBird's fake tests

10 min · deps: `lb-patch-diff`

- **Owns:** `docs/build/lyrebird-patch/applied.md`
- **Also edits:** `c:/repos/MusicPrompter/engine/lyrebird_engine/`, `c:/repos/MusicPrompter/engine/tests/`, `c:/repos/MusicPrompter/docs/SPEC.md`
- **Spec:**
  - STATUS.md, 2026-12-08: the one unit that writes to LyreBird, and only the patch's files; checks first (LyreBird not running, its tree clean at b9f631f, `apply --check`), else blocked with nothing changed; a re-run detects an applied patch (D15)
  - LyreBird's fake suite on the patched tree with the throwaway env and `-p no:cacheprovider`; `git status` shows only the patch; no commit; revert with `git apply -R`
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh apply-real
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh test-real
  git -C /c/repos/MusicPrompter status --porcelain
  ```

- **Done when:** The diff is applied, uncommitted, to c:\repos\MusicPrompter, LyreBird's fake suite passes there and `git status` lists only the patch's files; otherwise the unit is blocked with nothing changed.

### Phase 15: Machine baseline

The read-only machine-baseline research note, and SPEC §19's module map.

| # | id | title | deps | min | gpu |
|---|---|---|---|---|---|
| 129 | `machine-baseline` | The machine-baseline research note | `window-baseline-kit` | 10 |  |
| 130 | `spec-module-map` | SPEC §19's module map and §2.1's new folders | `m0-fake-exit`, `notices`, `window1-steps`, `window2-steps`, `lb-patch-diff` | 12 |  |

#### 129. `machine-baseline` — The machine-baseline research note

10 min · deps: `window-baseline-kit`

- **Owns:** `docs/research/<YYYY-MM-DD>-machine-baseline.md`
- **Spec:**
  - §17.2's read-only checks with their raw, redacted output in the dated note (PLAN §5.4); no CUDA; records whether `/usr/local/cuda-12.8` exists
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py machine-baseline
  ```

- **Done when:** The dated note holds every §17.2 check with its command and redacted raw output, or `not_measurable` with the reason.

#### 130. `spec-module-map` — SPEC §19's module map and §2.1's new folders

12 min · deps: `m0-fake-exit`, `notices`, `window1-steps`, `window2-steps`, `lb-patch-diff`

- **Owns:** `docs/build/spec-errata/spec-module-map.md`
- **Also edits:** `docs/SPEC.md`
- **Spec:**
  - §19 from the tree and m0-units.json (Appendix A is the draft); §2.1's new folders; §20 lists the logged errata
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** SPEC §19 lists every module and script in the tree with its origin and unit, and the T0 suite still passes.

### Phase 16: GPU window 1

Idle baseline, parity smoke test and RAM, golden set, NQ placement probe, then decisions and fixtures. Every unit here is gpu.

| # | id | title | deps | min | gpu |
|---|---|---|---|---|---|
| 131 | `w1-preflight-baseline` | Window 1: the request note, preflight and the idle baseline | `machine-baseline`, `window1-steps`, `env-parity`, `env-nq`, `tests-gpu`, `m0-fake-exit` | 15 | **yes** |
| 132 | `w1-parity-smoke` | Window 1: the parity smoke test and host RAM | `w1-preflight-baseline` | 15 | **yes** |
| 133 | `w1-golden` | Window 1: the golden set, capability and safe-length renders | `w1-parity-smoke` | 15 | **yes** |
| 134 | `w1-nq-probe` | Window 1: the NQ placement probe, GPU fp16 against CPU int8 | `w1-golden` | 15 | **yes** |
| 135 | `w1-decide` | Window 1: decisions, fixtures and the research note | `w1-nq-probe` | 15 | **yes** |

#### 131. `w1-preflight-baseline` — Window 1: the request note, preflight and the idle baseline

**gpu** · 15 min · deps: `machine-baseline`, `window1-steps`, `env-parity`, `env-nq`, `tests-gpu`, `m0-fake-exit`

- **Owns:** `docs/research/<YYYY-MM-DD>-gpu-window-1-request.md`
- **Spec:**
  - G1; §17.1 the request note quoting the standing permission (D10); §17.4 preflight (D11) and idle_baseline (120 samples) to window.json and `gpu.idle_baseline` (D12)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w1 --plan w1 --only preflight
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w1 --plan w1 --only idle_baseline
  ```

- **Done when:** window.json records a passing preflight and the idle baseline, and `gpu.idle_baseline` is set.

#### 132. `w1-parity-smoke` — Window 1: the parity smoke test and host RAM

**gpu** · 15 min · deps: `w1-preflight-baseline`

- **Owns:** nothing new
- **Spec:**
  - G1; §17.4 parity_smoke (`r01`, or the built-in conditionals: D13) with its timings, memory and RAM; `r01-builtin` rendered without the kit; the T2 smoke test
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w1 --plan w1 --only parity_smoke
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests_gpu --gpu -k parity
  ```

- **Done when:** parity_smoke is `pass` with its timings, memory and RAM recorded, and the host has exited with VRAM settled.

#### 133. `w1-golden` — Window 1: the golden set, capability and safe-length renders

**gpu** · 15 min · deps: `w1-parity-smoke`

- **Owns:** nothing new
- **Spec:**
  - G1; §15.10 runs A and B, §17.7's capability and safe-length renders, the CPU judge beside run B, the K set; `parity-v1-builtin` without the kit (D13); about 45 min of GPU time
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w1 --plan w1 --only golden_a
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w1 --plan w1 --only golden_b
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w1 --plan w1 --only known_bad
  ```

- **Done when:** Runs A and B are complete, or each missing cell is recorded with its reason, and the K set exists.

#### 134. `w1-nq-probe` — Window 1: the NQ placement probe, GPU fp16 against CPU int8

**gpu** · 15 min · deps: `w1-golden`

- **Owns:** nothing new
- **Spec:**
  - G1; §17.4 nq_gpu and nq_cpu (large-v3 and turbo), §16.7's no-CUDA confirmation, the optional v2_smoke and wrap_up; H is `not_run` without the kit
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w1 --plan w1 --only nq_gpu
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w1 --plan w1 --only nq_cpu
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w1 --plan w1 --only v2_smoke
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w1 --plan w1 --only wrap_up
  ```

- **Done when:** nq_gpu and nq_cpu have their measurements or `not_run` reasons, the no-CUDA confirmation is recorded, and wrap_up passes.

#### 135. `w1-decide` — Window 1: decisions, fixtures and the research note

**gpu** · 15 min · deps: `w1-nq-probe`

- **Owns:** `engine/voxpop_engine/capabilities/chatterbox.json`, `engine/tests/fixtures/golden/parity-v1-builtin.json`, `engine/tests/fixtures/nq/`, `docs/research/<YYYY-MM-DD>-gpu-window-1.md`
- **Spec:**
  - G1 (the CPU judge is a real model); §16.8 placement (R1 without H); §15.10 the golden manifest; §17.7 results into `capabilities/chatterbox.json`; §16.10 fixtures; §15.8 measured times; the note lists what waits for the owner
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/nq_probe.py decide --window last-w1
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py report --window last-w1
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
  ```

- **Done when:** `nq_placement` is set by the rule with its evidence, the golden manifest, capability manifest and NQ fixtures are written, and the window-1 note lists what waits for the owner.

### Phase 17: GPU window 2

For each engine: its environment from pinned sources with install scripts read first (not gpu), then its spike (gpu); then the verdicts.

| # | id | title | deps | min | gpu |
|---|---|---|---|---|---|
| 136 | `w2-env-chatterbox-v3` | Window 2 prep: the `chatterbox-v3` environment and its spike script | `window2-steps`, `env-parity`, `env-clone-tools`, `env-python` | 15 |  |
| 137 | `w2-spike-chatterbox-v3` | Window 2: the Chatterbox Multilingual V3 spike | `w2-env-chatterbox-v3`, `w1-decide` | 15 | **yes** |
| 138 | `w2-env-qwen3tts` | Window 2 prep: the `qwen3tts` environment and its spike script | `window2-steps`, `env-control` | 15 |  |
| 139 | `w2-spike-qwen3tts` | Window 2: the Qwen3-TTS 1.7B Base spike | `w2-env-qwen3tts`, `w2-spike-chatterbox-v3` | 12 | **yes** |
| 140 | `w2-env-voxcpm2` | Window 2 prep: the `voxcpm2` environment and its spike script | `window2-steps`, `env-control` | 15 |  |
| 141 | `w2-spike-voxcpm2` | Window 2: the VoxCPM2 spike | `w2-env-voxcpm2`, `w2-spike-qwen3tts` | 12 | **yes** |
| 142 | `w2-env-zonos3` | Window 2 prep: ZONOS3's source, its environment and the CUDA-server spike script | `window2-steps`, `server-shim`, `env-python` | 15 |  |
| 143 | `w2-build-zonos3-ggml` | Window 2 prep: build ZONOS3's ggml-CUDA server | `w2-env-zonos3`, `machine-baseline`, `env-python` | 15 |  |
| 144 | `w2-spike-zonos3-cuda` | Window 2: ZONOS3 through Zyphra's CUDA server | `w2-env-zonos3`, `w2-spike-voxcpm2` | 15 | **yes** |
| 145 | `w2-spike-zonos3-ggml` | Window 2: ZONOS3 through the ggml-CUDA server | `w2-build-zonos3-ggml`, `w2-spike-zonos3-cuda` | 12 | **yes** |
| 146 | `w2-wrapup` | Window 2: verdicts judged, and the research note | `w2-spike-zonos3-ggml` | 12 | **yes** |

#### 136. `w2-env-chatterbox-v3` — Window 2 prep: the `chatterbox-v3` environment and its spike script

15 min · deps: `window2-steps`, `env-parity`, `env-clone-tools`, `env-python`

- **Owns:** `setup/envs/chatterbox-v3/requirements.in`, `setup/envs/chatterbox-v3/overrides.txt`, `setup/envs/chatterbox-v3/requirements.lock.txt`, `setup/envs/chatterbox-v3/env.lock.json`, `setup/envs/chatterbox-v3/pin-violations.json`, `tools/spike/spike_chatterbox_v3.py`
- **Also edits:** `setup/setup-engine.sh`
- **Spec:**
  - §17.5 prep: the full SHA of `ab55923`, `from_local` with `t3_model="v3"` checked, scripts read into `reviewed`; §14.1 rules 4–5 (cu130 torch, parity's pins through overrides, no gradio); the source by commit with a `--no-deps` install (setup-engine.sh gains `sources`); the spike script
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh chatterbox-v3 lock
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh chatterbox-v3
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh chatterbox-v3 --check
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /home/david/.local/share/voxpop/envs/chatterbox-v3/bin/python -s /mnt/c/repos/VoxPop/tools/spike/spike_chatterbox_v3.py --help
  ```

- **Done when:** `chatterbox-v3` builds from its hashed lock and pinned source, passes its standard check with no CUDA context, and its spike script's `--help` runs.

#### 137. `w2-spike-chatterbox-v3` — Window 2: the Chatterbox Multilingual V3 spike

**gpu** · 15 min · deps: `w2-env-chatterbox-v3`, `w1-decide`

- **Owns:** `docs/research/<YYYY-MM-DD>-gpu-window-2-request.md`
- **Spec:**
  - G1; the w2 request note and preflight; §17.5's row (cap 45 min; overrides as listed); §17.6 record and verdict
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w2 --plan w2 --only preflight
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w2 --plan w2 --only spike_chatterbox_v3
  ```

- **Done when:** `spikes/chatterbox-v3.json` holds a verdict (works, works_with_overrides, or blocked with its blocker) and its measurements.

#### 138. `w2-env-qwen3tts` — Window 2 prep: the `qwen3tts` environment and its spike script

15 min · deps: `window2-steps`, `env-control`

- **Owns:** `setup/envs/qwen3tts/requirements.in`, `setup/envs/qwen3tts/requirements.lock.txt`, `setup/envs/qwen3tts/env.lock.json`, `tools/spike/spike_qwen3tts.py`
- **Spec:**
  - §14.1 `qwen3tts` (qwen-tts 0.1.1, transformers 4.57.3, accelerate 1.12.0, cu130 torch), scripts read into `reviewed`; the spike script per §17.5's row
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh qwen3tts lock
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh qwen3tts
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh qwen3tts --check
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /home/david/.local/share/voxpop/envs/qwen3tts/bin/python -s /mnt/c/repos/VoxPop/tools/spike/spike_qwen3tts.py --help
  ```

- **Done when:** `qwen3tts` builds from its hashed lock, passes its standard check with no CUDA context, and its spike script's `--help` runs.

#### 139. `w2-spike-qwen3tts` — Window 2: the Qwen3-TTS 1.7B Base spike

**gpu** · 12 min · deps: `w2-env-qwen3tts`, `w2-spike-chatterbox-v3`

- **Owns:** nothing new
- **Spec:**
  - G1; §17.5 row `spike_qwen3tts` (cap 45 min); §17.6
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w2 --plan w2 --only spike_qwen3tts
  ```

- **Done when:** `spikes/qwen3tts.json` holds a verdict and its measurements.

#### 140. `w2-env-voxcpm2` — Window 2 prep: the `voxcpm2` environment and its spike script

15 min · deps: `window2-steps`, `env-control`

- **Owns:** `setup/envs/voxcpm2/requirements.in`, `setup/envs/voxcpm2/requirements.lock.txt`, `setup/envs/voxcpm2/env.lock.json`, `tools/spike/spike_voxcpm2.py`
- **Spec:**
  - §14.1 `voxcpm2` (voxcpm 2.0.3, cu130 torch), scripts read into `reviewed`; the spike script per §17.5's row
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh voxcpm2 lock
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh voxcpm2
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh voxcpm2 --check
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /home/david/.local/share/voxpop/envs/voxcpm2/bin/python -s /mnt/c/repos/VoxPop/tools/spike/spike_voxcpm2.py --help
  ```

- **Done when:** `voxcpm2` builds from its hashed lock, passes its standard check with no CUDA context, and its spike script's `--help` runs.

#### 141. `w2-spike-voxcpm2` — Window 2: the VoxCPM2 spike

**gpu** · 12 min · deps: `w2-env-voxcpm2`, `w2-spike-qwen3tts`

- **Owns:** nothing new
- **Spec:**
  - G1; §17.5 row `spike_voxcpm2` (cap 45 min; `optimize` off as its override); §17.6
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w2 --plan w2 --only spike_voxcpm2
  ```

- **Done when:** `spikes/voxcpm2.json` holds a verdict and its measurements.

#### 142. `w2-env-zonos3` — Window 2 prep: ZONOS3's source, its environment and the CUDA-server spike script

15 min · deps: `window2-steps`, `server-shim`, `env-python`

- **Owns:** `setup/envs/zonos3/env.lock.json`, `setup/envs/zonos3/uv.lock`, `tools/spike/spike_zonos3.py`
- **Also edits:** `setup/setup-engine.sh`
- **Spec:**
  - §17.5 prep 3: the code pinned at the day's default-branch commit; install scripts, `serve.sh` and `env.sh` read into `reviewed`; §14.1 `uv_project` (`uv sync --locked`; setup-engine.sh gains `uv_project`); caches under `cache/zonos3/`; the CUDA-server spike script through the shim
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh zonos3
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh zonos3 --check
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /home/david/.local/share/voxpop/envs/zonos3/bin/python -s /mnt/c/repos/VoxPop/tools/spike/spike_zonos3.py --help
  ```

- **Done when:** `zonos3` syncs from upstream's lock at the pinned commit, passes its standard check with no CUDA context, and the reviewed list names every script read.

#### 143. `w2-build-zonos3-ggml` — Window 2 prep: build ZONOS3's ggml-CUDA server

15 min · deps: `w2-env-zonos3`, `machine-baseline`, `env-python`

- **Owns:** `setup/envs/zonos3/ggml-build.json`
- **Also edits:** `setup/setup-engine.sh`
- **Spec:**
  - §17.5 prep 3: the ggml-CUDA server from the same commit (CMake, CUDA 12.8, arch 120, at most 4 jobs), the binary's SHA-256 recorded; no toolkit is a documented blocker, never a system install (D14)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh zonos3 build-ggml
  ```

- **Done when:** `ggml-build.json` records the built binary's SHA-256, or the documented blocker.

#### 144. `w2-spike-zonos3-cuda` — Window 2: ZONOS3 through Zyphra's CUDA server

**gpu** · 15 min · deps: `w2-env-zonos3`, `w2-spike-voxcpm2`

- **Owns:** nothing new
- **Spec:**
  - G1; §17.5 row `spike_zonos3_cuda` (cap 2 h; JIT on the first start; memory ratio 0.5, then measured; process-group SIGTERM, settle, release; never killed)
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w2 --plan w2 --only spike_zonos3_cuda
  ```

- **Done when:** `spikes/zonos3-cuda_server.json` holds a verdict and its measurements, and the server's process group is gone.

#### 145. `w2-spike-zonos3-ggml` — Window 2: ZONOS3 through the ggml-CUDA server

**gpu** · 12 min · deps: `w2-build-zonos3-ggml`, `w2-spike-zonos3-cuda`

- **Owns:** nothing new
- **Spec:**
  - G1; §17.5 row `spike_zonos3_ggml` (cap 90 min); `blocked` without GPU work if the build failed; `not_run` and moved to M4 if time runs out
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w2 --plan w2 --only spike_zonos3_ggml
  ```

- **Done when:** `spikes/zonos3-ggml_cuda.json` holds a verdict, or a recorded `not_run` or blocker, with its evidence.

#### 146. `w2-wrapup` — Window 2: verdicts judged, and the research note

**gpu** · 12 min · deps: `w2-spike-zonos3-ggml`

- **Owns:** `docs/research/<YYYY-MM-DD>-gpu-window-2.md`
- **Spec:**
  - G1 (the CPU judge is a real model); `judge` WER and CER of each `p01` against §17.6's 0.15 bar; wrap_up; §17.6 every engine has a verdict; §17.1 the note
- **Tests:**

  ```bash
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window last-w2 --only judge
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window last-w2 --only wrap_up
  MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py report --window last-w2
  ```

- **Done when:** Every target engine has a verdict with its evidence, and the window-2 note is drafted.

## Appendix A: module map (the draft of SPEC §19)

Every file a unit owns, with its origin (SPEC §2.1: **E** existed before M0 · **K** copied from LyreBird, renamed only · **A** copied or salvaged from LyreBird and changed · **R** new, in place of a LyreBird file · **N** new · **G** generated) and its unit. `spec-module-map` turns this into SPEC §19 once the files exist.

| Path | Origin | Unit |
|---|---|---|
| `engine/dev-engine.sh` | N | `dev-scripts` |
| `engine/py.sh` | K | `skel-repo` |
| `engine/pytest.ini` | K | `skel-repo` |
| `engine/run-engine.sh` | A | `run-engine` |
| `engine/selfcheck.sh` | N | `dev-scripts` |
| `engine/tests/conftest.py` | A | `skel-repo` |
| `engine/tests/fixtures/db/m0-exit.db` | G | `fixture-db` |
| `engine/tests/fixtures/db/m0-exit.json` | G | `fixture-db` |
| `engine/tests/fixtures/format_vectors.json` | N | `chip-engine` |
| `engine/tests/fixtures/golden/parity-v1-builtin.json` | N | `w1-decide` |
| `engine/tests/fixtures/golden/texts-v1.json` | N | `window-baseline-kit` |
| `engine/tests/fixtures/gpu/` | N | `gpu-readings` |
| `engine/tests/fixtures/guard/` | N | `guard` |
| `engine/tests/fixtures/lease/` | N | `lease-files` |
| `engine/tests/fixtures/nq/` | N | `w1-decide` |
| `engine/tests/fixtures/proc/` | N | `lifecycle-identity` |
| `engine/tests/fixtures/sweep/` | N | `sweep` |
| `engine/tests/helpers/__init__.py` | N | `test-isolation` |
| `engine/tests/helpers/lease_holder.py` | N | `dev-scripts` |
| `engine/tests/helpers/live_engine.py` | N | `engine-startup` |
| `engine/tests/helpers/procs.py` | N | `dev-scripts` |
| `engine/tests/helpers/roots.py` | N | `test-isolation` |
| `engine/tests/helpers/tools.py` | N | `test-isolation` |
| `engine/tests/scenarios/test_arbiter_hosts.py` | N | `arbiter-hosts` |
| `engine/tests/scenarios/test_fault_cpu_nq_no_cuda.py` | N | `fault-fork-cpu-isolation` |
| `engine/tests/scenarios/test_fault_cuda_incident.py` | N | `fault-cuda-incident` |
| `engine/tests/scenarios/test_fault_engine_killed.py` | N | `fault-engine-killed` |
| `engine/tests/scenarios/test_fault_foreign_holder.py` | N | `fault-foreign-holder` |
| `engine/tests/scenarios/test_fault_forked_child.py` | N | `fault-fork-cpu-isolation` |
| `engine/tests/scenarios/test_fault_hung_host.py` | N | `fault-hung-host` |
| `engine/tests/scenarios/test_fault_isolation_guards.py` | N | `fault-fork-cpu-isolation` |
| `engine/tests/scenarios/test_fault_poison_pill.py` | N | `fault-vram-poison` |
| `engine/tests/scenarios/test_fault_vram_never_settles.py` | N | `fault-vram-poison` |
| `engine/tests/scenarios/test_pipeline.py` | N | `pipeline-flow` |
| `engine/tests/scenarios/test_slice.py` | N | `slice-t0` |
| `engine/tests/test_admission.py` | N | `admission` |
| `engine/tests/test_app.py` | A | `app-core` |
| `engine/tests/test_arbiter.py` | N | `arbiter-core` |
| `engine/tests/test_arbiter_lane.py` | N | `arbiter-lane` |
| `engine/tests/test_audio.py` | A | `skel-engine-media` |
| `engine/tests/test_auth.py` | A | `skel-engine-media` |
| `engine/tests/test_auth_requests.py` | N | `auth-requests` |
| `engine/tests/test_auth_sessions.py` | N | `auth-sessions` |
| `engine/tests/test_backend_chatterbox.py` | N | `backend-chatterbox` |
| `engine/tests/test_backend_faster_whisper.py` | N | `backend-faster-whisper` |
| `engine/tests/test_backup.py` | N | `backup-disk` |
| `engine/tests/test_chatterbox_patches.py` | N | `chatterbox-patches` |
| `engine/tests/test_chip.py` | N | `chip-engine` |
| `engine/tests/test_config.py` | N | `config-roots` |
| `engine/tests/test_credentials.py` | N | `redact-logging` |
| `engine/tests/test_db.py` | A | `db-core` |
| `engine/tests/test_db_schema.py` | N | `db-schema` |
| `engine/tests/test_db_upgrade.py` | N | `fixture-db` |
| `engine/tests/test_dbcheck.py` | N | `dbcheck` |
| `engine/tests/test_dev_scripts.py` | N | `dev-scripts` |
| `engine/tests/test_disk.py` | N | `backup-disk` |
| `engine/tests/test_env_clone.py` | N | `env-clone-tools` |
| `engine/tests/test_envs.py` | N | `routes-state` |
| `engine/tests/test_events.py` | A | `skel-engine-media` |
| `engine/tests/test_events_coalesce.py` | N | `events-coalesce` |
| `engine/tests/test_events_stream.py` | N | `events-stream` |
| `engine/tests/test_evidence.py` | N | `evidence-trail` |
| `engine/tests/test_fake_asr.py` | N | `fake-asr` |
| `engine/tests/test_fake_device.py` | N | `fake-device` |
| `engine/tests/test_fake_tts.py` | N | `fake-tts-audio` |
| `engine/tests/test_fake_tts_faults.py` | N | `fake-tts-faults` |
| `engine/tests/test_faults.py` | N | `faults` |
| `engine/tests/test_gpu.py` | A | `skel-engine-paths` |
| `engine/tests/test_gpu_window.py` | N | `window-runner` |
| `engine/tests/test_gpu_window_baseline.py` | N | `window-baseline-kit` |
| `engine/tests/test_gpu_window_w1.py` | N | `window1-steps` |
| `engine/tests/test_gpu_window_w2.py` | N | `window2-steps` |
| `engine/tests/test_gpu_worker_fake.py` | A | `gpu-worker-host` |
| `engine/tests/test_gpu_worker_faults.py` | N | `gpu-worker-faults` |
| `engine/tests/test_guard.py` | N | `guard` |
| `engine/tests/test_helpers.py` | N | `helpers-nokill` |
| `engine/tests/test_host_pool.py` | N | `host-pool` |
| `engine/tests/test_hostenv.py` | N | `hostenv` |
| `engine/tests/test_hygiene.py` | N | `skel-repo` |
| `engine/tests/test_ids.py` | N | `db-core` |
| `engine/tests/test_incident_notes.py` | N | `incident-notes` |
| `engine/tests/test_incidents.py` | N | `incidents-procedure` |
| `engine/tests/test_incidents_settle.py` | N | `incidents-settle` |
| `engine/tests/test_interop.py` | A | `skel-engine-paths` |
| `engine/tests/test_isolation.py` | N | `test-isolation` |
| `engine/tests/test_launcher_source.py` | N | `launcher-quit` |
| `engine/tests/test_launcher_version.py` | N | `launcher-look` |
| `engine/tests/test_lease_files.py` | N | `lease-files` |
| `engine/tests/test_lease_locking.py` | N | `lease-locking` |
| `engine/tests/test_library.py` | A | `skel-engine-paths` |
| `engine/tests/test_lifecycle.py` | A | `lifecycle-identity` |
| `engine/tests/test_main.py` | A | `main-cli` |
| `engine/tests/test_make_icon.py` | N | `icon-mark` |
| `engine/tests/test_notices.py` | N | `notices` |
| `engine/tests/test_nq.py` | N | `nq-gate` |
| `engine/tests/test_nq_worker_fake.py` | N | `nq-worker-fake` |
| `engine/tests/test_openapi.py` | N | `openapi` |
| `engine/tests/test_palette.py` | N | `launcher-look` |
| `engine/tests/test_probe_rules.py` | N | `window-rules` |
| `engine/tests/test_protocol.py` | N | `protocol-messages` |
| `engine/tests/test_protocol_loop.py` | N | `protocol-loop` |
| `engine/tests/test_records.py` | N | `db-records` |
| `engine/tests/test_recovery.py` | N | `recovery` |
| `engine/tests/test_redact.py` | N | `redact-logging` |
| `engine/tests/test_registry.py` | N | `registry` |
| `engine/tests/test_routes_admin.py` | N | `routes-admin` |
| `engine/tests/test_routes_booth.py` | N | `routes-booth` |
| `engine/tests/test_routes_gpu.py` | N | `routes-gpu` |
| `engine/tests/test_routes_state.py` | N | `routes-state` |
| `engine/tests/test_run_engine.py` | N | `run-engine` |
| `engine/tests/test_scheduler.py` | N | `scheduler-items` |
| `engine/tests/test_seeds.py` | N | `seeds-nq-text` |
| `engine/tests/test_server_shim.py` | N | `server-shim` |
| `engine/tests/test_settings.py` | N | `db-settings` |
| `engine/tests/test_setup_scripts.py` | N | `run-engine` |
| `engine/tests/test_shutdown.py` | N | `engine-shutdown` |
| `engine/tests/test_startup.py` | N | `engine-startup` |
| `engine/tests/test_states.py` | N | `db-states` |
| `engine/tests/test_sweep.py` | N | `sweep` |
| `engine/tests/test_takes.py` | N | `take-writer` |
| `engine/tests/test_textnorm.py` | N | `seeds-nq-text` |
| `engine/tests/test_views.py` | N | `views` |
| `engine/tests/test_worker_client.py` | A | `worker-client` |
| `engine/tests_gpu/conftest.py` | N | `tests-gpu` |
| `engine/tests_gpu/test_smoke.py` | N | `tests-gpu` |
| `engine/voxpop_engine/__init__.py` | A | `env-control` |
| `engine/voxpop_engine/__main__.py` | A | `main-cli` |
| `engine/voxpop_engine/admission.py` | N | `admission` |
| `engine/voxpop_engine/app.py` | A | `app-core` |
| `engine/voxpop_engine/arbiter.py` | N | `arbiter-core` |
| `engine/voxpop_engine/audio.py` | A | `skel-engine-media` |
| `engine/voxpop_engine/auth.py` | A | `skel-engine-media` |
| `engine/voxpop_engine/backends/__init__.py` | N | `gpu-worker-host` |
| `engine/voxpop_engine/backends/chatterbox.py` | N | `backend-chatterbox` |
| `engine/voxpop_engine/backends/chatterbox_patches.py` | N | `chatterbox-patches` |
| `engine/voxpop_engine/backends/faster_whisper.py` | N | `backend-faster-whisper` |
| `engine/voxpop_engine/backup.py` | A | `backup-disk` |
| `engine/voxpop_engine/capabilities/chatterbox.json` | N | `w1-decide` |
| `engine/voxpop_engine/chip.py` | N | `chip-engine` |
| `engine/voxpop_engine/config.py` | A | `skel-engine-paths` |
| `engine/voxpop_engine/credentials.py` | N | `redact-logging` |
| `engine/voxpop_engine/db.py` | A | `db-core` |
| `engine/voxpop_engine/dbcheck.py` | N | `dbcheck` |
| `engine/voxpop_engine/disk.py` | N | `backup-disk` |
| `engine/voxpop_engine/envcheck.py` | N | `env-control` |
| `engine/voxpop_engine/envs.py` | N | `routes-state` |
| `engine/voxpop_engine/events.py` | A | `skel-engine-media` |
| `engine/voxpop_engine/evidence.py` | N | `evidence-trail` |
| `engine/voxpop_engine/fake_asr.py` | N | `fake-asr` |
| `engine/voxpop_engine/fake_device.py` | N | `fake-device` |
| `engine/voxpop_engine/fake_tts.py` | A | `fake-tts-audio` |
| `engine/voxpop_engine/faults.py` | A | `faults` |
| `engine/voxpop_engine/foreign_apps.py` | N | `guard` |
| `engine/voxpop_engine/gpu.py` | A | `skel-engine-paths` |
| `engine/voxpop_engine/gpu_worker.py` | A | `gpu-worker-host` |
| `engine/voxpop_engine/guard.py` | N | `guard` |
| `engine/voxpop_engine/helpers.py` | N | `helpers-nokill` |
| `engine/voxpop_engine/host_pool.py` | R | `host-pool` |
| `engine/voxpop_engine/hostenv.py` | A | `hostenv` |
| `engine/voxpop_engine/ids.py` | N | `db-core` |
| `engine/voxpop_engine/incidents.py` | N | `incidents-procedure` |
| `engine/voxpop_engine/interop.py` | A | `skel-engine-paths` |
| `engine/voxpop_engine/lease.py` | N | `lease-files` |
| `engine/voxpop_engine/library.py` | A | `skel-engine-paths` |
| `engine/voxpop_engine/lifecycle.py` | A | `lifecycle-identity` |
| `engine/voxpop_engine/netguard.py` | N | `test-isolation` |
| `engine/voxpop_engine/nq.py` | N | `nq-gate` |
| `engine/voxpop_engine/nq_worker.py` | N | `nq-worker-fake` |
| `engine/voxpop_engine/paid/__init__.py` | N | `test-isolation` |
| `engine/voxpop_engine/paid/guard.py` | N | `test-isolation` |
| `engine/voxpop_engine/protocol.py` | A | `protocol-messages` |
| `engine/voxpop_engine/records.py` | N | `db-records` |
| `engine/voxpop_engine/recovery.py` | A | `recovery` |
| `engine/voxpop_engine/redact.py` | N | `redact-logging` |
| `engine/voxpop_engine/registry.py` | A | `registry` |
| `engine/voxpop_engine/routes/__init__.py` | N | `app-core` |
| `engine/voxpop_engine/routes/admin.py` | N | `routes-admin` |
| `engine/voxpop_engine/routes/booth.py` | A | `routes-booth` |
| `engine/voxpop_engine/routes/events.py` | A | `events-stream` |
| `engine/voxpop_engine/routes/gpu.py` | N | `routes-gpu` |
| `engine/voxpop_engine/routes/state.py` | N | `routes-state` |
| `engine/voxpop_engine/scheduler.py` | R | `scheduler-items` |
| `engine/voxpop_engine/seeds.py` | N | `seeds-nq-text` |
| `engine/voxpop_engine/server_shim.py` | N | `server-shim` |
| `engine/voxpop_engine/settings.py` | N | `db-settings` |
| `engine/voxpop_engine/sql/schema_v1.sql` | N | `db-schema` |
| `engine/voxpop_engine/states.py` | N | `db-states` |
| `engine/voxpop_engine/takes.py` | N | `take-writer` |
| `engine/voxpop_engine/textnorm.py` | N | `seeds-nq-text` |
| `engine/voxpop_engine/views.py` | N | `views` |
| `engine/voxpop_engine/worker_client.py` | A | `worker-client` |
| `.gitignore` | A | `skel-repo` |
| `LICENSE` | N | `skel-repo` |
| `README.md` | A | `skel-repo` |
| `THIRD_PARTY_NOTICES.md` | G | `notices` |
| `docs/api/openapi-v1.json` | G | `openapi` |
| `docs/build/lyrebird-patch/applied.md` | N | `lb-apply` |
| `docs/build/lyrebird-patch/part-1.diff` | G | `lb-patch-lease` |
| `docs/build/lyrebird-patch/part-2.diff` | G | `lb-patch-worker` |
| `docs/build/lyrebird-patch/part-3.diff` | G | `lb-patch-diff` |
| `docs/build/m0-fake-exit.md` | N | `m0-fake-exit` |
| `docs/build/spec-errata/db-schema.md` | N | `db-schema` |
| `docs/build/spec-errata/fault-engine-killed.md` | N | `fault-engine-killed` |
| `docs/build/spec-errata/spec-module-map.md` | N | `spec-module-map` |
| `docs/research/<YYYY-MM-DD>-gpu-window-1-request.md` | N | `w1-preflight-baseline` |
| `docs/research/<YYYY-MM-DD>-gpu-window-1.md` | N | `w1-decide` |
| `docs/research/<YYYY-MM-DD>-gpu-window-2-request.md` | N | `w2-spike-chatterbox-v3` |
| `docs/research/<YYYY-MM-DD>-gpu-window-2.md` | N | `w2-wrapup` |
| `docs/research/<YYYY-MM-DD>-machine-baseline.md` | N | `machine-baseline` |
| `launcher/VoxPop.cs` | A | `skel-launcher` |
| `launcher/build.ps1` | A | `skel-launcher` |
| `patches/lyrebird-gpu-lease-v1.diff` | G | `lb-patch-diff` |
| `setup/download-models.sh` | E | `env-resolved` |
| `setup/env_tools.py` | N | `env-python` |
| `setup/envs/chatterbox-v3/env.lock.json` | G | `w2-env-chatterbox-v3` |
| `setup/envs/chatterbox-v3/overrides.txt` | N | `w2-env-chatterbox-v3` |
| `setup/envs/chatterbox-v3/pin-violations.json` | G | `w2-env-chatterbox-v3` |
| `setup/envs/chatterbox-v3/requirements.in` | N | `w2-env-chatterbox-v3` |
| `setup/envs/chatterbox-v3/requirements.lock.txt` | G | `w2-env-chatterbox-v3` |
| `setup/envs/chatterbox/env.lock.json` | G | `env-parity` |
| `setup/envs/chatterbox/pin-violations.json` | G | `env-parity` |
| `setup/envs/chatterbox/pip-freeze.txt` | G | `env-parity` |
| `setup/envs/chatterbox/site-packages.sha256` | G | `env-parity` |
| `setup/envs/control/env.lock.json` | G | `env-control` |
| `setup/envs/control/requirements.in` | N | `env-control` |
| `setup/envs/control/requirements.lock.txt` | G | `env-control` |
| `setup/envs/nq/env.lock.json` | G | `env-nq` |
| `setup/envs/nq/requirements.in` | N | `env-nq` |
| `setup/envs/nq/requirements.lock.txt` | G | `env-nq` |
| `setup/envs/qwen3tts/env.lock.json` | G | `w2-env-qwen3tts` |
| `setup/envs/qwen3tts/requirements.in` | N | `w2-env-qwen3tts` |
| `setup/envs/qwen3tts/requirements.lock.txt` | G | `w2-env-qwen3tts` |
| `setup/envs/tools/env.lock.json` | G | `env-resolved` |
| `setup/envs/tools/requirements.in` | N | `env-resolved` |
| `setup/envs/tools/requirements.lock.txt` | G | `env-resolved` |
| `setup/envs/voxcpm2/env.lock.json` | G | `w2-env-voxcpm2` |
| `setup/envs/voxcpm2/requirements.in` | N | `w2-env-voxcpm2` |
| `setup/envs/voxcpm2/requirements.lock.txt` | G | `w2-env-voxcpm2` |
| `setup/envs/zonos3/env.lock.json` | G | `w2-env-zonos3` |
| `setup/envs/zonos3/ggml-build.json` | G | `w2-build-zonos3-ggml` |
| `setup/envs/zonos3/uv.lock` | G | `w2-env-zonos3` |
| `setup/install.ps1` | A | `skel-install` |
| `setup/make_icon.py` | A | `skel-launcher` |
| `setup/python.lock.json` | G | `env-python` |
| `setup/setup-engine.sh` | R | `env-python` |
| `setup/tools.in` | E | `env-resolved` |
| `setup/tools.lock.txt` | E | `env-resolved` |
| `tools/export_openapi.py` | N | `openapi` |
| `tools/gpu_window.py` | N | `window-runner` |
| `tools/lease_conformance.py` | N | `lb-patch-diff` |
| `tools/lyrebird_patch.sh` | N | `lb-patch-lease` |
| `tools/make_fixture_db.py` | N | `fixture-db` |
| `tools/make_notices.py` | N | `notices` |
| `tools/nq_probe.py` | N | `window-rules` |
| `tools/probe_rules.py` | N | `window-rules` |
| `tools/spike/spike_chatterbox_v3.py` | N | `w2-env-chatterbox-v3` |
| `tools/spike/spike_qwen3tts.py` | N | `w2-env-qwen3tts` |
| `tools/spike/spike_voxcpm2.py` | N | `w2-env-voxcpm2` |
| `tools/spike/spike_zonos3.py` | N | `w2-env-zonos3` |
| `ui/README.md` | A | `skel-ui-build` |
| `ui/e2e/auth.e2e.ts` | A | `skel-ui-e2e-mock` |
| `ui/e2e/harness.ts` | A | `skel-ui-e2e-mock` |
| `ui/e2e/slice.e2e.ts` | R | `e2e-slice-status` |
| `ui/e2e/status.e2e.ts` | N | `e2e-slice-status` |
| `ui/e2e/wsl-procs.sh` | A | `skel-ui-e2e-mock` |
| `ui/gallery.html` | N | `ui-gallery` |
| `ui/index.html` | A | `skel-ui-build` |
| `ui/mock/audio.ts` | A | `skel-ui-e2e-mock` |
| `ui/mock/data.ts` | R | `ui-mock` |
| `ui/mock/server.ts` | R | `ui-mock` |
| `ui/mock/shoot.ts` | A | `skel-ui-e2e-mock` |
| `ui/package-lock.json` | G | `skel-ui-build` |
| `ui/package.json` | A | `skel-ui-build` |
| `ui/public/voxpop-small.svg` | G | `icon-mark` |
| `ui/public/voxpop.svg` | G | `icon-mark` |
| `ui/src/App.tsx` | A | `skel-ui-build` |
| `ui/src/api/client.ts` | A | `skel-ui-lib` |
| `ui/src/api/types.ts` | R | `skel-ui-lib` |
| `ui/src/assets/fonts/` | N | `ui-fonts` |
| `ui/src/audio/player.ts` | A | `skel-ui-state` |
| `ui/src/gallery/Gallery.tsx` | N | `ui-gallery` |
| `ui/src/gallery/chip-fixtures.json` | G | `chip-engine` |
| `ui/src/gallery/fixtures.ts` | N | `ui-gallery` |
| `ui/src/gallery/main.tsx` | N | `ui-gallery` |
| `ui/src/index.css` | R | `skel-ui-build` |
| `ui/src/kit/Badge.tsx` | N | `kit-status` |
| `ui/src/kit/Button.tsx` | A | `kit-buttons-fields` |
| `ui/src/kit/Checkbox.tsx` | A | `kit-choices-overlays` |
| `ui/src/kit/Drawer.tsx` | N | `kit-choices-overlays` |
| `ui/src/kit/EmptyState.tsx` | N | `kit-status` |
| `ui/src/kit/Field.tsx` | A | `kit-buttons-fields` |
| `ui/src/kit/Icon.tsx` | R | `ui-icons` |
| `ui/src/kit/Meter.tsx` | A | `kit-status` |
| `ui/src/kit/OnAirTally.tsx` | N | `kit-status` |
| `ui/src/kit/Overlay.tsx` | A | `kit-choices-overlays` |
| `ui/src/kit/PlayButton.tsx` | N | `kit-buttons-fields` |
| `ui/src/kit/Progress.tsx` | N | `kit-status` |
| `ui/src/kit/Segmented.tsx` | A | `kit-choices-overlays` |
| `ui/src/kit/Slider.tsx` | A | `kit-choices-overlays` |
| `ui/src/kit/Switch.tsx` | A | `kit-choices-overlays` |
| `ui/src/kit/Timecode.tsx` | N | `kit-status` |
| `ui/src/kit/fields.tsx` | A | `kit-buttons-fields` |
| `ui/src/kit/icons.ts` | R | `ui-icons` |
| `ui/src/lib/appIcon.ts` | N | `icon-mark` |
| `ui/src/lib/chip.ts` | N | `ui-chip` |
| `ui/src/lib/format.ts` | A | `skel-ui-lib` |
| `ui/src/lib/keyboard.ts` | A | `skel-ui-lib` |
| `ui/src/lib/motion.ts` | A | `skel-ui-lib` |
| `ui/src/lib/notify.ts` | A | `skel-ui-lib` |
| `ui/src/lib/storage.ts` | A | `skel-ui-lib` |
| `ui/src/lib/tokens.ts` | N | `ui-tokens` |
| `ui/src/lib/useAction.ts` | K | `skel-ui-lib` |
| `ui/src/main.tsx` | A | `skel-ui-build` |
| `ui/src/screens/booth/BoothPreview.tsx` | N | `ui-booth` |
| `ui/src/shell/ChipPopover.tsx` | N | `ui-chip` |
| `ui/src/shell/LoadFailed.tsx` | A | `skel-ui-state` |
| `ui/src/shell/MessageLog.tsx` | N | `ui-shell` |
| `ui/src/shell/SessionScreen.tsx` | A | `skel-ui-state` |
| `ui/src/shell/SettingsDrawer.tsx` | A | `ui-settings` |
| `ui/src/shell/StatusChip.tsx` | A | `ui-chip` |
| `ui/src/shell/Toasts.tsx` | A | `skel-ui-state` |
| `ui/src/shell/TopBar.tsx` | A | `ui-shell` |
| `ui/src/shell/title.ts` | N | `ui-shell` |
| `ui/src/state/booth.ts` | N | `ui-api-state` |
| `ui/src/state/bootstrap.ts` | A | `skel-ui-state` |
| `ui/src/state/live.ts` | A | `skel-ui-state` |
| `ui/src/state/server.ts` | A | `skel-ui-state` |
| `ui/src/state/session.ts` | K | `skel-ui-state` |
| `ui/src/state/toasts.ts` | A | `skel-ui-state` |
| `ui/src/state/ui.ts` | A | `skel-ui-state` |
| `ui/tests/chip.test.ts` | N | `ui-chip` |
| `ui/tests/client.test.ts` | A | `skel-ui-lib` |
| `ui/tests/fonts.test.ts` | N | `ui-fonts` |
| `ui/tests/format.test.ts` | A | `skel-ui-lib` |
| `ui/tests/icons.test.ts` | N | `ui-icons` |
| `ui/tests/keyboard.test.ts` | N | `ui-keyboard` |
| `ui/tests/setup.ts` | K | `skel-ui-build` |
| `ui/tests/storage.test.ts` | A | `skel-ui-lib` |
| `ui/tests/stores.test.ts` | A | `skel-ui-state` |
| `ui/tests/tokens.test.ts` | N | `ui-tokens` |
| `ui/tsconfig.e2e.json` | K | `skel-ui-build` |
| `ui/tsconfig.json` | K | `skel-ui-build` |
| `ui/tsconfig.node.json` | K | `skel-ui-build` |
| `ui/tsconfig.test.json` | K | `skel-ui-build` |
| `ui/vite.config.ts` | A | `skel-ui-build` |


## Addendum, 2026-12-10: two units added (decided by Claude, owner to review)

- **engine-wiring.** Wires the GPU stack, the flow and the scheduler's events into the live engine.
  - `slice-t0` found that no unit did this: on a live fake engine, `POST /api/v1/booth/segments`
    answered 503, "The flow isn't running yet". See `spec-errata/slice-t0.md`.
  - `slice-t0` now depends on it.
- **suite-green.** Clears the three full-suite failures that every unit since about 07:00 has
  reported as "not mine":
  - the sister-app-name hygiene hits;
  - the stale `test_quit_chain_steps`;
  - the `test_fake_device` timing flake.

  `m0-fake-exit` now depends on it.

Both are in `m0-units.json`, which now has 148 units, and in the build script.

## Addendum, 2026-12-15: one more unit (decided by Claude, owner to review)

- **worker-orphans.** Five fake `gpu_worker` processes from tests were left running about 1 h after
  the tests that started them ended.
  - A real worker that outlives its engine would keep holding VRAM.
  - This unit finds the leak, makes workers exit when their engine dies (per SPEC §8), and tests
    it.
  - `m0-fake-exit` now depends on it. `m0-units.json` now has 149 units.
