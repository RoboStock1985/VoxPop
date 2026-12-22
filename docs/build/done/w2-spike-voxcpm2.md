# Done: w2-spike-voxcpm2

Window 2's VoxCPM2 spike ran for real on the RTX 5090 on 2026-12-16 in window **`20261216-w2`**.
Run 1 (17:54–17:59 UTC) was found to have skipped torch.compile, so the script was fixed and
the step re-run as run 2 (18:02–18:07 UTC). Run 2's record is the result. Every decision is
Claude's, owner to review; the details are in `docs/build/spec-errata/w2-spike-voxcpm2.md`.

## What was done

- **G1, idle with RoboStock's worker allowed (read-only checks):**
  - 17:54 UTC, Windows `nvidia-smi.exe`: 0 % in all 5 samples, 2,604–2,613 MiB.
    - The only Python on the card was PID 31760, RoboStock's worker (allowed while idle; never
      touched). The rest of the compute list was desktop apps.
  - `Win32_Process`: no LyreBird, ComfyUI or ChapterStream GPU server.
    - ChapterStream's backend (41308), its Next.js frontends and Ollama were running, with no
      context on the card.
    - RoboStock's API, web, worker and pgserver were also running.
  - WSL `/proc`: no GPU work, no process with `libcuda.so` mapped, no VoxPop process.
  - 18:02 UTC, re-checked before run 2: 0 %, 2,637–2,648 MiB, the same processes, WSL clear.
- **Run 1: `works`, but eager** (erratum 1).
  - The script loaded with `device="cuda:0"`. voxcpm 2.0.3's `optimize()` only compiles when
    the device is exactly `"cuda"`, so it printed "torch.compile disabled" and ran eager.
  - Results: RTF 0.965, 6,877 MB in process (6,258 reserved + 619 context), load 97.7 s.
  - Its records are kept in `spike_voxcpm2.aside-1/`, moved there by the tool.
- **The fix** (errata 1–2), in `tools/spike/spike_voxcpm2.py`:
  - `device="cuda"`, which is what the package's default picks;
  - a `compiled` flag and note in the result;
  - p01's `pieces` as a count, with the per-piece list in `piece_records`.
- **Run 2: `spike_voxcpm2` pass, verdict `works`** (provisional until `judge`).
  - Ran 18:02:45–18:07:31 UTC, 5.2 of its 45 min, under the real lease (wait 0.007 s, held
    315.4 s).
  - One attempt, with the stock settings (optimize on, torch.compile active, `compiled: true`)
    and no overrides. Attempt 2 (`optimize` off) wasn't needed.
  - `cuda_ok`: true. The parameters were on CUDA and `torch.cuda.is_initialized()` was true.
  - Load: `VoxCPM(<snapshot>, zipenhancer_model_path=None, enable_denoiser=False, optimize=True,
    device="cuda")`, offline, bfloat16, at snapshot `7936080b41163874f38610f46f438e2c0757f9fd`.
  - Ultimate cloning from `r01-builtin`: the prompt audio and its transcript, plus the same audio
    as the reference. The seed comes from `torch.manual_seed` before each call.
  - Times:
    - first start 194.8 s, of which imports took 6.5 s;
    - load 188.2 s, which includes torch.compile and the constructor's warm-up generate on a cold
      inductor cache. `jit_s` is null because it can't be separated;
    - warm-up (`g01`) 2.69 s.
  - `g01`: 2.56 s at 48 kHz, peak −0.28 dBFS, no clipping.
  - `p01`: 1,086 characters, 201 words, in 5 pieces of 188–252 characters (whole sentences up
    to 300). It made 49.28 s of audio in 11.62 s, **RTF 0.236**, about 4 times faster than real
    time. Peak −0.07 dBFS, no clipping.
  - VRAM, in process: `max_memory_reserved` 6,820 MB plus a context of 725 MB gives a **peak of
    7,545 MB**. The device-wide delta was 7,673 MiB (2,534 → 10,207). Nothing was pre-allocated.
  - RAM: 11,415 MB at the loading peak (VmHWM) and 3,681 MB at rest (after 60 s).
  - `cache_leaks` is empty, confirmed by a check of modification times (erratum 3).
  - VRAM settled (2,615 → 2,615 MiB in 2.4 s), the lease was released and there was no incident.
  - Afterwards no VoxPop process remained, and the card was at 0 % and 2,615 MiB.

## Files

