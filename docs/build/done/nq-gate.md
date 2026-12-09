# nq-gate: done

NQ gate v0, judge records and NQ check rows (SPEC §16.3, §16.5, §16.12 T0; §12.7 item 4,
§13.3.6, §13.4.4).

## Built
- `engine/voxpop_engine/nq.py` runs in `control` and uses only the standard library, `textnorm`
  and the database.
  - **Judges (§16.3):**
    - `judge_record` validates the 15 defining fields and returns them as canonical JSON.
    - `judge_id` gives `j_` plus 16 hex.
    - `store_judge` writes the row once, through `records.ensure_judge`.
    - `fake_judge(model_key)` has `asr` set to `fake`; `no_judge(model_key, placement)` has `asr`
      set to `none`.
    - `judge_from_report` takes either §16.3's names or the older names in §8.9.2 and §9.4 that
      the fake ASR reports.
  - **Gate v0 (§16.5):**
    - `gate_v0(expected, words, qc_flags=, vad_speech_s=, duration_s=)` returns a `Verdict`:
      `state`, `reasons`, `transcript`, `figures` and `words`.
    - `gate_v0_result(expected, asr_result_doc)` does the same from a worker's result document.
    - `not_run(code, message)` and `not_run_for_error(error_code, message)` cover checks that
      couldn't run; `ERROR_REASONS` maps §8.12's error codes onto `not_run` reasons.
    - Helpers: `word_rows_problem` and `qc_flags(qc_json)`.
    - The only outcomes are `pass`, `listen` and `not_run`, never `retry`.
  - **Check rows:**
    - `check_take(db, library, take_id, result=… | error=(code, msg), judge=, work_item_id=,
      dispatch_n=, started_at=, finished_at=, env_lock_sha256=, rtf=)` is the one call the
      pipeline needs.
    - It calls `record_check`, which writes the word-rows file
      `work:nq/<project>/<chapter>/<check id>.json` under an `nq_words` intent.
    - `apply_check_cx` then, in one transaction:
      - compare-and-sets the check item to `done` (`late` or `duplicate` change nothing);
      - inserts the `nq_checks` row;
      - copies the verdict to the take;
      - recomputes the segment's state;
      - deletes the intent.
    - Helpers: `check_row`, `components` and `CheckResult`.
- `engine/tests/test_nq.py` (68 tests), on fakes only:
  - Gate v0 on fixture word rows:
    - `pass`, including leading spaces, case and punctuation, and the colour/color, twenty-one/21
      and Mr./Mister normalisation;
    - `listen` for each reason (`mismatch` with its word diff, `gap` at exactly 2.0 s against
      1.99 s, `nothing_heard`, `qc`), and with every reason at once;
    - `not_run` for 12 kinds of unusable rows, every reason code and the §8.12 error mapping.
  - WER and CER against hand-worked cases: 1/6 and 3/22, 1/8 and 5/33, 1/4 and 4/16, 1/8 and 1/33.
  - On the in-process fake TTS and fake ASR:
    - no fault passes;
    - `garble`, `truncate`, `insert` and `repeat` give `mismatch`;
    - `gap` gives `gap`;
    - `silent` and `deaf` give `mismatch` and `nothing_heard`;
    - `mishear` gives `mismatch`;
    - `clip` gives `qc` through `audio.analyze`'s clipped samples;
    - `asr_fail`, a worker crash (`exited`) and a `hot` take the fake can no longer find give
      `not_run`.
  - Judge ids:
    - equal fields give one id;
    - changing any one of the 15 fields gives a new id;
    - fake, real and `none` ids never collide;
    - the refusals.
  - Check rows: every column of the row, the word-rows file, the take's verdict and the item set
    to `done`; a not_run check has no file; a not_run never replaces a verdict that ran; late and
    duplicate checks change nothing; and an interrupted check is finished from its intent alone.

## Tests
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_nq.py`:
  **68 passed** (5.7 s).
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`:
  **1633 passed, 1 failed** (214 s).
  - The failure isn't from this unit. `test_hygiene` flags `engine/voxpop_engine/arbiter.py:1283`
    (`lyrebird_sharing` in a docstring); that file was being edited by an in-flight unit
    (arbiter-lane) at 19:03.
  - This unit's files pass `test_hygiene`.
- Fakes only. No model, GPU, lease or paid API was touched.

## Acceptance
**Met.** Gate v0 gives `pass`, `listen` (with each reason) and `not_run` exactly as §16.5 says,
on fixture word rows and on fake faults.

## Decisions
All 16 are in `docs/build/spec-errata/nq-gate.md`; owner to review. The main ones:
- §16.3's 15-field record is the judge; §8.9.2's names are mapped onto it.
- A fake judge has `device` `fake` exactly when `asr` is `fake`. A CPU judge has no GPU-library
  versions, and a CUDA judge has no `cpu_threads`.
- A `not_run` check needs a judge id, so a worker that never started gets the `none` judge.
- §16.5's fields go in `components_json`, beside `gate: "v0"`.
- `not_run` reason codes, and how §8.12's error codes map onto them.
- Each gap is rounded to 1 µs before it's compared with 2.0 s.
- QC flags are a take's `flags`, plus `encode_gain` and `clipping`. The injected fault is never a
  flag.
- A `not_run` check never replaces a take's verdict that ran.
- If the normaliser fails, the check is `listen` with `mismatch`.

## Follow-ups
- **pipeline-flow:** finish a check item with `nq.check_take(..., work_item_id=item,
  dispatch_n=n)`.
  - Pass the worker's `asr_result`, or `error=(code, message)` from the worker client.
  - In fake mode the judge comes from the result. For a check that didn't run, pass
    `nq.fake_judge(model_key)` in fake mode; otherwise the judge from the last `ready`, or
    `nq.no_judge(model_key, placement)`.
  - Pass `env_lock_sha256` from the `nq` lock, and `started_at` and `finished_at`.
- **Start-up recovery (§13.5.2):** resolve an `nq_words` intent with
  `nq.apply_check_cx(cx, json.loads(apply_json)["nq_check"], dispatch_n=<intent dispatch_n>)`.
- **backend-faster-whisper:** report §16.3's 15 names at `ready` and in `result.judge`. On CPU, the
  GPU fields are null; on CUDA, `cpu_threads` is null. `nq.judge_from_report` validates them.
- **take-writer:** record `clipped_samples`, or `audio.analyze`'s `flags`, in `qc_json`, so the
  `clip` fault reaches the gate as `qc`.
- **API/UI:** the take's `nq.reason` string can come from `reasons_json` (each reason's `code`, or
  the `not_run` message).
- **Owner of `arbiter.py`:** fix the `test_hygiene` hit at line 1283.
