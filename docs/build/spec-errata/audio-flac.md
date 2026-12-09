# audio-flac errata

- §13.4.5: `silence_frac` threshold is unspecified (RMS or peak). Decided: per-10 ms-window RMS below -60 dBFS; trailing partial window ignored.
- §13.4.5: "peak above 0 dBFS" taken as sample magnitude > 1.0; exactly 1.0 gets no gain.
- §13.4.5: peak_dbfs/rms_dbfs are reported from the decoded 24-bit file (after gain), not the source.
- §13.4.5: error type unspecified. Decided: `audio.BadAudio(ValueError)` with `.code == "bad_audio"`; missing/unreadable file also maps to it.
- Existing `_frames`/`analyze` (LyreBird QC) kept unchanged; they raise ValueError on NaN, but `encode_take` checks first and raises BadAudio.
