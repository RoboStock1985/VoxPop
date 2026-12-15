# window-rules: done

Probe rules: golden tolerances, determinism, safe length, capability and the NQ decision (SPEC
§15.10, §16.7–§16.9, §17.4 "After the window", §17.7).

## Built
- `tools/probe_rules.py` holds the rules as pure functions, with no I/O, model, GPU or lease.
  - It uses `textnorm`, `seeds`, `nq` (constants and word-row checks) and numpy (sample
    comparison).
  - Every result is JSON-ready and carries an explicit state (§1.5.4).
  - It is loaded by path (D9). Run as a script, it puts `engine/` on `sys.path` itself.
  - The thresholds are module constants.
  - **The golden set (§15.10):**
    - `golden_cells(items)`: the cell keys `<item>-s<n>`, with seeds from
      `seeds.probe_seed("golden/<item>", attempt)`;
    - `smoke_seed()`: `seeds.SMOKE_KEY`;
    - `cell_metrics`: the per-cell metrics from the judge's word rows;
    - `golden_tolerances` and `duration_tolerance`: max(floor, 3 × p90 spread), with the
      duration floor per cell;
    - `golden_regression`: conditions 1–5, each with its state. Conditions 4 and 5 are `not_run`
      until the speaker scorer and gate v1 exist.
  - **Determinism (§17.7):**
    - `samples_identical` (1e-4), `durations_close`, `renders_equivalent` and `compare_renders`;
    - `golden_pairs`: SS_in from the in-process repeats, SS_x from A against B, DS from the seeds
      within A;
    - `determinism_class`: the four classes, or `not_measurable`.
  - **Safe length (§17.7):**
    - `sentences` and `cut_piece`: whole sentences, at the cut closest to the nominal length;
    - `render_failures`: through `textnorm.failures`;
    - `safe_length`: the prefix rule, `not_run` lengths, and `tell_owner` when the limit fails
      more often than 200. The probe never changes the limit.
  - **Capability (§17.7):**
    - `articulation_rate`;
    - `capability(control, kind, renders, owner_picks=)`: the sign test (8 of 10), 2 × noise, the
      minimum effects by kind (`pace`, `pitch` or `style`), and the owner's blind picks (9 of 10)
      for style.
  - **NQ placement (§16.7–§16.9):**
    - `percentile`;
    - `paired_bootstrap`: 10,000 resamples, `random.Random(0)`, exact `Fraction`s;
    - the K signatures: `signature`, `detected`, `tail_missing`, `middle_deletions` and
      `long_gaps`;
    - `start_deltas` and `agreement`: A, the differing renders, and the median and p95 of
      |Δ start|;
    - `nq_decision(data, owner_labels)`, which runs these steps in order:
      - the per-judge measurements: WER and CER on H (pooled), det on K, rtf alone and under
        load, stability and the no-CUDA confirmation;
      - R1;
      - the H label check;
      - the disagreement step (A > 0.02);
      - R2–R6, applied once;
      - §16.9's turbo rule at the decided placement;
      - the notes: a slowdown above 15%, and a CUDA-touching CPU judge.
    - The probe-data shape is documented on `nq_decision`.
- `tools/nq_probe.py decide --window <id>|last-w<n> [--library] [--home] [--data] [--labels]
  [--no-setting]` turns the rule into a record and a setting.
  - It reads `<library>/Lab/gpu-windows/<window>/nq-probe-data.json`, plus the optional
    `nq-owner-labels.json`.
  - It writes `nq-probe.json` (schema 1) atomically. The file holds every measurement, the rule,
    the placement, the turbo result, `decided_at`, and each input's `library:` path and SHA-256.
  - It then sets `nq_placement` (`cpu` or `gpu`) through `settings.update_settings`, while
    holding the app home's `engine.lock` (D12).

  | Exit code | Meaning |
  |---|---|
  | 0 | decided |
  | 1 | recorded, but an engine is running, so the setting wasn't stored |
  | 2 | bad usage or data, and nothing was written |
  | 3 | waiting for the owner |

- `engine/tests/test_probe_rules.py`: 140 tests on synthetic data. They cover:
  - every rule above, with a case for each outcome;
  - `decide`, run in-process and as a script under a `/tmp/vp-test-*` root. It writes the record
    and sets the placement; it reads the owner's labels; it never writes while the engine lock is
    held; and each of its refusals writes nothing.

## Tests
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_probe_rules.py`:
  **140 passed** (12.5 s).
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`
  (run with `-p no:cacheprovider`): **2254 passed, 2 failed** (723 s). Neither failure comes from
  this unit:
  - `test_hygiene` flags `setup/make_icon.py:311` and `ui/src/kit/fields.tsx:130`, which name the
    sister app in comments.
    - Both lines are in the owner's commit `4bbbbcc`, untouched since.
    - The files are owned by `skel-launcher`/`icon-mark` and `kit-buttons-fields`.
    - This unit's files pass the hygiene scan.
  - `test_fake_device.py::test_concurrent_processes_append_whole_lines` asserts that 4
    uncoordinated processes overlap their sections. That isn't guaranteed on a loaded machine,
    and this unit's tests were running beside the suite at the time. Run alone, it passes, and so
    does its whole module (28 passed).
- Fakes only. No model, GPU, lease, network or paid API was touched. `decide` never ran against
  the real library or app home.

