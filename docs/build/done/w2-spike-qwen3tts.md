# Done: w2-spike-qwen3tts

Window 2's Qwen3-TTS 1.7B Base spike, run for real on the RTX 5090 on 2026-12-16 between 17:43 and
17:49 UTC in window **`20261216-w2`**, after a small envcheck fix and a re-run of the window's
preflight. Every decision is Claude's, owner to review; details are in
`docs/build/spec-errata/w2-spike-qwen3tts.md`.

## What was done

- **G1 (17:32 UTC, read-only), idle with RoboStock's worker allowed:**
  - Windows `nvidia-smi.exe`: 0–8 % and 2,755–2,791 MiB in 5 samples. The only Python on the
    card was PID 31760, RoboStock's worker (allowed by the owner while idle; never touched).
  - The `Win32_Process` scan found no LyreBird, ComfyUI or ChapterStream GPU server.
    ChapterStream's backend (41308) and Ollama ran with no context on the card. A `robocopy` of
    ComfyUI's models to `E:\AI Models` (not VoxPop's) was running; it uses no GPU.
  - WSL `/proc`: no GPU work, no process with `libcuda.so` mapped, no VoxPop process.
  - Re-checked at 17:42 before the spike: 0 %, 2,580–2,588 MiB.
- **Why the spike wasn't ready, and the fix** (errata 1–2):
  - The first preflight (17:15) recorded `qwen3tts`'s full check as "no JSON from envcheck".
    The quoted SoX warning was on stderr and harmless. The real cause was on stdout: importing
    `qwen_tts` prints a "flash-attn is not installed" banner before envcheck's JSON.
  - `engine/voxpop_engine/envcheck.py` gained `stdout_to_stderr()`: while the checks run,
    `sys.stdout` and file descriptor 1 both go to stderr, so stdout carries only the JSON.
  - The SoX binary isn't needed: only the 25 Hz tokenizer imports `sox`, and the Base model uses
    the 12 Hz tokenizer in its snapshot's `speech_tokenizer/`.
- **The preflight, re-run: pass** (17:34:28 to 17:42:23 UTC; erratum 3).
  - The first preflight was moved aside to `preflight.aside-1/` by the tool. Nothing was deleted.
  - Full checks: `chatterbox-v3`, `qwen3tts`, `voxcpm2` and `nq` pass; `zonos3` still fails.
  - `spike_qwen3tts` and `spike_voxcpm2` are ready.
- **`spike_qwen3tts`: pass, verdict `works`** (provisional until `judge`).
  - It ran from 17:43:03 to 17:49:10 UTC, 6.1 of its 45 min, under the real lease (wait 0.01 s,
    held 366.9 s).
  - There's one attempt, with the stock settings and no overrides.
  - `cuda_ok`: true. The parameters were on CUDA and `torch.cuda.is_initialized()` was true.
  - Load: `from_pretrained(<snapshot>, device_map="cuda:0", dtype=bfloat16)`, offline.
  - Times: first start 97.3 s, load 55.8 s, warm-up (`g01`) 8.1 s. Building the voice-clone
    prompt took 28.5 s and isn't counted in any line.
  - The clone is from `r01-builtin`'s first two sentences (D13). The clip was cut at 4.42 s of
    13.84 s by character share, which is an estimate (erratum 6).
  - `g01`: 2.40 s at 24 kHz. It's finite, peaks at 0.578 and has no clipping.
  - `p01`: 1,086 characters, 201 words, one call with `non_streaming_mode=True`. It made 50.32 s
    of audio in 94.08 s, **RTF 1.87**, slower than real time. It's finite, peaks at 0.648 and
    has no clipping.
  - VRAM: `max_memory_reserved` 5,102 MB. The script's context reading came out 0, so the
    record's in-process peak is 5,102 MB. The tool's device-wide delta was **5,765 MiB**
    (2,579 → 8,344), which is the better upper figure (erratum 4).
  - RAM: 4,631 MB at the loading peak and 2,874 MB at rest (after 60 s).
  - `cache_leaks` is empty. VRAM settled (2,588 → 2,582 MiB in 2.3 s), the lease was released
    and there was no incident.
  - Afterwards no VoxPop process remained, and the card was back at 2,596 MiB.

## Files

