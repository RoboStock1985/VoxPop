# skel-ui-state: done

Built: ui/src/state/{bootstrap,session,toasts,live,server,ui}.ts, ui/src/audio/player.ts, ui/src/shell/{LoadFailed,SessionScreen,Toasts}.tsx, ui/tests/stores.test.ts.
Dropped (per SPEC §18.2): job, take, studio, library stores and their actions.
Kept: live.ts watchdog (45 s stale, backoff, 401 probe), ui.ts motion mirror, shared `<audio>` player, nonce bootstrap with 4 s retry.
Test: `cd /c/repos/VoxPop/ui && npm test && npm run build` -> 22 tests pass; typecheck (4 projects) and vite build pass. Fakes only; no GPU.
Decisions: see docs/build/spec-errata/skel-ui-state.md.
Follow-ups: define the `vp-*` classes in index.css; shell unit wires `<SessionScreen>`, `<Toasts>`, `<NoticeLog>`, calls `bootstrap()` and `applyMotion` from settings; App.tsx does not import these yet (so vite bundles only 16 modules, but tsc checks all).
