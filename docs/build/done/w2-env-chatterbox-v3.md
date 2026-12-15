# Done: w2-env-chatterbox-v3

This unit prepares `chatterbox-v3` for window 2 (SPEC §17.5 prep, §14.1 rules 4–5, §14.4, §14.5):
the environment is built and checked, and its spike script is written. Nothing used the GPU,
loaded a model, touched the real lease or called a paid API.

## What was built
- **The pin.** `ab55923` is `ab55923c27757c90cfcc407baa57dc25a7d25217`.
  - It is the only object with that prefix, and it is `origin/master`'s tip: "Update README
    (#581)", 2026-11-04T10:48:10-08:00.
  - It is recorded in `env.lock.json` `sources`.
  - At this commit, `mtl_tts.py`'s `from_local(ckpt_dir, device, t3_model=…)` accepts `"v3"`.
    So the spike uses `from_local`, never `from_pretrained`.
- **`reviewed`.** These files were read at the pin:
  - `pyproject.toml`, which has the setuptools backend. There is no `setup.py`, `setup.cfg`,
    `MANIFEST.in` or shell script.
  - `.github/workflows/install_check.yml`;
  - `src/chatterbox/__init__.py`, which reads its version from the installed metadata;
  - `src/chatterbox/mtl_tts.py`.
- **The environment.** It is `resolved` and has one source, built at
  `~/.local/share/voxpop/envs/chatterbox-v3` (5.4 GB).
  - **The lock:** 104 hashed distributions from PyPI and the PyTorch cu130 index
    (`unsafe-best-match`). Every one is a member of parity's `pip-freeze.txt` at the identical
    version, including torch 2.12.1+cu130, torchaudio 2.11.0+cu130, numpy 2.4.4 and
    transformers 5.2.0.
  - **Left out (rule 5):** gradio and its UI dependencies, torchvision, and parity's CUDA 12
    leftovers.
  - **The source:** chatterbox is installed from its checkout `envs/chatterbox-v3/src/chatterbox`
    with `--no-deps --no-build-isolation --no-index`. The checkout is at the pin and clean.
  - **Pin violations:** 4, all the source's own pyproject pins: `numpy<2.0.0`, `torch==2.6.0`,
    `torchaudio==2.6.0`, and `gradio==6.8.0`, which isn't installed.
  - `env_lock_sha256` is `71e4ebd30eb0110f511a0d196e4b6db8f2e50949c4ff7c12f06de1a0fce5fa3a`.
    Re-running `lock` reproduces it byte for byte.
- **`setup/setup-engine.sh` gained sources and pin violations** (SPEC §14.4, §14.5 steps 1 and
  5):
  - `sources_list` and `fetch_source`: `git init`, `fetch --depth 1 <40-hex>`, detached
    checkout, then `rev-parse HEAD` must equal the commit. A branch, tag or short id is refused,
    and hooks are off.
  - `stage_sources` (build step 1, before anything is moved): it refuses an empty `reviewed`
    and any `path` other than `envs/<env>/src/<name>`.
  - `install_sources` (step 5): the `--no-deps` install, then `git clean` of the build's files.
  - `probe_pin_violations`: `lock` installs the new lock and the sources in a scratch
    environment and writes `pin-violations.json`. `lock_pin_violations` records it in
    `env.lock.json` (`pin_violations` and `files`).
  - The build compares the pin violations it finds with the locked list and rolls back if they
    differ.
  - Only environments with `overrides.txt` or sources are affected. The others build as before.
- **`tools/spike/spike_chatterbox_v3.py`.** It follows window2-steps' contract:
  - it reads `--job` and writes `--result` (schema 1), atomically, also after a failure;
  - it loads `from_local(<snapshot>, "cuda", t3_model="v3")` offline;
  - it clones from r01 once;
  - it renders g01, then p01 piece by piece, seeding each piece and joining the pieces in
    order;
  - it applies the overrides `tf32` and `watermarker_device` (attempt 2), and refuses unknown
    params or overrides;
  - it reports `cuda`, `times`, `lines`, `vram` (`max_memory_reserved` plus the context, from
    nvidia-smi readings), `ram` (`VmHWM`, and `VmRSS` after `rest_s`), `source`, `model_rev`,
    `settings` and `versions`;
  - `error.kind` is `cuda_fatal`, `load`, `generate` or `other`;
  - SIGTERM keeps its default action;
  - `--help` imports only the standard library.

## Files
- **This unit's:**
  - `setup/envs/chatterbox-v3/requirements.in`
  - `setup/envs/chatterbox-v3/overrides.txt`
  - `setup/envs/chatterbox-v3/requirements.lock.txt`
  - `setup/envs/chatterbox-v3/env.lock.json`
  - `setup/envs/chatterbox-v3/pin-violations.json`
  - `tools/spike/spike_chatterbox_v3.py`
- **Edited, as allowed:** `setup/setup-engine.sh`.
- **Edited outside the file list (a deviation; errata 4 and 11):**
  `engine/voxpop_engine/envcheck.py`.
  - `check_distributions` now admits a resolved environment's `no_deps` source distribution
    (`source_distribution`). The checkout must be at the locked commit, and the distribution's
    `direct_url.json` must point at it.
  - The `watermarker` check also runs for `chatterbox-v3`.
  - Without this, §14.7's distributions check can never pass for an environment with a
    `no_deps` source. No open unit owns the file.
- `docs/build/spec-errata/w2-env-chatterbox-v3.md`: 13 items.

## Tests (2026-12-10; all rc 0, run in this order)
1. `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh chatterbox-v3 lock`
   - It compiled the lock, probed it (fetch, sync, source install; about 1 min) and found 4 pin
     violations.
   - The `env.lock.json` SHA was unchanged on the re-run.
2. `… setup-engine.sh chatterbox-v3`
   - First run: it built the environment. The pin violations matched and the standard check
     passed. The stamp was written.
   - Final run: "up to date".
3. `… setup-engine.sh chatterbox-v3 --check`: quick and standard both pass. The checks are
   stamp, python, distributions (105 = 104 locked + the source), sys_path, imports (10
   modules), no_cuda_context, cuda_arch `sm_120` and watermarker.
   - `no_cuda_context` passes with the known parity note: libcuda.so is mapped and /dev/dxg is
     open, but `torch.cuda.is_initialized()` is false.
4. `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /home/david/.local/share/voxpop/envs/chatterbox-v3/bin/python -s /mnt/c/repos/VoxPop/tools/spike/spike_chatterbox_v3.py --help`:
   the usage text prints.

Also run:
- `setup-engine.sh chatterbox-v3 --full-check`: rc 0.
- `envcheck --env chatterbox-v3 --mode full` directly: pass. It covered 34,223 RECORD hashes
  and the interpreter manifest. This is what the w2 preflight runs.
- `engine/py.sh -m pytest -q tests/test_envs.py tests/test_env_clone.py tests/test_backend_chatterbox.py tests/test_nq.py tests/test_hygiene.py`:
  all pass (29 s). They cover the `envcheck.py` change.
- The spike script's error paths, without a GPU (a bad snapshot, an unknown override, an unknown
  param): each wrote a schema-1 result with `ok: false` and the right `error.kind`, and exited 1.
