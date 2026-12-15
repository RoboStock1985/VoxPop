# ui-shell errata

- **§18.8.1 / §18.6.3 (chip not in UI state yet).** No unit has put the engine's `chip` object into the UI stores, and the status chip component is not built. Decision: `TopBar.useChip()` reads `chip` from the server store if present (cast), else shows "Ready"; the UI-only `connecting` and `offline` (after 10 s without a stream) states are done. The chip popover shows `text`, `detail` and only the `retry_now` action; engine actions (§18.8.5) are not wired. Title logic (`shell/title.ts: windowTitle`) takes any chip-shaped object and is tested.
- **§18.6.1 (Settings).** The Settings drawer content (§18.9) is not in this unit; the drawer opens with a placeholder body.
- **§18.6.1 (rooms).** Only the Booth tab exists; its `tabpanel` is an empty mounted section for the Booth unit to fill.
- **§18.6.5.** The old `NoticeLog` panel in `Toasts.tsx` is removed (replaced by the popover in `MessageLog.tsx`); `useUi.logOpen` is now unused but left in place. `vp-*` classes (card, toast, well) were never defined in index.css, so the shell uses Tailwind token utilities instead.
- **Encoding.** `api/client.ts`, `api/types.ts`, `audio/player.ts`, `state/live.ts`, `tests/client.test.ts` held stray cp1252 "§" bytes in comments, which made `vite build` fail ("stream did not contain valid UTF-8"). Transcoded to UTF-8 (comment-only change).
- Pure helpers (`nextTabIndex`, `unseenLabel`, route functions) live in `title.ts`, not the .tsx files, because the node test runner can't import JSX.
