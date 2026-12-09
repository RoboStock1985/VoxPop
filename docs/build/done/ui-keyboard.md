# ui-keyboard: done
Built: ui/src/lib/keyboard.ts rewritten around a data `KEY_MAP` (SPEC §18.10.3, M0 to M1c rows) and pure `resolveKey(input, ctx) -> Action | null`; `installShortcuts(handlers, scope)` is now action-keyed (`Partial<Record<Action, fn>>`) with a scope getter. LyreBird-only keys (1-5, F, X tick, Delete, /) dropped. ui/tests/keyboard.test.ts: no clash per scope, every binding resolves, scope isolation, typing blocks Space/J/K, chords work while typing, Ctrl/Alt/Meta, control keeps Space/Enter, modal/popover/composing.
- Tests: `cd /c/repos/VoxPop/ui && npm test && npm run build` -> all pass, build clean.
- Decisions: docs/build/spec-errata/ui-keyboard.md.
- Follow-ups taken: Esc for Drawer is via the `closeOverlay` handler (shell unit supplies it). Left for shell unit: call `installShortcuts` with handlers (closeOverlay, toggleSettings, perform, playPause, nextTake, prevTake) and a scope getter; add `aria-keyshortcuts`/titles from KEY_MAP (rule 19).
