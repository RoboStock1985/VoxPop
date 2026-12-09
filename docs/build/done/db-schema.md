# db-schema: done

Built: `engine/voxpop_engine/sql/schema_v1.sql` (the 112-statement schema, copied from docs/build/inputs), `db.py` additions (`split_statements`, `run_sql_file` using `complete_statement`, `migration_1`, `MIGRATIONS = [migration_1]`, a `migrations` row per migration inside its transaction, `APP_VERSION`), SPEC §12.4 now holds the eight SQL blocks (E1), tests `engine/tests/test_db_schema.py` (14: SQL equals SPEC, 112 statements, new DB == file alone, migrations row, newer schema refused, failed migration rolls back, and the guards of validate.py/validate2.py).

Tests: `py.sh -m pytest -q tests/test_db_schema.py tests/test_db.py` -> 35 passed. Full suite `-m pytest -q --ignore=tests/test_auth.py` -> 461 passed, 1 failed (test_hygiene: sister-app names in ui/ files, not this unit). `tests/test_auth.py` can't be collected (imports `test_api` from a later unit), so the plain full-suite command aborts at collection, as before.

Decisions: see spec-errata/db-schema.md.
Follow-ups: startup unit does §12.2 step 9 (properties row, Booth); owners of ui/ fix the hygiene failure; the data-layer unit adds dbcheck.py consistency checks.
