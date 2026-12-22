# Done: w1-parity-smoke

GPU window 1's `parity_smoke` (SPEC §17.4; M0-PLAN G1, D13) and the T2 smoke test, in window
`20261216-w1`. It ran on 2026-12-16 alongside RoboStock's idle worker, as the owner decided ("Let
VoxPop run alongside it.").

## What was run

- **G1, read-only,** 15:04 UTC and again at 15:08:51.
  - Utilisation was 0–1 % (5 samples each time). Memory was 2,724–2,726 MiB, then 2,691 MiB; the
    baseline is 2,676.
  - The only compute-only context was RoboStock's worker (PID 31760). It is allowed while idle, and
    it stayed idle throughout.
  - Nothing ran in WSL. No LyreBird, ComfyUI or ChapterStream GPU servers were running.
    ChapterStream's backend (PID 41308) and Ollama ran with no context on the card. No wait was
    needed.
- **`parity_smoke`: pass,** 15:05:25–15:08:00 UTC (155 s).
  - It held the real lease, waited 0.007 s, and released it.
  - The guard said `clear` at the run's start (23 MiB foreign) and before the context (25 MiB
    foreign, mean utilisation 0.4 %).
  - A fresh `chatterbox` host (PID 53020; torch 2.12.1+cu130, python 3.12.13) was `ready` with
    `cuda_initialized: false`.
  - It loaded `chatterbox-en` (rev `5bb1f6ee…`, `fp32_tf32`, patch set `chatterbox-parity-1`, P3–P5
    installed), using the built-in conditionals (D13: no owner kit, so no `voice.prepare`).
  - It rendered `g01` with the smoke seed (531,946,401), then `r01-builtin`: r01's text on the
    built-in voice, seed 1,422,557,186, for window 2's clones. The reference is recorded in
    `window.json` `decisions.reference`.
  - It rested 60 s loaded and idle, then unloaded. The host exited with code 0 (`EXIT_OK`), and
    VRAM settled.

| Figure | Value |
|---|---|
| start (spawn to `ready`) | 7.79 s |
| load (guard + import + build 16.68 s + warm-up) | 62.61 s |
| warm-up | 28.07 s |
| `g01` generation | 2.255 s for 2.44 s of audio, RTF 0.924 |
| `r01-builtin` generation | 9.14 s for 13.84 s of audio, RTF 0.660 |
| device memory before CUDA | 2,710 MiB |
| after the context | not measured: `null` (errata 1; derived about 630 MiB for the context) |
| after the weights (and warm-up) | 6,716 MiB |
| peak | 7,031 MiB |
| after unload (60 MiB still reserved) | 3,402 MiB |
| settle after exit | 6,990 → 2,691 MiB in 2.4 s (`settled`; baseline 2,676) |
| torch `vram_model_mb` / reserved after load | 3,248 MiB |
| `max_memory_reserved`: `g01` (step figure) / host peak (`r01-builtin`) | 3,308 / 3,648 MiB (errata 3) |
| RAM `VmHWM` after load (loading peak) | 5,329.4 MiB |
| RAM `VmRSS` after 60 s loaded and idle | 3,104.6 MiB (errata 4) |

- **Patch telemetry,** from `logs/hosts.log`. `step.json`'s `patch_telemetry` is null (errata 2).
  - `chatterbox-parity-1`, `tf32` true, watermark on `cuda`, `conds_cache_hit` true, `cfg_weight`
    0.35 requested and applied.
  - `g01`: 62 speech tokens; `max_new_tokens` 1000 → 256 (P4 cap); `hit_token_cap` false;
    `max_token_run` 1.
  - `r01-builtin`: 347 speech tokens; `max_new_tokens` 1000 (no reduction); `hit_token_cap` false;
    `max_token_run` 2.
- **Outputs:** 24 kHz mono, 24-bit FLAC, all samples finite.
  - `g01.flac` peaks at −0.2 dBFS with no clipping.
  - `r01-builtin.flac` peaks at +0.31 dBFS, with 9 clipped samples (errata 5).
- **Afterwards:** no VoxPop process was left in WSL, and the lease was released. RoboStock's worker
  was not touched. There was no incident. The kernel log has no NVRM or Xid line.
