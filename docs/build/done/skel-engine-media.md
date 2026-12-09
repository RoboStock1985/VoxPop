# skel-engine-media — done (accepted with a deferred test; decided by Claude, owner to review)

**Built** (by the unit agent, 2026-12-09):
- `audio.py`, `auth.py` and `events.py` are copied from LyreBird commit b9f631f and renamed: `voxpop_engine`, the `vp_session` cookie, the `X-VP-Launcher` header and VoxPop identity strings. CRLF line endings are stripped.
- Their tests are copied and renamed the same way.

**Tests:**
- `test_audio.py`, `test_events.py` and `test_hygiene.py` pass: 80 passed in total.
- `tests/test_auth.py` can't be collected yet. It imports `tests/test_api.py` (LiveEngine, SSE, `assert_error`), which a later unit owns.
- In a scratch stub run, its 4 AuthManager unit tests passed, and its 8 HTTP tests errored because they need the live engine.

**Why accepted:** the one missing test depends on a file this unit doesn't own. Leaving it partial would block five units: auth-requests, auth-sessions, audio-flac, events-stream and events-coalesce.

**Follow-up (required):**
- Once `tests/test_api.py` exists, `tests/test_auth.py` must pass in full.
- The auth-requests and auth-sessions units, or whichever unit lands `test_api.py`, run it.
