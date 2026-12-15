# routes-state: done

## Built
- `engine/voxpop_engine/envs.py`: `quick_check`, `health_check` (stamp + last standard check, files
  only, no subprocess), `engine_view`/`engine_views`/`engine_keys` (the catalogue; fakes report
  installed and passing, §9.3.1).
- `engine/voxpop_engine/routes/state.py`: `GET /state` (`state_view(engine)`, reusable by the hello
  event), `GET/PATCH /settings` (all-or-none via `settings.update_settings`; `SettingsError` ->
  400/409 with `details.field`; `settings` event), `GET /engines`, `GET /engines/{key}`,
  `POST /engines/{key}/check` (202, background, `engine` event).
- Tests: `engine/tests/test_envs.py`, `engine/tests/test_routes_state.py`.

## Tests
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_routes_state.py tests/test_envs.py`: 20 passed.
- Full suite: the run exceeded the 10-minute tool limit and was still in flight when this was written. Hygiene run alone: 2 passed, 1 failed (`test_no_sister_app_names_outside_docs`, pre-existing, only on setup/make_icon.py:311 and ui/src/kit/fields.tsx:130, other units). Neighbouring suites (app, views, settings, registry) pass: 86 passed.

## Decisions
See docs/build/spec-errata/routes-state.md.

## Follow-ups from dependencies
- db-settings: "PATCH maps SettingsError to 400/409" done here. Others (ensure_db_uuid at DB
  creation, test_api.py) left for engine-startup.
- views: gpu/queue builders left for routes-gpu/queue. registry/app-core follow-ups not for this unit.

## Follow-ups
- routes-gpu / engine startup: register `engine.parts["gpu_status"]` (callable -> GpuStatus) so
  `state.gpu` is live; the events route should send `state_view(engine)` in `hello`.
- Engine startup should pass the real `keep_models_loaded` residency probe state when known.
