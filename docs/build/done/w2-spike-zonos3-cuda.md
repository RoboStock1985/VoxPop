# Done: w2-spike-zonos3-cuda

Window 2's ZONOS3 spike through Zyphra's CUDA server ran for real on the RTX 5090 on
2026-12-16, in window **`20261216-w2`**, between 18:14 and 18:59 UTC.

**Verdict: `blocked`.** No attention backend in the pinned stack runs ZONOS3-Mini on sm_120:
- `fa`: sgl-kernel 0.3.20's FA3 is Hopper code, with no sm_120 kernels.
- `fi`: FlashInfer 0.5.3 has no FA2 prefill kernel for head_dim below 64, and ZONOS3-Mini's
  head_dim is 32.

The record holds this verdict and its measurements. Every server process group exited after
SIGTERM. Every decision is Claude's, for the owner to review; details are in
`docs/build/spec-errata/w2-spike-zonos3-cuda.md` (9 items).

## What was done

- **G1, five times, all read-only.** RoboStock's worker (PID 31760) was allowed while idle and
  never touched.
  - 18:14: Windows `nvidia-smi.exe` at 0–8 %, about 2,680 MiB. The only Python on the card was
    31760. No LyreBird, ComfyUI or ChapterStream GPU server; ChapterStream's backend and Ollama
    held no context. WSL had no GPU work and no `libcuda` mapping.
  - 18:23: clear, at 0 % and 2,836 MiB.
  - 18:33: **busy.** A RoboStock unit-test run (`pytest tests/unit`, PID 46824) held a CUDA
    context. Rechecked every 30 s; it left at 18:42:09, after 8 min 10 s. It was never touched.
  - 18:42 and 18:46: clear, at 0 % and about 2,550–2,570 MiB.
- **Preflight re-run (18:15–18:23): pass.**
  - The 17:39 preflight had failed `zonos3`'s full check on `site-packages/build_backend.py`.
    Two wheels, flashinfer-python and torch-c-dlpack-ext, both ship that path, and the file on
    disk matches flashinfer's RECORD.
  - `envcheck.check_files` now passes a path that matches one of the RECORDs claiming it
    (erratum 1).
  - All five environments' full checks passed. The old preflight is kept as
    `preflight.aside-2/`.
- **Run 1 (18:24–18:33), `blocked`, kept as `spike_zonos3_cuda.aside-1/`.**
  - Both attempts died at JIT compiles: nvcc 12.8 refuses gcc 15. Attempt 1 (`fa`) failed on
    ZONOS3's own tvm-ffi kernel, attempt 2 (`fi`) on FlashInfer's head_dim-32 prefill kernel.
  - The client's new server-log watch caught each failure within seconds, instead of waiting out
    the 2 h cap (erratum 2).
- **The JIT toolchain fix (CPU only, no GPU; erratum 3).**
  - nvcc 12.8 on this machine needs g++-14 (`NVCC_CCBIN`) and a `crt/math_functions.h` patched
    for glibc 2.43. Both were reproduced and fixed offline.
  - The fix is a VoxPop-owned view of the toolkit, `<app home>/cache/zonos3/cuda-shim/cuda-12.8/`.
    It is made of symlinks, plus one copy of `math_functions.h` patched with CUDA 13.3's own glibc
    guards.
  - `spike_zonos3.py --server-argv` builds it (stdlib only) and passes `CUDA_HOME`,
    `NVCC_CCBIN` and `PATH` for the CUDA server only.
  - Checked offline: ZONOS3's kernel and one FlashInfer kernel compiled and linked. No system
    file changed.
- **Run 2 (18:42–18:44): device incident `i_9f3422deaa7eff65` (`cuda_error`).**
  - The compiles now worked. The server loaded and allocated a 13.26 GiB KV cache, but
    tvm-ffi had built ZONOS3's kernel for sm_70 only. Under WSL it can't find `nvidia-smi`, so it
    used its fallback.
  - CUDA-graph capture then failed with "no kernel image is available". The window stopped, as
    the marker rule says (erratum 5).
  - VRAM settled 18,502 → 2,532 MiB in 2.3 s. The run is kept as `spike_zonos3_cuda.aside-2/`.
  - Fix: `TVM_FFI_CUDA_ARCH_LIST=12.0`, taken from the job's `cuda_arch` (erratum 4). The stale
    sm_70 build was removed from VoxPop's own cache.
