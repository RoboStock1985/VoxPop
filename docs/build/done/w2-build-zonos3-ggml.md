# w2-build-zonos3-ggml: done (verdict: blocked, D14)

Finished on 2026-12-15 at about 19:45. The acceptance criterion is met by **the documented blocker**.
The machine has no CUDA 12.8 build toolchain, and VoxPop never installs one. The build command is
complete, and it was tested end to end with a fake toolchain. Once the owner installs the packages
below, the same command builds and records the binary's SHA-256.

## The blocker (in `setup/envs/zonos3/ggml-build.json`)
- **Missing:**
  - `nvcc` 12.8 (`/usr/local/cuda-12.8/bin/nvcc`);
  - the 12.8 runtime headers (`cuda_runtime.h`, `libcudart.so`);
  - CMake;
  - cargo, because upstream's CMake builds the zyphra-textnorm Rust library;
  - a g++ that nvcc 12.8 accepts. Its `host_config.h` refuses GCC > 14, and only GCC 15.2 is
    installed.
- **Owner's fix** (a system change; one line, in WSL):
  `sudo apt install cuda-nvcc-12-8 cuda-cudart-dev-12-8 cmake cargo gcc-14 g++-14`, then
  `setup/setup-engine.sh zonos3 build-ggml`. All six packages are candidates in this machine's apt
  sources.
- **`tools/gpu_window.ggml_problems` reads the record:** "ZONOS3's ggml-CUDA build is blocked:
  missing nvcc 12.8 … (D14)". So `spike_zonos3_ggml` is blocked without any GPU work.

## Built
- **`setup-engine.sh zonos3 build-ggml [--force]`**, a new section, "ZONOS3's ggml-CUDA server":
  1. **Up to date?** If the record is a build of the pinned commit and the binary still matches
     its SHA-256, it says so and stops.
  2. **Toolchain check**, with no GPU:
     - nvcc of `host_env` `CUDA_HOME`'s version, the cudart and cuBLAS headers and libraries,
       CMake >= 3.18, cargo, git and make;
     - a host compiler, found by compiling a probe kernel with nvcc using `g++`, then `g++-14`,
       `-13`, `-12`.
     - Anything missing is recorded as the blocker, and the command exits 0.
  3. **Review check:** it refuses to build unless `ggml-build.json` `reviewed_commit` is the
     pinned commit (PLAN §2 rule 8).
  4. **Sources:** it fetches ZONOS3-Mini by its 40-hex commit, then `servers/ggml/ggml` and
     `third_party/zyphra-textnorm` by the pinned tree's gitlinks, from its `.gitmodules` URLs.
     It also checks cargo against textnorm's `rust-version`.
  5. **Build:** it moves the old build aside, then builds in place at
     `<app home>/envs/zonos3/ggml/src/ZONOS3-Mini/servers/ggml/build/zonos3-server`:
     - `-DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=120`, static ggml, target `zonos3-server`;
     - make, cargo and `MAX_JOBS` are all held to 4 jobs;
     - `CUDA_VISIBLE_DEVICES=""`, and cargo's registry under `<app home>/cache/zonos3-ggml/`.
  6. **Checks, without running the binary:** `ldd` with `LD_LIBRARY_PATH=$CUDA_HOME/lib64` (as
     the spike sets it), and `cuobjdump`, which must show `sm_120*` code.
  7. **Record:** it writes the SHA-256, commit, submodules, toolchain, CMake arguments, cubins,
     libraries and log. A failure restores the old build and exits 1. It records the failure as
     the blocker unless a current build is still in place.
- **`cmd_build_uv` now carries `<env>/ggml` over a `zonos3` environment rebuild.** Without that,
  every rebuild would delete the ggml build.
- **`start_log` now sets `SETUP_LOG`**, so the record can point at its log.

## Files
- Owned: `setup/envs/zonos3/ggml-build.json`. It holds the blocker record, plus the review list:
  13 entries read at `77a3bafd…`, including ggml's and textnorm's build files at their gitlinks.
- Edited (allowed): `setup/setup-engine.sh` (+284 lines, 3 changed).
- `docs/build/spec-errata/w2-build-zonos3-ggml.md` (8 items).

## Tests (2026-12-15, no GPU)
- **`MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/setup/setup-engine.sh zonos3 build-ggml`:**
  **exit 0**. It printed "BLOCKED (D14): …" and the fix, and wrote the record.
- `bash -n setup/setup-engine.sh`: OK. shellcheck isn't installed.
- **The build path, with a fake toolchain.** This used a scratch copy of the script and lock
  (`CUDA_HOME` pointed at a fake `cuda-12.8`), and fake `nvcc`, `cuobjdump`, `cmake`, `cargo` and
  `g++-14`. The fake nvcc refuses GCC 15, as the real one does. The sources were real fetches from
  GitHub, into the scratch app home. Four scenarios, all as expected:
  1. **Fresh build:** exit 0.
     - It fetched the project and both submodules and verified their gitlinks.
     - The host compiler probe skipped g++ 15 and chose g++-14.
     - The build ran with `CUDA_VISIBLE_DEVICES=` and 4 jobs for make, cargo and `MAX_JOBS`.
     - The record has the SHA-256, `submodules`, `cubin` `sm_120a` and the libraries.
  2. **Rerun:** "built and matches its SHA-256", exit 0, no fetch.
  3. **`--force` with a failing build:** the old build was restored, and the record was kept
     because it is still current. Exit 1.
  4. **Tampered binary, then a failing build:** the old tree was restored, and the record became
     the blocker "the build of 77a3bafd… failed while building zonos3-server (log: …)", with
     `reviewed` kept. Exit 1.

  The scratch tree was deleted afterwards.
