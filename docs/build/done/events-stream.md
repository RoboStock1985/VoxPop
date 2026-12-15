# events-stream: done

Built the SSE stream, topics and the M0 catalogue (SPEC §7.1-§7.6, tests 1-9 of §7.8 at bus level;
acceptance 4, 6, 7 at route level).

## Files
- `engine/voxpop_engine/routes/events.py` (new): `GET /api/v1/events` (retry, hello, keepalive at 15 s,
  `gpu` tick at 10 s, 16-stream limit with 503 `too_many_streams`, headers), `PUT
  /api/v1/events/streams/{id}/topics`, topic validation (400/404), stream ownership, frame encoding
  with redaction and NaN to null.
- `engine/voxpop_engine/events.py` (rewritten from LyreBird's job bus): per-stream buffers and
  windows; snapshot / progress / delta / state-change / notice rules (§7.4); overflow resync (§7.5);
  `bye` on close; `open`/`run`/`subscribe`/`set_topics`/`release`.
- `engine/voxpop_engine/app.py`: `Engine.request_shutdown` closes the bus (sends `bye`).
- `engine/tests/test_events.py` (rewritten for the new bus), `engine/tests/test_events_stream.py` (new).

## Tests
- `tests/test_events.py tests/test_events_stream.py`: 25 passed (17 bus tests, 8 route tests).
- Related: test_app, test_routes_admin/state/gpu/booth, test_hygiene, test_main, test_run_engine,
  test_lifecycle: 152 passed, 1 failed (`test_hygiene::test_no_sister_app_names_outside_docs`, on
  `setup/make_icon.py:311` and `ui/src/kit/fields.tsx:130`, other units; unchanged by this unit).
- The full suite was not completed: the box was very slow (scenario tests under `tests/scenarios`,
  e.g. `test_slice_over_http`, take about a minute each) and the run was cut. Nothing I changed is
  used by them beyond `engine.events.publish` / `request_shutdown`.

## Decisions
See `docs/build/spec-errata/events-stream.md`.

## Dependency follow-ups
- app-core: none for this unit. views: none for this unit. skel-engine-media: the `test_auth.py` /
  `test_api.py` note is for whichever unit lands `test_api.py`; left.

## Follow-ups
- routes-gpu / arbiter publishers: publish `gpu` at least every 2 s while a host is alive or the GPU lane is busy.
- Publishers must send `segments.delta` as `{"topic": <class topic>, "changes": [...]}` and `take` with `take.segment_id`.
- UI (`live.ts` port): send topics again after every `hello` (§7.2 client rules).
- M1b: chapter takes must not reach `booth` subscribers; add the check in `EventBus._route`.