- **Run 3 (18:46–18:57), with `--continue-after-incident`: the canary passed, then the step ran.
  This run is the record.**
  - Attempt 1 (`fa`) launched sgl-kernel's FA3 (`flash_ops` holds sm_80, sm_86 and sm_90a only).
    It printed "CUDA error … no kernel image" and exited the scheduler from C, with no traceback,
    so the server hung waiting for it.
    - At 18:54:32 Claude sent SIGTERM to the spike's own client (PID 106422). The tool then
      stopped the server's group, which exited in 1.4 s. VRAM settled (10,808 → 2,599 MiB).
      Nothing was killed (erratum 6).
    - The client now also watches the server's workers through `/proc`.
  - Attempt 2 (`--attn fi`) failed at graph capture: "FlashInfer Internal Error: Invalid
    configuration : NUM_MMA_Q=1 NUM_MMA_D_QK=2 NUM_MMA_D_VO=2 …". FlashInfer's `IsInvalid()`
    rejects `NUM_MMA_D_VO < 4`, that is, head_dim below 64 (erratum 7). The group exited
    0.4 s after SIGTERM.
  - Lease: waited 0.017 s, held 567.4 s, released. The window isn't stopped, and the incident is
    `recovered`.
- **Afterwards (18:59):** no VoxPop or zonos3 process, no `libcuda` mapping in WSL, the lease
  free (no lock in `/proc/locks`). The card was at 0 % and 2,632 MiB, with only RoboStock's
  worker.

## The record: `spikes\zonos3-cuda_server.json` (run 3)

- `verdict` `blocked`, `provisional` false.
- `blocker.tried` lists both attempts' symptoms; `blocker.next` is "the ggml-CUDA path, then M4
  (PLAN §15)".
- `overrides` on the deciding attempt: `FLA_TILELANG=0`, `ZONOS3_USE_TRAINING_SONIC_EXPERTS=0`
  and `--attn fi`. The toolchain settings show in `attempts[].starts[].argv` (`CUDA_HOME=…/cuda-shim/cuda-12.8`,
  `NVCC_CCBIN=/usr/bin/g++-14`, `TVM_FFI_CUDA_ARCH_LIST=12.0`).
- **Measurements:**
  - `cuda_ok`: true (device delta 18,140 MiB, at least the 500 required).
  - `device_before_mb` 2,615 and `device_peak_mb` 20,755. `vram_peak_mb` 18,140
    (`device_delta`), `vram_preallocated` true, `memory_ratio` 0.5.
  - `ram_load_peak_mb` 22,438, summed over the 124 processes seen, JIT compilers included
    (erratum 9).
  - `cache_leaks` empty. One settle between the attempts: settled.
  - Null, because the server never answered health: `first_start_s`, `load_s`, `warmup_s`,
    `passage`, `ram_steady_mb`. The second start (memory ratio from the measured budget) didn't
    run.
  - From the logs (erratum 9): about 25 s from server start to the KV-cache allocation with warm
    JIT caches, and 30.19 GiB free before load.
- `timebox`: 9.41 of the 120 min cap. Across the three runs, about 25 min of window time was
  used.

## Files

- **Edited** (other units' files, following the precedents of `w2-spike-qwen3tts` and
  `w2-spike-voxcpm2`):
  - `engine/voxpop_engine/envcheck.py` (unit `env-control`): `check_files` handles a path shipped
    by more than one distribution (erratum 1).
  - `tools/spike/spike_zonos3.py` (unit `w2-env-zonos3`):
    - `ServerWatch`: dead workers, found through the server log's tracebacks or through `/proc`;
    - `watched_request`;
    - `jit_toolchain`, `cuda_shim`, `patch_math_functions` and `nvcc_host_compiler`;
    - `TVM_FFI_CUDA_ARCH_LIST`, for the CUDA server only. The ggml path is unchanged.