- **Engine fake tests:** `engine/py.sh -m pytest -q tests/test_setup_scripts.py tests/test_envs.py
  tests/test_env_clone.py tests/test_gpu_window_w2.py` gave **35 passed**.
- **Not tested:** the real CMake, nvcc and cargo build. It needs the owner's install. It compiles
  only, so it is safe while the card is busy. Expect tens of minutes at 4 jobs.

## Decisions
See `docs/build/spec-errata/w2-build-zonos3-ggml.md`. The main ones:
- **(1)** A missing 12.8 toolchain is a blocker. The build doesn't fall back to CUDA 13.3 or to a
  private user-space toolchain.
- **(2)** Rust/cargo is part of the toolchain, with its jobs and cache confined.
- **(3)** Architecture 120 becomes `sm_120a`, which ggml rewrites itself; the build checks it with
  cuobjdump.
- **(4)** The submodules are pinned by the tree's gitlinks and recorded in `ggml-build.json`, not
  in `env.lock.json`.
- **(5)** The binary lives under `envs/zonos3/ggml/` and survives environment rebuilds.
- **(7)** A blocker exits 0; a failure exits 1.
- **(8)** The review list lives in `ggml-build.json`.

## Follow-ups
**From the dependencies:**
- **w2-env-zonos3 → this unit: "build from the same commit `77a3bafd…`; fetch your own copy by
  commit rather than building inside the environment": done.** The build fetches its own
  checkout by commit into `envs/zonos3/ggml/src/`, separate from the environment's checkout.
- **machine-baseline → this unit: "build with nvcc 13.3; if 12.8 is really required, ask the
  owner to install `cuda-nvcc-12-8`".** Decided that 12.8 is required (SPEC §17.5, D14). The ask
  is the record's `owner_fix`, and is listed below for the owner. Nothing was built with 13.3.
- **window2-steps → this unit: the record's shape** `{"schema": 1, "binary", "sha256", "commit",
  "blocker"}`, with `blocker.symptom`: **done**, and `ggml_problems` reads it.
- **env-python:** no follow-ups.

**New:**
- **The owner:**
  - Run `sudo apt install cuda-nvcc-12-8 cuda-cudart-dev-12-8 cmake cargo gcc-14 g++-14` in WSL,
    then `setup/setup-engine.sh zonos3 build-ggml`.
  - Or decide to allow CUDA 13.3 instead. That changes SPEC §17.5's pin and the spike's
    `LD_LIBRARY_PATH`.
  - Until then, `spike_zonos3_ggml` is blocked. If the CUDA server works in window 2, §17.5 makes
    the ggml spike `not_run` and moves it to M4.
- **w2-spike-zonos3-cuda (gpu):** `host_env` `CUDA_HOME` is `/usr/local/cuda-12.8`, which has no
  nvcc. The CUDA server's first start JIT-compiles kernels (FlashInfer, TileLang/CuTe), which
  likely need `$CUDA_HOME/bin/nvcc`. Check this before the window: the same `cuda-nvcc-12-8`
  install would fix both paths.
- **w2-spike-zonos3-ggml (gpu):** after a real build, run `setup-engine.sh zonos3 build-ggml`
  again first. It should say "up to date". Upstream marks its six CUDA ggml patches "UNVERIFIED
  (no CUDA build)", so a numerical oddity on the ggml path may come from them.
- **The w2-env-zonos3 owner (optional):** the ggml and textnorm submodules could become
  `build_only` sources in `env.lock.json`. That makes the environment stale once.
- **The SPEC owner:** fold errata 1–8 into §17.5 prep 3 and §14.1: Rust, the record's fields,
  where the binary lives, and `sm_120a`. Also correct PLAN §5.4's "12.8 … already at `/usr/local`"
  (`machine-baseline` already noted this).

## Update, 2026-12-15 21:06: built (decided by Claude, owner to review)
- The owner installed the toolchain. CUDA 12.8's nvcc then failed on this machine's glibc 2.43:
  `crt/math_functions.h` clashes on `cospi`, `sinpi` and `rsqrt`, with both g++-14 and g++-15.
- **The server is built with the installed CUDA 13.3:**
  - `ggml-build.json` has a new `build_cuda_home: /usr/local/cuda-13.3`, which
    `setup-engine.sh build-ggml` reads before the lock's `host_env` `CUDA_HOME`. `ggml_write`
    keeps it.
  - No system settings changed.
- **Result:**
  - binary `~/.local/share/voxpop/envs/zonos3/ggml/src/ZONOS3-Mini/servers/ggml/build/zonos3-server`;
  - SHA-256 `3c19622b…bcc73`;
  - cubin `sm_120a`;
  - it links `libcudart.so.13` and `libcublas.so.13` from `/usr/local/cuda-13.3/lib64`.
- **Tests:** `test_setup_scripts.py` 3 passed; `test_gpu_window.py` and `test_gpu_window_w2.py` 48
  passed.

## Follow-ups (for `w2-spike-zonos3-ggml`)
- `tools/spike/spike_zonos3.py` `ggml_server_argv` sets `LD_LIBRARY_PATH` from the lock's
  `CUDA_HOME` (12.8). Use the record's `toolchain.cuda_home` (13.3) instead. The `.so.13` libraries
  are also found through `/etc/ld.so.conf.d`, but say so explicitly.
