# Spec errata: w2-env-chatterbox-v3

All of these were decided by Claude while the owner was away ("make sensible decisions without
asking"). They are for the owner to review.

1. **§17.5 prep 2: resolving `ab55923`.**
   - **How it was resolved:** a blobless fetch of every branch of
     `https://github.com/resemble-ai/chatterbox` into a scratch repository, then:
     - `git rev-parse --disambiguate=ab55923` listed exactly one object;
     - `git rev-parse --verify ab55923^{commit}` gave
       `ab55923c27757c90cfcc407baa57dc25a7d25217`.
   - **The commit:** "Update README (#581)", committed 2026-11-04T10:48:10-08:00. It is
     `origin/master`'s tip, and still was on 2026-12-10.
   - **Decision:** the build never sees the short id. `env.lock.json` `sources[0].commit` holds
     the 40-hex SHA. `setup-engine.sh` refuses anything else: a short id, a branch or a tag
     (`fetch_source`).

2. **§17.5 prep 2: `from_local` with `t3_model="v3"`.** At ab55923, `mtl_tts.py` has
   `ChatterboxMultilingualTTS.from_local(ckpt_dir, device, t3_model=None)`.
   `_resolve_multilingual_t3_model("v3")` gives `t3_mtl23ls_v3.safetensors`. The loader also
   reads `ve.pt`, `s3gen.pt`, `grapheme_mtl_merged_expanded_v1.json` and `conds.pt`, which is
   optional.
   - **Decision:** the spike uses `from_local(<snapshot>, "cuda", t3_model="v3")` and never
     `from_pretrained`.
   - The pinned snapshot (`5bb1f6ee…`) holds every one of those files.
   - Parity's PyPI chatterbox-tts 0.1.7 has no `t3_model` argument. It has the same version
     number as master, but not the same code.

3. **§14.4 `reviewed`: its form.** Each entry's `path` is `<source name>/<path at the pinned
   commit>`. `at` is when the file was read (ISO-8601 UTC). Four files are listed:
   - `pyproject.toml`: the setuptools backend and the dependencies. The commit has no
     `setup.py`, `setup.cfg`, `MANIFEST.in`, shell script or requirements file.
   - `.github/workflows/install_check.yml`: the only install script (`pip install -e .`).
   - `src/chatterbox/__init__.py`: it reads `version("chatterbox-tts")` from the installed
     metadata at import. So the source must be installed (step 5); putting it on a path is not
     enough.
   - `src/chatterbox/mtl_tts.py`: the loader (item 2).

4. **§14.7 `distributions` contradicts §14.5 step 5.**
   - **The problem:** a `no_deps` source is "the only install outside a lock". So "the installed
     set equals the lock's set" can never pass for an environment that has one: chatterbox-tts
     isn't in `requirements.lock.txt`.
   - **Decision:** for a `resolved` environment, each `no_deps` source's distribution joins the
     expected set, with two conditions:
     - its checkout `<env>/src/<name>` has `.git/HEAD` at the locked commit;
     - exactly that distribution's `direct_url.json` points at the checkout.

     Anything else still fails the check.
   - **Where:** `engine/voxpop_engine/envcheck.py` (`source_distribution`).
   - **This edit is outside this unit's file list.** No open unit owns `envcheck.py`, and
     without it the acceptance check ("passes its standard check") can't pass. The change only
     adds to the check, and only for resolved environments with sources. The envcheck, envs,
     clone, backend, nq and hygiene tests still pass.
   - `uv_project` sources (zonos3) need their own rule.

5. **§14.4 and §14.5 steps 1–3: where a source waits.**
   - **The problem:** step 1 fetches the sources and step 2 moves the old environment aside, but
     the checkout belongs inside the new environment (`<app home>/envs/<env>/src/<name>`).
   - **Decision:**
     - step 1 fetches into `<app home>/tmp/src-<env>-<8 hex>/<name>` and verifies it, before
       anything is moved;
     - step 5 moves the checkout into `<env>/src/<name>` and installs it;
     - the staging folder is deleted, also on rollback.
   - **`path` in `sources`:** recorded relative to `<app home>` (`envs/chatterbox-v3/src/chatterbox`),
     so `env_lock_sha256` doesn't depend on the user's home. `setup-engine.sh` refuses any other
     path.
   - **After the `--no-deps` install,** `git clean -fdxq` removes setuptools' `build/` and
     `*.egg-info`, so the checkout stays as fetched (`git status` is empty).
   - **Hooks are off:** `git` runs with `core.hooksPath=/dev/null`.

6. **§14.4 `pin_violations` for a resolved environment: where the expected list comes from.**
   - **The problem:** a lock can't know its unmet requirements before something is installed.
     §14.6's "first clone writes them" has no equivalent here: a rewrite after the build would
     change `env_lock_sha256` and make the stamp stale.
   - **Decision:** for an environment with `overrides.txt` or sources, `setup-engine.sh <env>
     lock` does this:
     - it installs the new lock and the sources into a scratch environment
       (`<app home>/tmp/lock-<env>-<8 hex>/`, deleted afterwards);
     - it computes the unmet requirements with `env_tools.clone_freeze_and_violations` and
       writes them to `pin-violations.json`;
     - it records them in `env.lock.json`: `pin_violations`, and `files["pin-violations.json"]`.

     A build computes the same list after step 5 and rolls back if it differs.
   - **Cost:** about 1 minute with a warm uv cache.
   - Environments with neither overrides nor sources behave exactly as before.

7. **§14.1 rule 5 and §14.4: "handled by an override line" doesn't apply here.**
   - **The problem:** the source is installed `--no-deps`, so its own metadata never enters the
     resolution. Its pins therefore need no override line: `torch==2.6.0`, `torchaudio==2.6.0`,
     `numpy<2.0.0` and `gradio==6.8.0`.
   - **Decision:**
     - `requirements.in` lists the source's direct dependencies (minus gradio), each at
       parity's version, with a reason on each line.
     - `overrides.txt` holds every transitive dependency the resolution installs at parity's
       version, 88 lines, each naming what needs it.
     - The four unmet requirements of the source are recorded as pin violations. gradio is
       among them: rule 5 leaves it out.
   - **Result:** the locked set of 104 is a subset of parity's `pip-freeze.txt` at identical
     versions. What's left out:
     - chatterbox-tts, installed from the source instead;
     - gradio, gradio-client and their UI dependencies: fastapi, starlette, uvicorn, pandas,
       pydantic and others;
     - torchvision;
     - parity's leftover CUDA 12 wheels.
   - **torchaudio** is parity's 2.11.0+cu130. §14.1 names only the torch build.

8. **A uv override replaces extras too.**
   - **The problem:** an override line `cuda-toolkit==13.0.2` replaced torch's
     `cuda-toolkit[cudart,cufft,cufile,cupti,curand,cusolver,cusparse,nvjitlink,nvrtc,nvtx]==13.0.2`.
     That dropped nine CUDA runtime wheels (`nvidia-cuda-runtime`, `nvidia-cufft` and others)
     from the lock.
   - **Decision:** the override line repeats torch's extras.
   - **For any environment that uses overrides:** check the locked set against the source of the
     pins.

9. **§14.4 `index_strategy`.**
   - **Decision:** `indexes` = PyPI and `https://download.pytorch.org/whl/cu130`, with
     `unsafe-best-match`, as `qwen3tts` has.
   - **Why not `first-index`:** it was tried and fails. uv takes the cu130 index (an extra index
     has priority) as the only source of any package it mirrors, and that index has no
     `tqdm==4.68.3`.
   - **Why this is safe:** every package is pinned with `==` (in `requirements.in` or
     `overrides.txt`) and hashed.

10. **The Perth dependency.**
    - At ab55923, `pyproject.toml` asks for
      `resemble-perth @ git+https://github.com/resemble-ai/Perth.git@master`. That is a branch,
      which §14.4 refuses for sources.
    - **Decision:** parity's PyPI `resemble-perth==1.0.1`, under rule 5.
    - `env_tools`' violation checker counts a URL requirement as met by any installed version.
      So this one is not in `pin-violations.json`; it is noted in `requirements.in`.

11. **§14.7 `watermarker`: extended to `chatterbox-v3`.** The table lists it for `chatterbox`
    only. V3's `__init__` builds the same `perth.PerthImplicitWatermarker()`, and without this
    check a `None` watermarker would only fail at load time, inside the GPU window. This is a
    one-line change in `envcheck.py`, part of the deviation in item 4.

12. **`forbid` and `host_env`.**
    - `forbid` adds `gradio` and `gradio-client` to `ctranslate2` and `faster-whisper`, to
      enforce rule 5.
    - `host_env` is parity's three values: `KMP_DUPLICATE_LIB_OK=TRUE`,
      `PYTORCH_NVML_BASED_CUDA_CHECK=1` and `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`.
      §14.8 lists `KMP_DUPLICATE_LIB_OK` for `chatterbox` only. It is kept here so V3's process
      differs from parity's by the model and code only, as rule 5 intends.

13. **The spike script's own choices** (§17.5 prep 4; the contract is in window2-steps' done file):
    - **Seeds:** each piece of a line is seeded with that line's seed, with `torch.manual_seed`
      just before `generate`, as parity's S2 does.
    - **Joining:** pieces are joined with no gap.
    - **Output:** the WAV is 32-bit float at `model.sr` (24 kHz).
    - **The reference:** conditionals are prepared once from it, with the job's `exaggeration`.
    - **VRAM:** `context_mb` is the device-wide delta across the load (nvidia-smi, which reads
      NVML and opens no CUDA context) minus `torch.cuda.memory_reserved()`. It is `null` if
      nvidia-smi can't be read.
    - **Refused, never dropped:** an unknown parameter or override fails the attempt with
      `error.kind` `other`.
    - **SIGTERM:** it keeps its default action.
    - **Extra result fields:** `settings`, `versions`, `times.conditionals_s` and
      `vram.device_*`.
