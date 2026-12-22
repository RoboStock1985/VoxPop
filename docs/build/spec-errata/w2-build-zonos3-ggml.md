# w2-build-zonos3-ggml: spec errata and decisions

1. **§17.5 prep 3 versus this machine: there is no CUDA 12.8 build toolchain.** Checked on
   2026-12-15 in WSL (Ubuntu 26.04):
   - `/usr/local/cuda-12.8` has `libcublas-dev-12-8` and the 12.8 runtime `.so.12` files, but no
     `bin/nvcc`, no `include/cuda_runtime.h` and no `lib64/libcudart.so`. That means
     `cuda-nvcc-12-8` and `cuda-cudart-dev-12-8` are not installed, as `machine-baseline` found;
   - there is no `cmake` and no `cargo`/`rustc`;
   - only GCC 15.2 is installed. CUDA 12.8's nvcc refuses any GCC newer than 14: its
     `crt/host_config.h` has `#if __GNUC__ > 14 ... #error unsupported GNU version`. This was read
     from `cuda-crt-12-8` 12.8.93, fetched with `apt-get download` into VoxPop's tmp, extracted
     there, and deleted. Nothing was installed.

   **Decided:** this is D14's documented blocker. `setup-engine.sh zonos3 build-ggml` records it
   in `ggml-build.json` with each missing piece and the owner's one-line fix:
   `sudo apt install cuda-nvcc-12-8 cuda-cudart-dev-12-8 cmake cargo gcc-14 g++-14`. All six are
   candidates in this machine's apt sources, and `cuda-nvcc-12-8` pulls in `cuda-cudart-dev-12-8`,
   `cuda-crt-12-8` and `cuda-cccl-12-8` anyway. Once they are installed, the same command builds.

   **Not done**, so the owner can choose:
   - **Building with CUDA 13.3**, as `machine-baseline` suggested. It breaks SPEC's 12.8 pin.
     The spike also sets `LD_LIBRARY_PATH=$CUDA_HOME/lib64`, which points at 12.8's libraries.
   - **A private user-space toolchain**: debs extracted under the app home, CMake from PyPI, Rust
     from rustup. That stacks three substitutions on a path SPEC pins, for a spike that §17.5
     already lets move to M4.
2. **The build needs Rust, which SPEC doesn't mention.** Upstream's `servers/ggml/CMakeLists.txt`
   builds the `third_party/zyphra-textnorm` static library with
   `find_program(CARGO cargo ... REQUIRED)`, and `cargo rustc --release --locked`. Its workspace
   asks for `rust-version = "1.88"`; Ubuntu's `cargo` is 1.93.1.

   **Decided:**
   - cargo is part of the toolchain check;
   - after fetching, the build compares cargo's version with the crate's `rust-version`, and an
     older cargo is also a recorded blocker;
   - cargo's registry download goes to `<app home>/cache/zonos3-ggml/cargo`, not `~/.cargo`
     (§0 rule 2);
   - "at most 4 parallel jobs" covers cargo too (`CARGO_BUILD_JOBS=4`), alongside make
     (`-j 4`, `CMAKE_BUILD_PARALLEL_LEVEL=4`) and `MAX_JOBS=4`.
3. **"CUDA architecture 120" becomes `sm_120a`.** ggml at the pinned gitlink rewrites every plain
   `12X` architecture as `12Xa` (its `src/ggml-cuda/CMakeLists.txt`), so the device code is
   arch-specific `sm_120a`.

   **Decided:** pass `CMAKE_CUDA_ARCHITECTURES=120` as SPEC says. This is needed anyway: upstream's
   top-level CMake defaults to 90 (H100). After the build, `cuobjdump --list-elf` must show
   `sm_120*` code, and the list is recorded as `cubin`. No binary is ever run.
