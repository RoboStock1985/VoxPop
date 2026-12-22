# Spec errata: w1-golden

Window `20261216-w1`, steps `golden_a`, `golden_b` and `known_bad` (SPEC §15.10, §17.4, §17.7).
All decisions are Claude's, for the owner to review.

## 1. The CPU judge can't decode any file: faster-whisper 1.2.1 and PyAV 19 don't fit (§17.4 `golden_b`, §16)

- **Problem:** the `nq` environment pins `faster-whisper==1.2.1` and `av==19.0.2`
  (`setup/envs/nq/requirements.lock.txt`).
  - `backends/faster_whisper.py:526` passes the audio path to `whisper.transcribe`.
  - faster-whisper's `decode_audio` then calls `av.open(..., metadata_errors="ignore")`, and
    PyAV 19 no longer accepts that keyword.
  - So every `asr.transcribe` fails with `internal`: "TypeError: open() got an unexpected keyword
    argument 'metadata_errors'". In `golden_b` that was 30 of 30 (`golden_b/logs/hosts.log`).
  - The judge's load is fine: large-v3 `cpu_int8` loaded in 17.5 s (warm-up 5.5 s), RSS
    3,637 MiB, peak 3,742 MiB, with no CUDA touched (libcuda not mapped, `/dev/dxg` not opened).
  - The fake tests didn't catch this, because they never decode a real file through PyAV.
- **Decision:**
  - Run B is complete, so `golden_b` keeps its `pass`.
  - §17.4's "rtf_cpu under load" is **not measured**; the reason is above.
  - I didn't patch it, because the backend and the env lock belong to other units.
  - The fix belongs to the `backend-faster-whisper` or `env-nq` owner (see the done file's
    follow-ups). It **blocks `w1-nq-probe`**: `nq_gpu` and `nq_cpu` would fail every file in the
    same way.

## 2. `golden_b` reports the CPU judge as `pass` with nothing transcribed (§17.4)

- **Problem:** `step.json` `measurements.cpu_judge` says `state: pass`, `transcribed: 0`,
  `skipped: 0`, and `under-load.json` holds the 30 errors in `judge.errors`.
  - `judge_one` records a non-fatal worker error on the judge but leaves its state `pass`.
  - Someone reading only the step's summary would miss the failure.
- **Decision:** read it as failed (item 1). The `window1-steps` owner should mark a judge that
  transcribed nothing as `fail`, or `not_measurable`, and show it in the step's reason.

## 3. Runs A and B are bit-identical, so every tolerance falls to its floor (§15.10, §17.7)

- **Finding:**
  - All 30 run B cells have the same FLAC SHA-256 and frame count as run A.
  - The 6 in-process repeats (g05 and g08, three seeds each) match too.
  - The 10 capability "default" pairs (`exaggeration` 0.5 and `cfg_weight` 0.35 are the same
    request) match as well.
  - Different seeds of the same item always differ (10 of 10 items have 3 distinct outputs).
- **What follows:**
  - s_c = 0 in every cell for `duration_s`, and for `wer` and `cer` once the same judge
    transcribes the same audio. So tol_m = floor_m: duration max(0.10 s, 3 %), WER 0.02, CER 0.01.
  - Using §17.7's pairs, the determinism class should come out `seed_reproducible`: SS_in and
    SS_x are identical, and DS isn't.
  - §15.10 says `audio_sha256` is "provenance only, never compared". The class is still
    decided from samples (within 1e-4), as §17.7 says.
- **Decision:** no change. This is recorded for `w1-decide`. "A against B gives the spread"
  measures a spread of zero on this machine and stack, so the floors carry the tolerance.

## 4. `hit_token_cap` and `speech_tokens` are null in `renders.json` (§15.10, §15.4)

- **Problem:** `gpu_worker` still drops the adapter's `engine` block (the open follow-up from
  `w1-parity-smoke`).
- **Found:** each step's `logs/hosts.log` has one `chatterbox-en telemetry {...}` line per render,
  in render order: 114 in `golden_a` and 30 in `golden_b`.
  - No render hit the token cap.
  - `speech_tokens` peaks at 554 in `golden_a` and 369 in `golden_b`.
  - `max_token_run` peaks at 9 in `golden_a` and 5 in `golden_b`.
- **Decision:** until `gpu_worker` passes `engine` through, `w1-decide` takes these per-cell
  values from the host logs, matching them 1:1 in render order.

## 5. Some renders go over full scale and are written clipped (§15.10 regression rule 1)

- **Finding:** these renders have samples at or past ±1.0:
  - `golden_a`: 46 of 114 (A 11, A_repeat 3, capability 20, safe_length 12);
  - `golden_b`: 11 of 30.
- The most in one render is 9 samples, and 102 in all for `golden_a`. The highest peak is
  +1.2 dBFS.
- `save_output` writes them clipped at full scale and counts them. Nothing is rescaled.
- **Decision:** kept as recorded. §15.10 only asks that the audio be finite and non-empty, so
  this isn't a parity failure, and ChapterStream gets the same model output.
- The M1 take path should decide on a limiter or peak normalisation before the 24-bit write (a
  follow-up).

## 6. `golden_a`'s `rss_hwm_mb` isn't the process peak (§17.4 RAM figures)

- **Problem:** `step.json` `measurements.rss_hwm_mb` is 3,080.3 MiB, but the load reply's
  `rss_peak_mb` is 5,309.3 MiB.
  - `gpu_worker` resets `VmHWM` before each call (`/proc/self/clear_refs`).
  - So the step's end-of-run `VmHWM` is the last render's peak, not the process's.
- **Decision:** report the loading peak from the load reply (5,309.3 MiB in A and in B) and
  name the 3,080 MiB figure as "last call's peak".

## 7. How "RoboStock stays idle" was checked while our host ran (owner's decision of 2026-12-16)

- **Problem:** while a VoxPop host is generating, the card-wide utilisation is ours.
  - Windows `nvidia-smi.exe` shows `[N/A]` memory per process under WDDM.
  - It also can't attribute utilisation to RoboStock's PID.
- **Decision:** I used Windows' read-only performance counters every ~30 s through both GPU
  steps:
  - `\GPU Engine(pid_31760*)\Utilization Percentage`
  - `\GPU Process Memory(pid_31760*)\Dedicated Usage`
- RoboStock's worker stayed at **0.0 %** and **1,161.7 MiB** the whole time (15:16–15:33 UTC),
  so no wait was needed.
- I suggest the guard use these counters for an allowed foreign process (a follow-up).

## 8. G1's utilisation limit once the baseline exists (M0-PLAN G1)

- **Problem:** before `golden_b`, five samples read 7–20 % (and a recheck 0–23 %). That would be
  "busy" under the pre-baseline 10 % rule. No compute engine on Windows was above 1 %: it was
  desktop graphics.
- **Decision:** applied G1's after-window-1 rule: the idle baseline's p95, 18 %, plus 10 points,
  which is 28 %. Memory was at the 2,676 MiB baseline, and the guard said `clear` at the context
  (78 MiB foreign in `golden_a`).
