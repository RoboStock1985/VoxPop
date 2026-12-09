# fake-asr: done

Built `engine/voxpop_engine/fake_asr.py` (`FakeAsr.transcribe`, `judge_dict`, `validate_words`,
`write_result`) and `engine/tests/test_fake_asr.py` (11 tests). It keys the audio (works from a 24-bit
FLAC), loads the sidecar, reports words/text/segments/vad/judge per SPEC §9.4 and §8.9.2, applies
deaf/asr_fail/asr_slow/asr_hang/mishear from sidecar and command, refuses unknown audio with
`bad_request`, validates word rows (`bad_output`), writes `out_json` via .part+fsync+rename. No GPU.

Tests: `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_fake_asr.py` -> 11 passed.
Full suite: 1539 passed (159 s).

Decisions: see docs/build/spec-errata/fake-asr.md.
Follow-ups: the nq_worker --fake dispatch should call `FakeAsr.transcribe`, passing `cancel` and `faults`.
