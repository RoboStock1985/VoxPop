# w2-spike-zonos3-cuda: spec errata and decisions

Every item is decided by Claude, for the owner to review.

1. **§17.5 preflight: `zonos3`'s full check failed on a file two wheels both ship.**
   - Problem: the window's preflight (17:39 UTC) recorded `zonos3` as `fail`: "files: hash
     mismatch .../envs/zonos3/lib/python3.12/site-packages/build_backend.py". `spike_problems`
     would then have made the spike not ready without GPU work.
   - Cause: `flashinfer-python 0.5.3` and `torch-c-dlpack-ext 0.1.5` each install a stray
     top-level `build_backend.py`, with different contents. The file on disk is flashinfer's: it
     matches flashinfer's RECORD hash exactly. It was written at the build (2026-12-15 19:10:17)
     and hasn't changed since. Nothing tampered with it; the installation order decides which copy
     wins.
   - Decision: `engine/voxpop_engine/envcheck.py` `check_files` (unit `env-control`'s file, as
     `w2-spike-qwen3tts` edited the same file) now gathers every RECORD claim per path. A path
     passes when it matches one of the distributions that claim it. The pass message counts such
     paths ("2 path(s) shipped by more than one distribution match one of their RECORDs").
     A file that matches none still fails.
   - Then the window's preflight was re-run, so that its record shows the fixed check. The tool
     moved the old one aside; nothing was deleted.

2. **§17.5 "JIT on the first start" against ZONOS3's launcher: a scheduler that dies while it
   starts makes the server hang, not exit.**
   - Problem: `servers/sgl/src/zonos3_sgl/server/launch.py` blocks on `ack_queue.get()` until the
     scheduler, tokenizer and detokenizer acknowledge. If the scheduler subprocess raises, the API
     process waits forever and `/v2/health` never answers. `gpu_window.py` gives the client
     `ready_timeout_s` = the rest of the 2 h cap, so the attempt would use the whole cap, and the
     next override (`--attn fi`) would never run.
   - It was certain to happen here. With `--attention-backend fa` (`serve.sh`'s default), the
     backend calls `sgl_kernel.flash_attn.flash_attn_with_kvcache(..., ver=3)`, and sgl-kernel
     0.3.20's `is_fa3_supported()` accepts only compute capability 8 or 9. The RTX 5090 is 12.0, and
     the engine captures decode CUDA graphs at start-up, so the scheduler raises then.
   - Decision: `tools/spike/spike_zonos3.py` (unit `w2-env-zonos3`'s file, as `w2-spike-voxcpm2`
     edited its own spike script) reads the server's log (`server.log` beside the job file, where
     `gpu_window.py` writes it) while it waits for health and for each reply. multiprocessing's
     "Process <name>:" followed by a traceback ends the wait at once. The request now runs in a
     daemon thread so that the watch can end it too.
   - How that ending is classified:
     - `cuda_fatal` if the traceback shows a fatal CUDA error (an out-of-memory line isn't one).
       That is a device incident, as §8.12.3 treats one in a host.
     - Otherwise `load` while the server starts, or `generate` during a request. A Python
       exception with no CUDA marker is a software failure, not a device incident, so it is not
       `server_error`.
   - Checked without the GPU: three fake servers in the `zonos3` env. A start death ended in
     5.7 s with `load`. A death during a request, with an illegal-address line, ended in 6.7 s
     with `cuda_fatal`. A normal render was ok.

3. **§17.5 "JIT compiles" against this machine: CUDA 12.8's nvcc can't compile here (STATUS
   "Machine notes").**
   - Run 1 (18:24–18:33 UTC) ended `blocked`. Both attempts died at a JIT compile through nvcc 12.8
     (the lock's `CUDA_HOME`, which matches torch cu128):
     - attempt 1 (`fa`): ZONOS3's own tvm-ffi kernel (`zonos3_sgl/kernel/csrc`);
     - attempt 2 (`fi`): FlashInfer's `batch_prefill` for head_dim 32, which
       `flashinfer-jit-cache 0.5.3+cu128` doesn't ship (it has 64, 128 and 256).
   - Both failed on `#error -- unsupported GNU version! gcc versions later than 14` (the default
     g++ is 15.2). With g++-14, nvcc 12.8 then fails on glibc 2.43: `crt/math_functions.h`
     declares `sinpi`, `cospi` and `rsqrt` (and their `f` forms) without the `noexcept` that glibc
     gives them. This was reproduced offline.
   - Decision: a VoxPop-owned workaround, which the machine notes allow when recorded. In
     `tools/spike/spike_zonos3.py`, for the CUDA server only, `--server-argv` (stdlib, no GPU) now
     adds to the server's `/usr/bin/env` prefix, each only when the machine needs it:
     - `NVCC_CCBIN=/usr/bin/g++-14`: the newest `g++-<n>` at or below the limit that 12.8's
       `host_config.h` sets;
     - `CUDA_HOME=<app home>/cache/zonos3/cuda-shim/cuda-12.8` (and `PATH` through it): a view of
       `/usr/local/cuda-12.8` made of symlinks, except `targets/x86_64-linux/include/crt/math_functions.h`.
       That file is a copy patched with CUDA 13.3's own guards (`__NV_GLIBC_PROVIDES_IEC_60559_FUNCS`,
       `_NV_RSQRT_SPECIFIER`, `__NV_IEC_60559_FUNCS_EXCEPTION_SPECIFIER`).
   - nvcc finds its headers through the directory it was started from (`$(_HERE_)/..`), so the
     view's nvcc uses the patched copy. A stamp (source path, header SHA-256, patch version)
     rebuilds the view when the source header changes.
   - Nothing outside VoxPop's folders changed: no system header, no `/usr/local/cuda`, no default
     compiler. The ggml path is unchanged.
   - Checked offline (CPU only): through the view and g++-14, ZONOS3's tvm-ffi kernel and one
     FlashInfer head_dim-32 prefill kernel compile and link. Without `NVCC_CCBIN` the gcc error
     returns.
   - How it is recorded: it isn't one of `gpu_window.py`'s `Override`s, because that table and its
     T0 test belong to the window tooling. It shows in the spike record's `attempts[].starts[].argv`
     (`CUDA_HOME=…/cuda-shim/…`, `NVCC_CCBIN=…`) and in `server-argv.log`. Every attempt already
     carries the PLAN §7 env overrides, so a pass is `works_with_overrides` either way. The
     research note must list the toolchain workaround as an override.

4. **Run 2 (18:42–18:44 UTC): the JIT compiles now worked, but ZONOS3's own kernel was built for
   sm_70 only.**
   - tvm-ffi picks the arch from `nvidia-smi --query-gpu=compute_cap`. Under WSL, `nvidia-smi` is
     in `/usr/lib/wsl/lib`, which isn't on the server's PATH. So tvm-ffi used its fallback
     `-gencode=arch=compute_70,code=sm_70`, which is SASS only with no PTX. At CUDA-graph capture,
     `utils.cuh:113` reported "CUDA error: no kernel image is available for execution on the
     device".
   - Before that the server had loaded and allocated a KV cache of 13.26 GiB (memory ratio 0.5).
   - Decision: the spike's `--server-argv` gives the CUDA server `TVM_FFI_CUDA_ARCH_LIST` from the
     job's `cuda_arch` (`120` becomes `12.0`). That is what tvm-ffi's own detection gives on a
     native Linux box. The stale sm_70 build in `<app home>/cache/zonos3/tvm-ffi/` (VoxPop's own
     cache) was deleted.
   - Also checked offline with `cuobjdump`: sgl-kernel 0.3.20's `common_ops` (sm90 and sm100
     builds) and flashinfer-jit-cache's prebuilt modules carry sm_120a SASS. sgl-kernel's FA3
     (`flash_ops`) has none, but it refuses sm_120 in Python first, with a `NotImplementedError`.

