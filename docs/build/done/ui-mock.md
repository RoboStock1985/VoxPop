# ui-mock: done

Built the UI mock engine on 8696.

Files: `ui/mock/server.ts`, `ui/mock/data.ts` (new); `ui/mock/audio.ts` (added a `speech` synth kind).

- `node mock/server.ts [--port 8696] [--auth]` prints `VP_MOCK_READY`; serves `ui/dist` plus all M0 routes the UI client uses (state, settings, engines + check, booth perform/list, segments, takes, take audio with Range, queue pause/resume, work items + cancel, gpu, unload, lane resume, guard check/decisions, host decision, incidents + reveal, events SSE, topics PUT, health, session) and all 12 M0 events through a fake pipeline (generate with progress, take, check item, NQ pass verdict). Three seeded lines with takes; `#fail` in text fails a line.
- `--auth` needs a session cookie from POST /api/v1/session; `POST /api/__mock/expire` ends sessions.
- `--selfcheck` runs in-process on a free port, calls each route once, checks the events, then tests auth and expiry (50 checks).

Tests: `cd /c/repos/VoxPop/ui && npm run typecheck && node mock/server.ts --selfcheck` -> typecheck clean, "mock selfcheck ok (50 checks)", exit 0.

Decisions: see docs/build/spec-errata/ui-mock.md.

Follow-ups
- Dependency follow-ups (ui-api-state: Shell/Booth init; skel-ui-e2e-mock: harness features) are for other units; not done here. The harness note "shoot.ts needs mock/server.ts" is now satisfied.
- shoot unit: it starts the auth mock on port+1 (8697); SPEC §18.11.3 step 5 wants 8696, one at a time.
- Not browser-tested against ui/dist here (only the API and events).
