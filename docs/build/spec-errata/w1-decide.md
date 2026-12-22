# Spec errata: w1-decide

Window 1's decisions, fixtures and research note, built on 2026-12-16 from window `20261216-w1`'s
records. Every decision here is Claude's, owner to review. The owner said: "make sensible decisions
without asking - we can always fix later".

## 1. Where the capability manifest lives (§17.7, §8.6; M0-PLAN D6)

- **Problem:** M0-PLAN D6 and this unit's file list say
  `engine/voxpop_engine/capabilities/chatterbox.json`. But `registry.DEFAULT_CAPABILITIES_DIR` is
  `Path(__file__).resolve().parent.parent.parent / "capabilities"`, which is the repo root's
  `capabilities/`. The `registry` unit didn't find D6 and chose that folder (its errata item).
- **Decision:** the file is written where D6 and this unit's file list put it. `registry.py` isn't
  this unit's file to edit.
- **Effect until it's fixed:** the engine doesn't read the measured values yet. It keeps serving
  §15.8's provisional facts: call 120 s, load 180 s, determinism `not_run`. Those are safe, just
  longer waits. No parameter would be offered anyway: both probed controls came out `fail`.
- **Follow-up for the `registry` owner:** set `DEFAULT_CAPABILITIES_DIR` to
  `Path(__file__).resolve().parent / "capabilities"`, and make sure the JSON ships with the
  package.
