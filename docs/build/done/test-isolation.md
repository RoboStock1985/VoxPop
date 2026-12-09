# test-isolation: done
Built: engine/voxpop_engine/netguard.py (socket guard, install_from_env for VOXPOP_NETGUARD=1), paid/__init__.py, paid/guard.py (GUARDED, PAID_PACKAGES, PaidCallRefused, check, install/uninstall), tests/helpers/{__init__,roots,tools}.py, tests/test_isolation.py (15 tests), and tests/conftest.py extended (autouse socket + paid guards, own_addresses, vp_root at /tmp/vp-test-<8hex> kept on failure, paths over vp_root with path check).
Tests: `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_isolation.py` -> 15 passed. Full suite with `--ignore=tests/test_auth.py`: 331 passed, 1 failed.
Not mine: test_auth.py needs test_api.py (unwritten, another unit); test_hygiene fails on ui/src/lib/storage.ts and ui/tests/storage.test.ts naming LyreBird/MusicPrompter (UI units' files).
Decisions: docs/build/spec-errata/test-isolation.md.
Follow-ups: engine, gpu_worker and nq_worker must call netguard.install_from_env() first; the main engine must call paid_guard.install() in fake/dev mode; add the SDKs to guard.GUARDED/PAID_PACKAGES as M2 adds them.