- The pinned snapshot holds every file `from_local` reads for V3 (stat only).
- The full engine suite was not run (about 25 min). This unit changed no engine code beyond the
  `envcheck.py` addition.

## Acceptance: met
`chatterbox-v3` builds from its hashed lock and pinned source and passes its standard check
with no CUDA context. Its spike script's `--help` runs.

## Decisions
All 13 are in `docs/build/spec-errata/w2-env-chatterbox-v3.md`. The main ones:
- `no_deps` sources join the distributions check (the deviation above).
- Sources are staged in `<app home>/tmp/` until step 5.
- `lock` probes the new lock to record the pin violations.
- `requirements.in` has the source's direct dependencies at parity's versions, and
  `overrides.txt` has the transitive ones.
- The `cuda-toolkit` override keeps torch's extras.
- The index strategy is `unsafe-best-match`, because `first-index` fails (`tqdm==4.68.3`).
- Perth is parity's PyPI 1.0.1.
- `forbid` includes gradio, and `host_env` copies parity's.

## Follow-ups from dependencies
- **window2-steps → w2-env-chatterbox-v3:**
  - **Done:** the spike script, to the `spike_job`/`read_result` contract (`--job`/`--result`,
    `out_wav` per line with the pieces joined, cuda/times/lines/vram/ram, `cuda_fatal`, exit on
    SIGTERM, `rest_s` before `VmRSS`).
  - **Done for `chatterbox-v3`:** "the envcheck owner: `envcheck --env <spike env> --mode full`
    must work". It passes.
- **env-parity:** nothing was addressed to this unit. Its note that `.sh` files stay LF is
  respected: every file this unit wrote has LF line ends.
- **env-clone-tools, env-python:** nothing was addressed to this unit.

## Follow-ups
- **w2-spike-chatterbox-v3 (GPU):** this script's first real run. Check these:
  - whether nvidia-smi is on the shim's PATH (`/usr/lib/wsl/lib/nvidia-smi` is the fallback);
    `context_mb` is null without it;
  - V3's `generate` caps T3 at 1,000 speech tokens (about 40 s). That is enough for the
    350-character pieces.
- **w2-env-zonos3:**
  - `stage_sources` and `fetch_source` in `setup-engine.sh` are generic (any `install`) and can
    be reused for its `project` source.
  - `install_sources` handles only `no_deps`.
  - The `envcheck` sources rule covers resolved environments only. `uv_project` needs its own.
- **The env_tools owner:** consider moving `lock_pin_violations`' JSON update into
  `env_tools.py lock-write`. This unit could not edit that file; `lock-write`'s
  `DEFAULTS.get(env) or <existing doc>` fallback, added by another unit, is what lets
  `chatterbox-v3` keep its fixed fields in `env.lock.json`.
- **The SPEC owner:**
  - fold errata 4–7 into §14.4, §14.5 and §14.7: the sources rule in `distributions`, the
    staging, the pin-violations probe, and "the torch pin of a `no_deps` source is a recorded
    pin violation, not an override";
  - fold erratum 8 (uv overrides replace extras) into §14.4.
- **The owner:** review and commit the files above. Reviewing the `envcheck.py` deviation is
  part of that.