- **Evidence:** `C:\Users\david\Music\VoxPop\Lab\gpu-windows\20261216-w1\parity_smoke\`: `step.json`,
  `renders.json`, `g01.flac`, `r01-builtin.flac`, `logs\hosts.log` and `logs\kernel.log`.
  `window.json` has `parity_smoke: pass` and run 2.

## Files

- `docs/build/spec-errata/w1-parity-smoke.md` (items 1–7)
- `docs/build/done/w1-parity-smoke.md` (this file)

No code changed. This unit owns no files.

## Tests

Both were run from Git Bash on 2026-12-16, with `$(date -u +%Y%m%d)` = `20261216`.

- `... gpu_window.py run --window 20261216-w1 --plan w1 --only parity_smoke` gave exit 0:
  "parity_smoke pass".
- `... py.sh -m pytest -q tests_gpu --gpu -k parity`, as listed, gave exit 0 but "1 skipped". The
  test was skipped as `not_run` because `~` in the default app home isn't expanded (errata 6).
- Re-run with the same default spelled out, `VOXPOP_HOME=/home/david/.local/share/voxpop` and
  `WSLENV=VOXPOP_GPU_WINDOW/u:VOXPOP_HOME/u`: **1 passed**, 4 deselected (22.6 s). The gate's lease
  and guard both passed.

## Decisions (Claude, owner to review; details in the errata)

- "After the context" is left null, with a derived estimate here (errata 1).
- The patch telemetry is taken from the host log while `gpu_worker` drops the `engine` block
  (errata 2).
- The smoke figure for `max_memory_reserved` is `g01`'s. The host peak, `r01-builtin`'s 3,648 MiB,
  is reported beside it (errata 3).
- Host RAM: the loading peak is the `load` reply's `VmHWM`; "at rest" is `VmRSS` after 60 s
  (errata 4).
- `r01-builtin`'s slight clipping is kept as recorded and flagged for window 2 (errata 5).
- `tests_gpu/conftest.py` was not edited, since it isn't this unit's file. The T2 test was run with
  `VOXPOP_HOME` spelled out (errata 6).
- G1 was applied under the owner's RoboStock decision, as in `w1-preflight-baseline` (errata 7).

## Follow-ups

- **Done from the dependencies:**
  - `w1-preflight-baseline`: check that RoboStock's worker is still idle before the model load. It
    was idle at 15:04, and the guard said `clear` at 15:05:40, so there was no wait.
  - `w1-preflight-baseline`: check ChapterStream's backend and Ollama. Both had no context on the
    card, and the guard saw 25 MiB foreign. The window didn't cross midnight.
  - `backend-chatterbox`'s first real `load` and `tts.generate`, checked:
    - `vram_model_mb` is 3,248 and `warmup_s` 28.07;
    - the output converts (finite, 24-bit FLAC);
    - the sample rate is 24,000;
    - the telemetry log line is present.
- **Left:**
  - `voice.prepare` on `r01`: there is no owner kit (D13). It waits for `parity-v1`.
  - `gpu_worker` (`followups-open.md` row "add the adapter's `engine` block"):
    - pass `engine` in `tts.generate`'s `done`;
    - add `patch_set` to `ready`;
    - report device memory after the context.
    These are for the `gpu_worker` owner. Until they are done, `golden_a` and later steps also
    record `speech_tokens` and `hit_token_cap` as null.
- **New:**
  - **`tests-gpu` owner:** `tests_gpu/conftest.py` `real_app_home()` should call
    `.expanduser()`, so the listed T2 command runs without `VOXPOP_HOME` (errata 6).
  - **`hostenv` or the `chatterbox` host env owner:** the host's `XDG_CACHE_HOME`
    (`~/.local/share/voxpop/cache/chatterbox/xdg`) doesn't exist when the host starts. Perth
    (the watermarker) warns "Specified kernel cache directory could not be created! This disables
    kernel caching." Create the directory before spawning the host. This is harmless for now.
  - **Window 2's clone units:** `r01-builtin.flac` has 9 clipped samples (+0.31 dBFS). If the
    clone preparation doesn't normalise, use a copy with its peak normalised to −1 dBFS. Don't
    touch the original (errata 5).
  - **`w1-golden` and the later window-1 units** (same UTC day, `20261216-w1`):
    - run G1 before each step;
    - RoboStock's worker (PID 31760) still holds its idle context: wait between steps if it
      becomes active;
    - the 28 s warm-up and 63 s load recur in each fresh host.
  - **`w1-decide` and the window note:** host RAM is 5,329 MiB at the loading peak and 3,105 MiB at
    rest. VRAM is 3,648 MiB at torch's reserved peak and about 4.3 GB device-wide over the
    before-CUDA reading.
