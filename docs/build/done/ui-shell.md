# ui-shell: done

Built: top bar (brand, Booth tab with roving tabindex, status chip popover, Messages button with unseen-error pill and log popover, Settings gear), hash routing (`#/booth` etc., nonce ignored, `replaceState`), window title from the chip, four session screens restyled (logo, spinner, kit buttons), toasts restyled (3 px level bar, icon, kit buttons), Esc/Ctrl+, shortcuts wired, rooms kept mounted with `hidden`, Settings drawer shell.

Files: ui/src/shell/{TopBar.tsx,MessageLog.tsx,title.ts}, edited App.tsx, shell/SessionScreen.tsx, shell/Toasts.tsx, state/ui.ts (room + setRoom), tests/shell.test.ts; UTF-8 fix in api/client.ts, api/types.ts, audio/player.ts, state/live.ts, tests/client.test.ts.

Tests: `cd ui && npm test` 90 pass, 0 fail; `npm run build` passes (typecheck + vite).

Follow-ups taken: from ui-api-state/ui-keyboard/skel-ui-state (wire SessionScreen, Toasts, bootstrap, installShortcuts closeOverlay/toggleSettings). Left: `initBooth()`/`loadBooth()`/`setTopics`, and the keyboard handlers perform/playPause/nextTake/prevTake: for the Booth unit. Chip in stores + chip actions: chip unit. Settings drawer body, applyMotion from settings: Settings unit. Visual check: shots unit. Unused `useUi.logOpen` can be removed.
