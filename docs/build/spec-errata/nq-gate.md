# nq-gate errata (SPEC §16.3, §16.5, §12.4.5, §12.7 item 4, §13.3.6, §13.4.4)

Decided by Claude while the owner was away; owner to review.

1. **§16.3 against §8.9.2 and §9.4 step 7: the judge's field names.** §8.9.2 and §9.4 name the
   judge `runtime`, `runtime_version`, `ctranslate2`, `cuda_build` and `cudnn`, and the fake ASR
   (already built) reports those. §16.3 defines the judge as 15 fields: `asr`, `asr_version`,
   `ctranslate2_version`, … `input`.
   - **Decision:** §16.3's record is the judge, since §8.9.2 itself defers to §16. Its canonical
     JSON gives the `j_` id.
   - `nq.judge_from_report` accepts either shape:
     - a §16.3 record, as it is;
     - exactly §8.9.2's ten names, mapped:
       - `runtime` → `asr`, with `fake-asr` → `fake`;
       - `runtime_version` → `asr_version`;
       - `ctranslate2` → `ctranslate2_version`;
       - on CUDA only, `cuda_build` → `cublas_version` and `cudnn` → `cudnn_version`;
       - §16.3's other fields are null, and `input` is `take_file`.
   - `nq.fake_judge(model_key)` is exactly that mapping of the fake's report.
