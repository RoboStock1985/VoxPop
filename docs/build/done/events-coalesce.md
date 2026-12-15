# events-coalesce: done

Built: the coalescing, throttling, overflow, notice-dedupe and alert behaviour already lived in
`events.py` (events-stream); this unit added fake-clock injection and the tests.

Files:
- `engine/voxpop_engine/events.py`: `EventBus(clock=, call_later=)`; all windows use them.
- `engine/tests/test_events_coalesce.py`: §7.8 tests 1, 2, 3, 5, 8, 9 with a `FakeClock`, plus
  spend/per-chapter windows and notice ref keying.

Tests:
- `pytest -q tests/test_events.py tests/test_events_stream.py tests/test_events_coalesce.py`: 34 passed.
- Full `pytest -q`: 2600 passed, 1 failed (`test_hygiene.py::test_no_sister_app_names_outside_docs`: sister-app name in comments at `setup/make_icon.py:311` and `ui/src/kit/fields.tsx:130`, files of other units; not touched here).

Decisions: see spec-errata/events-coalesce.md.

Dependency follow-ups: events-stream's (gpu publish every 2 s, delta shape, `live.ts` topics
resend, M1b booth check) are for other units; left. incident-notes' follow-ups are for engine
startup, the incident procedure, the launcher and UI; left. skel-engine-media's `test_api.py`
note: left for the unit landing it.

Follow-ups: none new.
