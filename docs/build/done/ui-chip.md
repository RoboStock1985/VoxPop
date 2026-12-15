# ui-chip: done

## Built
- `ui/src/lib/chip.ts`: pure logic: UI-owned `connecting`/`offline` chips and `effectiveChip`, action whitelist/labels (`visibleActions` drops unknown keys), accessible name, title, `data-chip-*` attrs, dot kinds, `Announcer` (5 s throttle, latest wins, figure-only silent), §18.8.4 `fmtAbout/fmtLeft/fmtFor`.
- `ui/src/shell/StatusChip.tsx`: the pill button (`popovertarget`, hooks, truncation, Fake workers badge, hidden `role="status"` announcer) and its right-aligned `popover="auto"`.
- `ui/src/shell/ChipPopover.tsx`: headline, Needs you (actions, lease/foreign-app details, WSL restart steps), Work, GPU memory (Meter, model rows, unload countdown), GPU lease, Checker, Last incident, footer.
- `ui/tests/chip.test.ts`: 6 tests (connecting then offline, window titles incl. all 26 engine fixtures, throttled announcements, unknown reasons/actions, shared duration vectors).

## Tests
`cd /c/repos/VoxPop/ui && npm test && npm run build`: 96 pass, 0 fail; typecheck and build pass.

## Decisions
See docs/build/spec-errata/ui-chip.md.

## Follow-ups from dependencies
Did: chip in stores + chip actions (from ui-shell) are implemented in these files. Left: Booth items, Settings drawer, shots (other units).

## Follow-ups
- **ui-shell / integration (owner of TopBar.tsx):** TopBar still has its placeholder `StatusChip` and `useChip`. Replace them with `effectiveChip(...)` from lib/chip.ts and `<StatusChip chip={chip} fake={fake} />` from shell/StatusChip.tsx (and drop its own `CONNECTING/OFFLINE/READY` and `OFFLINE_AFTER_MS`). Until then my components are typechecked but not mounted.
- **server store:** `chip` is not in `ServerState`/`applyState`; TopBar reads it by cast. Add it (status snapshot + chip event, SPEC §6/§7).
- **Settings unit:** "GPU settings" only opens the drawer; it should open Advanced > GPU.
- **M1b:** `cancel_run`; **M2/M4b:** Spend block.
