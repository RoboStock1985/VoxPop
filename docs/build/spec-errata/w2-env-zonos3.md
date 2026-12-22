# w2-env-zonos3: spec errata and decisions

1. **§14.1 / §14.4 / §14.5, the `uv_project` kind was not defined anywhere.** Decided and built in
   `setup/setup-engine.sh` (section "uv projects"):
   - `setup-engine.sh zonos3 lock` fetches the pinned sources, copies upstream's own `uv.lock` at
     that commit to `setup/envs/zonos3/uv.lock` (the reviewed copy, its SHA-256 in `files`), and
     records `sync_set` ({name: version} of everything the locked sync installs here) from
     `uv sync --locked --dry-run --output-format json` into an empty venv. It never runs
     `uv lock`: upstream's lock is used as is.
   - `setup-engine.sh zonos3` (build) refuses a checkout whose `uv.lock` differs from the reviewed
     copy by a byte, moves the checkout to `<env>/src/ZONOS3-Mini` first (the workspace members
     install editable and record where they are), then runs `uv sync --locked <uv_sync>` in it
     with `UV_PROJECT_ENVIRONMENT=<env>`, `CUDA_VISIBLE_DEVICES=""` and `MAX_JOBS=4`. The venv
     `home` is pinned to the exact 3.12.13 interpreter (uv writes its minor-version link).
   - `uv_sync` may hold plain flags and values only; flags that would loosen the lock
     (`--frozen`, `--upgrade`, `--python`, ...) are refused.
   - The standard check (`voxpop_engine.envcheck`) compares the installed set with `sync_set`,
     checks every source checkout is at its locked commit and that every local-path install comes
     from inside `<env>/src/`. That is a small edit to `engine/voxpop_engine/envcheck.py`, a file of
     an earlier unit (same precedent as w2-env-qwen3tts editing `env_tools.py`).
2. **§17.5 prep 3, "the default branch's commit on the day the environment is built".** The lock was
   written on 2026-12-10 (a first build was cut off mid-download that day) and the environment was
   built on 2026-12-15. `git ls-remote` showed `main` at `77a3bafdeb2eb2b99d1c15d2bf3339b6062bfc74`
   on both days, so the pin satisfies either reading. Decided: the pin is the lock's day; a later
   re-pin is `setup-engine.sh zonos3 lock`, after re-reading what changed into `reviewed`.
