# skel-engine-media errata

- SPEC §9/§19 (test_auth): the copied `tests/test_auth.py` imports `voxpop_engine.config` and `test_api` (`LiveEngine`, `SSE`, `assert_error`), owned by other units. Decision: copy it faithfully, renamed only. Its collection fails until `config.py` and `test_api.py` land. Its 4 pure AuthManager tests pass with stubs (checked in scratch); the 8 HTTP tests need the live engine.
- Acceptance "copied tests pass" is therefore met for audio and events, and for auth only once config/test_api exist.
