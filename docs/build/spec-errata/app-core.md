# Spec errata: app-core

- **§6.2 query parameters.** "only those documented for the route" has no mechanism. Decided: an
  app-level dependency (`reject_unknown_query`) compares the request's query names with the
  `Query` parameters declared on the matched route and its dependencies, for `/api/` paths only
  (static files may carry cache-busting queries). Routes must therefore declare every parameter
  they take as a FastAPI `Query`. `GET /api/health?x=1` is 400.
- **§6.2 request bodies.** Checked in `RequestRulesMiddleware`, only when a body is present:
  a body-less POST (e.g. shutdown) needs no content type. Order: 413 (Content-Length, then bytes
  counted while reading), 415, then 400 for invalid JSON or a non-object. Upload routes (M1a+)
  opt out through `create_app(raw_body_prefixes=...)`.
- **§6.2 405.** A known API path with the wrong method answers 405 `method_not_allowed` (found by
  asking the other routes for a partial match), not 404.
- **§6.2 shutting down.** "every route except health and admin": static UI paths and unknown
  paths also answer 503. Auth (401/403) is checked before 503.
- **§1.5.1 `details`.** Every error body carries `details` (an empty object when none), since the
  spec shows it as optional but the contract test wants a stable shape.
- **§1.5 / §5.4.4 item 4.** Library exceptions (including `ValueError`, `FileNotFoundError`)
  are 500 with a ref; LyreBird mapped them to 400/404. Only `ApiError` subclasses map to codes.
  Pydantic validation messages (field path + rule) are used as-is, redacted.
- **Engine.** LyreBird's Engine held scheduler/worker/library/presets. VoxPop's holds paths, db,
  events, auth, fake, and a `parts` dict that later units fill (`build_engine(..., scheduler=...)`);
  `stop_services` awaits `shutdown()` on every part, then closes events. `request_shutdown` sets
  `stopping` at once (from any thread), which health reports as `state: "stopping"`.
- **routes/.** `routes/__init__.py` imports `admin, state, booth, gpu, events` if they exist and
  calls each module's `register(app, engine)`; the static catch-all is registered after them.
- **Not done here.** `POST /api/v1/admin/nonces` and shutdown/status belong to routes-admin; the
  OpenAPI export (§6.1/§6.17 test 1) is a later unit. Test 6 uses `Engine.request_shutdown` and a
  stub admin route.