3. **Submodule.** The pinned tree has one submodule the sync installs as a workspace path
   dependency: `third_party/fusealign-multilingual` (distribution `fusealign-hub`). Decided: it is a
   second `sources` entry, fetched by its own 40-hex commit into the checkout; the build refuses it
   unless the commit equals the gitlink the pinned tree records there. `git submodule update` is
   not used (it would follow `.gitmodules`' URL and branch).
4. **The sync selection.** `uv_sync: ["--all-packages"]`, upstream README's install line for
   "Linux with an NVIDIA GPU" (`uv sync --locked --all-packages`). That also installs the root's
   default `dev` group (pytest, ruff, pre-commit, matplotlib) and the `zonos3-mlx` member (its MLX
   dependencies are darwin-only, so it is inert here). Accepted: upstream's documented install,
   unchanged. 182 distributions.
5. **The `phonemize` group is left out; `espeakng-loader` is forbidden.** `serve.sh` runs with
   `--group phonemize`, which adds espeak-ng (GPL-3.0, opt-in upstream) for `POST /v2/phonemize`
   only. The spike never calls it. Decided: not installed, and `forbid` names it beside
   ctranslate2 and faster-whisper (§14.1 rule 2), so the check catches it if it creeps in.
6. **Python.** Upstream's `.python-version` says 3.12; the environment uses VoxPop's 3.12.13
   interpreter (`python` in the lock). torch is upstream's pin, 2.9.1 (+cu128 wheels from PyPI).
7. **`host_env` (§14.8; server-shim's "anything a server needs").** `env.sh`'s fixed settings:
   `CUDA_HOME=/usr/local/cuda-12.8`, `OMP_NUM_THREADS=1`, `QUACK_COMPILE_WORKERS=1`, the
   `ZONOS3_USE_TRAINING_*` exact-mode settings, and `FLA_TILELANG=0`,
   `ZONOS3_USE_TRAINING_SONIC_EXPERTS=0` from the start (PLAN §7: `env.sh`'s Hopper test reads
   compute capability >= 9 as Hopper, wrong for sm_120). Plus `MAX_JOBS=4`,
   `ZONOS3_SPEAKER_EMBEDDER_DEVICE=cuda` (what `serve.sh` sets when a steering bundle is served), and
   parity's `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` and
   `PYTORCH_NVML_BASED_CUDA_CHECK=1`. `PYTHONUNBUFFERED` and `PYTHONDONTWRITEBYTECODE` already come
   from `hostenv`.
8. **Settings that depend on the job.** `env.sh` also puts `$CUDA_HOME/bin` first on `PATH` and the
   TileLang cache inside the checkout. These depend on the job (`cache_dir`), so the spike's
   `--server-argv` sets them with `/usr/bin/env NAME=value ...` at the head of the server's command
   line: `PATH`, `MAX_JOBS` (the job's `compile_jobs`), and the TileLang, TVM-FFI, FlashInfer,
   CuTe-DSL and torch-extension caches under `<app home>/cache/zonos3/`. The ggml server also gets
   `LD_LIBRARY_PATH=$CUDA_HOME/lib64`.
9. **How the CUDA server is started.** Not `serve.sh` (it runs `uv run`, which may re-sync, and
   downloads from `hf://`). Decided: `<env>/bin/python -s -m zonos3_sgl` with `serve.sh`'s flags,
   except the host, port and memory ratio come from the job, `--model-path` and `--phoneme-rows`
   are the local snapshot's `lm/zonos3_mini` (offline), the steering bundle is the checkout's
   (absolute path), and the preset voices (`--tts-default-voices-dir`) are not loaded: they stay
   evaluation-only until upstream's consent question (#9) is answered; the spike clones r01.
10. **The shim's `--cwd` (server-shim's open question).** Not needed: every path on the command line
    is absolute, and the server code read resolves nothing against the cwd (`serve.sh`'s
    `cd "$repo_root"` only serves its own relative defaults). The private `HOME` is fine.
11. **§17.5 records, `first_start_s` vs `jit_s`.** From outside the server, the JIT compile can't be
    told apart from the load. Decided: the client reports `first_start_s` = `load_s` = the server's
    start to its first healthy `GET /v2/health`, and `jit_s` null, with a note; the second start
    (warm caches) shows the load alone. The CUDA server's VRAM is flagged pre-allocated
    (`--memory-ratio` reserves the KV cache at start).
12. **The reference clip.** `generation.json` caps a reference at 60 s
    (`audio_max_seconds.reference`). A longer r01 is trimmed to its first 60 s by the client, with
    a note.
13. **ggml backbone choice.** "The highest-precision GGUF that Zyphra's snapshot ships": the
    client takes `backbone-<quant>.gguf` in the order f32, f16, bf16, q8_0, ptq, qat, leaving out
    the speech-edit `-edit` variant, and passes the default decoder (`zac-keep2.gguf`, then
    `zac.gguf`) and the encoders when present, as upstream's `start-zonos3.sh` does.
14. **The speaker encoder is fetched from `hf://` at the first clone.** The checkpoint's
    `speaker_embedding_codec` is `ownmect_s2`. `zonos3/registries/speaker_encoder_registry.json`
    gives its checkpoint as `hf://Zyphra/ZONOS3-Mini/speaker_encoders/ownmect_s2/ckpt_0037.pth`,
    which `zonos3.utils.release.resolve_file` passes to `hf_hub_download` at revision `main`.
    Checked on 2026-12-15:
    - the local snapshot holds that file;
    - `refs/main` in `<models>/hf/hub/models--Zyphra--ZONOS3-Mini` names the locked revision
      `2921b88...`;
    - `hostenv.build` gives every server `HF_HUB_CACHE=<models>/hf/hub` and `HF_HUB_OFFLINE=1`.

    So that `hf://` location, and any other in the release, resolves offline from the locked
    snapshot. Decided: no registry override (`ZONOS3_SPEAKER_ENCODER_REGISTRY`) and no change to
    the spike. The files read for this are in `reviewed` (2026-12-15 entries).
15. **Changing `reviewed` makes the environment stale.** The stamp records `env_lock_sha256`, so
    the next `setup-engine.sh zonos3` rebuilds the environment. Accepted: it is the rule for every
    environment. A rebuild from uv's warm cache takes about 2 minutes (182 distributions installed
    in 69 s on 2026-12-15).
16. **A build cut off by the PC restart left `envs/zonos3.old-20261215-161854Z`** (14 GB, a good
    build from 16:11). The later build at 16:37 moved aside only the partial environment and
    deleted that one. The 16:11 copy was VoxPop's own build output, so this run deleted it before
    rebuilding. *For the setup owner:* a build that starts while an `.old-*` copy exists could
    warn about it, or remove it.
