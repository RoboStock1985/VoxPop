# GPU window 2: request (engine spikes)

Written 2026-12-16 at about 17:15 UTC by the build unit `w2-spike-chatterbox-v3` (M0-PLAN unit
137), under SPEC §17.1 and §17.5. The owner is away, so the standing permission below stands in
for the go-ahead (M0-PLAN G2, D10). The status at the end says what has happened so far; each
later w2 unit adds its own status line.

## The window

- **Window id:** `20261216-w2` (UTC date, `-w2`), plan `w2` (SPEC §17.5), run by
  `tools/gpu_window.py run --window <id> --plan w2`, one `--only <step>` per build unit
  (window2-steps' follow-up).
  - The go-ahead flag `VOXPOP_GPU_WINDOW` is that UTC date (M0-PLAN E11). If a later spike
    starts on a later UTC day, it runs as `<YYYYMMDD>-w2b` with its own preflight (D10).
  - Evidence: `C:\Users\david\Music\VoxPop\Lab\gpu-windows\20261216-w2\` (`window.json`, one
    folder for each step, `spikes\<engine>.json`).
- **Steps** (§17.5), with estimates (the in-window caps are §17.6's):

  | Step | What | GPU | Estimate (cap) | Build unit |
  |---|---|---|---|---|
  | `preflight` | the go-ahead; no VoxPop process; the lease free; the kernel log readable; the card idle by the guard (window 1's baseline); the owner kit, or D13's `r01-builtin` as the clones' reference; each spike environment's full check (`chatterbox-v3`, `qwen3tts`, `voxcpm2`, `zonos3`, `nq`) | no CUDA | 15 min | `w2-spike-chatterbox-v3` |
  | `spike_chatterbox_v3` | `chatterbox-v3` in process, `from_local(<snapshot>, "cuda", t3_model="v3")` at `ab55923c…`, `language_id` `en`, cloned from `r01-builtin`, parity's settings; `g01` warm-up, then `p01` in pieces of at most 350 characters. Overrides: none, then TF32 and the watermarker on CUDA | yes | 15 min (45 min) | `w2-spike-chatterbox-v3` |
  | `spike_qwen3tts` | Qwen3-TTS 1.7B Base in process, bfloat16, `non_streaming_mode=True`, `p01` in one call | yes | 15 min (45 min) | `w2-spike-qwen3tts` |
  | `spike_voxcpm2` | VoxCPM2 in process, no denoiser, "ultimate" cloning; then `optimize` off | yes | 15 min (45 min) | `w2-spike-voxcpm2` |
  | `spike_zonos3_cuda` | Zyphra's CUDA server on 127.0.0.1:8686, JIT on first start, memory ratio 0.5 then measured; then `--attn fi` | yes | 60 min (2 h) | `w2-spike-zonos3-cuda` |
  | `spike_zonos3_ggml` | the ggml-CUDA server on 127.0.0.1:8687 (built, SHA-256 `3c19622b…`) | yes | 30 min (90 min) | `w2-spike-zonos3-ggml` |
  | `judge` | the CPU judge (`nq`, `large-v3`, `cpu_int8`) on each `p01`: WER and CER against §17.6's 0.15 bar | no | 15 min | `w2-wrapup` |
  | `wrap_up` | no VoxPop process left; the lease free; memory back; `window.json` closed | no | 10 min | `w2-wrapup` |

- **Whole session:** 3 to 4 hours, of which about 2.5 hours uses the GPU, if every spike runs to
  its estimate; at most about 6 h 30 min if every spike reaches its cap (§17.5 estimates 4–6 h).
- **After the window, with no GPU** (`w2-wrapup`): `judge`, `wrap_up`, then
  `gpu_window.py report` drafts the research note `docs/research/<YYYY-MM-DD>-gpu-window-2.md`
  with every engine's verdict (§17.6).

## The owner's tasks

- **Before (about 5 min):** stop ChapterStream's GPU services (its Chatterbox pool, Whisper and
  the LLM service) and LyreBird; close other GPU users (ComfyUI, games, video, models loaded in
  Ollama); keep the PC awake on mains power. RoboStock's worker may stay while it's idle (the
  owner's decision of 2026-12-16, below).
- **During:** be on hand to restart WSL if VoxPop reports a wedged GPU. VoxPop never restarts
  WSL (§0 rule 11). With the owner away, a wedged GPU stops the window as blocked, with the lease
  left held (G5).
- **After (about 20 min):** listen to each spike's `p01` (`<step>\a<k>.p01.flac`) next to its
  verdict; the verdicts on speed are recorded, never judged (§17.6). Optional: record the owner
  kit (§17.3), so the spikes can be re-run on the owner's own `r01` in M4.

## If something goes wrong (§17.1, §10)

- A fatal CUDA error is a device incident: the window's GPU steps stop, hosts stop, VRAM settles,
  and the owner decides whether to continue (`--continue-after-incident` runs a canary first).
- A hung process is never killed; the window stops and the owner chooses.
- If VRAM doesn't settle, the GPU is wedged: the window stops and waits for the owner's WSL
  restart.
- A spike that reaches its cap stops at its next safe point, never by a kill: state `fail`,
  reason `timebox`, verdict `blocked` (§17.6). A spike that fails is a result, not a stop (D14).
- Steps not reached are `not_run`, with the reason. The window changes only VoxPop's own records.

## The go-ahead

The question: **may VoxPop run window 2 (`<UTC date>-w2`, plan `w2`) on the RTX 5090 now?**

The owner is away. The standing permission stands in for the reply (G2, D10). Quoted verbatim
from `docs/STATUS.md`:

- 2026-12-08, late: "you can run GPU tests and make the lyre bird changes. you should be able to
  manage almost everything without the paid API calls."
- 2026-12-15, about 16:50 UTC: "Pause the work for now, I'll continue later and you can do all
  tests including GPU."
- 2026-12-15, 19:08 UTC: "continue VoxPop" (the restart of the build, including the real-GPU
  units).
- 2026-12-16, about 14:45 UTC, on RoboStock's worker holding an idle CUDA context: "Let VoxPop
  run alongside it." (STATUS.md, Machine notes: the worker, PID 31760, may keep its idle context
  and is never touched; if it becomes active, VoxPop starts no new model load or generation and
  waits between steps, recording the wait; any other app on the card still blocks.)

The rules that come with it: check the card is idle first (G1); one GPU process at a time; never
`wsl --shutdown`; never kill a process VoxPop didn't start; no paid calls; no commits.

There is no reply specific to window 2, so `run` records none: `window.json`'s go-ahead says "no
reply recorded: the standing permission applies (D10)".

**The idle baseline** is window 1's (`20261216-w1`, 15:02 UTC): 2,676 MiB, utilisation p95
18 %. It includes RoboStock's idle context, so it should be measured again on a truly idle card
later (`gpu_window.py run --window <id> --only idle_baseline`).

## Status

- **2026-12-16, about 17:12 UTC, G1 (`w2-spike-chatterbox-v3`, read-only):** idle with
  RoboStock's worker allowed.
  - Windows `nvidia-smi.exe`, 5 samples 1 s apart: utilisation 1–6 %, memory.used
    2,802–2,845 MiB of 32,607 MiB, P8, 16–28 W. The only compute-only (type `C`) context was
    PID 31760, RoboStock's worker. WSL's `nvidia-smi` agreed: 2,806 MiB, 0 %.
  - Windows `Win32_Process` scan: no LyreBird, ComfyUI or ChapterStream GPU server.
    ChapterStream's backend (`uvicorn main:app` on port 8000, PID 41308) and Ollama
    (`ollama.exe serve`) ran with no context on the card, as in window 1. RoboStock's API, web
    front end, Postgres and its CPU test runs were up; none holds a context.
  - WSL `/proc` scan: no foreign GPU process and no VoxPop process.
- **`preflight`: pass** (17:13:20 to 17:20:26 UTC, window `20261216-w2`).
  - The go-ahead `VOXPOP_GPU_WINDOW=20261216`; no reply recorded, so the standing permission
    applies (D10). No VoxPop process; the lease free; the kernel log readable.
  - The card idle **by D11's test, not window 1's baseline**: the tool doesn't find a baseline
    measured on the same UTC day by another plan (errata `w2-spike-chatterbox-v3` 1). D11's test
    (no foreign app, Windows memory at most 4,096 MiB) passed at about 2,800 MiB.
  - Owner kit: none, so D13 applies; the clones use window 1's `r01-builtin`
    (`20261216-w1/parity_smoke/r01-builtin.flac`).
  - Environments' full checks: `chatterbox-v3`, `voxcpm2` and `nq` pass. Two fail, which makes
    their spikes not ready (each is blocked on its own, D14; the preflight still passes):
    - `qwen3tts`: "no JSON from envcheck (exit 0): /bin/sh: 1: sox: not found / SoX could not be
      found!" A package prints SoX's warning on stdout when imported, which breaks envcheck's
      JSON. For `w2-spike-qwen3tts`.
    - `zonos3`: "files: hash mismatch .../envs/zonos3/lib/python3.12/site-packages/build_backend.py".
      For `w2-spike-zonos3-cuda` (and the ggml path, which checks the same environment).
  - Spike readiness: `spike_chatterbox_v3` and `spike_voxcpm2` ready.
- **2026-12-16, 17:21 UTC, G1 again before `spike_chatterbox_v3`:** utilisation 0 %, memory.used
  2,773 MiB, P8, 14 W; RoboStock's worker the only type `C` context; no LyreBird, ComfyUI,
  ChapterStream GPU server or WSL GPU process. A `robocopy` of `C:\repos\ComfyUI\models` to
  `E:\AI Models\ComfyUI\models` (started 17:18 UTC, not by VoxPop) was copying files; it uses no
  GPU, but it may slow disk reads during the spike.
- **`spike_chatterbox_v3`: pass, verdict `works` (provisional until `judge`)** (17:21:59 to
  17:26:44 UTC; 4.7 of 45 min). Record: `...\20261216-w2\spikes\chatterbox-v3.json`.
  - The real lease, `gpu_window:20261216-w2:spike_chatterbox_`, acquired at once and held
    284.6 s. The guard before the context: clear by D11's test (Windows 2,697–2,786 MiB).
  - Attempt 1, the stock settings (no override), worked, so the TF32 and watermarker-on-CUDA
    attempt didn't run. `from_local(<snapshot>, "cuda", t3_model="v3")` at `ab55923c…`, model
    revision `5bb1f6ee…`, torch 2.12.1+cu130, chatterbox 0.1.7; parity's settings
    (`cfg_weight` 0.35, `exaggeration` 0.5, temperature 0.8, top_p 0.92, min_p 0.08,
    repetition penalty 1.2); cloned from `r01-builtin`.
  - CUDA confirmed: the parameters on CUDA and `torch.cuda.is_initialized()` true.
  - Times: first start 121.9 s (load 56.4 s, conditionals from `r01-builtin` 37.8 s, including
    numba's first compiles), warm-up `g01` 9.4 s for 2.72 s of audio.
  - `p01`: 1,086 characters, 201 words, 4 pieces of at most 350 characters; 57.16 s of audio in
    38.95 s, **RTF 0.681**. The output peaks at 1.0, with 117 clipped samples (recorded).
  - VRAM peak 4,451 MB in process (`max_memory_reserved` 3,992 MB plus a 459 MB context);
    device-wide delta 4,704 MiB. RAM: 5,405 MB at the loading peak, 3,576 MB after 60 s at rest.
  - No cache leak under `~/.cache`, `~/.nv` or `~/.triton`. VRAM settled (2,640 MiB) and the lease
    was released. No incident.
  - **Not fully offline:** loading V3's multilingual tokenizer builds its Chinese segmenter
    (`spacy_pkuseg`), which **downloaded `spacy_ontonotes.zip` (34.6 MB) from GitHub** into
    VoxPop's own cache (`~/.local/share/voxpop/cache/chatterbox-v3/home/.pkuseg/`).
    `HF_HUB_OFFLINE` doesn't stop it. It's left there and flagged for the owner; M4 must
    pre-provision it under `E:\AI Models` or skip it for languages other than Chinese (errata
    `w2-spike-chatterbox-v3` 2).
  - `w2-wrapup`'s `judge` makes the verdict final: `works` needs `p01` at WER 0.15 or lower.
