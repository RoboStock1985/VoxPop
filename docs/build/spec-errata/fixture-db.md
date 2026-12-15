# fixture-db errata

1. SPEC 12.10.1 / dbcheck `ids_times`: `perf_stats.voice_id` is `''` for "no voice" (schema 12 default and part of the
   primary key), but `dbcheck.check_ids_and_times` flags it as "not a valid id". The real engine writes it
   (`states.py`), so every M0 fixture trips it. Decision: `test_db_upgrade.py` filters exactly that finding
   (not mine to edit dbcheck.py). Follow-up for the dbcheck owner: skip `''` in `perf_stats.voice_id`, then delete the filter.
2. SPEC 12.10.2 names the files `m<k>.db` / `m<k>.json`; SPEC 9.12 and the unit say `m0-exit.db`. Decision: `m0-exit.db`
   and `m0-exit.json` (the unit's names); the JSON adds a `milestone` key to the specified fields.
3. SPEC 9.11 test 2 assumes an attended owner; a live engine is always unattended (engine-wiring follow-up), so the second
   incident trips the breaker (B2) and quarantines line A. Decision: the tool lets that happen, then resumes the GPU lane
   (`POST /api/v1/gpu/lane/resume`) so the canary and line C finish. The fixture holds 2 incidents, 1 quarantined work item.
4. Row counts of FTS shadow tables are in the JSON `counts` (every non-virtual table); harmless, kept.
