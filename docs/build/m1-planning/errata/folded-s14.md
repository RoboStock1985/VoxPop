# Errata folded into SPEC §14 (spec-work/14.md)

Folder for §14 (Environments, locks and the model cache). Started 2026-12-23.
Only `docs/build/m1-planning/spec-work/14.md` and this ledger are edited.

**Status: complete (second run, 2026-12-23).** All 96 items have a row. The first run's edits to
§14.1, §14.4, §14.5 and §14.9 went further than its rows; the second run checked each against the
code, added the missing rows, made the edits still owed, and read 14.md through once more. Totals:
62 applied (20 with an owner-review marker; two of them share one, so 14.md has 19), 17 partly
(§14's part of an item that is mainly another section's), 5 code follow-ups (a sixth item is
applied with a follow-up), 12 no change (already in the spec, superseded, or nothing in §14).
Below the table: edits beyond the item list, the code follow-ups, and the parts that belong to
other sections.

## Ledger

| Errata file and item | Kind | Outcome | Where | Note |
|---|---|---|---|---|
| env-nq.md 1 (§14.1 / §14.7: the `nq` lock's contents) | spec_gap | applied | §14.1 `nq` row | `requirements.in` pins `faster-whisper==1.2.1`, `ctranslate2==4.9.2`, `numpy==2.4.6`, `soundfile==0.14.0`; librosa and cuBLAS float; `nvidia-cudnn-cu12>=9,<10` (`setup/envs/nq/requirements.in:5-11`). Added the lock's count and the floated versions as locked on 2026-12-10 (48 distributions; librosa 1.0.1, cuBLAS 12.9.3.13, cuDNN 9.29.0.40, `requirements.lock.txt`). |
| w2-env-qwen3tts.md 2 (§14.1 torchaudio) | spec_gap | applied | §14.1 `qwen3tts` row | `torchaudio==2.11.0+cu130` (`setup/envs/qwen3tts/requirements.in:13`). |
| w2-env-qwen3tts.md 3 (§14.1 contents) | spec_gap | applied | §14.1 `qwen3tts` row | gradio 6.17.3, librosa, sox, onnxruntime, einops are in the lock (`requirements.lock.txt`: gradio==6.17.3, librosa==1.0.1, sox==1.5.0, onnxruntime==1.32.0, einops==0.8.2). |
| w2-env-zonos3.md 6 (Python and torch) | spec_change | applied | §14.1 `zonos3` row | `env.lock.json` `python` "3.12.13", `torch` "2.9.1"; `sync_set` torch 2.9.1. |
| env-control.md (tools: no numpy or soundfile; which checks apply) | spec_change | applied | §14.1 rules 2 and 3 | Rule 3 now covers every environment that runs a worker-side module (all but `tools`). Also added `tools` to rule 2's torch ban: its lock's `forbid` is `["torch"]` (`setup/envs/tools/env.lock.json`). `no_cuda_context` for every env and `no_torch` for `control` only are in §14.7's table already (`envcheck.py:465-471`). |
| env-python.md (uv's minor-version link inside `<app home>/python/`) | spec_gap | applied | §14.2 | The interpreter manifest is of the exact directory only (`setup-engine.sh:71`). |
| env-python.md (python.lock.json written with sorted keys) | spec_gap | applied | §14.2 | `json.dump(..., indent=2, sort_keys=True)` plus a final newline, `pythons` sorted by version (`env_tools.py:112-117`). |
| run-engine.md (14.3 scan: what the setup scan matches) | spec_gap | applied | §14.3 first bullet | Exactly what `test_no_forbidden_installs` refuses, over `.sh`, `.ps1` and `.py` files (`test_setup_scripts.py:10-37`). Also added `uv sync` only with `--locked`, for a `uv_project` (`setup-engine.sh:475`, `:525-526`), which the bullet's "never" list didn't allow for. |
| env-clone-tools.md (§14.6 step 5/§14.7: the format of site-packages.sha256) | already_in_spec | applied (small) | §14.4 Manifests | The format was already there; added that a manifest's SHA-256 is that of its whole text (`env_tools.py manifest --sha256`, `env_tools.py:71-82`) and that a symlinked directory isn't descended into (`:51-55`), so the archive name of §14.6 step 9 is testable. |
| env-python.md (§14.4: env_tools.py is standard-library only and runs under VoxPop's interpreter) | spec_change | applied | §14 intro; §14.1 `tools` row; §14.4 (file list, new `env_tools.py` bullet); §14.6 step 5 | `env_tools.py:1-3`; every call is `"$PY" -I "$TOOLS" …` with `$PY` the exact interpreter (`setup-engine.sh:71-77`, `:238`, `:280`, `:320`, `:842-889`). `env_tools.py` was also said to make "archives": it doesn't, `setup-engine.sh` runs `tar` itself (`:888-900`); dropped. |
| env-python.md (§14.4: the python-lock subcommand) | spec_gap | applied | §14.4 subcommand table; §14.2 | Listed every subcommand as built (`env_tools.py:5-35`, `:465-525`): `manifest`, `python-lock check|write` (`check`: `new`/`match` exit 0, a differing field or another `uv_version` exit 1; `write` never replaces), `lock-write`, `stamp`, `check` (setup's quick check; its `standard` mode is the unused interim check, see env-resolved 3), and the five `clone-*` steps. |
| w2-env-chatterbox-v3.md 1 (§17.5 prep 2: resolving ab55923) | spec_gap | applied, owner-review marker | §14.1 `chatterbox-v3` row; §14.4 Sources | `sources[0].commit` = `ab55923c27757c90cfcc407baa57dc25a7d25217`; `fetch_source` refuses anything not `^[0-9a-f]{40}$` (`setup-engine.sh:146`). Sources bullet now says a short id, a branch or a tag is refused, and that git runs with `core.hooksPath=/dev/null` (`:149`). The §17.5 prep 2 wording is §17's (cross-section). |
| w2-env-chatterbox-v3.md 3 (§14.4 reviewed: its form) | spec_gap | applied, owner-review marker | §14.4 `reviewed` row | `path` = `<source name>/<path>`, `at` the read time; the four V3 files. Also stated what the code checks: with sources, `lock` and the build refuse an empty list (`setup-engine.sh:160-161`, `:408-409`), and nothing reads an entry's form: `voxcpm2`'s entries are `{"what", "result"}` notes (see the code follow-ups). |
| w2-env-chatterbox-v3.md 7 (§14.1 rule 5 and §14.4: "handled by an override line") | spec_change | applied, owner-review marker | §14.4 `resolved` locks paragraph; §14.1 rule 5 | The replacement sentence as folded; the marker records `requirements.in` (direct deps at parity's versions) and `overrides.txt` (88 transitive lines, each naming its dependents). Rule 5 gained the as-built consequence: 104 locked, a subset of parity's freeze; torchvision and the cu12 leftovers left out too. |
| w2-env-chatterbox-v3.md 8 (a uv override replaces extras too) | spec_gap | applied, owner-review marker | §14.4, after the `resolved` paragraph | `overrides.txt:6-7` (comment) and the `cuda-toolkit[…]==13.0.2` line. |
| w2-env-chatterbox-v3.md 9 (§14.4 index_strategy) | spec_gap | applied, owner-review marker (shared with w2-env-qwen3tts 1) | §14.4 `indexes`, `index_strategy` row | Merged with w2-env-qwen3tts 1 and w2-env-voxcpm2 1 into one row: the two ways to get `+cu130` wheels, why `first-index` fails (`tqdm==4.68.3`), and why the strategy can't change what installs. |
| w2-env-chatterbox-v3.md 10 (the Perth dependency) | spec_gap | applied, owner-review marker | §14.4 Sources, second sub-bullet | `requirements.in:18`. Made the checker rule exact: a requirement with no version specifier, a URL one included, is met by any installed version (`env_tools.py:381`). |
| env-resolved.md 2 (§14.4 compile: --no-header and the indexes) | spec_change | applied | §14.4 `resolved` locks command and the text under it | `setup-engine.sh:239-243`; the index part as built now (`index_args`, `:114-123`). |
| env-nq.md 3 (env_tools.py DEFAULTS["nq"] and lock-write's host_env) | already_in_spec | applied (small) | §14.4 `env_lock_sha256` bullet | SPEC said `lock` writes the file and "nobody edits it by hand"; as built `lock` writes only the fields it computes and keeps the rest, which come from hand edits or, for a `resolved` lock that lacks them, `DEFAULTS` (`env_tools.py:122-177`). Stated so. |
| w2-env-voxcpm2.md 1 (cu130 torch named by wheel URL) | spec_gap | applied | §14.4 `indexes` row; §14.1 `voxcpm2` row | `setup/envs/voxcpm2/requirements.in:7-9`; the lock holds `torch @ <url> --hash=sha256:…`. |
| w2-env-voxcpm2.md 3 (env_tools DEFAULTS row for voxcpm2) | already_in_spec | no change | §14.4 | Checked `env_tools.py:130-132` against the lock; the `DEFAULTS` rows are now named in the `env_lock_sha256` bullet (env-nq 3). |
| w2-env-qwen3tts.md 1 (§14.1 / §14.4: cu130 torch needs a second index) | spec_gap | applied, owner-review marker | §14.4 `indexes`, `index_strategy` row | See w2-env-chatterbox-v3 9. `index_args` (`setup-engine.sh:114-123`) feeds `lock` (`:239-240`), the probe's and the build's `uv pip sync` (`:225`, `:308`); `uv venv` gets none (it needs none). |
| w2-env-qwen3tts.md 4 (§14.1 host settings and checks) | already_in_spec | no change | §14.4, §14.8 | Values of §14.4's fields; checked against `setup/envs/qwen3tts/env.lock.json`. |
| w2-env-qwen3tts.md 5 (§14.1 reviewed) | spec_gap | applied | §14.4 `reviewed` row | The four `qwen-tts-0.1.1.tar.gz (PyPI sdist)/…` entries in its lock. |
| w2-env-zonos3.md 3 (Submodule) | spec_gap | applied | §14.4 Sources, first sub-bullet; `sources` row | `sources[1]` (`path` `envs/zonos3/src/ZONOS3-Mini/third_party/fusealign-multilingual`, `install` `project`); `uv_sources` (`setup-engine.sh:359-390`) and the gitlink check (`:418-419`). |
| w2-env-zonos3.md 5 (the phonemize group is left out; espeakng-loader is forbidden) | spec_gap | applied | §14.1 `zonos3` row; §14.4 `forbid` row | `forbid` `["ctranslate2", "faster-whisper", "espeakng-loader"]`; `uv_sync` has no `--group phonemize`. |
| env-control.md (SPEC 14.1 control: versions shared with LyreBird's lock) | spec_change | applied | §14.4 tree; new `requirements.in` bullet | `setup/envs/control/requirements.in` (header comment, 8 `==` pins, 3 unpinned). The reasons are header comments, not one per line, in `control`, `nq`, `qwen3tts` and `voxcpm2`; per line in `chatterbox-v3`. Stated per environment what is pinned. |
| env-control.md (SPEC 14.7: imports listed as module names, defaults in env_tools.py) | spec_gap | applied | §14.4 `imports` row; `env_lock_sha256` bullet | `env_tools.py:122-134`; `control`'s `imports` in its lock. |
| w2-env-chatterbox-v3.md 5 (§14.4/§14.5 steps 1-3: where a source waits) | spec_change | applied, owner-review marker | §14.4 `sources` row; §14.5 steps 1, 3 and 5 | Staging `tmp/src-<env>-<8 hex>/<name>` (`setup-engine.sh:285-287`), deleted after the install and on rollback (`:296`, `:311`); `path` must be `envs/<env>/src/<name>` (`:164`); the move, the `--no-deps` install and `git clean -fdxq` (`:177-180`); hooks off (`:149`). |
| w2-env-chatterbox-v3.md 6 (§14.4 pin_violations for a resolved environment) | spec_gap | applied, owner-review marker | §14.5 `lock` row; new "Pin violations of a `resolved` environment" bullet; step 5; §14.4 tree | `probe_pin_violations` (`setup-engine.sh:217-232`), `lock_pin_violations` (`:203-215`), the build's comparison and rollback (`:312-318`). The tree's `pin-violations.json` line now says "a resolved environment with overrides.txt or sources" (was "with overrides"). |
| env-resolved.md 1 (§14.5 step 3: uv venv rewrites pyvenv.cfg home) | spec_change | applied | §14.5 step 3 | `setup-engine.sh:302-307` (resolved), `pin_venv_home` `:352-357` (uv_project, run after the venv and again after the sync, `:520`, `:527`). The clone's `python -m venv` gets the same `sed` (`:863`); §14.6 step 2 left as it was. |
| env-nq.md 6 (weights in all modes; --full-check and the stamp's full_check) | spec_change | applied | §14.5 table (`<env>` and `--full-check` rows); step 6 (stamp example and text); step 7 | `setup-engine.sh:275-276`, `:322-323`, `:491-492`, `:532-533`: an up-to-date environment runs quick, then standard (not recorded), then full `--update-stamp` with its output discarded; a missing, stale or failing one is rebuilt, then standard and full are recorded, and a failing full check rolls the build back. Also corrected the `<env>` row: a failing standard check also triggers a rebuild ("missing, stale or failing its check; rebuilding"). |
| env-parity.md 2 (§14.6/§14.5: --full-check for clone envs) | spec_change | applied | §14.5 `--full-check` row | `setup-engine.sh:915-916`: `cmd_clone <env> 0 && run_check <env> full --update-stamp`. The `--check` row also made exact: quick then standard, recording neither (`:912-913`, `:933-935`). |
| w2-env-voxcpm2.md 7 (sdist-only dependencies built at sync) | spec_gap | applied, owner-review marker | §14.5 step 5 sub-bullet | `setup/envs/voxcpm2/env.lock.json` `reviewed[1]`. The five versions are its lock's. |
| w2-env-zonos3.md 4 (the sync selection) | spec_gap | applied | §14.5 step 4 | `uv_sync: ["--all-packages"]`; 182 in `sync_set`. Step 4's command written as built (`setup-engine.sh:523-527`). |
| w2-env-zonos3.md 15 (changing reviewed makes the environment stale) | already_in_spec | applied (small) | §14.4 `env_lock_sha256` bullet | Already followed from §14.4 and §14.5; the bullet now says it outright: any edit changes `env_lock_sha256`, so the environment is stale until rebuilt. |
| w2-env-zonos3.md 16 (a build cut off left an envs/zonos3.old-* copy) | code_followup | code follow-up | — | No spec change. `cmd_build`, `cmd_build_uv` and `cmd_clone` delete only the copy they moved aside (`setup-engine.sh:290-292`, `:507-509`, `:850-852`); nothing looks for an earlier `envs/<env>.old-*`. Only `build-ggml` sweeps its own (`:765-769`). |
| env-clone-tools.md (§14.6 step 5: how pin violations are evaluated) | spec_gap | applied | §14.6 step 5 | `clone_freeze_and_violations` (`env_tools.py:359-386`): the marker environment (3.12, full version from `--python-full`, CPython, Linux, x86-64, `extra` ""), `packaging` from the running interpreter else the copy (`:346-356`), prereleases allowed, no specifier = met, the requirement without its marker, `installed` null, sorted, written with sorted keys (`:393`). |
| env-clone-tools.md (§14.6 step 9: where the archive goes) | spec_change | applied, owner-review marker | §14.6 step 9 | `setup-engine.sh:888-900`: `$VOXPOP_LIBRARY/Backups/envs/<env>-<16 hex>.tar.gz` through `.part`, `.sha256` beside it, an existing archive not rewritten, otherwise the warning. Merged with env-parity 4. The archive named is M0's (the first 16 hex of `files["site-packages.sha256"]`). |
| env-parity.md 4 (library path for the clone's archive) | spec_gap | applied | §14.6 step 9 | See the row above; the library root as in §1.8.1. |
| env-clone-tools.md (§14.6 step 1: VOXPOP_CLONE_SOURCE) | spec_gap | applied | §14.6 step 1 | `setup-engine.sh:825`, `:841-842`; also the missing-source message and that an existing clone is moved aside and restored on failure (`:848-860`). §1.1.1 names no variable list to extend (cross-section note). |
| env-clone-tools.md (§14.6: a clone's env.lock.json fields) | spec_gap | applied | §14.6, the `env.lock.json` paragraph | `clone-lock` (`env_tools.py:436-462`): `uv_version` null, `indexes` `[]`, and also `index_strategy` null (the erratum didn't say), `sources`/`reviewed` `[]`, the seven imports, the forbid list; `torch` from `pip-freeze.txt` and `--cuda-arch sm_120` (`setup-engine.sh:880-883`); written only when the file is missing. |
| env-parity.md 3 (§14.6 table numbers) | spec_change | applied | §14.6 `env.lock.json` example and the text under it; source table's Size row | The example is now the committed lock's `clone`, `torch`, `cuda_arch` and `host_env`, keys sorted as written. `source` is the absolute `/home/david/…` path the lock holds, not `~/…` (see the code follow-ups). The 2026-12-08 source table's 44,570 is kept, with the clone's 44,580 noted beside it. |
| env-clone-tools.md (§14.7 cuda_arch: no child-process fallback) | spec_change | applied | §14.7 `cuda_arch` row; the first bullet under the check table | `envcheck.py:326-336`: only `torch._C._cuda_getArchFlags()`, any failure `fail` with "cannot read torch's compiled architectures". Second run: the bullet under the table said "the self-check never calls … `get_arch_list()` (in-process)"; it now says `envcheck` never calls it (`envcheck.py:6-7`), and that the parity adapter's own self-check rows read it in process before `_cuda_getArchFlags()` (`backends/chatterbox.py:576-589`), as the item's code check and folded-s15-s16's cross-section note say. |
| w2-env-chatterbox-v3.md 4 (§14.7 distributions vs §14.5 step 5) | spec_change | applied, owner-review marker | §14.7 `distributions` row | `source_distribution` (`envcheck.py:161-183`), applied for `resolved` only (`:145-152`). Written with the voxcpm2 URL rule and the `uv_project` rule (w2-env-zonos3 1) in one row. |
| w2-env-chatterbox-v3.md 11 (§14.7 watermarker extended to chatterbox-v3) | spec_change | applied, owner-review marker | §14.7 `watermarker` row | `envcheck.py:468-469`. |
| w2-spike-zonos3-cuda.md 1 (zonos3's full check failed on a file two wheels both ship) | spec_change | applied, owner-review marker | §14.7 `files` row | `check_files` (`envcheck.py:233-261`); only RECORD lines with a hash are checked (`:240-243`), hence "lists with a hash". |
| env-nq.md 2 (host_env for nq) | spec_change | applied | §14.4 example; §14.7 `envcheck` paragraph | `envcheck.py:456-457` sets the lock's `host_env` in `os.environ` before any check. The paragraph also said envcheck runs "with the host environment of §14.8": as built it runs in its caller's environment (setup's, `setup-engine.sh:265-266`; the window tool's, `tools/gpu_window.py:3319-3325`; a host's, in-process, `gpu_worker.py:959-962`) plus the lock's `host_env`. Stated so. |
| w2-env-voxcpm2.md 2 (lock checks read a URL requirement's version) | spec_gap | applied | §14.7 `distributions` row | `envcheck.py:53-56`, `env_tools.py:215-218`. The engine's quick check doesn't (see the code follow-ups). |
| w2-spike-qwen3tts.md 1 (envcheck's stdout must carry only its JSON) | spec_gap | applied, owner-review marker | §14.7 `envcheck` paragraph | `stdout_to_stderr` (`envcheck.py:484-505`) around `run` (`:518-519`). Also made the exit codes exact: the document's state is only `pass` or `fail`, and 2 is a usage error (argparse, or no lock file, `:515-517`). |
| routes-state.md (§14.7 the quick check without a subprocess) | spec_change | applied | §14.7 mode table (`quick` row); `python` and `weights` rows | `envs.quick_check` (`envs.py:96-147`). The `quick` row's "before starting a host" wasn't so: the client only checks `bin/python` (`worker_client.py:819-828`) and `ready`'s `env_lock_sha256`; nothing calls `quick_check` but the health check (`routes/state.py:153`). Setup's own quick check (`env_tools.py check --mode quick`, `setup-engine.sh:257-263`) is named too. |
| routes-state.md (§6.8 health.state for an environment that isn't installed) | spec_change (secondary) | partly: §14's part applied | §14.7 `stamp` row; health-check bullet | `envs.py:103-128`, `:139-145`. The §6.8 `health` row is §6's. |
| env-control.md (SPEC 14.7: cuda_archs and torch for envs without torch) | spec_change | applied; code follow-up | §14.7, under the JSON example | As folded. But `envcheck.py:477-480` writes `"cuda_archs": []` for every environment, torch ones included: the contract (torch's compiled list) stays, and filling it is a code follow-up. |
| env-control.md (SPEC 14.7: not_measurable doesn't fail the environment) | spec_change | applied | §14.7 lead-in | `envcheck.py:476`. (A host self-check's `env_lock` row still counts only `pass`, §9.7.2.) |
| env-control.md (SPEC 14.7: --update-stamp) | spec_gap | applied | §14.7 `standard` row and the paragraph under the table; §14.5 step 6 | `envcheck.py:3`, `:512`, `:520-526`. Setup passes it after a build and for `--full-check`, not on the up-to-date path or `--check` (`setup-engine.sh:276`, `:322-323`, `:913`). |
| env-control.md (SPEC 14.7 sys_path: the interpreter directory) | spec_gap | applied | §14.7 `sys_path` row | `check_sys_path` (`envcheck.py:264-281`). |
| env-parity.md 1 (libcuda mapped and /dev/dxg open with no context) | spec_change | applied, owner-review marker | §14.7 `no_cuda_context` row and the bullet under the table | `check_no_cuda_context` (`envcheck.py:293-323`). The §9.7.2 torch-host part is already in the folded 09.md (its env-parity marker). |
| env-parity.md 5 (leftover cu12 wheels map libcudart.so.12) | already_in_spec | applied (small) | §14.7, bullet under the table | Added that only `libcuda.so` and `/dev/dxg` count, so `libcudart.so.12` doesn't. |
| env-resolved.md 3 (§14.7: voxpop_engine.envcheck didn't exist yet) | superseded | no change | §14.7; §14.4 subcommand table | Checked: `envcheck.py` exists and `run_check` runs it for standard and full (`setup-engine.sh:257-267`). `env_tools.py check --mode standard` is dead code now; the subcommand table says so. |
| env-resolved.md 4 (quick check in env_tools.py, not envs.py) | superseded | no change (see routes-state) | §14.7 `quick` row | `envs.quick_check` is the engine's; setup's own quick check, still in `env_tools.py`, is now named in the row. |
| env-nq.md 5 (the ctranslate2 check for nq) | already_in_spec | no change | §14.7 `ctranslate2` row | `envcheck.py:433-445` matches the row. |
| env-nq.md 4 (weights check scope: nq only) | code_followup | code follow-up | — | No spec change: §14.7 keeps "host envs". `WEIGHT_MODELS` (`envcheck.py:361-366`) has only `nq`, so `chatterbox`'s weights are never checked. |
| w1-preflight-baseline.md 10 (§17.4 "weights verified" for chatterbox) | code_followup | code follow-up | — | Same follow-up as env-nq 4; still open (`envcheck.py:362`). |
| window1-steps.md 5 (preflight: standard checks and the full weights check in one run) | spec_gap (secondary, owner_review) | partly: §14's part applied | §14.7 `full` row | §14's part: the `full` row says what a full check covers (every standard check plus `files`, the interpreter's manifest and the weights' hashes) and names the GPU windows' preflights among its uses. The §17.4 `preflight` row and its owner-review marker are §17's (cross-section). |
| gpu-worker-host.md (--selfcheck in real mode: the checks) | spec_gap (secondary) | partly: §14's part applied | §14.7 `standard` row; `envcheck` paragraph | The real self-check's `env_lock` row is `envcheck.run(env, "standard", <install home>)`, in-process (`gpu_worker.py:954-968`). §9.7.2 item 2 already lists the rows (folded 09.md). |
| w1-nq-probe.md 5a (the nq lock's CUDA_VISIBLE_DEVICES="" hid the GPU from the GPU nq host) | spec_change | applied, owner-review marker | §14.8 (second bullet); §14.4 `host_env` row | `worker_client.py:855-868` drops it for a GPU `nq` host; the lock keeps `{"CUDA_VISIBLE_DEVICES": ""}` and its hash; `hostenv.py:81-83` sets it for CPU `nq`; the `ctranslate2` row still wants it empty (`envcheck.py:441-445`). The §16.4 part is §16's (cross-section). |
| hostenv.md (§5.4.5 / §14.8: torch hosts and host keys) | spec_gap | applied | §14.8 table (`PYTORCH_*` rows); first bullet | `NON_TORCH_HOSTS` (`hostenv.py:22`, `:76-78`); `host = host or env` (`:99`). |
| hostenv.md (§5.4.5: <env>/bin) | spec_change (secondary) | partly: §14's part applied | §14.8 first sentence; `LD_LIBRARY_PATH` row | `<install home>/envs/<env>/bin/python` (`worker_client.py:104-106`, `hostenv.py:107` for `PATH`), and `<nq>` = `<install home>/envs/nq` (`hostenv.py:84-86`). §5.4.5's `PATH` row is already so in the folded 05.md. Also added to §14's intro that setup's `<app home>` is the install home. |
| w2-env-chatterbox-v3.md 12 (forbid and host_env) | spec_change | applied, owner-review marker | §14.4 `forbid` row (marker); §14.8 `KMP_DUPLICATE_LIB_OK` row | `chatterbox-v3`'s lock: `forbid` adds `gradio`, `gradio-client`; `host_env` parity's three. `hostenv.host_settings` sets `KMP_DUPLICATE_LIB_OK` only for the `chatterbox` host key (`hostenv.py:79-80`), so V3 gets it from its lock. |
| w2-env-zonos3.md 7 (host_env) | spec_gap | applied | §14.8 table, new `zonos3` row | `setup/envs/zonos3/env.lock.json` `host_env` (13 values, as listed). Hosts cell: the servers get it through the shim (`tools/gpu_window.py:5108-5122`). |
| worker-client.md (§8.2 real mode only: the lock's host_env, no VOXPOP_FAKE_*) | already_in_spec (secondary, owner_review) | applied (small) | §14.8 first bullet | §14.8's note said every host gets the lock's `host_env`; as built only real-mode hosts do (`worker_client.py:885`), on top of `hostenv`'s table (`hostenv.py:115-116`). Stated so. The owner-review marker for this decision is §8.2's (already in the folded 08.md / 05.md). |
| window2-steps.md 15 (env overrides and the shim's environment) | spec_gap (secondary, owner_review) | partly: §14's part applied | §14.8 first bullet | §14's part: a cross-reference, the window tool gives each spike process the lock's `host_env` with the attempt's `env` overrides on top, through the shim (`gpu_window.py:5108-5122`). The rule that an unnamed `env` override fails its attempt (`:4933-4947`) and its owner-review marker belong in §17.5 (cross-section). |
| w2-env-zonos3.md 8 (settings that depend on the job) | spec_gap (secondary) | partly: §14's part applied | §14.8 `zonos3` row | A pointer only: job-dependent settings go on the server's command line (§17.5). The list itself is §17.5's (cross-section). |
| backend-chatterbox.md 6c (`Cangjie5_TC.json` isn't needed for a V2 load) | spec_change | applied, owner-review marker | §14.9 files table (`chatterbox-mtl-v2` row) and the paragraph under it | First run's edit, checked: `SNAPSHOT_FILES` (`backends/chatterbox.py:75-81`) has five V2 files; `setup/models.lock.json:29` still downloads it. The §15.2 part is §15's. |
| registry.md (revisions are constants in registry.py, tested against setup/models.lock.json) | spec_gap (secondary) | partly: §14's part applied | §14.9 The lock | First run's edit, checked: `registry.py:297-300`; `test_revisions_match_lock` (`engine/tests/test_registry.py:26-29`). The same paragraph also says M0 built no `deferred` handling and no Parakeet entry (`download_models.py`, `models.lock.json`: true). §19's part is §19's. |
| backend-faster-whisper.md 12 (§14.9/§8.7.1: the missing-file error) | spec_gap | applied, owner-review marker | §14.9 Offline loading step 4 (new table) | First run's edit, checked word for word: `check_snapshot` (`backends/faster_whisper.py:295-317`) runs first in `load` (`:483`); the parity adapter's messages (`backends/chatterbox.py:121-145`); `installed` is the folder for the judge (`nq_worker.py:240-242`) and every file for parity (`chatterbox.py:301-303`). §8.7.1's part is §8's. |
| w2-env-chatterbox-v3.md 2 (§17.5 prep 2: `from_local` with `t3_model="v3"`) | spec_change (secondary, owner_review) | partly: §14's part applied | §14.9, the spike models paragraph | "the tokenizer files" made exact: `ve.pt`, `t3_mtl23ls_v3.safetensors`, `s3gen.pt`, `grapheme_mtl_merged_expanded_v1.json`, optional `conds.pt` (`tools/spike/spike_chatterbox_v3.py:57`, `:254`). Nothing in §14.1 needed it. The `from_local` call, "never `from_pretrained`" and the owner-review marker are §17.5's (cross-section). |
| window2-steps.md 16 (§17.6's `model_key` for the spikes) | spec_gap (secondary, owner_review) | partly: §14's part applied | §14.9, the spike models paragraph | Names V3's model key, `chatterbox-mtl-v3`, on `chatterbox`'s weights (`tools/gpu_window.py:4687-4704`); the other three already used `models.lock.json`'s names. The `model_rev` rule and its marker are §17.6's. |
| window-baseline-kit.md 5 (the summary of MANIFEST.json) | spec_gap (secondary, owner_review) | no change in §14 | — | The kit's digest of `MANIFEST.json` is §17.2's; §14.9's description of `MANIFEST.json` itself is unchanged. |
| gpu-worker-host.md (ready: `env` and `env_lock_sha256` from the stamp; `unstamped`) | spec_gap (secondary) | partly: §14's part applied | §14.5 step 6 | `env_stamp`, `env_identity` (`gpu_worker.py:662-683`; `nq_worker.py:792` uses it too). §8.5's `env` row is already folded (08.md). |
| w2-spike-chatterbox-v3.md 2 (V3's tokenizer fetches offline) | code_followup (secondary, owner_review) | code follow-up | — | No spec change (see the code follow-ups). §14.9's "a host never downloads" stays the rule. |
| w2-spike-chatterbox-v3.md 6 (§17.5 preflight: environment checks that fail) | spec_gap (secondary, owner_review) | no change in §14 | — | §14.7's `full` row already names the windows' preflights; both causes are fixed and folded (`stdout_to_stderr`, w2-spike-qwen3tts 1; shared `RECORD` paths, w2-spike-zonos3-cuda 1). That a failing check makes only its own spike not ready is §17.5's. |
| run-engine.md (SPEC 4.2 step 4: the lock stamp and the lock's SHA-256) | spec_gap (secondary) | partly: §14's part applied | §14.4 `env_lock_sha256` bullet | `engine/run-engine.sh:21-32`: `sha256sum` of the lock, the stamp's value read with `sed`, a missing file also `env_mismatch` (exit 3). §4.2's wording is §4's. |
| notices.md 1 (§2.5: every file in `setup/envs/<key>/`) | spec_change (secondary) | no change in §14 | — | §2.5's. §14.4's tree already lists the files each kind has. |
| evidence-trail.md (§10.10.5 `envs` and `sysmem_fallback` aren't passed in) | code_followup (secondary, owner_review) | code follow-up | — | No spec change (see the code follow-ups). |
| nq-worker-fake.md 10 (§9.7.2 the NQ self-check) | spec_gap (secondary, owner_review) | no change in §14 | — | §14.7's `standard` row already names a real host self-check's `env_lock` row; the NQ self-check's real branch runs it the same way (`nq_worker.py:975`, `gpu_worker._env_lock_check`). The checks list is §9.7.2's. |
| worker-client.md (§8.5 the expected environment lock in real mode) | spec_gap (secondary, owner_review) | partly: §14's part applied | §14.4 `env_lock_sha256` bullet | First run's edit plus citations: `expected_env_lock` (`worker_client.py:114-130`), the refusal (`protocol.py:1310-1311`). The owner-review marker is §8.5's (in the folded 08.md). |
| worker-client.md (§8.12.2 `not_installed`) | already_in_spec (secondary, owner_review) | no change | §14.7 `quick` row | Checked: `env_python` and `setup_command` (`worker_client.py:104-111`); §14.7's `quick` row names the check. |
| w2-env-zonos3.md 1 (the `uv_project` kind was not defined) | spec_gap | applied | §14.4 field table (`uv_sync`, `sync_set`) and the `uv_project` locks bullet; §14.5 table (`lock` row) and steps 1, 3, 4, 7; §14.7 `distributions` row | First run's edits, checked: `uv_sync_args` (`setup-engine.sh:394-403`), `cmd_lock_uv` and `uvp_lock_write` (`:427-482`), `cmd_build_uv` (`:484-538`); `check_distributions` and `uv_project_problems` (`envcheck.py:126-214`). Second run: a `uv_project` has sources but no pin violations (`has_pins` is used only by the `resolved` `lock` and build, `setup-engine.sh:184-186`, `:244`, `:246`, `:312`), so §14.4's `env_lock_sha256` bullet and §14.5 step 5 now say "a `resolved` environment with `overrides.txt` or sources". |
| w2-env-zonos3.md 2 (§17.5 prep 3: the pin's day) | spec_change (secondary) | partly: §14's part applied | §14.4 `env_lock_sha256` bullet | A re-pin edits a source's `commit`, adds what was re-read to `reviewed`, then runs `lock`; `zonos3`'s pin (`77a3bafd…`) is the lock's day, referred to §17.5. |
| w2-env-zonos3.md 14 (the speaker encoder from `hf://` at the first clone) | already_in_spec | no change | §14.9 Offline loading steps 1 and 3 | `refs/main` holds the pin and hosts get `HF_HUB_OFFLINE=1`, so `hf_hub_download` at `main` resolves offline. |
| w2-build-zonos3-ggml.md 1 (no CUDA 12.8 build toolchain) | superseded (secondary, owner_review) | no change | §14.1 `zonos3` row | Superseded the same day: built with CUDA 13.3 (`ggml-build.json` `build_cuda_home`, `blocker` null); §14.1 already says so. |
| w2-build-zonos3-ggml.md 4 (the submodules aren't in SPEC or `env.lock.json`) | spec_gap (secondary) | partly: §14's part applied | §14.4 Sources, first sub-bullet; tree (`ggml-build.json`); `files` row | First run's edits, checked: `GGML_SUBMODULES` and `ggml_stage` (`setup-engine.sh:557`, `:715-727`); `ggml-build.json` `submodules`. The rest is §17.5's. |
| w2-build-zonos3-ggml.md 5 (where the binary lives) | spec_gap (secondary) | partly: §14's part applied | §14.1 `zonos3` row; §14.5 `build-ggml` row and step 7 | First run's edits, checked: `ggml-build.json` `binary`; `cmd_build_uv` carries `<env>/ggml` over (`setup-engine.sh:534-535`). §17.5's and §10.4.8's parts are theirs. |
| w2-build-zonos3-ggml.md 8 (the build files to review) | spec_gap | partly: §14's part applied | §14.4 `reviewed` row | Added `reviewed_commit` and the refusal (`ggml_reviewed`, `setup-engine.sh:686-688`; `:761`). The list of what was read is §17.5's (cross-section). |
| w2-spike-zonos3-ggml.md 1 (CUDA 13.3, not 12.8) | spec_change (secondary, owner_review) | partly: §14's part applied | §14.1 `zonos3` row; §14.8 `zonos3` row | §14.1 already said CUDA 13.3. §14.8: the ggml server's `PATH` and `LD_LIBRARY_PATH` name its build toolkit, not the lock's `CUDA_HOME` (`tools/spike/spike_zonos3.py:563-592`). §17.5's prep 3 text and its marker are §17.5's. |

## Edits beyond the item list (second run)

Made because an item's change touched the text, or because the text contradicted the code it
cites; each is small and as built.

| Where | Edit | Why |
|---|---|---|
| §14 opening paragraph | The exceptions now also name the short scripts `setup-engine.sh` runs inline under VoxPop's bare interpreter (`"$PY" -I -`, e.g. `uvp_lock_write`, `pin_violations_of`), and, as built, its JSON reads with the system's `python3` (`setup-engine.sh:86-87`). | The first run's env-python edit listed `env_tools.py` as the only exception. The system `python3` use is deliberate (the `json_get` comment) but has no erratum: see code follow-up 9. |
| §14.4 `env_lock_sha256` bullet; §14.5 step 5 | "an environment with overrides or sources" became "a `resolved` environment with `overrides.txt` or sources". | `zonos3` (a `uv_project`) has sources, but neither its `lock` nor its build computes pin violations (`has_pins` is used only at `setup-engine.sh:244`, `:246`, `:312`). |
| §14.7, first bullet under the check table | "The self-check never calls …" became "`envcheck` never calls …", plus the parity adapter's own rows. | The parity adapter's self-check reads `get_arch_list()` in process (`backends/chatterbox.py:576-589`); folded-s15-s16 asked for this (its cross-section list) and the env-clone-tools `cuda_arch` item's code check says the same. |

## Code follow-ups (no spec change)

1. **`weights` covers only `nq`** (env-nq 4, w1-preflight-baseline 10). `WEIGHT_MODELS`
   (`envcheck.py:361-366`) has only `nq`, so the standard and full checks never verify
   `chatterbox`'s weights (`chatterbox-en`, `chatterbox-mtl-v2`, §14.9's five files each), though
   §14.7's `weights` row covers every host env. Add `chatterbox`'s row.
2. **A stale `envs/<env>.old-*` survives** (w2-env-zonos3 16). `cmd_build`, `cmd_build_uv` and
   `cmd_clone` delete only the copy they moved aside (`setup-engine.sh:290-292`, `:507-509`,
   `:850-852`); a build that starts should warn about, or remove, an earlier `.old-*`, as
   `build-ggml` does for its own (`:765-769`).
3. **`cuda_archs` is always `[]`** (env-control). `envcheck.py:477-480` writes `[]` for torch
   environments too; fill it from what `check_cuda_arch` reads (§14.7's contract).
4. **V3's tokenizer fetches at load** (w2-spike-chatterbox-v3 2, owner to review). At `ab55923`,
   `MTLTokenizer` builds `ChineseCangjieConverter` for every language: `hf_hub_download(cache_dir=
   <snapshot>)` of `Cangjie5_TC.json` fails offline (or would write an HF cache inside the
   snapshot), and `spacy_pkuseg` fetched `spacy_ontonotes.zip` (34,567,143 bytes) into the spike's
   private `HOME`. For M4's `chatterbox-v3` adapter: a pinned, hashed segmenter copy under
   `E:\AI Models` (or a segmenter built only for `zh`), `Cangjie5_TC.json` passed from the
   snapshot, and spikes and hosts run with no network so a fetch fails visibly (§14.9: a host
   never downloads).
5. **`versions` gets no environments** (evidence-trail, owner to review). `w.trail.versions()`
   (`wiring.py:658`) passes neither `envs` nor `sysmem_fallback` (`evidence.py:1904-1907`), so an
   environment's torch or CUDA change goes unseen. The stamp's `standard_check` holds only
   `{state, at}`, so the stamp or envcheck's document would have to record torch, torch_cuda and
   cudnn first.
6. **`voxcpm2`'s `reviewed` form** (first run, w2-env-chatterbox-v3 3). Its three entries are
   `{"what", "result"}` notes, not §14.4's `{"path", "at"}`; nothing reads the form. Rewriting
   them changes `env_lock_sha256`, so `voxcpm2` would rebuild.
7. **The clone lock's `source` is absolute** (first run, env-parity 3). `setup-engine.sh:882`
   passes `--source "${CLONE_SOURCE/#$HOME/~}"`, but bash expands that `~` back to `$HOME`
   (checked with bash 5.3: `\~` keeps it), so the lock holds
   `/home/david/orpheus-tts-setup/chatterbox-env`. Fixing it changes the committed parity lock's
   bytes: the owner decides.
8. **The engine's quick check misreads three locks** (first run, w2-env-voxcpm2 2).
   `envs._locked_set` reads only `name==version` lines and `quick_check` uses
   `requirements.lock.txt` for every non-clone (`envs.py:64-70`, `:130-146`): `voxcpm2` (torch and
   torchaudio by URL) and `chatterbox-v3` (its `no_deps` source) would read as differing from the
   lock, and `zonos3` (no `requirements.lock.txt`) skips the comparison. Latent in M0, since no
   engine runs in those environments yet. Give it envcheck's rules (`envcheck.py:45-57`,
   `:126-214`).
9. **Setup uses the system `python3`** (found while folding, no erratum). `setup-engine.sh` reads
   JSON and checks sources with `/usr/bin/python3` (`:86-87`, `:118`, `:134`, `:160`, `:200`,
   `:231`, `:360`, `:402`, `:408`, `:479`, `:488`, and the ggml section), where §14.2 says VoxPop
   runs only its own CPython builds. The opening paragraph now says so; the owner decides whether
   to keep it (and say so in §14.2) or switch them to `"$PY" -I`.
10. **The free-space check** (found while folding, no erratum). §14.1 rule 6 and §14.5 step 1
    check C:'s free space against the estimate plus 20 GB. As built a `resolved` build needs 5 GB
    free on `$APP_HOME`'s filesystem (`setup-engine.sh:282-283`), a `uv_project` 35 GB
    (`UVP_FREE_GB`, `:341`, `:498-499`, the rule's figure for `zonos3`), `build-ggml` 10 GB
    (`:560`, `:762-763`), and a clone nothing; `df` on `$APP_HOME` reads WSL's virtual disk, not
    C:. The rule stays.

## Cross-section (parts of these items that belong to other sections' files)

| Item | Section | Note |
|---|---|---|
| w1-nq-probe 5a | §16.4 | The GPU host never gets the lock's `CUDA_VISIBLE_DEVICES`: done in folded-s15-s16. |
| backend-chatterbox 6c | §15.2 | The V2 load list without `Cangjie5_TC.json`: done in folded-s15-s16. |
| backend-faster-whisper 12 | §8.7.1, §8.12.1 | The four `load` cases are §14.9 step 4's; §8.7.1 may point there. |
| env-parity 1 | §9.7.2, §8.5 | The torch-host `no_cuda_context` rule: in the folded 09.md (its env-parity marker). |
| env-control (`not_measurable`) | §1.5.4 | If §1.5.4 says an environment passes only when every check passes, it needs §14.7's rule. |
| env-clone-tools (`VOXPOP_CLONE_SOURCE`) | §1.1.1 | §1.1.1 names no variable list to extend; only if a list of setup variables is added. |
| env-python (uv's minor-version link) | §1.8.2 | `<app home>/python/` also holds uv's `cpython-3.12-linux-x86_64-gnu` link, never used. |
| w2-env-chatterbox-v3 1, 2 | §17.5 prep 2, `spike_chatterbox_v3` row | The 40-hex SHA; `from_local(<snapshot>, "cuda", t3_model="v3")`, never `from_pretrained`; markers. Listed in folded-s17. |
| w2-build-zonos3-ggml 4, 5, 8; w2-spike-zonos3-ggml 1; w2-env-zonos3 2, 8 | §17.5 prep 3, `spike_zonos3_*` rows; §10.4.8 | Submodules, the binary's place, the review list, CUDA 13.3, the pin's day, the job's settings. Listed in folded-s17. |
| window1-steps 5; window-baseline-kit 5; w2-spike-chatterbox-v3 6; window2-steps 15, 16 | §17.4, §17.2, §17.5, §17.6 | The preflight's full checks, the manifest digest, failing checks, `env` overrides, spike `model_key`. Listed in folded-s17. |
| gpu-worker-host (`ready` env); worker-client §8.5, §8.2 | §8.5, §8.2 | In the folded 08.md (`unstamped`; the expected lock's marker). |
| run-engine 4.2 step 4 | §4.2 step 4 | The stamp and lock paths, `sed` and `sha256sum`. |
| registry | §19 | The revision constants and their test. |
| notices 1 | §2.5 | Every file in `setup/envs/<key>/` for four keys. |
| routes-state (§6.8) | §6.8 | `installed: false`, `not_run` for an environment with no stamp. |
| hostenv (`<env>/bin`) | §5.4.5 | `PATH`'s `<install home>/envs/<env>/bin`: in the folded 05.md. |
| nq-worker-fake 10 | §9.7.2 | The NQ self-check's rows. |
| w2-env-voxcpm2 7 | PLAN §2 rule 8 | Sdists built at sync are read and listed in `reviewed`; PLAN isn't edited by this workflow. |
| §14.3, §14.8 (existing notes) | §1.8.3, §5.4.5, §20 | `CUDA_CACHE_PATH` in §1.8.3's table; one rule for `PYTHONDONTWRITEBYTECODE` versus `PYTHONPYCACHEPREFIX`. |

## Check (independent, 2026-12-23)

**What was checked.** Every applied and partly applied row was re-derived from its erratum and the
code, then read against the new text in 14.md; every no-change and code-follow-up call was judged
again; 14.md was read through for contradictions, against the original §14 (HEAD's `14.md`) word by
word. Code read: `setup/setup-engine.sh`, `setup/env_tools.py`, `setup/download-models.sh`,
`setup/download_models.py` (its variables), `setup/install.ps1` (its WSL checks), every
`setup/envs/<env>/` file (locks counted: `tools` 15, `control` 30, `nq` 48, `chatterbox-v3` 104
with all 104 at parity's `pip-freeze.txt` versions, `qwen3tts` 107, `voxcpm2` 168, `zonos3`'s
`sync_set` 182; `overrides.txt` 88 lines), `setup/python.lock.json`, `setup/models.lock.json`,
`engine/voxpop_engine/` `envcheck.py`, `envs.py`, `hostenv.py`, `worker_client.py`,
`gpu_worker.py`, `protocol.py`, `server_shim.py`, `registry.py`, `nq_worker.py`,
`backends/chatterbox.py`, `backends/faster_whisper.py`, `engine/run-engine.sh`,
`engine/tests/test_setup_scripts.py`, `test_registry.py`, `tools/gpu_window.py` (`run_envcheck`,
`check_env`, the shim's environment), `tools/spike/spike_zonos3.py`, `spike_chatterbox_v3.py`, and
the library's `Backups/envs/` listing (read only: the archive and its `.sha256` exist). The bash
claim of code follow-up 7 was re-run with bash 5.3 (`"${S/#$HOME/~}"` gives the absolute path,
`\~` keeps it). Every file:line cited in 14.md was opened; two were off (corrected below).

**Verified as folded.** Of the 79 applied or partly applied rows, 47 are true to the code and
complete as written, with their tables, examples and citations. 32 needed a correction, most of
them small (a scope, a citation, a missing as-built note); the table below lists them by place,
with the edits outside the item rows. The 12 no-change calls hold (each checked against the code
its row names). The five code-follow-up calls hold, and so do the ten in the list above. Three of
the five (`weights`, the stale `.old-*`, V3's tokenizer) and follow-ups 3, 7, 8 and 10 of the list
now also have an as-built note in 14.md, as the other sections' folds give theirs (01.md's §1.5.4,
04.md, 10.md). All 11 *Decided here* markers and the M1+ reservations
(Parakeet in M2, hosts from M4, `--rebuild-check` in M4) are intact; the 19 owner-review markers are
unchanged. LF only; every table keeps its column count.

**Unrecorded edits, checked.** The first run also changed text no row names; each is true to the
code: the `install.ps1` paragraph of §14.5 (§4.13; `install.ps1:16`, `:187-192`), the
`--rebuild-check` row's "M4 (M0's script has no such option)", the log-name bullet
(`setup-engine.sh:32-38` and every `start_log` caller; `--check` writes none), the `UV_PIN`
paragraph of §14.2, the `python`/`uv_version` field row, "with `cuda_arch` null the standard check
has no `cuda_arch` row" (`envcheck.py:466`), §14.6's "M0's `setup-engine.sh` re-clones from the
source only", and the `PYTHONDONTWRITEBYTECODE` bullet of §14.8 (`hostenv.py:111`; new in v1.1,
though the cross-section table above calls it an existing note). The `download-models.sh` bullet's
new clause was true, but the bullet as a whole wasn't (corrected below).

**Corrected in 14.md.**

| Where | Correction | Why |
|---|---|---|
| §14.7 lead-in (env-control, `not_measurable`) | Reverted to "an environment passes only if every applicable check passes (§0 rule 3)", with an as-built note: `envcheck.py:476` counts `not_measurable` as passing, a code follow-up. The row moves from applied to code follow-up. | §0's preamble: where a section conflicts with a ground rule, the ground rule wins. §0 rule 3 and §1.5.4 (folded 00.md, 01.md) say `not_measurable` never counts as passed, and §1.5.4 already carries this as-built note; folded-s0-s1's check asked for exactly this revert (its cross-section 4). T1's `env_lock` row already needs every check `pass` (09.md, §9.7.2); the `standard` row now says so. |
| §14.7 health-check bullet (routes-state) | "A stamp whose standard check is missing or older than its lock reads `not_run`" became "no standard check, or still step 6's `not_run`"; added that a lock file missing from the repo is `fail`; cited `envs.py:96-147`. | A stamp from another lock is `env_stale`, `fail` (`envs.py:119-122`), which the same bullet said; `not_run` comes only from a missing or `not_run` record (`:156-168`); a missing lock file is `fail` (`:114-118`). |
| §14.7 `envcheck` paragraph (env-nq 2, gpu-worker-host, w2-spike-qwen3tts 1) | "which gives it §14.8's fixed values" became the lock's fixed values only, the rest of the table only when a host calls it; added that in-process its app home is the host's install home (`gpu_worker.py:954-968`); "lands in the log" became "goes to stderr". | `envcheck.run` sets only `host_env` (`:456-457`); setup and the window tool give it no `hostenv` table (`setup-engine.sh:265-266`, `gpu_window.py:3319-3325`); `_env_lock_check` passes `prefix.parent.parent`. |
| §14.7 JSON text (env-control `cuda_archs`) | Added the as-built note: `[]` for every environment (`envcheck.py:477-480`), nothing reads it: a code follow-up. | The ledger kept the contract and listed the follow-up, but the text described something M0 doesn't do, unmarked. |
| §14.7 `distributions` row (code follow-up 8) | Added the as-built note on the engine's quick check (`envs.py:64-81`, `:130-146`). | The row's Modes cell says "all", yet the quick check skips a `uv_project` and misreads `voxcpm2` and `chatterbox-v3`. |
| §14.7 `weights` row (env-nq 4, w1-preflight-baseline 10) | Added the as-built note: only `nq`'s models (`envcheck.py:361-366`). | As above: follow-up kept, text now says what M0 does. |
| §14.7 `standard` row | `-s` added to the command (both callers pass it, `setup-engine.sh:265`, `gpu_window.py:3323`). | Exact command. |
| §14.4 `env_lock_sha256` bullet (worker-client §8.5) | `protocol.py:1310-1311` became `:1309-1310`. | The `if` is line 1309, the `env_mismatch` return 1310. |
| §14.7 `--update-stamp` | `envcheck.py:520-526` became `:520-525`. | Line 526 is the `print`. |
| §14.4 `indexes` row (w2-env-chatterbox-v3 9, w2-env-qwen3tts 1) | "so the strategy can't change what installs" became "the strategy matters only when `lock` resolves … a build installs exactly the reviewed lock". | `unsafe-best-match` can pick other versions at `lock` for `qwen3tts`'s unpinned transitive dependencies; only `chatterbox-v3` pins everything in its inputs (the erratum's reason). Hashes fix what a build installs. |
| §14.4 resolved-locks marker (w2-env-chatterbox-v3 7) | `numpy<2.0.0` became `numpy<2.0.0,>=1.24.0`, as the lock and §14.6 record it; added that V3's `requirements.in` also holds soundfile (rule 3) and `setuptools==70.2.0`, the build backend its `--no-build-isolation` install uses. | `setup/envs/chatterbox-v3/env.lock.json` `pin_violations`; `requirements.in:25-26`. |
| §14.4 uv-override bullet (w2-env-chatterbox-v3 8) | "an environment with overrides checks its locked set against the source of its pins" became a by-hand check after each `lock`, which no code makes. | Nothing in `setup-engine.sh` compares the locked set with parity's freeze; the erratum asks for a review step. |
| §14.4 `sources` row (w2-env-zonos3 1) | "the project, listed first" became "the one source whose `path` is `envs/<env>/src/<name>`". | `uv_sources` finds the project by its path and requires exactly one (`setup-engine.sh:371-373`); the order in the lock isn't checked. |
| §14.4 `reviewed` row (w2-build-zonos3-ggml 8) | `build-ggml` also refuses while `ggml-build.json`'s `reviewed` is empty. | `ggml_reviewed` needs a non-empty list and the pinned `reviewed_commit` (`setup-engine.sh:686-688`). |
| §14.4 Sources sub-bullets (w2-build-zonos3-ggml 4, w2-env-chatterbox-v3 10) | The ggml build's submodule fetch "the same way" now says from the URLs in `.gitmodules` (`setup-engine.sh:715-729`); the Perth rule is scoped to a `no_deps` source's dependency, listed as a pinned release. | `ggml_stage` reads the URL from `.gitmodules`, unlike a `uv_project`'s submodule, whose `repo` is in the lock; "the parity environment's release" only means anything for `chatterbox-v3`. |
| §14.4 `host_env` row | "Path-valued ones are computed at run time" became values that depend on a home or the job, `zonos3`'s fixed `CUDA_HOME` being a system path. | The fold's `zonos3` row put a path in a lock's `host_env`. |
| §14.4 `torch`, `cuda_arch` row (found here) | As-built note: `voxcpm2`'s lock has `torch` but a null `cuda_arch`, so its check never looks for `sm_120`. | `setup/envs/voxcpm2/env.lock.json`; `envcheck.py:466`. New code follow-up (lock data; fixing it rebuilds `voxcpm2`). |
| §14.4 `env_tools.py` bullet; §14 opening (env-python, edits beyond 1) | §14.4 now names the inline scripts the opening points to (`-I -c` one-liners, `pin_violations_of`, `lock_pin_violations`, `uvp_lock_write`); the opening's system-`python3` clause now also covers writing and checking `ggml-build.json` (`ggml_write`, `ggml_current`, `:630-688`). | The opening's "(§14.4)" pointed at nothing; `python3` does more than JSON reads. |
| §14.5 `--full-check` row (env-nq 6, env-parity 2) | Says what a failing full check does: rolls back a build made in the same run, otherwise only fails the command (an up-to-date environment, and a clone, which runs it after the clone has finished). | `setup-engine.sh:276`, `:323`, `:915-916`. |
| §14.5 step 4 (w2-env-zonos3 1) | "No build step sees the GPU" became "This sync sees no GPU". | Only the `uv_project` sync sets `CUDA_VISIBLE_DEVICES=""` and `MAX_JOBS=4` (`:525`); a `resolved` build's `uv pip sync` and `--no-deps` install don't. |
| §14.5 step 5 sdist bullet (w2-env-voxcpm2 7) | "the built distribution itself is in the hashed lock" became: the sdist is pinned and hashed; neither the backend nor the built wheel is. | The lock holds one sha256 per sdist (`voxcpm2`'s `requirements.lock.txt`: `crcmod==1.7`, `jieba==0.42.1`, …). |
| §14.5 step 1, step 2; §14.1 rule 6 (code follow-ups 2 and 10) | Step 1: a submodule is staged inside its project's checkout. Step 2 and rule 6: as-built notes for the stale `.old-*` copy and the free-space check. | `stage_uv_project` (`:405-423`); the follow-ups' own findings. |
| §14.6 step 2, step 6, the `source` text (env-resolved 1, env-clone-tools, code follow-up 7) | Step 2: the clone's `pyvenv.cfg` `home` is set as §14.5 step 3 does (`:862-863`). Step 6: only the three files are compared; `env.lock.json` is kept. `source`: as-built note that it is absolute. | `cmd_clone` (`:870-883`). |
| §14.8 opening (hostenv) | A fake host runs on the engine's own interpreter; `-s`; options are §8.2's (`worker_client.py:819-853`, §3.2). | `_python()` returns `sys.executable` in fake mode. |
| §14.8 first bullet, `zonos3` row (window2-steps 15, w2-env-zonos3 8) | The shim builds the rest with `hostenv.build` (`server_shim.py:244-262`); the CUDA server's command line may replace `CUDA_HOME` with VoxPop's patched 12.8 view and add `NVCC_CCBIN` and `TVM_FFI_CUDA_ARCH_LIST` (`spike_zonos3.py:466-519`, §17.5). | The row said ZONOS3's servers get `CUDA_HOME=/usr/local/cuda-12.8`; on this machine the CUDA server's doesn't. |
| §14.1 rules 3 and 5, `zonos3` row; `requirements.in` bullet | `tools` holds its two packages and their dependencies (15); V3's `forbid` makes the check fail if gradio or gradio-client is installed (not "enforces the rule", which also covers UI dependencies it doesn't name); "which VoxPop never calls" became "which M0's spike never calls"; "the newest release its specifier allows" (`nq`'s cuDNN range). | Lock counts; `forbid`; the erratum says the spike; `nvidia-cudnn-cu12>=9,<10`. |
| §14.9 V3 paragraph (w2-spike-chatterbox-v3 2) | As-built note: the V3 tokenizer asks for `Cangjie5_TC.json` through `hf_hub_download(cache_dir=<snapshot>)` and fetched spacy-pkuseg's model (34,567,143 bytes) into the spike's `HOME`: a follow-up for M4's adapter. | The paragraph said what V3 reads but not that it reached the network. The call (code follow-up, no rule change) holds. |
| §14.9 `download-models.sh` bullet (unrecorded edit) | `download-models.sh` itself exports only `PATH` and `VOXPOP_HOME`; `setup-engine.sh tools` gets §1.8.3's and §14.3's variables, and `download_models.py` sets `HF_HUB_CACHE`, `HF_XET_CACHE` and clears the offline variables itself (`download_models.py:35-51`), never reading `VOXPOP_MODELS`. | The bullet said the script gets §1.8.3's and §14.3's variables. New code follow-up: `download_models.py` ignores `VOXPOP_MODELS` (§1.8.1). |
| §14.10 | "VoxPop reads the compiled list without it" became "VoxPop's `envcheck`". | The fold's new §14.7 bullet says the parity adapter's self-check reads `get_arch_list()`. |

**Counts after the check.** 60 applied, 17 partly, 6 code follow-ups (env-control `not_measurable`
added), 12 no change, plus the row applied with a follow-up (`cuda_archs`), 96 in all. 19
owner-review markers, 11 *Decided here*.

**New code follow-ups, found while checking** (no erratum):
11. `voxcpm2`'s lock has `cuda_arch` null with torch `2.12.1+cu130`: its standard check never looks
    for `sm_120`. Set it to `sm_120` (a rebuild, since `env_lock_sha256` changes).
12. `setup/download_models.py:35-36` takes the model cache from `VOXPOP_HOME` only, so with
    `VOXPOP_MODELS` set elsewhere it downloads into a cache the hosts don't read (§1.8.1), while
    `setup-engine.sh:11` honours `VOXPOP_MODELS`.
13. `envcheck.py`'s stamp and `sync_set` messages print a literal `<env>` ("In WSL run:
    setup/setup-engine.sh <env>", `:92`, `:98`, `:144`) where `envs.py` and `env_tools.py` name the
    environment.
14. env-control (`not_measurable`): `envcheck.py:476` should not give an environment `pass` while a
    check is `not_measurable` (§0 rule 3); what state it gives instead is the owner's call (§1.5.4).

**Left open.**
- The window tool's preflight also counts a `not_measurable` check as passed
  (`tools/gpu_window.py:3855-3856`), against §0 rule 3: §17's to note (cross-section).
- §14.1 rule 6 and §14.5 step 1 still state the intended free-space check; whether to measure C:
  (from Windows) or keep WSL's disk with the rule's figures is the owner's.
- The env-control reversal undoes a fold the ledger had applied; if the owner prefers the as-built
  rule, §0 rule 3 and §1.5.4 change with it, not §14.7 alone.

**Continuation (2026-12-23, after the check's run was cut off before it reported).** Every
correction in the table above was found in 14.md as described. The file:line citations were
opened again against the code as built (`setup-engine.sh`, `env_tools.py`, `envcheck.py`,
`envs.py`, `hostenv.py`, `worker_client.py`, `gpu_worker.py`, `protocol.py`, `server_shim.py`,
`spike_zonos3.py`, `spike_chatterbox_v3.py`, both backends, `registry.py`, the two tests,
`run-engine.sh`, `download_models.py`, `download-models.sh`), and the lock counts, the V3 set
against parity's `pip-freeze.txt` (104, all at parity's versions; 38 of parity's left out) and
the 19 owner-review and 11 *Decided here* markers were counted again. Three more corrections:

| Where | Correction | Why |
|---|---|---|
| §14 opening | The system-`python3` clause now ends "a code follow-up, since §14.2 allows only VoxPop's own interpreters". | As written it read as an accepted exception, against §14.2's first rule; code follow-up 9 leaves it to the owner, and every other as-built note in 14.md says so. |
| §14.2 `python.lock.json` | `env_tools.py:115-117` became `:114-117`. | `pythons` is sorted at line 114. |
| §14.7 JSON example | The `chatterbox` document's `no_cuda_context` message is now the torch-environment form, "… is false (note: libcuda.so is mapped; /dev/dxg is open)". | env-parity's rule: the parity clone's imports map `libcuda.so.1` and open `/dev/dxg`, so that environment can't produce the strict message (`envcheck.py:316-320`). |

Cross-section, updated: the folder's §1.5.4 entry (env-control `not_measurable`) is obsolete:
§14.7 keeps §0 rule 3 and §1.5.4 already has the matching as-built note, so §1.5.4 needs nothing.