- Edited: `engine/voxpop_engine/envcheck.py` (unit `env-control`'s file, erratum 1):
  `import contextlib`, the new `stdout_to_stderr()`, and `main()` running the checks inside it.
- `docs/build/spec-errata/w2-spike-qwen3tts.md` (6 items) and this file.
- Outside the repo, the window's records (written by `gpu_window.py`) are in
  `C:\Users\david\Music\VoxPop\Lab\gpu-windows\20261216-w2\`:
  - `preflight\`, the re-run, and `preflight.aside-1\`, the first preflight;
  - `spike_qwen3tts\`: `step.json`, `spike.json`, `a1.g01.flac`, `a1.p01.flac`, `attempt-1\`
    (job, result, `spike.log`), `logs\` and the cache listings;
  - **`spikes\qwen3tts.json`**;
  - `window.json` and `telemetry.jsonl`, both updated.

## Tests

1. The qwen3tts envcheck, standard mode, by hand in WSL with `CUDA_VISIBLE_DEVICES=""`:
   - before the fix, stdout began with the flash-attn banner;
   - after it, stdout parses as JSON, with state `pass` on all 7 checks, rc 0.
2. `py.sh -m pytest -q -p no:cacheprovider tests/test_hygiene.py tests/test_env_clone.py`:
   **13 passed**.
3. `MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w2 --plan w2 --only preflight`
   - **rc 0**: "window 20261216-w2: preflight pass" (8 min).
4. **The unit's test:**
   `MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window $(date -u +%Y%m%d)-w2 --plan w2 --only spike_qwen3tts`
   - **rc 0**: "window 20261216-w2: spike_qwen3tts pass" (6 min).
5. `py.sh -m pytest -q -p no:cacheprovider tests/test_gpu_window_w2.py tests/test_setup_scripts.py`:
   **14 passed, 1 failed**.
   - The failure is the known flake `test_a_hung_server_is_never_killed`, whose final
     `lab.lock_free()` fails after the test's own cleanup. It's listed in
     `docs/build/followups-open.md` for the `window2-steps` owner.
   - Run alone, it failed again the same way.
   - It runs no envcheck and doesn't touch this change.
- The FLACs were also checked read-only with soundfile in `control`: both are 24-bit at
  24 kHz and finite, with the peaks above.
- No full T0 run (26 min). The change is limited to envcheck's `main()`, and every test that
  imports envcheck passed (test 2).

## Acceptance: met

`spikes/qwen3tts.json` holds the verdict `works` (provisional, pending `judge`'s WER) and its
measurements (§17.6 schema 1).

## Status line for the request note

The request note `docs/research/2026-12-16-gpu-window-2-request.md` belongs to
`w2-spike-chatterbox-v3`:

> 17:34–17:42 UTC: preflight re-run after the envcheck stdout fix; pass, `qwen3tts` ready.
> 17:43–17:49 UTC: `spike_qwen3tts` pass, verdict `works` (provisional), RTF 1.87, 5.1 GB
> reserved (5.8 GB device delta), no incident.

## Decisions (errata items in brackets)

- envcheck now sends stdout to stderr while its checks run [1].
- The missing SoX binary and flash-attn don't block this spike [2].
- The preflight was re-run rather than its record edited by hand; the old one is kept aside [3].
- The record keeps the in-process VRAM method, and the device delta is reported beside it [4].
- A provisional `works` meets the acceptance; `judge` finalises it [5].
- The clone used `r01-builtin`, cut by character share [6].

## Follow-ups

- **Taken from the dependencies:**
  - From `w2-spike-chatterbox-v3`, done:
    - `qwen3tts`'s failing full check is fixed (erratum 1) and now passes;
    - the status line is above.
  - From `w2-env-qwen3tts`, done:
    - the spike script's first real run needed no change: `dtype=` and `generate_voice_clone`
      worked as written;
    - `envcheck --mode full` for `qwen3tts` was exercised by the preflight and passed.
  - Left for their owners, as `w2-spike-chatterbox-v3` assigned them:
    - `zonos3`'s hash mismatch: the zonos3 spike units;
    - `find_baseline`'s `window_key`: the `window-runner` owner. The guard still runs on D11's
      fallback;
    - the WSL `nvidia-smi` version parse: the `gpu-readings` owner. It's still logged every run;
    - chatterbox-v3's M4 items: M4;
    - the owner's list.
- **`w2-spike-voxcpm2`:** ready by the re-run preflight. The window is still `20261216-w2`
  until 23:59 UTC.
- **`w2-wrapup`:**
  - `judge` makes `qwen3tts`'s verdict final (WER bar 0.15) from `a1.p01.flac`.
  - The research note should give:
    - RTF 1.87, without flash-attn and in non-streaming mode;
    - the 28.5 s voice-clone prompt build;
    - both VRAM figures (5,102 MB reserved, 5,765 MiB device delta);
    - the 0 MB context reading (erratum 4).
- **The `env-control` owner (envcheck):** add a T0 test that a module printing on import leaves
  envcheck's stdout as pure JSON.
- **M4, the `qwen3tts` adapter:**
  - Cache the voice-clone prompt per voice. It costs 28.5 s to build.
  - Speed: RTF 1.87 is slower than real time. Try flash-attn for sm_120 (a build, recorded as
    an override), or other `attn_implementation` values, and streaming mode.
  - Silence or route qwen-tts's import-time prints (flash-attn, SoX) in the host's log.
  - Measure the CUDA context once per engine, e.g. from `torch.cuda.mem_get_info` deltas
    (erratum 4).
- **The owner:**
  - Listen to `spike_qwen3tts\a1.p01.flac`; the clone is of the built-in voice.
  - Review and commit the envcheck change.
