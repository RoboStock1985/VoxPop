# db-settings: done
Built engine/voxpop_engine/settings.py (registry of §6.7 + §13.11 keys, get_settings, atomic update_settings, SettingsError(code, field), set_guard_decision, properties get/set, ensure_db_uuid) and engine/tests/test_settings.py (24 tests).
Tests: `pytest -q tests/test_settings.py` -> 24 passed. Full suite: 512 passed; 1 failure (test_hygiene: sister-app names in ui/ files, another unit) and test_auth.py collection error (imports missing test_api, another unit). Neither touches settings.
Decisions: see spec-errata/db-settings.md.
Follow-ups: wire routes (PATCH maps SettingsError to 400/409); call ensure_db_uuid at DB creation; test_api.py missing; ui hygiene mentions.
