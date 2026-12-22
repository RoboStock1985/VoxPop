# Done: w2-spike-zonos3-ggml

Window 2's ZONOS3 spike through the ggml-CUDA server ran for real on the RTX 5090 on
2026-12-16, in window **`20261216-w2`**, from 19:06:46 to 19:09:10 UTC (2.35 min of the 90 min
cap).

**Verdict: `works`** (provisional until `w2-wrapup`'s `judge` measures p01's WER against the
0.15 bar). No overrides. On the first attempt, it gave **p01 (62.1 s of audio) in 8.0 s, an RTF
of 0.128**. The server stopped 0.31 s after SIGTERM to its group, and the lease was released.
Every decision is Claude's, for the owner to review; details are in
`docs/build/spec-errata/w2-spike-zonos3-ggml.md` (5 items).

## What was done
- **Before the window (no GPU):**
  - `setup/setup-engine.sh zonos3 build-ggml` re-run, as `w2-build-zonos3-ggml` asked: "built and
    matches its SHA-256" (`3c19622b…bcc73`), rc 0. Nothing rebuilt.
  - Read upstream's `servers/ggml/scripts/start-zonos3.sh`, the server's flags
    (`src/server/main.cpp`) and its reference decoding (`src/audio-decode.cpp`: cloning uses
    `ffmpeg` from PATH, `/usr/bin/ffmpeg` here). The spike's command line matches the launcher's
    `--gpu` mode, without the preset voices (as for the CUDA server).
  - `tools/spike/spike_zonos3.py`: the ggml server's `LD_LIBRARY_PATH` and `PATH` now come from
    the build record's toolkit (`ggml-build.json` `build_cuda_home`, CUDA 13.3), not the lock's
    12.8 (erratum 1). Checked offline with `--server-argv` on a ggml job.
- **G1 idle check (19:05–19:06), read-only:**
  - Windows `nvidia-smi.exe` through WSL interop: 0 % for six samples over 12 s, 2,688–2,702 MiB
    used. The only pure compute ("C") process was RoboStock's worker, PID 31760, allowed while
    idle and never touched. Everything else was desktop C+G.
  - Windows process scan: no LyreBird or ComfyUI. ChapterStream's dev frontend and its uvicorn
    backend were running but held no CUDA context. Ollama (`ollama serve`) held none either.
    Another session's `poll_book.py` was polling a ChapterStream drafts folder (files only).
  - WSL: no VoxPop, zonos3 or other GPU process, no `libcuda` mapping, and no lease lock in
    `/proc/locks`.
- **The run (one attempt, one start):**
  - The server loaded the `ptq` backbone (0.58 GiB), both ZAC decoders, the speaker encoder and
    the steering bundle on CUDA0, warmed its backbone in 2.9 s, and answered health 9.7 s after
    start. Nothing JIT-compiled.
  - g01 (warm-up, cloned from `r01-builtin`): 2.4 s of audio in 28.6 s. The SSL teacher and ZAC
    reference encoder load on the first cloned request (erratum 4).
  - p01, one request of 1,086 characters: 62.07 s of audio in 7.98 s.
  - Then 60 s at rest, then SIGTERM to the server's process group. It exited in 0.31 s with no
    descendants left. The lease was held 143.3 s (waited 0.01 s).
- **Afterwards (19:10):** the card was at 0 % and 2,711 MiB, with only RoboStock's worker. WSL had
  no VoxPop or zonos3 process and no `libcuda` mapping, and the lease was free.
- **A rough check of the outputs** (Windows Python, `soundfile`; this is not the judge): g01 has
  92 % voiced 50 ms frames; p01 has 81 %, with the longest pause 0.65 s. The peaks are −2.9 and
  −2.1 dBFS, with no clipping.

