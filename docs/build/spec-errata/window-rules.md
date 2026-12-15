# window-rules errata (SPEC §15.10, §16.4, §16.7–§16.9, §17.4, §17.7)

Decided by Claude while the owner was away; owner to review. The code is `tools/probe_rules.py`
(pure rules) and `tools/nq_probe.py` (`decide`); each constant below is a module constant there.

## The golden set (§15.10)

1. **"The 90th percentile of s_c" names no method.**
   - **Decision:** linear interpolation between closest ranks (numpy's default): position
     0.9 × (n − 1) in the sorted spreads. It is taken over the cells that have the metric in both
     runs.
   - `duration_s`'s floor applies per cell. Its entry therefore stores the spread part
     (3 × p90) and a `per_cell` table: max(0.10 s, 3% of that cell's run-A duration, the spread
     part).
2. **Condition 2: "at least 27 of the 30 cells are within tolerance on `duration_s`, `wer` and
   `cer`".**
   - **Decision:** a cell counts only when all three metrics are within. A missing cell counts as
     outside.
   - The allowance is 3 cells: n − 3 for n baseline cells, which is 27 of 30.
   - "Within" is |new − baseline| ≤ tol, inclusive. Float noise at the boundary is forgiven
     (`math.isclose`, rel 1e-9, abs 1e-12), because |0.07 − 0.05| is 0.020000000000000004.
3. **Condition 1's terms.**
   - "Finite and non-empty" means the new cell's `finite` flag is true and its `duration_s` is
     above 0.
   - A `max_gap_s` of null (fewer than two words) reads as 0.
4. **Conditions 4 and 5 before they exist.**
   - **Decision:** both are `not_run` until there is a speaker scorer (M4–M5) and gate v1 (M1).
   - The regression passes on conditions 1–3. It is `fail` if any condition fails, and
     `not_measurable` if one of 1–3 couldn't be computed.

## Determinism (§17.7)

5. **Identical and equivalent.**
   - "Within 1 × 10⁻⁴" is inclusive, and a NaN sample is never identical.
   - In "3% of the duration", the duration is the pair's first render's, the earlier one, as
     §15.10's "baseline duration".
   - Equivalent uses `textnorm.compare_transcripts(...).exact` (the `seeds-nq-text` follow-up).
6. **A gap in the class table.** No row covers this case: every same-seed (SS) pair is
   equivalent or identical, some SS pair isn't identical, and every different-seed (DS) pair is
   identical.
   - Example: an engine that ignores its seed but differs slightly across processes.
   - **Decision:** `deterministic`, with a `note`. The DS pairs show that the seed does nothing,
     so a retry with a new seed can't help, which is the class's consequence.
7. **Not enough pairs.**
   - **Decision:** for a seeded engine, the class is `not_measurable` when there is no SS pair or
     no DS pair, or when a pair the class depends on couldn't be compared.
   - This is not counted as `deterministic`.
8. **The golden pairs.**
   - SS_in is each repeated cell against its run-A render.
   - SS_x is each cell, A against B.
   - DS is every two seeds of the same item within run A: 3 pairs per item.
   - Cell keys are `<item>-s<attempt>`, as §16.10's example `g05-s2`.

## Safe length (§17.7)

9. **What failures(ℓ) counts.**
   - **Decision:** renders at ℓ with any failure class (skip, hallucination or catastrophic).
     Failure events aren't counted.
   - A length is `not_measurable`, and ends the scan, in two cases:
     - one of its renders wasn't transcribed;
     - its render count differs from the 200-character base. A count of failures only compares
       over the same number of renders.
   - `not_run` lengths (parity's 1,000 and 2,000) are listed and ignored.
   - `tell_owner` is set exactly when failures(limit) > failures(200), as the SPEC words it. The
     limit itself is never changed.
10. **Cutting the pieces.**
    - Sentences end at `.`, `!` or `?`, plus any closing quote or bracket, followed by white space.
      A colon or semicolon never ends one.
    - A piece's length is its characters, with single spaces between sentences.
    - When two cuts are equally close, the shorter piece wins.
    - The result for p01:
      - from the start: 252, 366 and 447 characters for nominal 200, 350 and 500;
      - from the sixth sentence: 215, 378 and 449.

## Capability (§17.7)

11. **The relative minimum effects** (5% for articulation rate and duration, 10% for F0 spread)
    don't say what they are a percentage of.
    - **Decision:** of the median of the metric at the default level, over the 10 item-and-seed
      renders.
12. **Which metric decides.** A kind of control has one or two metrics.
    - **Decision:** a control is measurable when any of its kind's metrics meets conditions 1
      and 2.
    - A style control also needs condition 3: at least 9 correct of exactly 10 blind pairs.
    - Without the owner's picks, a style control is `not_run`, and stays hidden (D13).
    - The test needs exactly 10 item-and-seed pairs, with 2 seeds per item and all three levels.
      Otherwise it is `not_measurable`.
13. **Smaller points.**
    - A zero difference counts for neither sign.
    - Articulation rate counts the normalised expected words (§16.6), not the raw ones.
    - Noise is the median over items of |seed 1 − seed 2| at the default level.

## The NQ placement probe (§16.7–§16.9)

14. **The K signatures (§17.4) as counts.** "Detected" means the count on the defective render is
    strictly greater than on the clean one.

    | Kind | Count |
    |---|---|
    | `truncate_tail` | expected words after the last correctly heard word |
    | `insert_gap` | gaps of 2.0 s or more between consecutive words, rounded to 1 µs as gate v0 does |
    | `drop_span` | deletions strictly between the first and last correctly heard runs |
    | `repeat_span` | insertions |

    - The planted position (`at_s`, `len_s`) is recorded but not used.
    - Detection counts are compared over the K items both judges were measured on.
15. **Agreement on F.** WER isn't symmetric, so a reference must be chosen.
    - **Decision:**
      - A uses the CPU judge's transcript as the reference;
      - the turbo rule uses large-v3's;
      - pooling is total errors ÷ total reference words.
    - |Δ start| is taken over words matched in order: each word is normalised, then matched with
      difflib's matching blocks.
    - "The two judges differ" means their normalised transcripts differ.
16. **The paired bootstrap.**
    - **Decision:** Python's `random.Random(0)`. Each of the 10,000 resamples draws n item indexes
      as `int(random() × n)`. The statistic is the pooled ΔWER over the resampled items.
    - The interval is the 2.5th and 97.5th percentiles, interpolated as in item 1.
    - Every threshold is compared exactly, as a `Fraction`:
      - ΔWER ≥ 0.005 is inclusive;
      - the interval's bounds must be strictly above or below 0;
      - WER_gpu ≤ WER_cpu + 0.002, and the turbo bound ≤ 0.003, are inclusive.
17. **What R1's "couldn't be measured" covers.**
    - **Decision:** each placement's large-v3 judge must have run (state `pass`) and have both of
      these:
      - H items it transcribed;
      - K items comparable with their clean renders.
    - For `cpu_int8`, rtf_cpu during generation (`golden_b`) and the parity engine's rtf_tts in
      run B are also needed, because R4 and R5 can't be evaluated without them.
    - Jointly, the two judges need shared H, K and F items, and a computable A.
    - If any of these is missing, R1 fires.
18. **R1 comes before the disagreement step.** §16.8 says "Disagreement first".
    - **Decision:** R1 is checked on the measurements first. The disagreement step only enlarges
      a measured H, and it can't make an unmeasured placement measured.
    - So without the owner kit (D13), R1 fires whatever A is. A and the renders where the judges
      differ are still recorded, with disagreement state `not_applied`.
19. **The owner's steps before the rule.**
    - Two cases give `waiting_for_owner`. No rule is applied, no placement is set, and the
      setting is unchanged:
      - an H item where both large-v3 judges agree with each other but not with the label, and
        the item lacks `label_checked: true` (§16.7's label check);
      - A > 0.02 (strictly), and an F render where the judges differ has no owner label.
    - With the labels in, the labelled renders join H, keyed by their F keys. R2–R6 are then
      applied once, to the enlarged set.
20. **The turbo rule's placement.**
    - **Decision:** turbo is compared with large-v3 at the placement the rule decided, on the same
      (possibly enlarged) H, with the same bootstrap.
    - It isn't evaluated under R1 or while waiting.
    - Missing turbo data at that placement means `not_run` or `not_measurable`, and large-v3
      stays.
21. **Setting values.**
    - §16.4 says `nq_placement` takes `cpu_int8` and `gpu_fp16`. §12's settings table, and
      `settings.py` as built, say `cpu` and `gpu`.
    - **Decision:** `nq-probe.json` keeps §16's names, and `nq_probe.py` stores `cpu` or `gpu`
      through `settings.update_settings`. The owner of `settings.py` may reconcile the two.
    - R1 stores `cpu`, because the rule says the placement "stays `cpu_int8`".
22. **Writing the setting (M0-PLAN D12).**
    - `decide` holds the app home's `engine.lock` (`lifecycle.EngineLock`) while it opens the
      database and writes. If an engine holds the lock, the decision is still recorded and
      nothing is written; `decide` exits 1.
    - A database that doesn't exist yet is created by the engine's own `Database`, as a first
      start would create it.
23. **States of `nq-probe.json`.** §1.5.4 lets a section add its own states.
    - **Decision:**
      - `decided` (R2–R6);
      - `not_run` (R1: "the probe is recorded as not run");
      - `waiting_for_owner`.
    - R6 also sets `later_pass: true`.
24. **What `decide` reads.** The SPEC names only the output. `decide` reads two files from the
    window folder:
    - `nq-probe-data.json` (schema 1), whose shape `probe_rules.nq_decision` documents. The
      window's steps write it.
    - `nq-owner-labels.json` (schema 1, optional), with the owner's transcripts for the
      disagreement step.
    - `--window last-w<n>` means the latest date, then the latest continuation letter (D10's
      `-w1b`).
    - Exit codes:

      | Code | Meaning |
      |---|---|
      | 0 | decided |
      | 1 | decided, but the setting wasn't stored because an engine runs |
      | 2 | bad usage or data, and nothing was written |
      | 3 | waiting for the owner |

25. **Smaller points.**
    - The slowdown note fires when the slowdown is strictly above 15%: rtf_tts B ÷ A > 1.15.
    - A CPU judge that mapped `libcuda.so` or opened `/dev/dxg` gets a note. That isn't an input
      to R1–R6.
    - Stability compares each word's text, start and end exactly.
