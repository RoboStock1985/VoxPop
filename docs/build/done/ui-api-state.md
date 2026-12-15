# ui-api-state: done

Built (M0 UI contract layer):
- `ui/src/api/types.ts`: typed views (SegmentView, SegmentDelta, TakeView, WorkItemView, WorkSummary, LaneView, GpuStatus, IncidentView, EngineView, Settings, StateView, Page, PerformBody) and typed SSE payloads.
- `ui/src/api/client.ts`: `api.*` calls for every M0 route the UI uses (state, settings, engines, booth perform/list, segment, takes, take, audio URL, queue pause/resume, work items, GPU, guard, host decision, incidents, topics PUT); `PUT` method; `openEventStream(handlers, topics)`.
- `ui/src/state/live.ts`: topics (`setTopics`, URL `?topics=`, PUT after hello), resync on every later hello and on `resync`, `bye` handled; 45 s watchdog, 401 probe and 1-15 s backoff were already there.
- `ui/src/state/server.ts`: typed store, tolerant `applyState`.
- `ui/src/state/booth.ts` (new): booth store with `liveMark` guard, `updated_at` ordering, `loadBooth/loadMoreBooth/loadTakes/performLine/cancelWorkItem`, `initBooth()` (subscribes to events, topic `booth`, resync).
- Tests: `client.test.ts` (all 26 routes against recorded shapes and the OpenAPI file, errors, topics URL), `stores.test.ts` (booth guard, deltas, takes, progress, load/perform, hello/topics/resync, watchdog).

Tests: `cd /c/repos/VoxPop/ui && npm test && npm run build` -> 86 pass, 0 fail; typecheck and vite build clean.

Decisions: see docs/build/spec-errata/ui-api-state.md.

Follow-ups
- Shell/Booth unit: call `initBooth()` after `bootstrap()` succeeds, and `loadBooth()`; call `setTopics(['booth', 'segment:<id>'])` as needed.
- Screens' units: dependency follow-ups from skel-ui-lib (setActionErrorReporter, installShortcuts, etc.) were for the shell unit, not done here.
- Optional: stronger runtime shape checks per view if the engine drifts (only wrapper keys are checked now).