4. **The submodules aren't in SPEC or in `env.lock.json`.** The build needs `servers/ggml/ggml`
   (ggml-org/ggml at `a05c9922…`) and `third_party/zyphra-textnorm` (at `bc3157c0…`).

   **Decided:**
   - both are fetched by the gitlinks the pinned tree records, from the URLs in the pinned
     `.gitmodules`, through `fetch_source` (40-hex only, verified HEAD);
   - they are recorded in `ggml-build.json` `submodules`;
   - they are *not* added to `env.lock.json` `sources` as `build_only`. That file is
     `w2-env-zonos3`'s, and changing it makes the environment stale (its errata 15). The 40-hex
     project commit fixes the gitlinks anyway.
   - The third submodule, `fusealign-multilingual`, isn't needed for the build.
5. **Where the binary lives (SPEC is silent).** At
   `<app home>/envs/zonos3/ggml/src/ZONOS3-Mini/servers/ggml/build/zonos3-server`, built in place.
   The reasons:
   - upstream's `exe-path.h` finds the checkout's `model/src` by walking up from the executable;
   - the start-up sweep counts an executable under `<install home>/envs/` as a model server
     (lifecycle.py);
   - `test_every_built_env_has_setup_dir` requires every directory in `<app home>/envs/` to have a
     `setup/envs/<name>/env.lock.json`, which rules out a sibling `envs/zonos3-ggml`;
   - `cmd_build_uv` (setup-engine.sh) now carries `<env>/ggml` over when it rebuilds the `zonos3`
     environment. Without that, every rebuild (e.g. after a `reviewed` edit) would delete the
     ggml build.
6. **The build configuration.** It is upstream README's CUDA line plus SPEC's pins:
   - `-DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=120`,
     `CMAKE_CUDA_COMPILER` and `CUDAToolkit_ROOT` from `host_env` `CUDA_HOME`;
   - `-DBUILD_SHARED_LIBS=OFF`, as upstream's CI does, so that the recorded SHA-256 covers ggml
     too;
   - `-DBUILD_TESTING=OFF`, and only the `zonos3-server` target;
   - `GGML_NATIVE` left at its default (on), as README's local build does: CPU code tuned for this
     machine. With an explicit CUDA architecture it never queries a GPU;
   - `CUDA_VISIBLE_DEVICES=""` throughout;
   - the host compiler is the first of `g++`, `g++-14`, `g++-13` and `g++-12` that nvcc compiles a
     probe kernel with (compile only), with the matching `gcc-N` for C.
7. **What the command returns.** The unit's test must pass when the toolkit is missing, and D14
   says a blocked result is a result.

   **Decided:**
   - a recorded blocker exits **0**, and so do a build and an up-to-date check;
   - a failed fetch or build exits **1**. It is also recorded as the blocker unless a current
     build of the pinned commit is still in place (the old build is restored on failure).

   The record keeps window2-steps' agreed shape: `{"schema": 1, "binary", "sha256", "commit",
   "blocker": null | {"symptom", ...}}`. It adds `repo`, `submodules`, `built_at`, `toolchain`,
   `cmake_args`, `cubin`, `libraries` (ldd with `LD_LIBRARY_PATH=$CUDA_HOME/lib64`), `log`,
   `reviewed_commit` and `reviewed`.
8. **The build files to review (PLAN §2 rule 8).** `w2-env-zonos3`'s `reviewed` covers the
   environment, not the ggml build. **Decided:** the build's own review list lives in
   `ggml-build.json` (`reviewed`, `reviewed_commit`). Each build keeps it, and a build refuses to
   run when `reviewed_commit` isn't the pinned commit. Read on 2026-12-15:
   - the top-level CMakeLists;
   - `.gitmodules` and the CI workflow;
   - the patches (`cuda-accurate-math.patch` in full);
   - ggml's three CMake files: CCCL and OpenMP downloads are off by default, and nothing else is
     downloaded;
   - textnorm's `Cargo.toml` and `Cargo.lock`: no `build.rs`, 32 locked packages.

   Of note, upstream marks its six CUDA ggml patches "UNVERIFIED (no CUDA build)".
