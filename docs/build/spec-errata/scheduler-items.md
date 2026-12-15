# Spec errata: scheduler-items

- **§12.6.2 / §10.9.3 column name.** §10.9.3 says `infra_incidents`; the table (§12) has `infra_attempts`. Used `infra_attempts`.
- **§12.6.2 `priority`.** The table column is an INTEGER ("higher first"); §10.5.2 has four named classes with rank 0 = first. Decided: `priority = 4 - rank` (recovery 4, interactive 3, production 2, background 1), `PRIORITY_VALUE` in `scheduler.py`.
- **§12.6.2 owner retry of a quarantined item.** A final state is never left, so a retry is a new item. The unique index `work_one_generate_per_attempt` allows one non-cancelled generate item per (segment, text_rev, attempt), so the retry takes the next `attempt` and keeps the planned `seed` (§10.9.3's "same attempt" applies to the automatic requeue only). It carries `infra_attempts` and `incident_ids_json`, so one more incident quarantines it at once.
- **§6.9 pause.** Pausing moves every queued item to `waiting` with `wait_reason = lane_paused` (one row update each, the table lists `lane_paused`); resume moves them back. Only items waiting for `lane_paused` are released by resume.
- **§6.9 cancel of a running item.** Only `cancel_requested_at` is set, unless the request is still waiting inside the arbiter (withdrawn) or the item's kind is in `mid_call_cancel_kinds` (the engine's per-step hook; empty until a backend supports it). No host is signalled and there is no watchdog (§8.17).
- **A GPU `cancelled` outcome with no cancel request** (the arbiter withdrew it) ends the item `failed` / `cancelled_by_engine`; the table has no `dispatched` -> `queued` edge for it.
