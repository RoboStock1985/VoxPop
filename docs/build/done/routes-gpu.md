# routes-gpu: done

## What it builds
`engine/voxpop_engine/routes/gpu.py`: every §6.11 route (gpu, unload, lane/resume, guard/check,
guard/decisions, hosts/{key}/decision, incidents list/get/reveal) with 409 `conflict` refusals.
`app.py` needed no change (the `gpu` module was already in `routes.MODULES`).

## Files
- engine/voxpop_engine/routes/gpu.py
- engine/tests/test_routes_gpu.py (8 tests, fake stack/pool/guard)

## Tests
- `pytest -q tests/test_routes_gpu.py`: 8 passed.
- Full suite: 2577 passed, 2 failed, neither mine: `test_hygiene::test_no_sister_app_names_outside_docs` (make_icon.py:311, fields.tsx:130, known) and `test_arbiter::test_at_most_one_command_in_flight` (flaky: fails and passes on reruns alone; arbiter unit).

## Decisions
See spec-errata/routes-gpu.md.

## Follow-ups from dependencies
- views: used `gpu_status_view` and `incident_view(folder=)`. arbiter-hosts: used `pool.keep_waiting`,
  `pool.stop_hung`, `procedure.resume`, `stack.gpu_status()`.

## Follow-ups
- **engine-startup:** put `gpu_stack`, `guard` (and `unload_idle`, e.g. a pool idle teardown) in
  `engine.parts`; pass `hosts_info` (env_key, fake, bound_s), real `nq` host state and
  `kernel_log` into `gpu_view` (currently nq host_state "absent", kernel_log "unavailable").
- **engine-startup:** publish `gpu` events if the UI needs them after these POSTs.