- **Written:** `docs/build/spec-errata/w2-spike-zonos3-cuda.md` and this file.
- **VoxPop-owned, outside the repo:**
  - `~/.local/share/voxpop/cache/zonos3/cuda-shim/cuda-12.8/` (symlinks, one patched header and
    `voxpop-shim.json`);
  - the JIT caches in `~/.local/share/voxpop/cache/zonos3/` (`tvm-ffi`, `flashinfer`).
- **The window's records** (written by `gpu_window.py`), in
  `C:\Users\david\Music\VoxPop\Lab\gpu-windows\20261216-w2\`:
  - `spike_zonos3_cuda\` (run 3): `step.json`, `spike.json`, `attempt-1\` and `attempt-2\` (job,
    result, `server.log`, `client.log`, `server-argv.log`), `logs\` and the cache listings;
  - `spike_zonos3_cuda.aside-1\` (run 1) and `spike_zonos3_cuda.aside-2\` (run 2, the incident);
  - `canary\` (pass), `preflight\` (the re-run) and `preflight.aside-2\`;
  - **`spikes\zonos3-cuda_server.json`**, plus `window.json` (incident `i_9f3422deaa7eff65`
    `recovered`) and `telemetry.jsonl`.

## Tests

1. **The unit's test**, run three times:
   `MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w2 --plan w2 --only spike_zonos3_cuda`
   - Run 1: rc 1, "spike_zonos3_cuda fail (blocked …)": the JIT compiles.
   - Run 2: rc 3, a device incident ("no kernel image": sm_70-only kernel).
   - Run 3, with `--continue-after-incident`: "canary: pass", then rc 1, "spike_zonos3_cuda fail
     (blocked: no path met the bar …)". This is the record.
   - rc 1 is the tool's code for a step that ended `fail`. Under D14 a spike that fails is a
     result: the verdict is `blocked` with its blocker recorded, which is this unit's acceptance.
2. The preflight re-run, the same command with `--only preflight`: rc 0, "preflight pass".
3. By hand in WSL (`CUDA_VISIBLE_DEVICES=""`): `envcheck --env zonos3`, standard mode, pass. Full
   mode, pass: "all 48857 RECORD hashes match; 2 path(s) shipped by more than one distribution
   match one of their RECORDs".
4. Fake-server checks of the client, in the `zonos3` env with no GPU (scratchpad scripts, `/tmp`
   cleaned):
   - start death with a traceback: `load`, 5.7 s;
   - death during a request with a CUDA line: `cuda_fatal`, 6.7 s;
   - silent worker exit: `cuda_fatal`, 5.7 s;
   - normal render: ok.
   - Also: `--help` and `--server-argv` rc 0, and the script parses.
5. Offline nvcc checks (CPU only): the 12.8 failures reproduced, then compiled through the view
   with g++-14.
6. `py.sh -m pytest -q -p no:cacheprovider tests/test_env_clone.py tests/test_envs.py tests/test_setup_scripts.py tests/test_hygiene.py`:
   **26 passed**. `tests/test_gpu_window_w2.py`: **12 passed**. `tests/test_hygiene.py` again
   after the final edit: **3 passed**.

## Acceptance: met

`spikes/zonos3-cuda_server.json` holds the verdict `blocked`, with its measurements and blocker.
The server's process groups are gone: every start exited after SIGTERM to its group, and none
was hung. The lease is free.

## Status line for the request note

The request note `docs/research/2026-12-16-gpu-window-2-request.md` belongs to
`w2-spike-chatterbox-v3`.

> 18:15–18:23 UTC: preflight re-run after the envcheck fix (`zonos3` full check: pass).
> 18:24–18:57 UTC: `spike_zonos3_cuda`, three runs.
> - Run 1: blocked by nvcc 12.8 JIT compiles (gcc 15, glibc 2.43).
> - Run 2: the toolchain fixed; incident `i_9f3422deaa7eff65`, "no kernel image" from a
>   kernel built for sm_70; VRAM settled at once.
> - Run 3: the canary passed. `fa` failed (FA3 has no sm_120 code), and `fi` failed (FlashInfer
>   has no kernel for head_dim 32).
>
> Verdict **`blocked`**: 18.1 GB device delta at memory ratio 0.5. The ggml path is next.

## Decisions (errata items in brackets)

- envcheck accepts a path two wheels both ship when it matches one of them; the preflight was
  re-run [1].
- The client watches the server's log and workers, so a dead scheduler ends the wait at once
  instead of at the cap [2, 6].
- A VoxPop-owned toolkit view, g++-14 and the arch list let the JIT run on this machine. They
  are recorded in the start's argv rather than as `gpu_window` overrides [3, 4].
- Run 2's "no kernel image" was kept as an incident under §8.12.3's marker rule. The window
  continued only after the canary passed [5].
- Run 3's hung `fa` attempt was ended by SIGTERM to VoxPop's own client, so it is recorded as a
  failure, not a second incident [6].
- No fourth run: FlashInfer's head_dim limit applies to prefill too, so
  `ZONOS3_FLASHINFER_USE_TENSOR_CORES=0` can't help [7].
- The foreign test process during run 1 was waited out, not touched [8].

## Follow-ups

- **Taken from the dependencies:**
  - From `w2-env-zonos3`:
    - "The first start JIT-compiles … `ready_timeout_s` must allow for it": done. The tool gives
      the rest of the cap, and the client now ends the wait early only when a worker has died.
      With the toolchain fixed, the compiles took under 2 minutes.
    - "Check that the server exits within 120 s of SIGTERM": done. It exited in 1.4 s and 0.4 s
      (run 3), and no group hung.
    - "The speaker encoder loads on the first clone … g01's gen_s includes it": **left for M4**.
      The server never reached a request.
  - From `w2-spike-chatterbox-v3` ("`zonos3`'s full check fails … re-check or rebuild"): done
    (erratum 1). Its "status line in your done file" request: done, above.
  - From `w2-spike-voxcpm2`: nothing was addressed to this unit. Its items for `w2-wrapup`, the
    `window-runner` owner, M4 and the owner are left to them.
- **`w2-spike-zonos3-ggml` (next):**
  - The CUDA server is `blocked`. Under §17.5 the ggml spike runs now, with no time-out shortcut.
  - The window isn't stopped; incident `i_9f3422deaa7eff65` is `recovered`.
  - `ggml_server_argv` is unchanged by this unit. The machine notes ask for the build record's
    `toolchain.cuda_home` (13.3) instead of the lock's 12.8 for `LD_LIBRARY_PATH`.
- **`w2-wrapup`:**
  - There is no p01 to judge for `zonos3-cuda_server`, and the verdict stays `blocked`.
  - The research note should give:
    - the three runs and the incident;
    - the toolchain workaround, as an override (erratum 3);
    - the blocker analysis: FA3 Hopper-only; FlashInfer `NUM_MMA_D_VO < 4`; head_dim 32
      (errata 6–7);
    - 18.1 GB device delta at ratio 0.5, about 8 GB of it the codec worker.
- **The `window-runner` / `window2-steps` owner (`gpu_window.py`):**
  - Make the JIT toolchain an explicit `Override` (or a recorded `toolchain` field), so that it
    appears in the record's `overrides` [3].
  - With no idle baseline, the guard says `not_measurable` and lets a new foreign compute app go
    by [8].
  - `ram_load_peak_mb` sums `VmHWM` over every process seen, short-lived compilers included.
    Consider counting only long-lived group members [9].
- **The SPEC owner (§8.12.3, §10):** decide whether "no kernel image is available" and other
  non-sticky CUDA errors are device incidents [5].
- **The env-control owner:** add a T0 test for `check_files` with a path claimed by two
  distributions [1].
- **M4, the `zonos3` CUDA adapter:**
  - Needs an attention path for head_dim 32 on sm_120: FA4 for Blackwell (upstream `fa.py`
    TODO), a newer FlashInfer, or an SDPA or Triton backend.
  - `fa`, and so LACI, isn't available on this card.
  - Keep the toolkit view and `TVM_FFI_CUDA_ARCH_LIST`, or move the environment to a CUDA 13
    torch.
- **The owner:**
  - Review and commit the envcheck and spike-script changes.
  - Review the run-3 SIGTERM decision [6] and the incident's classification [5].
  - Optionally ask Zyphra about Blackwell (sm_120) support for ZONOS3-Mini's head_dim 32.