- Edited: `tools/spike/spike_voxcpm2.py` (`w2-env-voxcpm2`'s file; errata 1–2).
- `docs/build/spec-errata/w2-spike-voxcpm2.md` (5 items) and this file.
- Outside the repo, the window's records (written by `gpu_window.py`) are in
  `C:\Users\david\Music\VoxPop\Lab\gpu-windows\20261216-w2\`:
  - `spike_voxcpm2\`, run 2: `step.json`, `spike.json`, `a1.g01.flac`, `a1.p01.flac`,
    `attempt-1\` (job, result, `spike.log`), `logs\` and the cache listings;
  - `spike_voxcpm2.aside-1\`, run 1 (eager), with the same layout;
  - **`spikes\voxcpm2.json`**, from run 2;
  - `window.json` (the step is `pass`, and its `aside` lists run 1) and `telemetry.jsonl`.
- Compile caches (VoxPop's own, §14.8) are in `~/.local/share/voxpop/cache/voxcpm2/`
  (`inductor`, `triton`, `nv`).

## Tests

1. **The unit's test**, run twice:
   `MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w2 --plan w2 --only spike_voxcpm2`
   - Run 1: **rc 0**, "window 20261216-w2: spike_voxcpm2 pass" (4.4 min, eager).
   - Run 2, after the fix: **rc 0**, "window 20261216-w2: spike_voxcpm2 pass" (5.3 min,
     compiled).
   - Both printed the known guard fallback lines: "idle baseline isn't measured yet" (D11) and
     the WSL nvidia-smi version parse.
2. After the edit, in the `voxcpm2` env: `py_compile` and `spike_voxcpm2.py --help`, rc 0. The
   `__pycache__` that this created was removed.
3. `py.sh -m pytest -q -p no:cacheprovider tests/test_hygiene.py`: **3 passed**.
   - The w2 tool tests use fake spike scripts and don't load this script. `gpu_window.py` is
     unchanged.

## Acceptance: met

`spikes/voxcpm2.json` holds the verdict `works` (provisional, pending `judge`'s WER) and its
measurements (§17.6 schema 1, `"pieces": 5`).

## Status line for the request note

The request note `docs/research/2026-12-16-gpu-window-2-request.md` belongs to
`w2-spike-chatterbox-v3`:

> 17:54–17:59 UTC: `spike_voxcpm2` run 1 pass, but eager (torch.compile silently off for
> `device="cuda:0"`); kept as `spike_voxcpm2.aside-1`. 18:02–18:07 UTC: run 2 with
> `device="cuda"`, compiled: pass, verdict `works` (provisional), RTF 0.236, 7.5 GB in process
> (7.7 GB device delta), no incident.

## Decisions (errata items in brackets)

- The stock path is torch.compile on. The script now uses `device="cuda"` so it really compiles,
  and the step was re-run. Run 1 is kept aside [1].
- The result's `pieces` is now a count [2].
- Cache leaks were confirmed by modification time, because the tool's listing is capped at
  200,000 entries [3].
- A provisional `works` meets the acceptance; `judge` finalises it [4].
- Attempt 2 (`optimize` off) didn't run, because attempt 1 passed. Run 1 gives the eager numbers
  [5].

## Follow-ups

- **Taken from the dependencies:**
  - From `w2-env-voxcpm2`, done:
    - `jit_s` is null for voxcpm2, as planned (the compile is inside `load_s`);
    - `context_mb` from nvidia-smi worked on the first real run (619 and 725 MB);
    - the spike's GPU path, untested until now, works after the device fix.
  - From `w2-env-voxcpm2`, left: `--no-build` for unhashed sdist build requirements (the owner).
  - From `w2-spike-qwen3tts`, done: the voxcpm2 spike ran in `20261216-w2`, ready from the
    re-run preflight.
  - From `w2-spike-qwen3tts`, left: everything it gave to other owners (the zonos3 spikes,
    `window-runner`, `gpu-readings`, `env-control`, M4 and the owner).
- **`w2-wrapup`:**
  - `judge` makes `voxcpm2`'s verdict final (WER bar 0.15) from `spike_voxcpm2\a1.p01.flac`.
  - The research note should give:
    - RTF 0.236 compiled, against 0.965 eager (run 1);
    - load 188 s with a cold compile, against 98 s eager;
    - 7,545 MB in process (7,673 MiB device delta);
    - RAM 11.4 GB at the load peak;
    - the `cuda:0` pitfall.
- **The `window-runner` / `window2-steps` owner (`gpu_window.py`):**
  - `list_caches` stops at 200,000 entries, which hides leaks past the cap. Exclude big trees
    or compare by mtime (erratum 3).
  - `passage_record` could also accept a list for `pieces`.
- **M4, the `voxcpm2` adapter:**
  - Load with `device="cuda"` (never `"cuda:0"`) or upstream's compile silently turns off. A
    test should assert that `_feat_encoder_raw` is set.
  - Keep the inductor and triton caches per environment. Measure a warm-cache load, which should
    be far below 188 s.
  - Inductor warns that TF32 is available but not enabled; try `torch.set_float32_matmul_precision`.
  - RAM peaks at 11.4 GB during load; check whether the safetensors load can go straight to the
    GPU.
  - Triton's C helper build prints harmless `_POSIX_C_SOURCE` redefinition warnings on
    glibc 2.43; silence them in the host's log.
- **The owner:**
  - Listen to `spike_voxcpm2\a1.p01.flac`; the clone is of the built-in voice.
  - Review and commit the spike script change.
