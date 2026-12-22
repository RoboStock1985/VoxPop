# Done: w1-golden

This unit ran GPU window 1's `golden_a`, `golden_b` and `known_bad` (SPEC §15.10, §17.4, §17.7;
M0-PLAN G1, D13) in window `20261216-w1`, on 2026-12-16 between 15:12 and 15:34 UTC. It ran
alongside RoboStock's idle worker, as the owner decided ("Let VoxPop run alongside it."). The
golden set is `parity-v1-builtin` (provisional): there's no owner kit, so it uses the model's
built-in conditionals (D13).

## What was run

- **G1** at 15:12 UTC before `golden_a`, and again at 15:27–15:28 before `golden_b`. Both were
  read-only.
  - At 15:12, utilisation was 0 % and memory 2,761–2,780 MiB.
  - At 15:27–15:28, utilisation was 0–23 % and memory 2,652–2,732 MiB. That is within the
    baseline's p95 of 18 % plus 10 points (errata 8). The baseline is 2,676 MiB.
  - The only compute context was RoboStock's worker (PID 31760), which is allowed while idle.
  - Nothing was running in WSL: no VoxPop, ComfyUI or LyreBird, and no ChapterStream GPU server.
  - ChapterStream's backend (PID 41308) and Ollama were running but had no work on the card.
  - `known_bad` uses no GPU.
- **RoboStock stayed idle** throughout: 0.0 % and 1,161.7 MiB by its own per-process counters,
  checked every ~30 s (errata 7). No wait was needed.
- **`golden_a`: pass** (15:13:03–15:26:30, host 1, PID 54518).
  - The lease wait was 0.006 s, and the guard said `clear` at the context (78 MiB foreign).
  - It rendered 114 of 114, with none missing:
    - **run A**: 30 cells, g01–g10 × seeds `golden/<item>` attempts 1–3;
    - **6 in-process repeats** of g05 and g08;
    - **capability**: 60 renders. That is `exaggeration` (0.25, 0.5, 0.9) and `cfg_weight` (0.2, 0.35, 0.6)
      on g03, g05, g07, g09 and g10 × 2 seeds.
    - **safe_length**: 18 renders. That is p01 from sentence 1 and from sentence 6, at nominal 200, 350 and 500
      characters, × 3 seeds. The actual cuts were 252/366/447 and 215/378/449 characters;
      1,000 and 2,000 are `not_run` (§17.7).
  - Load took 41.1 s, including an 18.0 s warm-up.
  - Run A's median RTF was 0.741 (range 0.635–0.923), with 183.1 s of audio in 131.2 s of generation.
  - Device peak was 7,329 MiB, and torch reserved up to 3,886 MiB (safe_length).
  - The RAM loading peak was 5,309 MiB (errata 6).
  - VRAM settled from 7,221 to 2,684 MiB in 2.3 s, and the host exited with code 0.
- **`golden_b`: pass** (15:28:35–15:32:35, host 2).
  - The guard said `clear` (0 MiB foreign).
  - **Run B**: 30 of 30, none missing; median RTF 0.732. Load took 42.4 s, with an 18.3 s
    warm-up.
  - **All 30 cells are bit-identical to run A** (errata 3).
  - VRAM settled from 7,139 to 2,704 MiB in 4.3 s.
  - The **CPU judge** (`faster-whisper-large-v3`, `cpu_int8`) ran beside it in an `nq` host.
    - It loaded with no CUDA touched (17.5 s; RSS 3,637 MiB, peak 3,742 MiB).
    - **Every transcription failed**: PyAV 19 doesn't accept faster-whisper's
      `metadata_errors` keyword (errata 1).
    - So **rtf_cpu under load is not measured**, and the step's `cpu_judge.state: pass` is
      misleading (errata 2).
- **`known_bad`: pass** (15:33:32–15:33:52, no GPU). The **K set has 36 items**, built from run A's
  first-seed renders:
  - 10 `truncate_tail`, 10 `insert_gap`, 8 `drop_span` and 8 `repeat_span`;
  - 4 span edits were skipped, because g01-s1 and g06-s1 are under 3 s.
  - Each item has its position, its source and SHA-256s in `planted.json`.
- **Afterwards:**
  - No VoxPop process was left in WSL, and the lease is free (`/proc/locks` is empty).
  - Neither step's `kernel.log` has an NVRM or Xid line.
  - There was no incident, and RoboStock was not touched.
  - `window.json`: preflight, idle_baseline, parity_smoke, golden_a, golden_b and known_bad are
    `pass`. nq_gpu, nq_cpu, v2_smoke and wrap_up are `pending`.
