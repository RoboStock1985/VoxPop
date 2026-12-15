# e2e-slice-status: done

## Built
- `ui/e2e/slice.e2e.ts`: §9.10 through the page, launcher auth: Resume from the chip popover, Perform in the Booth, work item
  and take events in order, ledger pair, one take with provenance, FLAC STREAMINFO vs the take, no tmp leftovers, NQ pass,
  Range 206, muted playback (currentTime advances, `ended` fires), the garble variant, lease free, clean stop on stdin EOF (exit 0, `stdin_eof`, no leftovers).
- `ui/e2e/status.e2e.ts`: `lease_holder` plays `otherapp`; the chip says "Waiting for the GPU: otherapp is using it", the
  popover names the pid, it clears when the holder lets go, ledger has no overlap. Plus §7.8 test 10: a `{{fault:cuda}}` incident shows in
  `GET /admin/status` alerts and as a toast in the open window.
- Integration the suites needed (see errata for the list): Booth mounted, new chip in TopBar, `chip` in state and as a
  `chip` event, a fake-mode built-in voice, a Booth Details crash fix.

## Tests
- `cd /c/repos/VoxPop/ui && npm run e2e`: 10 pass, 0 fail (auth 5, slice 3, status 2), one at a time, 94 s.
- `npm run typecheck`, `npm test` (96 pass); engine: test_routes_state, test_envs, test_events_stream, test_wiring, test_openapi, test_routes_admin,
  test_views, test_chip, test_hygiene: 217 passed.

## Decisions
See `docs/build/spec-errata/e2e-slice-status.md`.

## Follow-ups
- Dependencies' follow-ups done: ui-booth (mount `BoothPreview`), ui-chip (TopBar uses `effectiveChip`/`StatusChip`; `chip` in the server store). Left: Settings "GPU settings" to Advanced > GPU (settings unit); `cancel_run` (M1b).
- The chip is fed only partly (errata); the engine owner should feed the incident, breaker, hung, checker, memory, foreign-app, loading and mastering rows.
- `docs/api/openapi-v1.json` and SPEC §6/§7 should list `chip` in `StateView` and the `chip` event (the test_openapi test passes because the state body is untyped).
- The Booth shows raw work-item state words such as "dispatched" (ui-booth errata); a words table is needed.
- SPEC §9.10 step 3: device is `cuda`.
- `ui/tests`: `StateView.chip` and the `chip` event have no node test yet.
