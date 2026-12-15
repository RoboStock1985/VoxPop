# Done: routes-booth

## Built
`engine/voxpop_engine/routes/booth.py` (registered by the existing `routes.MODULES` entry `booth`;
`app.py` needed no edit).

- `POST /api/v1/booth/segments` (202): every field rule of §6.9, `LineError` mapped to 400/409 with
  `details`, `segments.delta` (topic `booth`) published.
- `GET /api/v1/booth/segments`, `GET /api/v1/segments/{id}`, `GET /api/v1/segments/{id}/takes`:
  newest first, keyset cursors, `total`.
- `GET /api/v1/takes/{id}`; `GET|HEAD /api/v1/takes/{id}/audio`: streamed from the file in 256 KiB
  chunks; Range (one range, suffix, open end; multiple/other-unit/garbage ignored), 416 with
  `Content-Range: bytes */size`, `If-Range`, `If-None-Match` 304, `file_missing` 404 that marks
  the take's `file_state` `missing`.
- `GET /api/v1/queue`, `POST /api/v1/queue/pause|resume`, `GET /api/v1/work-items/{id}`,
  `POST /api/v1/work-items/{id}/cancel` (202; finished item 409 `conflict`).
- Needs `engine.parts["flow"]` (a `Flow` with its scheduler built); `scheduler` falls back to
  `flow.scheduler`; `library` optional; missing flow is 503 `unavailable`.
- Queue summary is `routes.admin._work` (arbiter lane + scheduler pause state).

## Tests
`engine/tests/test_routes_booth.py`: 31 tests (validation table, honest capabilities, lists and
cursor walking, queue/cancel, and a full slice over HTTP through the fake arbiter rig and a
`--fake` Chatterbox host with every Range/ETag/If-Range/304/416/HEAD/missing-file case).
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_routes_booth.py` -> 31 passed.
- Full suite: 2570 passed, 1 failed: `test_hygiene.py::test_no_sister_app_names_outside_docs`, from
  "LyreBird" in `setup/make_icon.py:311` and `ui/src/kit/fields.tsx:130` (other units' files; my
  one hit in booth.py was removed). Not routes-booth's to fix.
The test module imports the Rig and Studio from `tests/scenarios` by a `sys.path` insert.

## Decisions
See `docs/build/spec-errata/routes-booth.md` (fault field as tokens, `when`/`confirm` in M0,
param honesty via `offered_params`, cursor shape, error order).

## Follow-ups from dependencies
- pipeline-flow "routes-booth: call perform_line, map LineError, map events to topics":
  done for LineError and `segments.delta` on the line's creation; mapping `take`/`work_item` events
  onto SSE topics (`booth`, `segment:`) and later `segments.delta` left for **routes-events**.
- routes-state follow-ups (gpu_status part, hello state) left for routes-gpu / events / startup.
- app-core: nothing for this unit.

## Follow-ups
- **engine-startup:** put `flow` (and `scheduler`) into `engine.parts`; the queue comes back
  paused after restart (`start_paused`).
- **routes-events:** emit `segments.delta` for take/verdict changes of a Booth line.
- **M1a:** `/preview`, `renders`, `circle`, `voice_id`, presets in the engine view.
- **M4b:** `confirm`, `switch_needed` for Tier 1.
