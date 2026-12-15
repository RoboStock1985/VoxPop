# views (done)

Built `engine/voxpop_engine/views.py`: pure builders for §6.16's SegmentView, TakeView,
WorkItemView, LaneView, WorkSummary, GpuStatus, IncidentView, AlertView and Drain, plus `instant`,
`num`, `json_text` (allow_nan=False), `collection`, `voice_object`, `folder_win`. Every field is
present and null when empty; instants are 24-character UTC; non-finite numbers become null; error
messages are redacted; stored paths are never exposed. Readers take `Database` and never write.
Tests: `engine/tests/test_views.py` (14 tests; each view on a fixture record, field sets, formats).

## Test commands and results
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_views.py` : 14 passed.
- Full suite: 2379 passed, 1 failed: `test_hygiene::test_no_sister_app_names_outside_docs`, only on `setup/make_icon.py:311` and `ui/src/kit/fields.tsx:130` (other units; arbiter-hosts follow-up). views files are clean.

## Decisions
See docs/build/spec-errata/views.md.

## Follow-ups from dependencies
- app-core, pipeline-flow, arbiter-hosts follow-ups are for engine-startup/routes; none was meant for views.

## Follow-ups
- **routes-booth/queue/gpu:** use these builders; `GET /api/v1/gpu` passes
  `stack.gpu_status(...)` into `gpu_status_view` with `hosts_info`, `nq`, `last_incident_id`.
- **routes-queue:** pass the live `progress`/`eta_s` of the running item to `work_item_view`, and
  the arbiter lane status to `work_summary(gpu_lane=...)`.
- **incident folder:** callers give the incident's WSL folder to `incident_view(folder=...)`.
