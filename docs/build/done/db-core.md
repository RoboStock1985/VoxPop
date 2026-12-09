# db-core: done

Built: `engine/voxpop_engine/ids.py` (random/derived ids, `IdCollisionError`, instants, dates, canonical JSON; stdlib only), `engine/voxpop_engine/db.py` (`Database`: open sequence steps 1-8 with the exact §12.2 messages, pragmas WAL/synchronous FULL/foreign_keys/busy_timeout 5000, application_id check, migration runner with premigrate backup, RLock + re-entrant `BEGIN IMMEDIATE` `write()`, `read()`, read-only `file:...?mode=ro` connection, `backup_to` via VACUUM INTO without the write lock, close = optimize + checkpoint TRUNCATE), tests `engine/tests/test_db.py` (21) and `test_ids.py` (9+).

Tests: `...py.sh -m pytest -q tests/test_db.py tests/test_ids.py` -> 36 passed.
Full suite `-m pytest -q`: 445 passed, 1 failed (test_hygiene sister-app names in ui/ files, not this unit), plus tests/test_auth.py cannot be collected (imports test_api, from a later unit). Neither is caused by db-core.

Decisions: see spec-errata/db-core.md.
Follow-ups: schema unit appends migrations to `db.MIGRATIONS`; startup unit does step 9 and passes backups_dir/backups_display; the unrelated hygiene failure in ui/ needs its owning unit.
