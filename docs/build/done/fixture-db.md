# fixture-db: done

Built: `tools/make_fixture_db.py --milestone m0` runs a fake-mode LiveEngine through the slice (line, garble variant) and fault test 2 (cuda incident plus two lines, breaker, resume), saves `engine/tests/fixtures/db/m0-exit.db` via `VACUUM INTO` (634,880 bytes, user_version 1, quick_check ok) and `m0-exit.json` (schema, user_version, counts, sample rows).
`engine/tests/test_db_upgrade.py`: size/summary, open + migrate + quick_check + dbcheck + sample rows read back, newer schema refused with code `db`.

Tests: make_fixture_db run OK; test_db_upgrade 4 passed; full suite 2795 passed, 3 failed: the hygiene failure was this unit's (fixed, see errata 2); the other two (test_fault_poison_pill, test_pipeline gpu placement) passed on rerun in isolation, and had run alongside another pytest process (timing flakiness under load).

Decisions: see docs/build/spec-errata/fixture-db.md.

Follow-ups: dbcheck owner: skip the `perf_stats.voice_id = ''` sentinel, then drop the filter in test_db_upgrade.py. Dependency follow-up (last_user_action_at to wire_gpu) is for the wiring/routes owner, left. Possibly flaky under load: the two scenario tests above (owners: fault-cuda-incident / slice-t0).
