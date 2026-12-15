# ui-gallery-shell: done

Built sections 13-20 of the gallery (overlays, toasts + message log, chip grid from `chip-fixtures.json` (26 chips, M0 rows first, then previews), five chip popovers, Settings drawer with Advanced open, ON AIR tally, EmptyState/LoadFailed/four session screens, Booth rows waiting/performing/checking/each verdict/failed with Details). Real shell components are mounted; stores are seeded from fixtures and `/api/` fetches are answered from fixtures, so no API call is made. Added a TOC entry for each, and a scroll reset after mount (drawer focus scrolls the page).

Files: ui/src/gallery/Gallery.tsx, ui/src/gallery/fixtures.ts (both edited; no new files).

Tests: `cd /c/repos/VoxPop/ui && npm test && npm run build`: 96 pass, 0 fail; typecheck and vite build pass. Also in Chrome against `vite preview`: 20 sections, 26 chips, 5 popovers, drawer with Advanced open and 4 engines, 9 booth rows with the expected statuses/verdicts, 0 `/api` requests, 0 console errors.

Decisions: docs/build/spec-errata/ui-gallery-shell.md.

Dependency follow-ups: ui-gallery: sections 13-20 appended, as asked (done). ui-chip: none for this unit (TopBar wiring left for integration). ui-settings: none for this unit. ui-booth: none for this unit.

Follow-ups:
- shots unit: sections 13, 17 and the popovers need clicks (modal, confirm, menu, chip popover); the drawer, toasts and session screens are always visible in frames. Frames carry `role=group` with an aria-label; chips have `data-chip-fixture`, popovers `data-popover-fixture`, session frames `data-session-frame`.
- The Space shortcut from BoothPreview is live on the gallery page.
