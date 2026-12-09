# dbcheck: done

Built `engine/voxpop_engine/dbcheck.py`: `Problem`, `CHECKS` (segment_text, block_text, segment_state, take_nq, voice_rights, recipe, paths, ids_times), `run_checks(cx)`, `check_database(db)` (read-only connection, one snapshot), plus `fts_query` and `search_segments`.
Tests: `engine/tests/test_dbcheck.py` (55 cases: clean DB passes, each check catches its seeded fault, search insert/edit/removal, accent folding, hostile input).
Commands: `py.sh -m pytest -q tests/test_dbcheck.py` -> 55 passed. Full suite `-m pytest -q --ignore=tests/test_auth.py` -> all pass (plain run still aborts collecting test_auth.py, which imports test_api from a later unit).
Decisions: docs/build/spec-errata/dbcheck.md.
Follow-ups: `tools/db_upgrade_check.py` and the Settings endpoint should call `check_database`.
