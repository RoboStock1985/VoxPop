# Unit: fake-tts-audio (done)
Built `engine/voxpop_engine/fake_tts.py` and `engine/tests/test_fake_tts.py` (31 tests).
- `render(...)`: pure, deterministic speech-like audio on the 2^-12 grid with the param effects (exaggeration, cfg_weight, temperature), the faults that change audio (garble, truncate, repeat, insert, gap, silent, clip, hot, nan) and the ASR faults recorded for the fake ASR; returns samples, `said`, `speech`, `asr`.
- `audio_key(samples)`, `wav_bytes` (byte-stable float32 WAV), `sidecar_dict`/`write_sidecar` (`.part` + rename; collision is `internal` "fake sidecar collision"), `read_sidecar`, `model_entries` (real keys, 40-zero `model_rev`), `voice_band`, `nominal_duration`, `tokenise`.
- `FakeTts`: `load` (0.5 s, stray `print` plus `os.write(1)`), `unload`, `prepare` (0.2 s, `ref_audio` decode check), `generate` (steps of 20 ms with a cancel hook and progress, `VOXPOP_FAKE_SEC_PER_SEC` and `slow`, oom/cuda/crash/fork/hang/voice_unknown/load_fail/voice_invalid/nan faults), writing the WAV and sidecar before returning.
Tests: `... py.sh -m pytest -q tests/test_fake_tts.py` -> 31 passed; full `pytest -q` -> 1457 passed after the hygiene fix (one stray sister-app name in a docstring, removed).
Decisions: spec-errata/fake-tts-audio.md.
Follow-ups: the TTS host unit must wire `cancel` (raise on cancel), `progress`, the real `os.fork`/SIGKILL hooks and the lease sections around `generate`; fake ASR reads sidecars via `read_sidecar(app_home, audio_key)`.
