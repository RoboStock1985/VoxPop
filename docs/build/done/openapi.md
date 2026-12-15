# openapi: done

## Built
- `tools/export_openapi.py`: builds the app over a throwaway fake engine in a temp folder and writes
  `docs/api/openapi-v1.json` (sorted keys, indent 2, LF). `--check` compares only. `normalise()` makes the
  output independent of hash seed (see spec-errata/openapi.md).
- `docs/api/openapi-v1.json`: 35 paths (`/api/health` + `/api/v1/...`).
- `engine/tests/test_openapi.py` (13 tests): regenerated == checked-in file; shape; success bodies are
  objects; errors carry error/message and `Cache-Control: no-store`.

## Tests
- export tool: wrote file, stable md5 over 4 runs.
- `tests/test_openapi.py`: 13 passed (3 consecutive runs).
- Full suite: 2663 passed, 1 failed: pre-existing `test_hygiene::test_no_sister_app_names_outside_docs`
  (setup/make_icon.py:311, ui/src/kit/fields.tsx:130; other units). An earlier run also hit a one-off failure in
  `test_dev_scripts::test_dev_engine_starts_on_8690...` (dir list order home/lease/library) that passed on rerun.

## Follow-ups
- Dependency follow-ups (engine-shutdown, routes-state, events-stream): none were for this unit.
- Whenever any unit adds/changes a route or model, rerun `tools/export_openapi.py` and have the owner commit
  the file; the test fails until then.
- Owner: reword the two hygiene hits; check `test_dev_scripts` flakiness (directory order).
