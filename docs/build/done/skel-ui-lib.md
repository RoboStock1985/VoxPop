# skel-ui-lib: done

Built: ui/src/lib/{format,motion,useAction,storage,notify,keyboard}.ts, ui/src/api/{client,types}.ts, ui/tests/{format,storage,client}.test.ts.

- storage: `voxpop.*` keys, no legacy migration. notify: no jingle/pixel favicon. client: request/ApiError/helpers/timeouts/401 handler/SSE decoding, routes under `/api/v1/`, music types dropped. Decisions in docs/build/spec-errata/skel-ui-lib.md.
- Tests: `cd /c/repos/VoxPop/ui && npm test && npm run build` -> 15 tests pass, typecheck and vite build clean.
- Follow-ups: shell units must call `setActionErrorReporter`, `setReduceMotionSetting`, `installShortcuts(handlers)`; screen units add routes and view types.