- **Evidence** is in `C:\Users\david\Music\VoxPop\Lab\gpu-windows\20261216-w1\`:
  - `golden_a\`: `step.json`, `renders.json` and 114 FLACs;
  - `golden_b\`: `step.json`, `renders.json`, `under-load.json` and 30 FLACs;
  - `known_bad\`: `step.json`, `planted.json` and 36 FLACs;
  - each with `logs\hosts.log` and `logs\kernel.log`.

## Acceptance

Runs A and B are complete: 30 of 30 cells each, plus the 6 repeats, with no missing cell. The K set
exists, with 36 items. The per-cell judge metrics (`wer`, `cer`, `max_gap_s`, `words_heard`) come
"after the window" (§17.4). They need the judge, which is blocked by errata 1.

## Files

- `docs/build/spec-errata/w1-golden.md` (items 1–8)
- `docs/build/done/w1-golden.md` (this file)

No code changed, because this unit owns no files.

## Tests

All three were run from Git Bash on 2026-12-16, with `$(date -u +%Y%m%d)` = `20261216`.

- `... gpu_window.py run --window 20261216-w1 --plan w1 --only golden_a`: exit 0, "golden_a pass".
- `... --only golden_b`: exit 0, "golden_b pass".
- `... --only known_bad`: exit 0, "known_bad pass".

## Decisions (Claude, owner to review; details in the errata)

- `golden_b` keeps `pass`, because run B is complete. "rtf_cpu under load" is recorded as not
  measured, and the judge failure is reported rather than patched, since those files belong to
  other units (errata 1 and 2).
- The tolerances will be the floors, because A and B don't differ, and the determinism class
  should come out `seed_reproducible` (errata 3).
- `hit_token_cap` and `speech_tokens` are taken from the host-log telemetry lines, 1:1 in render
  order (errata 4).
- Clipped renders are kept as recorded (errata 5).
- The RAM loading peak is the load reply's `VmHWM` (errata 6).
- RoboStock's activity was checked with per-process Windows GPU counters (errata 7).
- G1 used the post-baseline utilisation limit (errata 8).

## Follow-ups

- **Done from the dependencies (`w1-parity-smoke`):**
  - G1 before each GPU step.
  - RoboStock checked between steps and during them. It stayed idle, so there was no wait.
  - The window stayed on the same UTC day.
  - The long load recurs in each fresh host. Here it was 41–42 s with an 18 s warm-up: faster
    than the smoke test's cold 63 s and 28 s.
- **Left:**
  - `gpu_worker` should pass `engine` in `tts.generate`'s `done` (`gpu_worker` owner).
    `golden_a` and `golden_b` still record `speech_tokens` and `hit_token_cap` as null; the host
    logs have them (errata 4).
  - `voice.prepare` and `parity-v1` wait for the owner kit (D13).
- **New, blocking `w1-nq-probe`:**
  - **For the `backend-faster-whisper` or `env-nq` owner:** fix the PyAV clash (errata 1). Either
    of these works:
    - (a) in `backends/faster_whisper.py`, decode the file with soundfile, resample to
      16 kHz mono float32 and pass the array to `transcribe`, so PyAV isn't used;
    - (b) pin `av` to a release whose `open()` still takes `metadata_errors`, then re-lock and
      rebuild `nq`.
  - Option (a) also removes a hidden FFmpeg dependency.
  - Add a T1 test that decodes a real FLAC through the real decode path.
  - Then `w1-nq-probe` can run `nq_gpu` and `nq_cpu`.
  - After the fix, `--only golden_b` can be re-run (about 4 min of GPU; the old folder is moved
    aside and nothing is deleted) to measure rtf_cpu under load. Otherwise, `w1-decide` records
    it as `not_run` with this reason.
- **For the `window1-steps` owner:** a CPU judge that transcribed nothing should be `fail` or
  `not_measurable` and named in the step's reason (errata 2).
  - Consider renaming `rss_hwm_mb` to the last call's peak, or reporting the load peak
    (errata 6).
- **For the `guard` owner:** to check an allowed foreign process's activity, use
  `\GPU Engine(pid_<pid>*)\Utilization Percentage` and `\GPU Process Memory(pid_<pid>*)`
  (errata 7).
- **For M1's take path:** decide on a limiter or peak normalisation for output over full scale
  (errata 5).
- **For `w1-decide`:**
  - golden manifest `parity-v1-builtin`: run A in `golden_a/renders.json` (`run: "A"`), run B in
    `golden_b/renders.json`;
  - the tolerances come out at the floors, and the class `seed_reproducible`, from the SS_in,
    SS_x and DS pairs (errata 3);
  - capability and safe-length metrics need the judge, plus librosa F0 and energy, after the
    window;
  - the K set is in `known_bad/planted.json`.
