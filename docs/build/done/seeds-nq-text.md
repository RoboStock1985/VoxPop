# seeds-nq-text: done

The seed schedule, the text normaliser, WER and CER, and §17.7's skip and hallucination classes.

## Built
- `engine/voxpop_engine/seeds.py` (standard library only): §17.7's schedule
  `lo + (u64 mod (hi − lo + 1))`, where u64 is the first 8 bytes, big-endian, of
  SHA-256(UTF-8 of `"<base_seed>:<key>:<attempt>"`).
  - Functions:
    - `schedule_message`, `schedule_u64` and `schedule_seed(base, key, attempt, lo, hi)`;
    - `seed_for(base, key, attempt, spec)` with a `{"min", "max"}` dict or null (the
      registry's `ModelInfo.seed`);
    - `seed_range`, `check_seed_range`, `probe_seed(key, attempt)` (base seed 0) and
      `new_base_seed()`.
  - Constants: `SEED_MIN`, `SEED_MAX`, `PROBE_BASE_SEED` and `SMOKE_KEY`.
  - Bad input is refused, never coerced.
- `engine/voxpop_engine/textnorm.py` (normaliser `whisper-en-1`): OpenAI Whisper's
  `EnglishTextNormalizer` and `BasicTextNormalizer`, with the spelling map.
  - Vendored from `openai/whisper` at `31243bad24cc746f07d4c8bfdd2d974872cb1803` (tag
    `v20250625`). The MIT notice is in the module docstring.
  - Upstream hashes are in `UPSTREAM_SHA256`; `WHISPER_REPO`, `WHISPER_COMMIT` and
    `WHISPER_TAG` record the source.
  - The VoxPop layer adds:
    - `normalise` (transcripts) and `normalise_expected` (the expected spoken text);
    - `align(ref, hyp)` on jiwer's alignment, giving an `Alignment` with `wer`, `cer`, `exact`,
      `diff()` (the word diff, JSON-ready) and `summary()`;
    - `compare(expected, heard)` and `compare_transcripts(a, b)`;
    - `pooled(alignments)`: total errors ÷ total reference units;
    - `stretches()` and `failures()`: skip (10+ deleted), hallucination (20+ substituted or
      inserted) and catastrophic (WER > 0.30);
    - `TextNormError`.
- `engine/tests/test_seeds.py`: 33 tests.
  - The hand-computed vectors were worked outside Python, with Git Bash `sha256sum` and
    32-bit-half arithmetic. They cover the full range, [1, 6], [1000, 1999], a single-value
    range and a UTF-8 key.
  - Also tested: the same seed in fresh processes with different `PYTHONHASHSEED`, ranges from
    the `ParamSpec`, and refusals.
- `engine/tests/test_textnorm.py`: 43 tests.
  - Provenance: the module source rebuilds upstream's `basic.py` and `english.py` byte for
    byte, and the embedded map rebuilds `english.json`, each checked by SHA-256.
  - Normaliser cases, the bracket and ellipsis rules, and a fuzz of number words.
  - Hand-worked WER and CER cases: substitution, deletion plus insertion, spaces counted as
    characters, kitten/sitting, WER above 1, empty texts, and pooled 3/8 and 2/32. They are
    checked against `jiwer.wer` and `jiwer.cer`.
  - Each failure class, with its boundaries (9 and 10 deletions; 19 and 20 insertions;
    WER 0.30 and 0.40).

## Tests
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_seeds.py tests/test_textnorm.py`:
  **76 passed**.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`:
  **1107 passed**.
- Fakes only. No model, GPU, lease or paid API was touched. The Whisper files were a free
  download from GitHub at the pinned commit, checked by hash.

## Acceptance
Seeds match the hand-computed vectors, and WER and CER match the hand-worked cases after
normalisation: **met**.

## Decisions
All are in `docs/build/spec-errata/seeds-nq-text.md`; owner to review.
- Pinned the release `v20250625`, not the unreleased `main` change about "1".
- The spelling map is embedded. Its corrupt `archaeology` entry is corrected.
- The expected text keeps words inside brackets, while transcripts keep Whisper's annotation
  removal.
- Words with no letter or digit, such as the lone "." Whisper leaves after "...", are dropped.
- An empty reference gives WER and CER of 0.0 when nothing was heard, otherwise `None`.
- "Consecutive" in the failure classes means "not separated by a correctly heard word".
- Catastrophic is compared exactly, as a `Fraction`.
- Seed inputs are validated strictly. A null seed range means the full range.

## Follow-ups
- `notices`: list `textnorm.py` under Whisper's MIT licence, using the repo, commit and hashes
  from `textnorm` (`WHISPER_REPO`, `WHISPER_COMMIT`, `UPSTREAM_SHA256`).
- `nq-gate`:
  - use `textnorm.compare(expected, heard)`, with `.exact` for `pass` and `.diff()` for
    `mismatch`;
  - use `.summary()` for `wer`, `cer` and the word counts;
  - catch `TextNormError` on the transcript (suggested: `listen` with `mismatch`).
- `window-rules`:
  - use `failures()` per item, `pooled()` for pooled WER and `compare_transcripts()` for
    inter-judge WER and determinism "equivalent";
  - use `seeds.probe_seed("golden/<item>", attempt)` and `seeds.SMOKE_KEY`.
- Project creation: store `seeds.new_base_seed()`. Dispatch: use
  `seeds.seed_for(project_base_seed, segment_id, attempt, model_info.seed)`. A re-dispatch
  passes the same attempt.
- `registry.py` has its own `SEED_MIN` and `SEED_MAX`, with the same values. It could import
  them from `seeds` (not this unit's file).
