# Spec errata: ui-gallery-shell

## §18.11.1 "no API call" versus §18.11.2 sections 15-17 and 20 (real components)
The Settings drawer, Booth and chip popover read the engine when they mount (`/state`, `/settings`, `/engines`, `/booth/segments`, takes). Decision: the gallery mounts the real components and answers `fetch` for `/api/` from fixtures (`installFixtureApi` in Gallery.tsx, `fixtureApi` in fixtures.ts); the stores are seeded from fixtures. Anything not a fixture gets a 503 "This is the gallery". No request leaves the page (checked in Chrome: 0 `/api` requests). Fonts and icons still use the real `fetch`.

## §18.11.2 section 16: five popovers, one gpu store
The chip popover reads the global `gpu`/`work` stores, so all five popovers share one fixture (lease held by Narrator Pro, Image Studio on the card, a Chatterbox host in a long call). Each popover therefore also shows the memory, lease and checker blocks identically. `now` is fixed (`GALLERY_NOW`).

## §18.11.2 section 17: "Advanced open"
`SettingsDrawer` keeps Advanced in internal state, closed. The gallery clicks its disclosure after mount. Drawer is shown in a transformed frame (so its `position: fixed` is relative to the frame, with `--vp-topbar-h: 0`).

## §18.11.2 section 14: toasts
The store's TTL would remove the toasts after 5 to 14 s. The gallery writes `toasts` and `log` straight into the store (no timers), so they stay until dismissed.

## §18.11.2 section 20: Booth
Rows are the real `BoothPreview` (Engine/Voice/Line form included) with 9 fixture lines. Work items are seeded into the store (REST has no work-item list). "Waiting" and "performing" rows have a work item and no take; "checking" has a take plus a `checking` work item.

## Known side effects
- BoothPreview installs the global Space / Ctrl+Enter / J / K shortcuts, so Space on the gallery page plays the selected take (a user action; the audio route is not a fixture and fails).
- SessionScreen and the drawer each contain an h1/h2 of their own, so the page has several h1s.
- Fixed `FIXTURE_PATHS` in fixtures.ts: the backslashes were unescaped (`'D:\VoxPop'` rendered as `D:VoxPop`).
