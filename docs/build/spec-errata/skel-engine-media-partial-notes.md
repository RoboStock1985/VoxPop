# skel-engine-media: PARTIAL (not marked done)
Built: engine/voxpop_engine/{audio,auth,events}.py and engine/tests/test_{audio,auth,events}.py, taken from LyreBird commit b9f631f and renamed (voxpop_engine, vp_session, X-VP-Launcher, VoxPop), CRLF stripped.
Tests: test_audio + test_events + test_hygiene: 80 passed. test_auth: collection error (needs voxpop_engine.config and tests/test_api.py from other units).
Follow-up: re-run all three test commands once config and test_api exist; then this file can be treated as done.
