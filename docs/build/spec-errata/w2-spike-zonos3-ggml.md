# Spec errata: w2-spike-zonos3-ggml

Every decision here is Claude's (owner AFK, "make sensible decisions"), for the owner to review.

## 1. §17.5 prep 3 / the ggml row: the server's CUDA toolkit is 13.3, not 12.8
- **Problem:** §17.5 prep 3 pins the ggml-CUDA build to CUDA 12.8. On this machine 12.8's nvcc
  can't compile on glibc 2.43, so `w2-build-zonos3-ggml` built the server with CUDA 13.3
  (`ggml-build.json` `build_cuda_home`). The binary links `libcudart.so.13` and
  `libcublas.so.13`. `tools/spike/spike_zonos3.py` `ggml_server_argv` still set
  `LD_LIBRARY_PATH` (and `PATH`) from the zonos3 lock's `CUDA_HOME`, 12.8, which holds neither
  library; the loader only found them through `/etc/ld.so.conf.d`.
- **Decision:** `ggml_server_argv` reads `setup/envs/zonos3/ggml-build.json` itself
  (`build_cuda_home`, else `toolchain.cuda_home`) and uses that toolkit for the server's
  `LD_LIBRARY_PATH` and `PATH`. The lock and its `host_env` are unchanged (the shim still sets
  `CUDA_HOME=/usr/local/cuda-12.8` in the server's environment; the C++ server doesn't read it).
  `gpu_window.py` is unchanged: the job keeps `binary`, `binary_sha256` and `gguf_dir`.
- Checked offline: `--server-argv` on a ggml job prints `PATH=/usr/local/cuda-13.3/bin:…` and
  `LD_LIBRARY_PATH=/usr/local/cuda-13.3/lib64`.

## 2. §17.5 the ggml row: "the highest-precision GGUF that Zyphra's snapshot ships"
- **Reality:** the pinned snapshot (`2921b882…`) ships one backbone, `backbone-ptq.gguf` (plus the
  speech-edit variant `backbone-ptq-edit.gguf`, left out). There is no f16 or q8_0 file, and
  upstream's launcher defaults to `ptq` too.
- **Decision:** the spike runs `backbone-ptq.gguf`, as `ggml_backbone` already chooses. A
  higher-precision backbone would need a conversion (`models/convert-*.py`), which is M4's.

## 3. §17.5 the ggml row's "same requests" and the CUDA row's memory ratio
- **Problem:** the CUDA row's two starts (memory ratio 0.5, then one derived from the measured
  budget) have no ggml counterpart: `zonos3-server` takes no memory ratio, and the row says only
  "the same requests".
- **Decision:** one start, as `gpu_window.py` already does for `ggml_cuda`: `memory_ratio` and
  `vram_preallocated` are `null` in the record. The server's own allocation is what the
  device-wide delta shows (12,398 MiB at its default `batch=8` slots). Sizing it (`--batch`,
  `--max`) is M4's.

## 4. §17.5 "Records": the warm-up includes the reference encoders' lazy load
- **Reality:** the ggml server loads its SSL teacher and ZAC reference encoder on the first
  cloned request, not at start, and unloads them after 60 s idle (`--reference-idle-unload`,
  default 60). So `warmup_s` (g01, 28.6 s for 2.4 s of audio) includes that load, and
  `ram_steady_mb` (after the 60 s rest) was measured after the unload ("reference encoder
  unloaded after 60s idle" in `server.log`).
- **Decision:** recorded as measured; no override. M4 decides whether to pin the encoders
  (`--reference-idle-unload 0`) for long jobs.

## 5. §17.6 the verdict stays provisional
- The record's verdict is `works`, `provisional: true`, intelligibility `pending`. §17.6's WER bar
  is `judge`'s, which belongs to `w2-wrapup`. This unit doesn't run `judge`.
