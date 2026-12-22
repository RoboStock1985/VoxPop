# Errata: fixture-db

1. SPEC 12.10.2 / dbcheck: `perf_stats.voice_id` is `''` for "no voice" (schema default and primary-key sentinel), and dbcheck's `ids_times` reports it as a bad id. Decision: `tests/test_db_upgrade.py` filters that one finding; remove the filter when dbcheck skips the sentinel.
2. SPEC 12.10.2 (JSON summary `rows`) vs the copy-hygiene test (no sister-app names outside docs/): lease rows quote the sister app's name in `lease_json`. Decision: `make_fixture_db.py` leaves any column whose text names the sister app out of the sampled rows (counts are unaffected; the .db keeps the data).
