# w2-env-zonos3: done

Finished on 2026-12-15 at about 19:15. Earlier runs (2026-12-10, and 2026-12-15 before the PC
restart and the pause) wrote the lock, the setup-engine.sh `uv_project` section, the envcheck
change and the spike script. This run continued from those files.

## Built
- The **`zonos3` environment**, kind `uv_project` (new, errata 1). It is ZONOS3-Mini pinned at
  `77a3bafdeb2eb2b99d1c15d2bf3339b6062bfc74` (`main` on the lock's day), plus its submodule
  `third_party/fusealign-multilingual` at `64d31187…`, which equals the gitlink the pinned tree
  records.
  - Synced with `uv sync --locked --all-packages`, from upstream's own `uv.lock` at that commit.
    The reviewed copy is `setup/envs/zonos3/uv.lock`, with its SHA-256 in `files`.
  - Python 3.12.13, torch 2.9.1, 182 distributions (`sync_set`). It lives at
    `~/.local/share/voxpop/envs/zonos3` (14.7 GB), with the checkout in `src/ZONOS3-Mini`.
  - The standard check passes, including `no_cuda_context`: "torch.cuda.is_initialized() is
    false".
- **`setup/setup-engine.sh`, section "uv projects":**
  - `zonos3 lock` copies upstream's lock and records `sync_set` from uv's dry run;
  - the build refuses a lock that differs from the reviewed copy, moves the checkout into
    `<env>/src/`, then syncs with `CUDA_VISIBLE_DEVICES=""` and `MAX_JOBS=4`;
  - `uv_sync` flags that would loosen the lock are refused.
- **`engine/voxpop_engine/envcheck.py`** (an earlier unit's file, as errata 1 says): `uv_project`
  compares the installed set with `sync_set`. Every checkout must be at its locked commit, and
  every local-path install must come from inside `<env>/src/`.
- **`setup/envs/zonos3/env.lock.json`:**
  - `host_env` (errata 7) names `FLA_TILELANG=0`, `ZONOS3_USE_TRAINING_SONIC_EXPERTS=0`,
    `MAX_JOBS=4`, `CUDA_HOME` and `env.sh`'s fixed settings;
  - `forbid` adds `espeakng-loader`;
  - `reviewed` lists 42 files read at the pinned commit: the install files (pyproject files,
    `uv.lock`, `constraints.txt`, `.gitmodules`, `.python-version`, `tools/setup_asr_env.sh`,
    the ggml CI workflow), `serve.sh`, `env.sh`, `serve-common.sh`, the server's launch, args and
    API code, and the generation registry and speaker-encoder code. It also covers the ggml
    server's launcher and README.
- **`tools/spike/spike_zonos3.py`**, written to `spike_job` and `read_result`'s contract:
  - **`--server-argv`** (stdlib only, no GPU) prints the server's command line.
    - It starts with `/usr/bin/env`, which sets `PATH` with `$CUDA_HOME/bin` first, `MAX_JOBS`
      from `compile_jobs`, and the TileLang, TVM-FFI, FlashInfer, CuTe-DSL and torch-extension
      caches under the job's `cache_dir`.
    - CUDA server: `<env>/bin/python -s -m zonos3_sgl` with `serve.sh`'s flags. The port and
      memory ratio come from the job, the model and text rows from the local snapshot, the
      steering bundle from the checkout, and `--attn fi` becomes `--attention-backend fi`.
    - ggml server: the binary, `backbone-ptq.gguf` (the only non-edit backbone the snapshot
      ships), `zac-keep2`, `zac`, the encoders and `--gpu`, plus `LD_LIBRARY_PATH`.
  - **The client:**
    - polls `/v2/health`, then reads `/v2/capabilities`;
    - clones from r01 (`speaker_audio_base64`, trimmed to 60 s if longer);
    - renders g01, then p01 (pieces joined in order) as float32 PCM at 44.1 kHz, and writes
      24-bit WAVs;
    - writes the result also on failure, with `server_error` for a 5xx or a dropped connection
      and `cuda_fatal` for CUDA messages;
    - exits on SIGTERM;
    - reports `source` `{repo, commit}`, `first_start_s` = `load_s`, `jit_s` null, and
      `vram.preallocated` true for the CUDA server.

## Files
- Owned: `setup/envs/zonos3/env.lock.json`, `setup/envs/zonos3/uv.lock`,
  `tools/spike/spike_zonos3.py`.
- Also edited, as errata 1 says: `setup/setup-engine.sh` (allowed) and
  `engine/voxpop_engine/envcheck.py`. Both were committed by the owner in `da9a21c`; this run
  changed neither.
- `docs/build/spec-errata/w2-env-zonos3.md` (16 items).
- The only working-copy change since `da9a21c` is 4 `reviewed` entries in `env.lock.json`:
  `speaker_cloning.py`, `mect_speaker.py`, `speaker_encoder_registry.json` and
  `zonos3_sgl/tts/llm.py`.

## Tests (2026-12-15, all run, no GPU)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh zonos3`:
  **exit 0**.
  - The `reviewed` edit made the environment stale, so it was rebuilt: fetched by commit, uv.lock
    compared, 182 packages installed in 69 s.
  - Standard check **pass** (7 checks, `no_cuda_context` pass), at `env_lock_sha256` `11c25908…`.
- `... setup-engine.sh zonos3 --check`: **exit 0**. The quick and standard checks pass.
- `... envs/zonos3/bin/python -s /mnt/c/repos/VoxPop/tools/spike/spike_zonos3.py --help`:
  **exit 0**.
- **Extra checks:**
  - `--server-argv` on fake `cuda_server` and `ggml_cuda` jobs gave the expected command lines.
    Every flag was checked against upstream's `args.py` and `main.cpp`, and every path exists.
  - The client was run against a fake stdlib HTTP server (no model, no GPU): `ok` true, g01 and
    p01 (2 pieces) written, `source` recorded.
  - Engine fake tests: `tests/test_envs.py`, `tests/test_setup_scripts.py` and
    `tests/test_env_clone.py` gave **23 passed**.
- **Not tested:** the real ZONOS3 server on the GPU. That is `w2-spike-zonos3-cuda`.

## Decisions
See `docs/build/spec-errata/w2-env-zonos3.md`. The main ones:
- the `uv_project` kind uses upstream's lock as is (errata 1);
- the pin is the lock's day, and `main` was unchanged on 12-10 and 12-15 (2);
- the submodule is a second source, checked against the gitlink (3);
- the sync is `--all-packages`, with no `phonemize` group (4, 5);
- `python -m zonos3_sgl` runs directly, not `serve.sh`, and the preset voices are not loaded (9);
- no `--cwd` is needed (10);
- the speaker encoder resolves offline (14).

This run also deleted the leftover `envs/zonos3.old-20261215-161854Z` (14 GB), VoxPop's own
interrupted-build copy (errata 16).

## Follow-ups
**From the dependencies:**
- **window2-steps → w2-env-zonos3: all done.**
  - `host_env` names `FLA_TILELANG`, `ZONOS3_USE_TRAINING_SONIC_EXPERTS` and `MAX_JOBS=4`.
  - The pinned upstream is recorded: `sources[0]` `{repo, commit}`, which `gpu_window.lock_source`
    reads, and the result's `source`.
  - `--server-argv` builds the command from the job: the port, the memory ratio, `--attn`, the
    caches under `cache_dir`, and `compile_jobs`.
- **window2-steps → every w2-env unit:** the spike contract is done, as listed above.
  - `ram` is left null for the server path: the window measures and rests the server.
- **server-shim → "the `--cwd` option":** not needed (errata 10). It was left unbuilt.
- **env-python:** no follow-ups.

**New:**
- **w2-spike-zonos3-cuda (gpu):**
  - The first start JIT-compiles kernels into `<app home>/cache/zonos3/`, which may take many
    minutes. `ready_timeout_s` must allow for it.
  - The speaker encoder loads on the first clone, on CUDA (`ZONOS3_SPEAKER_EMBEDDER_DEVICE`), so
    g01's `gen_s` includes it.
  - Check that the server exits within 120 s of SIGTERM.
- **w2-build-zonos3-ggml:** build from the same commit, `77a3bafd…`. The checkout is at
  `~/.local/share/voxpop/envs/zonos3/src/ZONOS3-Mini`, but fetch your own copy by commit rather
  than building inside the environment.
- **The setup owner:** a build could warn about, or remove, a stale `envs/<env>.old-*` left by a
  cut-off build (errata 16). Changing only `reviewed` forces a full rebuild (errata 15). That is
  accepted for now.
- **The envcheck owner:** the check JSON shows `"cuda_archs": []` while `cuda_arch` passes
  ("sm_120 is in torch's compiled list"). It looks cosmetic, but worth a look.
- **The SPEC owner:** fold errata 1 (the `uv_project` kind and its lock fields) into §14.1, §14.4
  and §14.5, and errata 9-14 into §17.5.
