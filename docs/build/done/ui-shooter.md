# ui-shooter: done

Built `ui/mock/shoot.ts` (rewritten from LyreBird's driver): mock on 8696 (plain, then `--auth` restarted on 8696, one at a time), installed Chrome only (registry App Paths, then Program Files; msedge refused), fresh profile in `<out>\chrome-profile\`, cleanup by pid then by profile path, profile deleted. Parts: gallery (every size x full/reduced; CSS.forcePseudoState for `data-demo-state`; animations paused at 400 ms in full; one PNG per section), app (booth-empty, chip-popover, settings-drawer, message-log; line-performed and take-playing are `pending`), session (no-session, booting, expired, unreachable), icons copied, `VoxPop.exe --render-splash`, and `manifest.json` (schema 1: created_at, git commit + dirty, chrome version, sizes, files with bytes/sha256, `missing`, plus `pending`). Exit 0/1/2 as specified; `ui/dist` missing exits 2.

Files: ui/mock/shoot.ts; docs/build/spec-errata/ui-shooter.md.

Tests: `cd ui && npm run build && npm run shots` -> build clean (typecheck included), shots exit 0, pack `%LOCALAPPDATA%\VoxPop\shots\20261210-095312Z\` with 101 files, 0 missing, 4 pending; no Chrome left running. Screens spot-checked (settings drawer).

Decisions: see the errata file (gallery-ready fallback, `pending` list, fetch-held unreachable, icons present only at 256).

Dependency follow-ups: ui-gallery-shell's (clicks for modal/confirm/menu popovers; frame attributes) NOT done: gallery sections 13, 17 and popovers are captured as they render, without clicking. ui-mock's port note done (8696 only).

Follow-ups:
- Gallery owner: set `data-gallery-ready`.
- Integration: when the Booth mounts, re-run shots and check the line/take selectors; the pending entries should vanish.
- Run `setup/make_icon.py --frames` for all icon sizes.
- Owner sign-off of the pack (18.11.4) is pending.