- **Format:** the `registry` unit's shape is used, `{"models": {key: {"capabilities": {...},
  "probes": {param: {"effect": bool, ...}}}}}`, with three additions:
  - a top-level `schema: 1` and `source`;
  - per model, an `evidence` block (pairs, renders, times), which `manifest()` ignores;
  - in `capabilities`, the extra keys `determinism` (class, pairs and judge, as §17.7 asks) and
    `safe_length`.

## 2. `exaggeration` has a measurable effect, but on pace, not style (§17.7)

- **Finding:** §17.7 judges `exaggeration` as a style control, by F0 spread and energy range.
  Neither passes:
  - `f0_sd_st`: the sign agrees in 9 of 10 pairs, but the effect is 0.63 st against a noise of
    2.48 st;
  - `energy_range_db`: the sign agrees in 10 of 10, but the effect is −1.05 dB against a noise of
    1.69 dB.
- So the control is `fail`, hidden and refused by the API.
- Measured for information only, by pace metrics, `exaggeration` passes: high exaggeration is
  faster, and both articulation rate and duration pass. That's recorded in `info_other_kind`.
- `cfg_weight` (pace) fails too:
  - articulation rate: 6 pairs up, 2 down, 2 unchanged;
  - duration: 4 up, 5 down, 1 unchanged.
- **Decision:** follow §17.7 as written. Both controls have `effect: false`, so the UI shows
  neither. This is provisional: it was measured on the built-in voice (D13), and it's re-run with
  the owner kit.
- **For the owner:** decide whether `exaggeration` should count as a pace control. If so, it
  would be offered now. The SPEC thresholds weren't changed after the data was seen.
- **The capability A/B** (the owner's blind picks, 10 minutes) is no longer needed by the rule,
  because conditions 1–2 already fail. It stays on the list as optional.

## 3. How pitch and energy are measured (§17.7)

- **Problem:** §17.7 names pYIN and "frame RMS over voiced frames", but gives no parameters.
- **Decision:** these were fixed before any result was seen:
  - librosa 1.0.1 in `nq`, at 24 kHz;
  - frames of 2,048 samples with a hop of 240 (10 ms);
  - pYIN between C2 and C6 (65.4–1,046.5 Hz);
  - semitones relative to 440 Hz, and population SD.
- The run took 36 s, CPU only, with `CUDA_VISIBLE_DEVICES` empty.
- **Note:** the F0 SD noise between seeds is large (median 2.5 st, against default values near
  5 st). pYIN octave jumps across the wide C2–C6 range may inflate it. M4's capability tests may
  use a narrower speech range, decided before their data.

## 4. Measured times (§15.8)

- **Expected call time:** 40 s × p99 RTF + 15 s.
  - The p99 RTF is 1.217, over all 146 `chatterbox-en` renders of the window: `parity_smoke`,
    all of `golden_a`, and `golden_b`, which ran with the CPU judge beside it, as production
    will.
  - That gives **64 s**, rounded up to a whole second.
- **Expected load time:** "the measured load plus warm-up × 1.5". §15.8 doesn't say which
  host's measurement.
  - **Decision:** use the worst fresh host: `parity_smoke`'s cold start, 62.6 s + 28.1 s.
    That gives **137 s**.
  - The other hosts: `golden_a` 59.1 s and `golden_b` 38.5 s.
- **`chatterbox-mtl-v2`:** 58 s and 80 s, from `v2_smoke`'s single render. These are marked
  provisional.

## 5. NQ fixtures (§16.10)

- **Words have no leading spaces.** §16.10 says rows are stored "exactly as the worker returned
  them, leading spaces included". But §8.9.2, and `nq_worker.check_words`, trim every word.
  - **Decision:** store them as the worker returned them, which means trimmed.
- **`owner_verdict` is `null`** until the owner listens. §16.10's example shows a filled one.
- **`vad_speech_s` is `null`:** the window's records don't carry it.
- **Extra fields:**
  - `set` (F or K);
  - per judge: `model_key`, `placement` and `transcribe_s`;
  - for K: `source.planted_into` and `source.source_path`.
  - `settings` is the full resolved set (§15.7), not just the two in the example.
- **Coverage:** one file per F item (30) and per K item (36), each with all four judges'
  transcripts. H has no fixtures: it isn't recorded (D13).
- **Words:** each judge's `wer`, `cer` and `max_gap_s` are recomputed from its word rows with
  `textnorm` and `probe_rules`.

## 6. The golden manifest `parity-v1-builtin` (§15.10)

- **Reference:** the built-in conditionals (D13), so `reference.sha256` and `reference.path` are
  null. `r01-builtin` is window 2's clone reference, not this set's.
- **`hit_token_cap`, `speech_tokens` and `max_token_run`** come from the host logs' telemetry
  lines, matched 1:1 in render order (`w1-golden` errata 4).
  - Each match was checked against the render's `max_new_tokens` cap note and its
    `cfg_weight`: 144 of 144 agree.
- **Seeds** were checked against `probe_rules.golden_cells` (base seed 0, key `golden/<item>`).
- **Tolerances:** runs A and B are bit-identical, so every spread is 0 and the tolerances fall to
  their floors: duration max(0.10 s, 3 %), WER 0.02 and CER 0.01. `speaker_sim` is `not_run`.
- **Added beyond §15.10's list:**
  - `repeats`, the 6 in-process re-renders;
  - `self_check_b_against_a`: run B through the regression rule against A, which **passes**
    (conditions 4–5 are `not_run`);
  - the determinism summary.
- **`owner_verdict`** is null in every cell until the owner gives the golden verdicts.

## 7. The determinism class (§17.7)

- **Result:** `seed_reproducible`.
  - SS_in: 6 of 6 identical.
  - SS_x: 30 of 30 identical.
  - DS: 30 pairs, none identical. 7 are equivalent (same transcript, close duration) and 23
    are different.
- The pairs come from the golden runs (§15.10). Samples were compared from the stored FLACs,
  each within 1e-4, and the transcripts from the M0 judge. The judge is
  `j_57d9ecf7dcd9a7c7` (large-v3 `cpu_int8`).

## 8. NQ placement (§16.8)

- **`tools/nq_probe.py decide --window last-w1`:** **R1**, `cpu_int8`, provisional. H wasn't
  recorded (D13), so neither placement could be measured.
- `nq_placement` was stored as `cpu`; it was already `cpu`. The app home's database is
  `/home/david/.local/share/voxpop/db/voxpop.db`.
- **For information only, since R1 decided:**
  - The CPU judge runs at an RTF of 1.05 under load, slower than generation's 0.96 (B) and 0.74
    (A). So R4 wouldn't hold once H exists.
  - K detection is equal: 31 of 36 for both large-v3 placements, 30 of 36 for both turbo
    placements.
  - F agreement A is 0.006, below the 0.02 trigger.
  - Parity generation slowed by 30 % while the CPU judge ran, above the 15 % mark. M1's scheduler
    should take that into account (the note says so).
- Turbo: `not_run`; large-v3 stays.

## 9. G1 for a unit that loads no model

- The unit's G1 line reads "the CPU judge is a real model". This unit loaded no model and used no
  CUDA:
  - every transcript was already in `judge-m0.json` and `nq-probe-data.json`;
  - its only computation was librosa on the CPU.
- G1 still ran first (16:33 UTC):
  - Windows `nvidia-smi.exe` showed 0–2 % and 2,684–2,697 MiB;
  - the compute apps were the desktop's plus RoboStock's worker (PID 31760, allowed while
    idle);
  - no LyreBird, ComfyUI or VoxPop process, and no WSL GPU process;
  - ChapterStream's backend (PID 41308) and Ollama were running, but held no CUDA context.

## 10. Re-running `wrap_up` for D12's copy of the placement

- `wrap_up` had passed at 16:29, before `decide` existed, so `window.json`'s
  `decisions.nq_placement` read `pending`. This unit re-ran `--only wrap_up` at 16:41 to copy the
  placement in (D12).
- That run **failed its `memory_back` check**: Windows reported 3,146 MiB, +470 MiB over the idle
  baseline. The cause is a foreign process that appeared at 16:36:
  - a `python -m pytest tests/unit` run, PID 53560, from the RoboStock uv Python;
  - it holds a CUDA context;
  - it isn't VoxPop's, and it wasn't touched.
- **Decision:** wait for it, never touch it, and run again.
  - A 10-minute wait found it still there.
  - Once it had gone and the engine's full suite had finished, `wrap_up` ran a third time at
    17:10 and **passed**: memory was back, no VoxPop process, the lease free.
- `window.json` now holds the placement (D12). The 16:29 pass is kept in `wrap_up.aside-1` and the
  16:40 fail in `wrap_up.aside-2`; nothing was deleted.