5. **§17.1 / §10 stop rules: "no kernel image" counted as a fatal CUDA error, so the window
   stopped.**
   - What happened: the client classified the dead scheduler's traceback as `cuda_fatal`, because
     its line holds "CUDA error". That is §8.12.3's own marker rule (`protocol.CUDA_ERROR_MARKERS`),
     which `gpu_window.cuda_marker` applies too. The window recorded incident
     `i_9f3422deaa7eff65` (`cuda_error`) and stopped.
   - VRAM settled at once: 18,502 → 2,532 MiB in 2.3 s, all 15,951 MiB the server held released.
   - Problem: `cudaErrorNoKernelImageForDevice` is an arch mismatch in a module just compiled. It
     isn't a sticky device error, and the context stays usable. §8.12.3's markers don't tell the
     two apart.
   - Decision, with the owner away: kept as an incident, as the rules classify it. The next run
     uses `--continue-after-incident`, which runs the plan's canary first (a fresh `chatterbox`
     host, one line, §10.9.7) and continues only if it passes. That is the path the window tooling
     gives the owner, and `w1-nq-probe` planned the same after its configuration incident.
     - For the SPEC owner: consider whether "no kernel image is available" (and other non-sticky
       errors) should be a load failure rather than a device incident.

6. **Run 3, attempt 1 (`fa`): sgl-kernel's FA3 has no sm_120 code and exits from C, so the server
   hung.**
   - Run 3 started at 18:46 with `--continue-after-incident`. The canary passed first.
   - In attempt 1, `flash_attn_with_kvcache` (unlike sgl-kernel's varlen path) has no Python
     capability check. It launched FA3, whose `flash_ops.abi3.so` holds only sm_80, sm_86 and
     sm_90a code. It printed "CUDA error (…/hopper/flash_fwd_launch_template.h:166): no kernel
     image is available for execution on the device" and exited the scheduler from C, with no
     Python traceback (18:50:44).
   - The scheduler was left a zombie (PID 106561). The API process waited for its
     acknowledgement, the codec worker went on loading (about 8 GB), and `/v2/health` never
     answered.
   - Decision (Claude, at 18:54:32): SIGTERM to the spike's own client (PID 106422, VoxPop's
     process). It wrote its result ("stopped by a signal") and exited. The window tool then sent
     SIGTERM to the server's process group, the group exited, VRAM settled (back to 2,617 MiB),
     and attempt 2 (`--attn fi`) started. Nothing was killed.
     - The result is that attempt 1 is recorded as a failure, not a second device incident.
     - Its real cause is the FA3 line above. Under §8.12.3's marker rule, a client that saw it
       would have classed it `cuda_fatal`, an incident. It is the same arch refusal as erratum 5:
       a kernel library with no sm_120 code, on a device the canary had just passed.
     - Owner to review.
   - The client now also watches the server's spawned workers (direct `multiprocessing.spawn`
     children of `python -m zonos3_sgl … --port <port>`). One seen running that is gone or a zombie
     ends the wait: `cuda_fatal` if the log shows a CUDA error line (not out-of-memory), else
     `load` or `generate`. Tested on a fake server whose worker exits from C: ended in 5.7 s. The
     earlier fake tests still pass.
   - For M4: `fa` (and so LACI, which needs `fa`) can't run on sm_120 with sgl-kernel 0.3.20. FA3
     is Hopper code; sgl-kernel's own comment says FA4 is for Blackwell (ZONOS3's `fa.py`:
     "TODO: support FA4 on blackwell").

