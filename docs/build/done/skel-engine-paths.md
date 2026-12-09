# skel-engine-paths: done
Built: engine/voxpop_engine/{config,interop,library,gpu}.py and engine/tests/test_{interop,library,gpu}.py (renamed copies). config: VoxPop, port 8680, fallbacks 8681-8685, VOXPOP_HOME/VOXPOP_LIBRARY, no music catalogue.
Tests: test_interop+test_library+test_gpu 93 passed; test_hygiene 3 passed; full suite passes except collection of another unit's test_auth.py (needs test_api, not yet written) - ran with --ignore for it.
Decisions: see docs/build/spec-errata/skel-engine-paths.md.
Follow-ups: library take naming to be replaced (UTC, FLAC, stored-path grammar); Paths.gpu_lease_dir later.
