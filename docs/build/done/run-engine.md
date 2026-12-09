# run-engine: done
Built engine/run-engine.sh (no_env / env_mismatch exit 3, cd engine, `exec env -i <allowlist> python -s -m voxpop_engine`), engine/tests/test_run_engine.py (stub python in temp home: errors, args, CWD, exact env), engine/tests/test_setup_scripts.py (forbidden-install scan, setup/envs/<key>/ check).
Tests: `py.sh -m pytest -q tests/test_run_engine.py tests/test_setup_scripts.py`: 9 passed. Full suite: 221 passed, 1 failed (test_hygiene: other units' ui/ files name the sister app; tests/test_auth.py can't import test_api, not built yet).
Decisions: docs/build/spec-errata/run-engine.md.
Follow-ups: the full-suite command fails until test_api exists and ui storage files pass the hygiene scan.
