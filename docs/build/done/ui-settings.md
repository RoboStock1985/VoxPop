# ui-settings: done

Built `ui/src/shell/SettingsDrawer.tsx`: `SettingsDrawer({open,onClose,returnFocusTo})` wrapping kit Drawer. Sections: Engines (name, role, licence, pilot, fake badges, installed/setup hint, health with only `pass` = "Ready", weights/revision when reported, "Check again" busy until health.running clears), Paths (when reported; Copy), General (Reduce motion switch, saves on change, busy, refusal toasts and value restored), Advanced (disclosure, closed) > GPU read-only rows, About (version, Engine API, schema, mode, gallery link, licence). On open it reads /state, /settings, /engines. Exports `healthText`, `roleText`.

Tests: `cd ui && npm test` 90 pass; `npm run build` passes (typecheck + vite).

Decisions: see docs/build/spec-errata/ui-settings.md.

Follow-ups from ui-shell: Settings drawer body and applyMotion from settings: done here (in the component). Left: `useUi.logOpen` cleanup (anyone).

Follow-ups:
- App.tsx (not my file): replace the placeholder `<Drawer ...>` in `Shell` with `<SettingsDrawer open={settingsOpen} onClose={() => setSettingsOpen(false)} returnFocusTo={gear} />` and drop the Drawer import. Until then the drawer is built and typechecked but not mounted.
- Engine: report paths/schema_version/weights in state/engines, a `reduce_motion` setting, and an open-folder route; then Paths/Open and Weights rows appear with no UI change. Add THIRD_PARTY_NOTICES modal then.
- No DOM test harness exists (node tests only), so the component has no render tests.
