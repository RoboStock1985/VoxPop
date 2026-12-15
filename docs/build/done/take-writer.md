# Done: take-writer (Milestone 0)

## Built
`engine/voxpop_engine/takes.py`: `TakeWriter(db, library, tmp_dir=, crash=, disk=, publish=).write(item_id, dispatch_n, event, ready, expected=, sent_text=, voice_ref_sha256=, provider_voice_id=, runtime=, fault=)` runs §13.5.1 steps 1-8:
1. dispatch check (late: host output deleted, `late_result` logged, nothing stored);
2. read/encode via `audio.encode_take` (`bad_audio` for unreadable, empty, NaN/inf);
3. recipe built from item + `ready` + result; mismatch on `model_key`, `model_rev`, `device`, `precision`, `sample_rate` gives `provenance_mismatch`;
4. FLAC 24-bit at the native rate to `work:takes/<p>/<c>/<take>.flac.<8hex>.part`, fsync, SHA-256, size, frames, peaks BLOB (§13.4.5), qc_json (dc_offset, silence_frac, encode_gain_db, fault, notes), `encode_gain` pass;
5. `file_intents` row; 6. rename + fsync folder; 7. `states.complete_generate` (recipe, take, NQ check, mirror for paid, perf_stats, intent delete); 8. host output deleted.
The four `take.*` crash points, a `take.created` publish hook, the disk floor wait, and `apply()` (an async `Scheduler.apply` adapter taking a `context` callable) are included. Failures raise `scheduler.WorkError` (`bad_audio`, `provenance_mismatch`, `write_failed`, `internal_error`).

Files: `engine/voxpop_engine/takes.py`, `engine/tests/test_takes.py` (39 tests).

## Tests
- `... py.sh -m pytest -q tests/test_takes.py`: 39 passed.
- Full suite: 2322 passed, 2 failed (884 s). `test_hygiene` is the known failure (`setup/make_icon.py:311`, `ui/src/kit/fields.tsx:130`, not this unit). `test_fake_device::test_concurrent_processes_append_whole_lines` failed under load (other units were running pytest at the same time) and passes when rerun alone.

## Acceptance
Take-writer row of §13.12: 24-bit FLAC at the native rate; hash, size and frames match the row; committed after the rename; NaN/inf/empty/unreadable give `bad_audio` and mismatch gives `provenance_mismatch` with nothing stored; overshoot gives a recorded `encode_gain`.

## Decisions
See `docs/build/spec-errata/take-writer.md`.

## Follow-ups from dependencies
- scheduler-items (engine-startup, routes-queue): not for this unit.
- library-paths: used `Library.work_take`; sweep/intent units use `is_part_file`. Left for them.
- audio-flac: peaks BLOB done here (`takes.peaks_blob`); `audio.compute_peaks` is still the old JSON-pair form (left for the waveform route unit).
- backup-disk: not for this unit (disk monitor used only for the floor wait).

## Follow-ups
- engine-startup: build `TakeWriter(db, lib, tmp_dir=paths.tmp_dir, disk=monitor, publish=...)` and pass `lambda i, r: writer.apply(i, r, context=...)` as the scheduler's `apply`; `context` supplies `ready`, `expected` (pins from `models.lock.json`), `sent_text`, `voice_ref_sha256`, `runtime`.
- Start-up recovery (§13.5.2) resolves a `take` intent: file present and no row, delete or adopt; rebuild peaks from the file.
- Promote `library._fsync_file/_fsync_dir/_link_no_clobber` to public names.
- Cloud fields (`cost_usd_micro`, `billed_chars`, provider ids) are not written yet (M4b).
