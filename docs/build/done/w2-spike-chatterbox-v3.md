# Done: w2-spike-chatterbox-v3

Window 2's request note, its preflight, and the Chatterbox Multilingual V3 spike, run for real on
the RTX 5090 on 2026-12-16 between 17:12 and 17:30 UTC as window **`20261216-w2`**. Every
decision is Claude's, owner to review; details are in
`docs/build/spec-errata/w2-spike-chatterbox-v3.md`.

## What was done

- **G1 (17:12 UTC, read-only), idle with RoboStock's worker allowed:**
  - Windows `nvidia-smi.exe` showed 1–6 % and 2,802–2,845 MiB in 5 samples, P8. The only type
    `C` context was PID 31760, RoboStock's worker, which the owner allowed on 2026-12-16 while
    it's idle; it was never touched.
  - The `Win32_Process` and WSL `/proc` scans found no LyreBird, ComfyUI, ChapterStream GPU
    server, foreign WSL GPU process or VoxPop process. ChapterStream's backend (PID 41308) and
    Ollama ran with no context on the card.
  - Re-checked at 17:21 before the spike: 0 %, 2,773 MiB. A `robocopy` of ComfyUI's models to
    `E:\AI Models` (not VoxPop's) was running; it uses no GPU.
- **The request note** `docs/research/2026-12-16-gpu-window-2-request.md` (§17.1): the window
  id and plan with estimates and caps, the whole-session estimate, the owner's tasks, what
  happens on an incident, the go-ahead question, and the standing permission quoted verbatim
  (G2, D10), including the owner's RoboStock decision. Its Status section records G1, the
  preflight and the spike.
- **`preflight`: pass** (17:13:20 to 17:20:26 UTC).
  - The go-ahead was `VOXPOP_GPU_WINDOW=20261216`; no reply was recorded, so the standing
    permission applies.
  - No VoxPop process; the lease free; the kernel log readable.
  - The card was idle by **D11's test**, because the tool doesn't find window 1's same-day
    baseline (erratum 1).
  - There's no owner kit, so D13 applies and the clones use `r01-builtin`.
  - Full checks: `chatterbox-v3`, `voxcpm2` and `nq` pass; `qwen3tts` and `zonos3` fail (see
    the follow-ups). The two spikes ready are `spike_chatterbox_v3` and `spike_voxcpm2`.
- **`spike_chatterbox_v3`: pass, verdict `works`** (provisional until `judge`).
  - It ran from 17:21:59 to 17:26:44 UTC, 4.7 of its 45 min, under the real lease (no wait,
    held 284.6 s).
  - Attempt 1, the stock settings, worked, so the override attempt (TF32 and the watermarker on
    CUDA) didn't run.
  - `cuda_ok`: true. The parameters were on CUDA and `torch.cuda.is_initialized()` was true.
  - Times: first start 121.9 s, load 56.4 s, conditionals 37.8 s, warm-up 9.4 s.
  - `g01`: 2.72 s at 24 kHz. It's finite, peaks at 0.958 and has no clipping.
  - `p01`: 1,086 characters, 201 words, 4 pieces. 57.16 s of audio in 38.95 s, **RTF 0.681**.
    It peaks at 1.0 with 117 clipped samples.
  - VRAM: **4,451 MB** in process (3,992 reserved + 459 context); the device delta was
    4,704 MiB.
  - RAM: 5,405 MB at the loading peak and 3,576 MB at rest.
  - `cache_leaks` is empty. VRAM settled, the lease was released and there was no incident.
  - Afterwards no VoxPop process remained, and the card was back at 2,696 MiB.
- **Finding: the V3 load isn't fully offline** (erratum 2).
  - At this pin, the multilingual tokenizer always builds its Chinese segmenter, and
    `spacy_pkuseg` downloaded `spacy_ontonotes.zip` (34.6 MB) from GitHub.
  - It went into VoxPop's own cache, `~/.local/share/voxpop/cache/chatterbox-v3/home/.pkuseg/`.
  - `HF_HUB_OFFLINE` doesn't stop this download, and the tool's cache-leak check can't see that
    folder.
  - The verdict is unaffected, because English never uses it. The file was left in place.

## Files

- `docs/research/2026-12-16-gpu-window-2-request.md` (new; this unit's file)
- `docs/build/spec-errata/w2-spike-chatterbox-v3.md` (6 items) and this file
- Outside the repo, the window's records (written by `gpu_window.py`):
  `C:\Users\david\Music\VoxPop\Lab\gpu-windows\20261216-w2\`. It holds:
  - `window.json`, `telemetry.jsonl` and `kernel\`;
  - `preflight\`, with its `step.json`, `envcheck-*.json` and logs;
  - `spike_chatterbox_v3\`: `step.json`, `spike.json`, `a1.g01.flac`, `a1.p01.flac`,
    `attempt-1\` (job, result, `spike.log`) and the cache listings;
  - **`spikes\chatterbox-v3.json`**.
- Also outside the repo: `pkuseg`'s download in VoxPop's own cache, as above.

## Tests

1. `MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w2 --plan w2 --only preflight`
   - **rc 0**: "window 20261216-w2: preflight pass" (7 min).
2. `MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w2 --plan w2 --only spike_chatterbox_v3`
   - **rc 0**: "window 20261216-w2: spike_chatterbox_v3 pass" (5 min).
- Also checked, read-only, with soundfile in `control`: both FLACs are 24-bit at 24 kHz and
  finite, with the peaks and clipping above.
- No T0 suite run: this unit changed no code.

## Acceptance: met

`spikes/chatterbox-v3.json` holds the verdict `works` (provisional, pending `judge`'s WER) and
its measurements (§17.6 schema 1).

## Decisions (errata items in brackets)

- The window ran on D11's idle test, because the tool doesn't find window 1's same-day
  baseline. `gpu_window.py` was left alone [1].
- `pkuseg`'s download doesn't change the verdict. It was left in VoxPop's cache and flagged for
  the owner [2].
- A provisional `works` meets the acceptance; `judge` finalises it [3].
- Clipping is recorded and doesn't affect the verdict [4].
- The `STATUS.md` link to the request note is left for the owner [5].
- The failing `qwen3tts` and `zonos3` checks don't gate the window (D14) [6].

## Follow-ups

- **From the dependencies:**
  - Done, from `w2-env-chatterbox-v3`: this was the spike script's first real run.
    - The device-wide readings worked, and `context_mb` was measured (459 MB).
    - All 4 pieces were well within V3's 1,000-token cap. By `spike.log`'s sampling bars, the
      pieces stopped at 320, 284, 384 and 445 tokens, and `g01` at 69.
    - The spike script needed no change.
  - Nothing else in `w2-env-chatterbox-v3`'s or `w1-decide`'s follow-ups was addressed to this
    unit.
- **`w2-spike-qwen3tts`:**
  - `qwen3tts`'s full check fails: "no JSON from envcheck (exit 0): /bin/sh: 1: sox: not found /
    SoX could not be found!". An import prints SoX's warning on **stdout**, which breaks
    envcheck's JSON.
  - So the spike isn't ready. The envcheck owner or that unit must keep stdout clean (e.g.
    redirect it during imports) or record a blocker.
  - VoxPop never installs system packages, so a missing `sox` binary is a blocker for the owner
    if the package truly needs it.
- **`w2-spike-zonos3-cuda` / `w2-spike-zonos3-ggml`:**
  - `zonos3`'s full check fails: "files: hash mismatch
    .../envs/zonos3/lib/python3.12/site-packages/build_backend.py". Something changed that file
    after the build; possibly the ggml build.
  - Re-check or rebuild the environment, or record the blocker.
- **`w2-spike-voxcpm2`:** ready; its environment passed the full check.
- **Every later w2 unit:**
  - The window is `20261216-w2`. After 23:59 UTC a spike runs as `<date>-w2b` with its own
    preflight (D10).
  - Each guard here works by D11's fallback (erratum 1).
  - Add a status line to the request note in your own done file, since the note belongs to this
    unit.
- **`w2-wrapup`:**
  - `judge` makes `chatterbox-v3`'s verdict final (WER bar 0.15).
  - The research note should carry erratum 2's `pkuseg` finding and the clipping in `p01`.
- **The `window-runner` owner:** `find_baseline` uses `window_key` `(date, part)`, which skips
  window 1 when window 2 runs on the same date. Compare `(date, n, part)`, or wire
  `Machine.baseline` to the setting `gpu.idle_baseline` [1].
- **The `gpu-readings` owner:** every run logs "WSL nvidia-smi version query unavailable
  (not_measurable): unexpected nvidia-smi output: no 'NVIDIA-SMI ... Driver Version ... CUDA
  Version' header". The WSL version parse doesn't match this driver's output (617.68).
- **M4, the `chatterbox-v3` adapter:**
  - Provide `pkuseg`'s model from a pinned copy under `E:\AI Models`, or build the segmenter
    only for `zh`.
  - Load `Cangjie5_TC.json` from the snapshot, not through `hf_hub_download(cache_dir=<snapshot>)`.
  - Consider running hosts with no network.
  - The record also has the speed and memory figures: RTF 0.68, about 4.5 GB VRAM and 3.6 GB
    RAM at rest.
- **The owner:**
  - Link the request note from `STATUS.md`.
  - Decide whether `pkuseg`'s 34.6 MB download in VoxPop's WSL cache should move to
    `E:\AI Models`.
  - Listen to `a1.p01.flac`.
  - Re-measure the idle baseline without RoboStock.
  - Commit.
