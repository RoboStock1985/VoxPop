# seeds-nq-text: SPEC errata and decisions

Unit: the seed schedule (`seeds.py`), and the vendored Whisper normaliser with WER, CER and the
failure classes (`textnorm.py`). Every item below was decided by Claude while the owner was away
("make sensible decisions without asking"); owner to review.

## §16.6: which Whisper commit is pinned
- **Problem:** SPEC says "vendored … from a pinned commit" without naming one. The latest release
  is tag `v20250625` (commit `31243bad24cc746f07d4c8bfdd2d974872cb1803`). `main` has one later
  change to the normalisers, `86098128` (2026-08-31, "Only spell out a standalone 1"). It's
  unreleased, and it only changes how a "1" next to "$", "%" or "." is written. Both texts go
  through the same rule, so in practice it doesn't change WER.
- **Decision:** pin the release, `31243bad…` (`v20250625`). The version label stays
  `whisper-en-1`. Adopting the later change would be a new normaliser version, `whisper-en-2`.
- Source: `basic.py`, `english.py` and `english.json` from `whisper/normalizers/`, plus `LICENSE`,
  fetched from raw.githubusercontent.com at that commit (a free download, not an API call).
  Their SHA-256 hashes are in `textnorm.UPSTREAM_SHA256`.

## §16.6: "vendored with its spelling map as `textnorm.py`"
- **Decision:** one file. The spelling map is embedded as a dict, in upstream's order.
  `EnglishSpellingNormalizer.__init__` reads it instead of opening `english.json`; nothing else in
  the vendored code changed.
- Two tests prove it:
  - one rebuilds upstream's `basic.py` and `english.py` from the module source and checks their
    SHA-256 against the pinned hashes;
  - the other checks that `json.dumps(map, indent=4)` reproduces `english.json`'s hash.

## §16.6: the spelling map's corrupt entry
- **Problem:** upstream maps `archaeology` to `archeology</span>`, an HTML fragment that the
  normaliser never strips. So a British "archaeology" heard as "archeology" counts as an error.
- **Decision:** a one-entry correction, `{"archaeology": "archeology"}`, applied over the
  embedded map. The upstream value stays in the embedded data, so the provenance hash still holds.

## §16.6 "Both texts go through EnglishTextNormalizer": brackets in the expected text
- **Problem:** Whisper's normaliser deletes everything inside `( )`, `[ ]` and `< >`, because ASR
  reference transcripts use them for non-speech ("[MUSIC]", "(laughs)"). VoxPop's expected text is
  the words the engine should speak (`takes.spoken_text`: "the expected spoken words NQ compares
  against"; engine tags belong in `engine_text`). So "He (the doctor) left." would expect only
  "he left", and every correct reading of a parenthetical would show as insertions. Gate v0 would
  then send it to `listen`.
- **Decision:** the two sides are normalised differently.
  - The expected side (`normalise_expected`) turns `( ) [ ] < >` into spaces first, so their words
    count.
  - The transcript side (`normalise`) keeps upstream's rule, so an annotation the ASR adds, such
    as "(laughs)", is still ignored.
  - `compare(expected, heard)` applies both. `compare_transcripts(a, b)` uses the transcript
    rule on both sides, for inter-judge WER and the determinism probe's "same normalised
    transcript".

## §16.6: spaces at the edges, and lone "." words
- **Problem:** upstream can return leading and trailing spaces (" hello "). It also leaves a lone
  "." after some ellipses: "The end..." gives "the end .", "Wait…what?" gives "wait . what", and
  "Hmm..." gives ".". A book's "..." would then fail to match a transcript's "." or ",".
- **Decision:** `normalise` re-joins the words with single spaces and drops any word with no
  letter or digit. This applies to both sides. Words such as "$20", "50%" and "3.5" are kept.

## §16.6: WER and CER when the reference is empty
- **Problem:** with no reference units, jiwer 4.0.0 returns the bare insertion count as the "WER".
- **Decision:**
  - When both texts are empty, `wer` and `cer` are 0.0.
  - When nothing was expected but something was heard, they are `None` (undefined, JSON null).
  - `pooled()` follows the same rule when its total reference is 0.
  - `Alignment.exact` is gate v0's "word for word" test.

## §17.7: what "consecutive" means for skips and hallucinations
- **Problem:** where the aligner puts a substitution rather than a deletion inside a run of
  errors is arbitrary. For example, 11 words heard as 1 wrong word is 1 substitution plus 10
  deletions, in some order. A strict "10 consecutive deletions" test would then depend on
  rapidfuzz's tie-breaking.
- **Decision:** "consecutive" means "not separated by a correctly heard word". `stretches()`
  splits the alignment at hits:
  - a stretch is a **skip** when it holds 10 or more deletions;
  - it is a **hallucination** when its substituted plus inserted words number 20 or more. These
    are consecutive in the transcript, so this is exactly the SPEC rule.
  - One stretch can be both.
- **Catastrophic** is WER > 0.30, compared exactly with `Fraction`, so exactly 0.30 is not
  catastrophic. An undefined WER (nothing expected, words heard) counts as catastrophic.

## §16.6: input the normaliser can't handle
- **Problem:** upstream's number normaliser fails with a bare `AssertionError` on a number longer
  than Python's 4,300-digit int-string limit.
- **Decision:** `normalise` raises `TextNormError`, a `ValueError` subclass, instead. A fuzz test
  of 3,000 random number-word strings never raises; 200,000 more ran during the build.

## §17.7 / §15.5 / §8: inputs to the seed schedule
- **Decision:**
  - `base_seed` must be in 0–4,294,967,295.
  - `key` must be a non-empty str. It may contain ":", because `base_seed` and `attempt` are
    digits, so the message still parses only one way.
  - `attempt` must be an int ≥ 1.
  - The range must satisfy 0 ≤ lo ≤ hi ≤ 2³² − 1 (§8: "unless the model declares a smaller
    range").
  - A bool or float is refused with `TypeError` and never coerced. A bad value raises
    `ValueError`.
- A `ParamSpec`/`ModelInfo` seed of `null` (the engine takes no seed) gives the full range, so the
  take still records the seed it was given (§17.7, class `seed_ignored`).
- `seed_for(base, key, attempt, model_info.seed)` accepts the registry's `{"min", "max"}` dict
  as it is.
- `new_base_seed()` mints a project's base seed (`secrets.randbelow(2**32)`).
- `probe_seed(key, attempt)` uses base seed 0. `SMOKE_KEY` is "smoke".
