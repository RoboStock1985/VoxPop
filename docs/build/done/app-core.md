# Done: app-core

Built `engine/voxpop_engine/app.py`: error model (`ApiError` and subclasses, redacted, `details`,
500 with ref), `Utf8JSONResponse` (objects only, charset), `RequestRulesMiddleware` (503 while
stopping, 413/415/400 body rules, no-store on API JSON), `reject_unknown_query`, helpers
(`path_id`, `query_bool`, `query_int`, `page_limit`, `encode_cursor`/`decode_cursor`, `Body`),
`Engine`/`build_engine`, `create_app` with `GET|HEAD /api/health`, `POST /api/v1/session` and the
static UI (§6.15). `routes/__init__.py` registers later route modules. `tests/test_app.py`: 20 tests
(§6.17 tests 2, 6 503-part, 7, plus health, session, errors, static UI).

Tests: `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_app.py` -> 20 passed. Full suite: see final report.

Decisions: docs/build/spec-errata/app-core.md.

Follow-ups: routes-admin adds `admin` module (nonces, status, shutdown calling
`engine.request_shutdown`); `__main__.py` should build the app with `build_engine`/`create_app`
and drop `health_token` from VP_READY; OpenAPI export is a later unit.