## Acceptance
Every rule is tested on synthetic data with a case for each outcome, including R1–R6 and the
disagreement step: **met.**

| Rule | Cases tested |
|---|---|
| R1 | 7 causes, the joint "no shared H item", and R1 before the disagreement step |
| R2 | ΔWER, including exactly 0.005; detection |
| Not R2 | the interval touching 0; a defect only the CPU judge detects |
| R3 | ΔWER, including exactly −0.005; detection |
| R4 | including rtf exactly equal |
| R5 | including WER_gpu exactly WER_cpu + 0.002 |
| R6 | through WER; through detection |
| The disagreement step | not triggered at A = 1/60; waiting with no labels or some; labels applied once, turning an R4 into an R2 |
| The H label check | waits for the owner, and proceeds once checked |
| Turbo | adopted at either placement; rejected by each of its 4 checks; `not_run` |

Every regression condition, determinism class, safe-length outcome and capability outcome
(`pass`, `fail`, `not_run`, `not_measurable`) has its own case.

## Decisions
All 25 are in `docs/build/spec-errata/window-rules.md`; owner to review. The main ones:
- The p90 and the bootstrap interval use linear interpolation. The bootstrap uses
  `random.Random(0)` with draws of `int(random() × n)`. Thresholds are compared exactly, as
  `Fraction`s.
- Golden condition 2: a cell counts only when `duration_s`, `wer` and `cer` are all within
  tolerance.
- The class-table gap (SS only equivalent, DS all identical) is `deterministic`, with a note.
- The relative capability effects are fractions of the median at the default level. Any metric of
  the control's kind can show the effect.
- The K signatures are counts. A defect is detected when its count is strictly above the clean
  render's.
- A uses the CPU transcript as the reference.
- R1 covers each placement's H, K and (for the CPU) rtf under load and rtf_tts. It comes before
  the disagreement step, so with no owner kit (D13) R1 fires.
- A missing H label check, or missing disagreement labels, gives `waiting_for_owner`. The rule is
  then applied once, when the owner's input is in.
- Turbo is judged at the decided placement.
- The setting stores `cpu` or `gpu`: §12 and `settings.py` use those values, while §16.4 says
  `cpu_int8` or `gpu_fp16`.

## Follow-ups
- **From dependencies (done here):**
  - `seeds-nq-text` → window-rules, all done:
    - `failures()` per item, through `render_failures` and `safe_length`;
    - `pooled()` for pooled WER, in the H figures and `agreement`;
    - `compare_transcripts()` for inter-judge WER and determinism's "equivalent";
    - `seeds.probe_seed("golden/<item>", attempt)` through `golden_cells`, and `seeds.SMOKE_KEY`
      through `smoke_seed()`. The window steps call them when they render.
  - `nq-gate` and `test-isolation` had no follow-ups for this unit.
    - `test-isolation`'s netguard and paid-guard items are for the engine and its workers, not
      tools. `nq_probe.py` makes no network call.
- **window1-steps** (edits `tools/gpu_window.py`):
  - Write `<window>/nq-probe-data.json` in `probe_rules.nq_decision`'s documented shape, after
    `nq_gpu`, `nq_cpu`, `golden_b` and `known_bad`. It holds:
    - the four judges, with their ids, states, `no_cuda` (CPU), `repeats`, and the CPU large-v3's
      `under_load` times from `golden_b`;
    - the H, F and K items, with word rows and `transcribe_s`, the K `source` and `planted`, and
      H's `label_checked` from `kit.json`;
    - `tts.rtf_a` and `tts.rtf_b`.
  - Use these helpers:
    - `golden_cells` and `smoke_seed` for seeds;
    - `cell_metrics` for §15.10's metrics;
    - `cut_piece(p01, n, start_sentence=1|6)` for the safe-length items;
    - `golden_pairs` and `compare_renders` for the determinism pairs.
  - D12: copy `nq-probe.json`'s placement into `window.json`.
- **w1-decide:** run `nq_probe.py decide --window last-w1`.
  - Exit 0 means decided.
  - Exit 3 means waiting for the owner. List `label_check.pending` and `disagreement.missing`
    under "what waits for the owner".
  - Build the golden manifest's tolerances with `golden_tolerances(run_a, run_b)`.
  - Build the determinism class with `determinism_class(pairs, takes_seed=True, judge_id=…)`.
  - Build the safe length with `safe_length(…, limit=350, not_run={1000: …, 2000: …})`.
  - Build the capability results with `capability(…)`. Style is `not_run` until the owner's
    picks are in.
  - Put these results into `capabilities/chatterbox.json`.
- **Owner of `settings.py` (`db-settings`):** decide whether `nq_placement` stays `cpu`/`gpu`
  (§12) or becomes `cpu_int8`/`gpu_fp16` (§16.4). `nq_probe.SETTING_VALUES` maps between them.
- **`skel-launcher`/`icon-mark` and `kit-buttons-fields`:** reword `setup/make_icon.py:311` and
  `ui/src/kit/fields.tsx:130`, or add hygiene exceptions, so `test_hygiene` passes.
- **`fake-device`:** `test_concurrent_processes_append_whole_lines` can fail under load, because
  its overlap assertion depends on scheduling. Consider making the processes overlap on purpose,
  for example with a barrier file.