2. **§16.3: the rules a record must meet** (the SPEC gives an example, not rules).
   - **Decision:**
     - exactly the 15 fields;
     - `device` is `cpu`, `cuda` or `fake`, and it is `fake` exactly when `asr` is `fake`, so a
       fake judge and a real one differ in two fields;
     - a CPU judge has `gpu_name`, `cublas_version` and `cudnn_version` null, as in §16.3's example.
       Those versions can't change a CPU transcript, so upgrading cuDNN doesn't create a new CPU
       judge;
     - a CUDA judge has `cpu_threads` null (§16.3's bullet);
     - `model_rev` is required, except for the `none` judge (item 3);
     - version fields are non-empty strings or null;
     - `cpu_threads` is a positive int or null;
     - `settings` is an object;
     - the record must be plain JSON (NaN is refused).
3. **§16.5 `not_run` against §12.4.5's `judge_id NOT NULL`.** A check whose worker never started
   still needs a judge id, but no worker reported one.
   - **Decision:** `nq.no_judge(model_key, placement)`:
     - `"asr": "none"`, with `model_rev` null;
     - `device` and `compute_type` from the placement: `cpu_int8` gives `cpu` and `int8`,
       `gpu_fp16` gives `cuda` and `float16`;
     - every other field null.
   - It never shares an id with a judge that ran, and its checks are `not_run`, never compared.
   - Fake mode uses the static `fake_judge`.
4. **§16.5's fields have no columns in §12's `nq_checks`.**
   - **Decision:**
     - `components_json` holds `gate` ("v0"), `normaliser`, `wer`, `cer`, `expected_words`,
       `heard_words`, `hits`, `substitutions`, `deletions`, `insertions`, `expected_chars`,
       `heard_chars`, `char_errors`, `max_gap_s`, `vad_speech_s`, `qc_flags`, `env_lock_sha256`
       and `rtf`;
     - reasons go in `reasons_json`, the transcript in `heard_text`, and the word rows in the
       `words_path` file (§13.3.6);
     - `score` and `thresholds_version` are null (v0 has neither), `role` is `primary` and
       `profile` is `tts`;
     - `expected_sha256` is the SHA-256 of the take's `spoken_text`, as UTF-8, exactly as given.
5. **§16.5: what reasons look like.**
   - **Decision:** `reasons_json` is a list of objects, each with a `code`, in §16.5's order:
     - `mismatch`: `{diff}`, from textnorm's `Alignment.diff()`;
     - `gap`: `{max_gap_s, gaps: [{after_word, start_s, end_s, gap_s}]}`, one entry per gap of
       2.0 s or more;
     - `nothing_heard`: no other fields;
     - `qc`: `{flags}`.
   - A `not_run` check has exactly one reason: `{code, message, error}`. The message is cut to
     2,000 characters, and `error` is the §8.12 code or null.
6. **§16.5 names the causes of `not_run` but gives no codes.**
   - **Decision:** the codes are `worker_unavailable`, `worker_crashed`, `load_failed`, `timeout`,
     `transcribe_failed`, `bad_output` and `unreadable`.
   - §8.12's codes map onto them (`nq.ERROR_REASONS`):

     | §8.12 code | Reason |
     |---|---|
     | `exited` | `worker_crashed` |
     | `hung`, `lease_timeout` | `timeout` |
     | the start-up codes, `not_installed`, `shutting_down` | `worker_unavailable` |
     | `load`, `not_loaded` | `load_failed` |
     | `bad_output` | `bad_output` |
     | anything else (`bad_request`, `internal`, `oom`, `cuda`, …) | `transcribe_failed` |

   - The fake ASR's "no record of this audio" is `bad_request`, so it gives `transcribe_failed`.
     The engine passes `unreadable` itself when it can't read the take file.
7. **§16.5: the gap rule.** A gap is the next word's `start_s` minus this word's `end_s`.
   - **Decision:**
     - only rows with text count;
     - overlapping words count as 0;
     - silence before the first word or after the last isn't a gap;
     - each gap is rounded to 6 decimals before it's compared with 2.0 s. In floats,
       4.1 − 2.1 = 1.9999999999999996, which must count as 2.0 s;
     - `max_gap_s` is null when fewer than two words were heard.
8. **§16.5 `nothing_heard`.**
   - **Decision:** the normalised transcript has no words. So Whisper's "..." over silence counts
     as nothing heard.
   - When the expected text has words, hearing nothing is also a mismatch, so the reasons are
     `[mismatch, nothing_heard]` ("every reason that applies").
9. **§16.5 `qc` ("an engine QC flag"): no list of flags exists.** §8.9.1 says the engine records
   "any gain or clipping". §13.4.5's `qc_json` holds the DC offset, the silence fraction, the
   encode gain and the fault.
   - **Decision:** `nq.qc_flags(qc_json)` gives:
     - any `flags` list in it, such as `audio.analyze`'s;
     - `encode_gain` when the writer had to bring an overshoot down: `encode_gain_db` or `gain_db`
       not 0, or an `encode_gain` pass;
     - `clipping` when `clipped_samples` is above 10 (`audio.CLIP_MAX_SAMPLES`).
   - The DC offset and silence fraction are measurements, not flags.
   - A fake take's injected `fault` is provenance, never a flag. Otherwise `garble` and the rest
     would be caught by their label, not by NQ.
10. **§8.9.2 against §16.2 and §16.10: leading spaces.** §8.9.2 says the worker trims each word;
    §16.2 and §16.10 keep Whisper's leading space in the raw rows.
    - **Decision:** the gate accepts both:
      - it trims each word for the transcript and joins the words with single spaces, so there are
        no leading-space joins (PLAN §10 item 7);
      - it skips rows that are empty once trimmed;
      - the word-rows file stores the rows exactly as given.
11. **§13.3.6 says rows are "validated before they are written".**
    - **Decision:** the gate re-applies §8.9.2's rules:
      - each `word` is a string;
      - times are finite, with 0 ≤ `start_s` ≤ `end_s` ≤ duration + 0.1;
      - `start_s` never decreases;
      - `probability` is in [0, 1];
      - VAD speech is finite and non-negative.
    - Rows that break them make the check `not_run` with `bad_output`, and nothing is written.
12. **The normaliser can fail.** textnorm raises `TextNormError` on a number of 4,300 digits or more.
    - **Decision**, as seeds-nq-text suggested: `listen` with `mismatch`, where `diff` is null and
      `error` holds the message; `wer` and `cer` are null.
    - It isn't `not_run`: the transcription did run.
13. **§12.7 item 4: which check decides the take's verdict** when a take has several. The SPEC says
    "the check that decides" but not which one.
    - **Decision:** the newest check decides, except that a `not_run` never replaces a verdict that
      ran: a failed re-check tells us nothing new about the audio.
    - Gate v0 doesn't circle, flag, retry or queue a mirror item. M0's circling is §6's, and v0
      never retries.
14. **§12.7 item 4: the check item.**
    - **Decision**, as `states.complete_generate` does for takes: given `dispatch_n`,
      `apply_check_cx` compare-and-sets the check item from `dispatched` to `done`, with
      `result_json` `{check_id, state}`.
    - If the dispatch no longer matches, the result is `late` or `duplicate`. Nothing is written,
      the intent is dropped, and `record_check` deletes the word-rows file it placed.
    - A `not_run` check also ends its item as `done`, and its verdict carries the reason. Whether
      to requeue or quarantine after a crash is the scheduler's decision.
15. **§13.4.4: the `nq_words` intent.**
    - `files_json` is `[{path, part, sha256, bytes}]`, where `part` is the stored path of the
      `.part` file.
    - `apply_json` is `{"nq_check": <the nq_checks row>}`. Recovery replays it with
      `nq.apply_check_cx(cx, row, dispatch_n=<the intent's dispatch_n>)`.
    - A `not_run` check has no word-rows file and no intent.
16. **`rtf`.**
    - **Decision:** when it isn't given, it is the check's wall time (finished minus started)
      divided by the take's `duration_s`, rounded to 4 places.
    - `language` defaults to `en`. `segments` are stored as given.
