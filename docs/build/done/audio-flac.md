# audio-flac: done

Added to engine/voxpop_engine/audio.py: `BadAudio` (code "bad_audio"), `silence_fraction`, `encode_take(src, dest, *, fault=None)`.
Reads a host float32 WAV, refuses unreadable/empty/non-finite (nothing written), applies one constant gain to -0.1 dBFS if peak > 1.0 (recorded as `qc.passes=["encode_gain"]`, `qc.encode_gain_db`), writes `soundfile.write(format="FLAC", subtype="PCM_24")` at native rate, undithered. Returns frames, duration_s, sample_rate, channels, peak_dbfs, rms_dbfs, qc{dc_offset, silence_frac, encode_gain_db, fault, passes}.
LyreBird QC (analyze, peaks, preview) kept. Tests added to engine/tests/test_audio.py (round trip, gain not clip, bad_audio cases, QC, determinism).

Tests: tests/test_audio.py: 74 passed. Full suite: 755 passed with `--ignore=tests/test_auth.py`; unfiltered run fails collection because test_auth.py imports `test_api`, which another unit has not yet created.
Decisions: see spec-errata/audio-flac.md.
Follow-up: peaks BLOB (§13.4.5) not in this unit's scope; compute_peaks still LyreBird JSON-pair form.
