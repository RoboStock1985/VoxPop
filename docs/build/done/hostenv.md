# hostenv: done
Built engine/voxpop_engine/hostenv.py (build, tool_env, cache_vars, identity_marks, host_settings, EnvNotAllowed code env_not_allowed) and engine/tests/test_hostenv.py (11 tests).
Tests: test_hostenv.py 11 passed; full suite passes except tests/test_auth.py, which fails at collection (imports test_api, owned by another unit not yet built).
Decisions: see docs/build/spec-errata/hostenv.md.
Follow-ups: host launcher must call build() and map EnvNotAllowed to host start failure; per-env `host_env` lock hashing (env.lock.json) is not here.
