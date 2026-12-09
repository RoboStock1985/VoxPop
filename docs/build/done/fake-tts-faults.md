# Done: fake-tts-faults
Extended `engine/voxpop_engine/fake_tts.py`: `FakeTts.section(req_id)` (ledger enter/exit via fake_device), VRAM registration on load/unload (`write_reservation`), `req_id` on load/prepare/generate, `_hang` (ignores SIGTERM, SIGUSR1 dumps stacks), default `os.fork` child hook, cuda/crash always firing inside the section, oom respects `at`.
Tests: `engine/tests/test_fake_tts_faults.py` (20): vram, oom/cuda at load/prepare/generate (fatal, exit left open), crash (hook + real SIGKILL subprocess), load_fail, voice_invalid, voice_unknown, slow, nan, fork, hang (real subprocess), ledger replay.
Commands: `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_fake_tts_faults.py` -> 20 passed (with test_fake_tts.py 51 passed). Full `pytest -q`: 1527 passed, 1 flaky failure `test_arbiter.py::test_at_most_one_command_in_flight` (unrelated timing test, passes on rerun).
Decisions: spec-errata/fake-tts-faults.md.
Follow-ups: the TTS host unit passes `req_id`, wires `kill`/cancel and maps fatal cuda to exit 2; arbiter test flakiness belongs to its unit.
