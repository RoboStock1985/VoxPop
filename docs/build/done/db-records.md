# db-records: done

Built `engine/voxpop_engine/records.py`: `ensure_booth` (one project + one chapter, one transaction, idempotent, base_seed in settings_json), `project_base_seed`, `ensure_recipe`/`recipe_id`/`check_recipe`, `ensure_judge`/`check_judge`, `ensure_fixture_voice`; raises `IdCollisionError` (`id_collision`) when a different definition has an existing id. Tests: `engine/tests/test_records.py` (6).

Tests: `py.sh -m pytest -q tests/test_records.py` -> 6 passed. Full suite `-m pytest -q --ignore=tests/test_auth.py` -> 467 passed, 1 failed (test_hygiene, ui/ sister-app names, not this unit). Plain `-m pytest -q` aborts at collecting tests/test_auth.py (imports test_api from a later unit), as before.

Decisions: spec-errata/db-records.md.
Follow-ups: startup unit calls ensure_booth at open step 9; ensure_fixture_voice for fake mode; owner of ui/ fixes the hygiene failure.