## The record: `spikes\zonos3-ggml_cuda.json`
In `C:\Users\david\Music\VoxPop\Lab\gpu-windows\20261216-w2\`:
- `verdict` `works`, `provisional` true, `intelligibility.state` `pending` (bar 0.15), and
  `overrides` `[]`.
- **Measurements:**
  - `cuda_ok`: true.
  - `first_start_s` = `load_s` = 9.685, and `jit_s` null, because there is no JIT compile.
  - `warmup_s` 28.644.
  - `passage`: p01, 1,086 chars, 201 words, 1 piece, `audio_s` 62.067, `gen_s` 7.976,
    **`rtf` 0.1285**.
  - VRAM: `device_before_mb` 2,692, `device_peak_mb` 15,090, so a **device delta of 12,398 MiB**
    (`vram_method` `device_delta`). `memory_ratio` and `vram_preallocated` are null (erratum 3).
  - RAM: `ram_load_peak_mb` 1,323.2 and `ram_steady_mb` 1,263.8, over 1 process.
  - `cache_leaks`: none.
- `timebox`: 2.35 of the 90 min cap.
- Evidence: `spike_zonos3_ggml\a1.g01.flac` and `a1.p01.flac` (44.1 kHz mono, PCM_24), plus
  `attempt-1\` (`job.json`, `result.json`, `server.log`, `client.log` and `server-argv.log`),
  `step.json`, `spike.json`, `caches-*.json` and `logs\`.
- The window's step state is `spike_zonos3_ggml: pass`.

## Files
- **Edited** (unit `w2-env-zonos3`'s file, following the precedent of `w2-spike-zonos3-cuda`):
  `tools/spike/spike_zonos3.py`.
  - New: `GGML_BUILD` and `ggml_cuda_home()`.
  - `env_prefix(…, cuda_home=None)`.
  - `ggml_server_argv` passes the build's toolkit and notes it on stderr (`server-argv.log`).
  - The CUDA server's path is unchanged.
- **Written:** `docs/build/spec-errata/w2-spike-zonos3-ggml.md` and this file.
- **Written by `gpu_window.py`:** the window records listed above, plus `window.json`'s step state.

## Tests
1. **The unit's test:**
   `MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w2 --plan w2 --only spike_zonos3_ggml`.
   It gave **rc 0**: "spike_zonos3_ggml pass". The guard printed `not_measurable` (no idle
   baseline in this window), as in the earlier window-2 steps.
2. `setup/setup-engine.sh zonos3 build-ggml`: rc 0, up to date.
3. `spike_zonos3.py --server-argv` on a scratch ggml job, with `CUDA_VISIBLE_DEVICES=""`: rc 0,
   with `PATH` and `LD_LIBRARY_PATH` on `/usr/local/cuda-13.3`.
4. `py.sh -m pytest -q -p no:cacheprovider tests/test_gpu_window_w2.py tests/test_gpu_window.py tests/test_hygiene.py`,
   with no GPU: **51 passed**.

## Acceptance: met
`spikes/zonos3-ggml_cuda.json` holds the verdict `works` (provisional, pending the judge), with
its measurements and output files as evidence. The server's group exited after SIGTERM, and the
lease is free.

## Status line for the request note
The request note `docs/research/2026-12-16-gpu-window-2-request.md` belongs to
`w2-spike-chatterbox-v3`.

> 19:05–19:06 UTC: G1 clear (0 %, about 2.7 GB, only RoboStock's idle worker).
> 19:06–19:09 UTC: `spike_zonos3_ggml`, one attempt, no overrides. `works` (provisional):
> p01 62.1 s of audio in 8.0 s (RTF 0.128), 12.4 GB device delta, 1.3 GB RAM, load 9.7 s, no
> JIT, no cache leaks. The server exited 0.31 s after SIGTERM.

## Decisions (errata items in brackets)
- The ggml server runs with the toolkit it was built with (13.3) on its `LD_LIBRARY_PATH`; the
  lock is unchanged [1].
- The backbone is `ptq`, the only one the snapshot ships [2].
- One start, with no memory ratio. The device delta is the server's own allocation at
  `batch=8` [3].
- `warmup_s` includes the reference encoders' lazy load, and `ram_steady_mb` follows their
  60 s idle unload; both are recorded as measured [4].
- `judge` is left to `w2-wrapup` [5].

## Follow-ups
- **Taken from the dependencies:**
  - `w2-build-zonos3-ggml`:
    - "Run `setup-engine.sh zonos3 build-ggml` again first; it should say up to date": **done**.
    - "Use the record's `toolchain.cuda_home` (13.3) for `LD_LIBRARY_PATH`": **done** (erratum 1).
    - "A numerical oddity may come from the six UNVERIFIED CUDA ggml patches": **nothing seen**.
      The output levels are sane, with no clipping or long silences. Left to `judge`'s WER
      (`w2-wrapup`).
  - `w2-spike-zonos3-cuda`:
    - "The CUDA server is `blocked`; the ggml spike runs now, with no time-out shortcut":
      **done**. `ggml_time_out` didn't apply.
    - "The window isn't stopped": confirmed; the run needed no `--continue-after-incident`.
    - Its "status line" convention: **done**, above.
- **`w2-wrapup`:**
  - Run `judge` on `a1.p01.flac`, ideally before 00:00 UTC on 2026-12-17, because the go-ahead
    env is the window's UTC date.
  - The research note should give ZONOS3's outcome: the CUDA server is `blocked` (sm_120 has no
    attention path for head_dim 32), but the **ggml-CUDA server works**, at RTF 0.128 and a
    12.4 GB delta.
- **M4, the `zonos3` adapter:**
  - The ggml-CUDA server is the working path on this card.
  - Size its VRAM with `--batch` and `--max`: the default of 8 slots took 12.4 GB.
  - Decide whether to keep the reference encoders loaded (`--reference-idle-unload`).
  - Consider a higher-precision backbone, through upstream's `models/convert-*.py`.
  - Cloning needs `ffmpeg` on the server's PATH.
- **The SPEC owner (§17.5):**
  - Record CUDA 13.3 for the ggml build, and the server's `LD_LIBRARY_PATH`.
  - Say that the ggml row has one start and no memory ratio.
  - (Errata 1 and 3.)
- **The owner:** review and commit the `spike_zonos3.py` change.
