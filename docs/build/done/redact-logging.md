# Done: redact-logging
Built: engine/voxpop_engine/redact.py (registry, PATTERNS, redact_text, RedactingFormatter in UTC,
install_log_redaction with noisy loggers at WARNING, new_error_ref/unexpected_error_body for 500s),
engine/voxpop_engine/credentials.py (is_credential_name, scrub_environment with one WARNING,
disable_core_dumps, key_file_state with `disabled` in fake/dev without touching fs, harden_process),
tests/test_redact.py, tests/test_credentials.py.

Tests: `... py.sh -m pytest -q tests/test_redact.py tests/test_credentials.py` -> 24 passed.
Full suite: tests/test_auth.py fails to collect (imports `test_api`, another unit's file, not yet present);
with `--ignore=tests/test_auth.py`: 303 passed, 2 failed, both outside my files
(test_hygiene: sister-app names in test_main.py:169 and ui/ files; test_lifecycle matcher fixture).

Decisions: see spec-errata/redact-logging.md.

Follow-ups (owner of __main__.py / app.py):
- In `__main__._start`: call `credentials.harden_process()` before provider imports, and make
  `configure_logging` use `redact.RedactingFormatter()` on both handlers + `redact.install_log_redaction()`.
- app.py 500 handlers should use `redact.new_error_ref()` / `unexpected_error_body()`.
- Keystore should call `redact.register_secret()` on loaded keys.
