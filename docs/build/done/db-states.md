# db-states: done

Built `engine/voxpop_engine/states.py`: segment state derivation (`segment_state`, `recompute_segment_state[_cx]`, `recompute_chapter_cx`, `state_mismatches`, `chapter_counts`; SPEC §12.6.1 rows 1-10), `complete_generate` (§12.7 item 3 compare-and-set on dispatch: outcomes stored / stale / late / duplicate; stores recipe + take, queues NQ check and paid mirror item, deletes the take's file intent, updates measurements), and `perf_stats` rules (`update_perf[_cx]`, `get_perf`: EMA 0.3, rise-at-once for vram_peak_mb and rss_load_peak_mb, median of newest 64).

Files: engine/voxpop_engine/states.py, engine/tests/test_states.py.
Tests: `py.sh -m pytest -q tests/test_states.py` -> 21 passed. Full suite `-m pytest -q --ignore=tests/test_auth.py` -> all pass (plain run aborts collecting test_auth.py, which imports test_api from a later unit).
Decisions: docs/build/spec-errata/db-states.md.
Follow-ups: NQ-result transaction (§12.7 item 4), circle (item 5), new-text-revision (item 1) and requeue transactions should call `recompute_segment_state_cx`; queue unit may replace `next_seq`.
