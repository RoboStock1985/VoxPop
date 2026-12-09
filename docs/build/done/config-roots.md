# config-roots: done
Built: engine/voxpop_engine/config.py (VERSION 0.0.1, port constants, ConfigError, check_port, real_home/real_roots, Paths with models_root/lease_dir/library_source/fake, default_paths with §4.3 precedence and all refusals; _detect_windows_music_dir removed, no library fallback) and engine/tests/test_config.py (40 tests, temporary HOME throughout).
Tests: `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_config.py` -> 40 passed. Full suite: all pass with `--ignore=tests/test_auth.py` (it needs test_api.py from another unit, not yet written).
Decisions: docs/build/spec-errata/config-roots.md.
Follow-ups: __main__ should call default_paths(...) and map ConfigError.code to VP_ERROR; the lease/launcher units use Paths.lease_dir; `--default-library` and stored setting plumbing live in the engine start-up unit.