7. **Run 3, attempt 2 (`--attn fi`): FlashInfer can't serve ZONOS3-Mini's head_dim 32. This is
   the blocker, and no fourth run was made.**
   - The scheduler raised in `BatchPrefillWithPagedKVCacheDispatched`: "FlashInfer Internal Error:
     Invalid configuration : NUM_MMA_Q=1 NUM_MMA_D_QK=2 NUM_MMA_D_VO=2 …".
     - The model logs `num_kv_heads=4, head_dim=32`.
     - FlashInfer 0.5.3's `prefill.cuh` `KernelTraits::IsInvalid()` starts
       `return ((NUM_MMA_D_VO < 4) || …`, so no FA2 prefill kernel exists for head_dim below 64,
       on any GPU.
     - ZONOS3's `fi` backend runs prefill through `BatchPrefillWithPagedKVCacheWrapper(backend="fa2")`,
       and decode through the same kernel when `use_tensor_cores` (GQA ≥ 4).
   - Upstream's `ZONOS3_FLASHINFER_USE_TENSOR_CORES=0` would move only decode off it; prefill
     would still fail. FA3 (`fa`) is Hopper code (erratum 6).
   - Decision: no attention backend in the pinned stack runs ZONOS3-Mini on sm_120, so the
     verdict `blocked` stands, and no fourth run was made. Next paths:
     - the ggml-CUDA server (`w2-spike-zonos3-ggml`, §17.5);
     - upstream: FA4 for Blackwell (`fa.py`: "TODO: support FA4 on blackwell"), or an SDPA or
       Triton attention backend for head_dim 32.
   - The record's `blocker.tried` has the two attempts' symptoms. The analysis above is here and
     in the done file, because the record is the tool's and isn't edited by hand.

8. **The guard and a foreign compute process during run 1.**
   - G1 at 18:23:52 was clear. Then a RoboStock unit-test run (`pytest tests/unit`, Windows
     PID 46824, started 18:24:06) held a CUDA context until 18:42:09.
   - Run 1's in-tool guard (18:25) reported only "not_measurable: The card's idle baseline isn't
     measured yet" (D11's fallback) and went on.
   - Run 1 failed at its JIT compile, so nothing was measured beside it. Run 2 waited for G1:
     8 min 10 s of 30-second rechecks, until the process left. Nothing was touched.
   - For the window-runner and guard owner: with no idle baseline, the guard doesn't stop a new
     foreign compute app.

9. **§17.5 / §17.6 records for a blocked server.**
   - `first_start_s`, `load_s`, `warmup_s`, `passage`, `ram_steady_mb` and the second start
     (memory ratio derived from the budget) are null or not run, because the server never answered
     health.
   - `ram_load_peak_mb` (22,438) is `VmHWM` summed over 124 processes seen in the group. That
     includes nvcc, cicc and ptxas from the JIT, so it overstates the server.
   - From the logs (run 3, warm JIT caches), the model reached its KV-cache allocation about 25 s
     after the server started: 13.26 GiB at `--memory-ratio` 0.5, with 30.19 GiB free before
     load. The device delta peaked at 18,140 MiB, including the codec worker's about 8 GB.
