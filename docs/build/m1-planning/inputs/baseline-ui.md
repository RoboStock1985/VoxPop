# M1 input: the UI as M0 built it

Written 2026-12-22 by the M1 gather workflow (`voxpop-m1-gather`). It describes `ui/` and the launcher parts the UI
relies on, as M1's starting point, and ends with the seams M1 plugs into and the debts M1 must clear first.

**Sources.** Every file in `ui/` (`src/`, `tests/`, `e2e/`, `mock/`, the gallery, `package.json`, `vite.config.ts`,
the four `tsconfig*.json`, `index.html`, `gallery.html`); `launcher/VoxPop.cs` (window, nonce, tray, alerts); the UI
units' files in `docs/build/done/` and `docs/build/spec-errata/`; `docs/build/followups-open.md`; `docs/STATUS.md`;
the frozen SPEC copy `docs/build/m1-planning/spec-v1-draft1.md` (cited "SPEC §n.m"); `docs/PLAN.md` (cited
"PLAN §n (line)").

**State of the code.** `git status --short ui` is empty: `ui/` is exactly as committed in `da9a21c` ("Creation").
On 2026-12-22 `npm test` gave 96 tests, 96 pass, 0 fail (Node 24.17.0). Nothing else was run: no build, no e2e, no
shooter, no mock, no engine. The last shot pack (`%LOCALAPPDATA%\VoxPop\shots\20261210-095312Z\`) was only read.

**Citations.** Paths are relative to `c:/repos/VoxPop`, except that `src/...` means `ui/src/...`. Short names:
`BoothPreview.tsx` is `ui/src/screens/booth/BoothPreview.tsx`, `SettingsDrawer.tsx` is
`ui/src/shell/SettingsDrawer.tsx`, `StatusChip.tsx` and `ChipPopover.tsx` are in `ui/src/shell/`, `Gallery.tsx` is
`ui/src/gallery/Gallery.tsx`, and `shoot.ts` is `ui/mock/shoot.ts`. `file:n-m` means lines n to m. A bare `:n`
refers to the file named last before it in the same list item, paragraph or table row, unless its section says
otherwise: in §2 the files are in `ui/src/kit/`, and in §5 every bare `:n` is `launcher/VoxPop.cs`.

## 0. Summary

- One single-page app: React 19.3.1, Vite 8.4.0, TypeScript 7.0.2 (strict), Tailwind 4.3.5 and zustand 5.1.0, and
  nothing else at run time (`ui/package.json:20-35`). About 5,600 lines of app source, 1,760 of gallery, 1,220 of
  unit tests, 1,200 of e2e and 1,820 of mock and shooter.
- The shell is built: top bar, one room tab (Booth), status chip with popover, Messages log, toasts, the four
  session screens, window title, hash routing, one keyboard map. The Booth room is M0's `BoothPreview`.
- The kit has every M0 primitive of SPEC §18.7.1: 30 exported components in 17 `.tsx` files (two of them are
  called `Spinner`), the imperative `confirm()`, and 26 code-drawn icons in `icons.ts`. Nothing of M1's heavier set
  exists yet: no waveform, take card, virtual list or Engine-room controls.
- The Settings drawer is built and shown on the gallery, but **the app still mounts a placeholder drawer**
  (`ui/src/App.tsx:75-77`). This is the first debt.
- Reduced motion never reaches the app's CSS: neither the OS preference nor the setting sets `data-motion` in the
  app (debt D2). The keyboard scope is fixed at `booth`, and the hidden Booth keeps its shortcuts in every room; that
  must be fixed before a second room lands (D3).
- Data layer: one typed client (28 HTTP calls), one EventSource with a watchdog, back-off, topics and resync, and a
  Booth store that resolves races between REST replies and live events (`liveMark`). It is Booth-shaped: topics,
  rows and the player all assume Booth lines and takes.
- Tests: 96 node unit tests (pure logic only; no DOM test harness), three e2e suites with 10 tests on a fake engine
  in WSL and headless Chrome, a mock engine with a 50-check self-test, and a shooter whose app steps no longer match
  the mounted Booth.
- The launcher opens Chrome as an app window with a one-time `#k=` nonce, treats the UI's live stream as "window
  open", and shows the engine's alerts as tray balloons only while no window is connected
  (`gpu_wedged` always shows).

## 1. The source tree

### 1.1 Files

| Area | Files | Lines | What it holds |
|---|---|---|---|
| Entries | `ui/index.html`, `ui/gallery.html`, `src/main.tsx`, `src/gallery/main.tsx` | 62 | two Vite entries: the app and the fixtures-only gallery |
| App | `src/App.tsx` | 94 | boot, hash route, session screens, the shell, rooms, the drawer slot, toasts |
| Shell | `src/shell/` (9 files) | 1,132 | `TopBar`, `StatusChip`, `ChipPopover`, `MessageLog`, `Toasts`, `SessionScreen`, `SettingsDrawer`, `LoadFailed`, `title.ts` |
| Screens | `src/screens/booth/BoothPreview.tsx` | 312 | the M0 Booth preview (SPEC §18.6.6) |
| Kit | `src/kit/` (18 files) | 1,350 | primitives (§2 below) and `icons.ts` |
| State | `src/state/` (7 files) | 817 | zustand stores: session, server, live link, toasts, ui, booth; `bootstrap.ts` |
| API | `src/api/client.ts`, `src/api/types.ts` | 716 | the typed client, SSE decoding, wire types |
| Audio | `src/audio/player.ts` | 168 | the one shared `<audio>` player |
| Lib | `src/lib/` (9 files) | 726 | `keyboard`, `chip`, `format`, `motion`, `tokens`, `storage`, `notify`, `appIcon`, `useAction` |
| Styles, fonts | `src/index.css`, `src/assets/fonts/` | 311 + 4 WOFF2 | tokens, base styles, the `vp-` classes, vendored fonts and `fonts.lock.json` |
| Icons | `ui/public/voxpop.svg`, `ui/public/voxpop-small.svg` | 31 | the app mark, written by `setup/make_icon.py` |
| Gallery | `src/gallery/` (4 files) | 1,764 | `Gallery.tsx`, `fixtures.ts`, `chip-fixtures.json` (written by the engine's `chip.py`) |
| Unit tests | `ui/tests/` (11 files) | 1,222 | `node --test`, no DOM (§4.1) |
| e2e | `ui/e2e/` (5 files) | 1,200 | harness, `auth`, `slice`, `status` suites, `wsl-procs.sh` (§4.2) |
| Mock and shooter | `ui/mock/` (4 files) | 1,819 | mock engine on 8696, its data and fake audio, the screenshot shooter (§4.3, §4.4) |

### 1.2 Build and tooling

- Scripts (`ui/package.json:11-19`): `dev` (Vite), `typecheck` (four `tsc --noEmit` projects), `build` (typecheck
  then `vite build`), `test`, `e2e` (`--test-concurrency=1`), `mock`, `shots`.
- `ui/vite.config.ts:12-44`: dev server on 127.0.0.1:8695 with `strictPort`; `/api` (JSON, SSE, WebSockets)
  proxied to `VOXPOP_ENGINE_URL`, default `http://127.0.0.1:8690` (the dev engine port, SPEC §1.7.1); `Origin`
  rewritten to the engine's; build target `chrome129`; two Rollup inputs, `index.html` and `gallery.html`. The engine
  serves `ui/dist` in production; there is no `vite preview`.
- Four TypeScript projects: `tsconfig.json` (app, `src/`), `tsconfig.node.json` (`vite.config.ts`, `mock/`),
  `tsconfig.test.json` (`tests/`), `tsconfig.e2e.json` (`e2e/` plus `tests/setup.ts`). All strict with
  `noUncheckedIndexedAccess`. Node-run files use only erasable TypeScript (Node strips the types).
- `ui/tsconfig.tsbuildinfo` is tracked in git (`git ls-files ui`); it is a build artefact.
- `ui/README.md:15-17` still marks `mock`, `shots` and `e2e` as "(later unit)"; all three exist.

### 1.3 Entry and boot

1. `src/main.tsx:7-14` renders `<App/>` in `StrictMode` into `#root`.
2. `App` calls `bootstrap()` once and follows the hash (`src/App.tsx:83-94`). Until the session is `ready` it renders
   `SessionScreen`; then `Shell`.
3. `bootstrap()` (`src/state/bootstrap.ts:54-92`):
   - reads the launcher's `#k=<nonce>` (`readNonce`, `:17-25`), keeps it in `pendingNonce` and drops the fragment
     with `replaceState` (`:27-29`, `:59-63`);
   - trades it for the session cookie with `POST /api/v1/session` (`:65-76`); a refusal is never resent, a network
     failure (status 0) keeps the nonce for the retry;
   - reads `GET /api/v1/state` into the server store (`:78-79`). A 401 gives `no-session`; any other failure gives
     `unreachable` and a retry every 4 s (`BOOT_RETRY_MS`, `:14`, `:85-86`);
   - sets `ready` and opens the live link (`startLive()`, `:90-91`).
4. A second sign-in link opened in the same window only changes the hash; a module-level `hashchange` listener
   re-runs `bootstrap()` or just tidies the URL (`src/state/bootstrap.ts:40-44`).
5. Every 401 from any request calls the unauthorised handler: the session becomes `expired`, the live link stops
   and the player is released (`src/state/bootstrap.ts:46-52`; `src/api/client.ts:105`).
6. `--dev-no-auth` engines simply have no fragment and no 401s (`src/state/bootstrap.ts:1-6`).

Session statuses are `booting`, `ready`, `no-session`, `expired` and `unreachable` (`src/state/session.ts:11`).

### 1.4 Routing and rooms

- Room ids are `booth`, `voices`, `projects` and `lab`; `booth` is the default (`src/shell/title.ts:34-36`).
- `roomFromHash` accepts only `#/<id>` with an optional trailing slash; anything else, including `#k=`, is the
  Booth (`src/shell/title.ts:39-43`). `hashForRoom` gives `#/<id>` (`:45-47`). There are no sub-routes.
- `useUi.setRoom` writes the hash with `history.replaceState`, so tab switches add no history entries
  (`src/state/ui.ts:37-42`). `useHashRoute` follows `hashchange` and ignores a nonce fragment (`src/App.tsx:19-29`).
- The "Rooms" tablist is built from `ROOM_TABS`, which holds only the Booth (`src/shell/TopBar.tsx:16`, `:36-75`):
  `role="tab"`, `aria-selected`, `aria-controls`, roving tabindex, Left/Right wrapping and Home/End through
  `nextTabIndex` (`src/shell/title.ts:50-64`).
- Rooms stay mounted and are hidden with the `hidden` attribute (`src/App.tsx:61-74`). The only room content is
  `tab.id === 'booth' ? <BoothPreview /> : null` (`src/App.tsx:71`).
- Gap: `#/voices`, `#/projects` and `#/lab` are valid room ids but have no tab and no panel. Opening one shows an
  empty main area, and no tab is selected, so every tab has `tabIndex=-1` and the tablist has no tab stop
  (`src/shell/TopBar.tsx:52-64`).

### 1.5 The shell

**Top bar** (`src/shell/TopBar.tsx:77-100`; SPEC §18.6.1): brand (`voxpop-small.svg` at 20 px and "VoxPop"), the Rooms
tablist, a spacer, the status chip, the Messages button, and the Settings gear (`IconButton` with `shortcut="Ctrl+,"`
and `pressed` while open). The height is `var(--vp-topbar-h,48px)`; nothing in the app sets the variable, so the
fallback applies. There is no breadcrumb and no Search button yet (SPEC §18.6.1 tags both M1b).

**The chip the bar shows** comes from `useChip()` (`src/shell/TopBar.tsx:21-34`): the live-link status, the engine's
`chip` from the server store, and a 10 s timer that turns `connecting` into `offline`; `effectiveChip` picks the
result (`src/lib/chip.ts:39-42`). The window title follows the chip (`src/App.tsx:38-40`;
`src/shell/title.ts:23-32`): "Needs you · VoxPop", "{pct}% · VoxPop", "Paused · VoxPop" or "VoxPop".

**Status chip** (`src/shell/StatusChip.tsx:33-70`; SPEC §18.8.7): a 28 px pill `<button>` with `popovertarget`, the
`data-chip-state`, `data-chip-reason` and `data-chip-tone` hooks (`src/lib/chip.ts:101-103`), the tone dot, the
truncated `text`, a hairline, `gpu_text` ("GPU —" when null) and a dashed "Fake workers" tag in fake mode. Its
popover is `popover="auto"`, anchored with CSS anchor positioning, and renders `ChipPopover` only while open
(`StatusChip.tsx:56-66`). A visually hidden `role="status"` region announces `state`/`reason` changes through
`Announcer`, at most once every 5 s, latest wins, first chip silent (`StatusChip.tsx:10-31`;
`src/lib/chip.ts:120-162`).

**Chip popover** (`src/shell/ChipPopover.tsx:303-361`; SPEC §18.8.6): headline with "for {for}"; "Needs you" for
tones `waiting` and `alert` with `detail`, lease-holder or foreign-app lines and the action buttons (`:159-204`);
"Work" while anything is queued, running or waiting (`:206-228`); "GPU memory" with a `Meter` and one row per loaded
model with its unload countdown (`:230-265`); "GPU lease" (`:267-273`); "Checker (NQ)"; "Last incident" within
24 h, fetched on open (`:275-300`); footer "GPU settings" and "Messages" (`:349-356`). While the link is down it
shows only the headline, the UI's own detail and "Retry now" (`:323-331`). Actions run in `runAction`
(`:68-145`):

| Action | What the UI calls |
|---|---|
| `retry_now` | `stopLive()` then `startLive()` |
| `pause`, `cancel_wait` | `POST /api/v1/queue/pause` (`cancel_wait` pauses the whole queue; spec-errata `ui-chip.md`) |
| `resume` | after `breaker`: a confirm, then `POST /api/v1/gpu/lane/resume`; else `POST /api/v1/queue/resume` |
| `proceed_unproven` | a `danger` confirm, then `POST /api/v1/gpu/guard/decisions` for the guard's first app |
| `keep_waiting`, `stop_hung` | `POST /api/v1/hosts/{host}/decision` on the lease holder's host (`stop_hung` after a `danger` confirm) |
| `open_incident` | `POST /api/v1/incidents/{id}/reveal` |
| `restart_help` | toggles the three WSL-restart steps in the popover (`ChipPopover.tsx:147-157`) |
| `cancel_run` | nothing: "M1b: runs arrive with Projects" (`ChipPopover.tsx:135-138`) |

Unknown action keys are dropped (`src/lib/chip.ts:75-84`); labels are SPEC §18.8.5's (`:57-68`).

**Messages** (`src/shell/MessageLog.tsx:13-69`; SPEC §18.6.5): an icon button with an unseen-error pill ("9+" above
nine) that opens a `popover="auto"` log, newest first, with level icon, message and time of day; opening it marks
errors seen.

**Toasts** (`src/shell/Toasts.tsx:18-63`): bottom right, at most 5, a 3 px level bar and icon, `role="alert"` for
errors and `role="status"` otherwise inside an `aria-live="polite"` container, at most two action buttons, a close
button. Lifetimes and the log live in the store (§3.1).

**Session screens** (`src/shell/SessionScreen.tsx:15-75`; SPEC §18.6.4): a centred card with the 48 px mark, title,
body lines, the engine's reason in a mono well, and "Retry now" (`unreachable`) or "Reload this window"
(`expired`, `no-session`). The card carries `data-status` for the shooter.

**Settings drawer** (`src/shell/SettingsDrawer.tsx:156-302`; SPEC §18.9): built, but mounted only in the gallery
(`src/gallery/Gallery.tsx:807`). The app renders a placeholder `Drawer` whose body reads "Settings arrive with the
Settings drawer unit." (`src/App.tsx:75-77`). What the built drawer does (bare `:n` are lines of
`SettingsDrawer.tsx`):

- On each open it reads `/state`, `/settings` and `/engines` (`:167-183`).
- **Engines**: one card per engine with role (`roleText`, a key containing "whisper" is the checker, `:38-42`),
  licence, pilot and fake badges, installed or the setup hint, health (`healthText`: only `pass` reads "Ready",
  `:22-36`), weights and revision when reported, and "Check again" (busy until `health.running` clears)
  (`:80-119`).
- **Paths**: shown only when the state carries `paths` (it does not yet); Copy buttons only (`:123-146`,
  `:199-206`).
- **General**: the Reduce motion switch. It saves `reduce_motion` through `PATCH /settings` only if the engine
  reports that key, else it sets the local store (`:186-194`, `:232-240`; spec-errata `ui-settings.md`).
- **Advanced › GPU**: a disclosure, closed by default, with read-only rows; "Apps you allowed" with "Forget",
  which posts the guard decision `wait` (`:195-197`, `:242-286`). Three rows are constants in the UI ("One at a
  time", "3 GB of GPU memory and 4 GB of RAM", "3 errors in 10 min", `:256-262`).
- **About**: version, Engine API, schema (when reported), mode, a link to `/gallery.html`, licence (`:288-299`).

**LoadFailed** (`src/shell/LoadFailed.tsx:11-23`): "Could not load {what}: {message}" with "Try again" through
`useAction`. Not used by the app; only the gallery mounts it (`src/gallery/Gallery.tsx:836`).

### 1.6 The screen: `BoothPreview`

`src/screens/booth/BoothPreview.tsx:166-312`, SPEC §18.6.6. The room's whole content in M0. Bare `:n` in this
section are lines of `BoothPreview.tsx`.

- **Voices** are not a list of voices: the Engine select offers installed engines that have presets, and the Voice
  select offers that engine's presets (`:92-94`, `:180-181`, `:263-288`; spec-errata `ui-booth.md`). Perform sends
  `voice: {preset}` and the default model's key (`:218`).
- **Line**: a `TextArea` labelled "Line" with a `{n} / {limit}` counter of NFC code points (`:184-187`,
  `:289-299`). The limit is the default model's `max_chars`, else 350 (`DEFAULT_LIMIT`, `:24`, `:183`).
- **Perform**: the primary button, `shortcut="Control+Enter"`, disabled with the reason in its title ("No voice to
  perform with", "Type a line first", "The line is over the limit of {limit} characters") (`:212`, `:300-304`). A
  refusal shows the API's message under the field (`:214-222`, `:291`).
- **Takes**, newest first, one `<li>` per take plus one per take-less `generate` work item (`buildRows`,
  `:63-90`): "Take {n}", status words (`statusOf`, `:36-51`), `VerdictBadge` (`:53-55`), length as `Timecode`
  with tenths, `PlayButton` ("Play take {n} (unmastered)"), Cancel while waiting or performing, and a Details
  popover with the provenance (`:96-123`, `:125-164`). Hooks: `data-take-id`, `data-take-status`,
  `data-nq-verdict`; the selected row has `aria-current` and `amber-wash`, the playing row `teal-wash`
  (`:135-141`).
- **Keys**: Ctrl+Enter performs, Space plays the selected (else newest) take, J/K step and play (`:224-255`).
- **Loading**: `initBooth()` and `loadBooth()` on mount; takes are read for lines whose `take_count` says they have
  some, and re-read when the count grows (`:189-208`).
- **Empty**: with no engine that has presets, an `EmptyState`: "No voices yet" / "The first voice can be added in
  M1.", with no action (`:257-259`). In real mode that is all the owner sees; he called it "mostly a blank screen"
  (`docs/STATUS.md:96-98`).
- Not shown: the store's `loadError` (`:191`, "the list just stays empty"); older pages (`loadMoreBooth` has no
  caller); any status word for states outside the guessed sets, which then appear raw (for example `dispatched`,
  which the slice test sees: `ui/e2e/slice.e2e.ts:193`).

## 2. The component kit

All in `ui/src/kit/`, one look (SPEC §18.7), Tailwind utilities in the `.tsx` files plus a few `vp-` classes in
`src/index.css` (§3.5). Every primitive is shown on the gallery; the "§" column is the gallery section
(SPEC §18.11.2). "Props M1 will use" lists the props that matter for M1's screens, not every native attribute
passed through.

### 2.1 Buttons

| Primitive | File | Props M1 will use | § |
|---|---|---|---|
| `Button` | `Button.tsx:75-116` | `variant` (`primary`, `secondary` default, `quiet`, `danger`); `size` (`sm` 28, `md` 32 default, `lg` 40); `icon`; `busy` (disables, `aria-busy`, spinner); `pressed` (`aria-pressed`); **`note`** (" · {note}", linked by `aria-describedby`: the "wait on the button" of PLAN §4.3 (line 221)); `shortcut` (`aria-keyshortcuts` and title); `title` (a disabled button's reason); `ref` | 07 |
| `IconButton` | `Button.tsx:127-158` | `icon`, `label` (accessible name and tooltip), `disabledReason`, `variant` (`quiet` default), `size`, `busy`, `pressed`, `shortcut` | 07 |
| `PlayButton` | `PlayButton.tsx:18-39` | `what` ("Play {what}" / "Pause {what}"), `playing`, `onToggle`, `size`, `disabled` | 07 |
| `Spinner` | `Button.tsx:60-62` and `Progress.tsx:33-39` | two components with one name: the first is decorative, the second takes a `label` and becomes `role="status"` | 04, 07, 12 |
| helpers | `Button.tsx:41-58` | `buttonClasses(...)` and `titleWith(...)`, shared with `PlayButton` | — |

### 2.2 Fields

| Primitive | File | Props M1 will use | § |
|---|---|---|---|
| `Field` | `Field.tsx:35-64` | `label`, `htmlFor`, `hint`, `error`, `aside` (readout or reset); gives its controls `id`, `aria-describedby` and `aria-invalid` through context (`useFieldIds`, `:13-15`) | 08 |
| `TextInput` | `fields.tsx:40-49` | `error`, native input props, `ref` | 08 |
| `TextArea` | `fields.tsx:66-92` | `error`, `showCount` (code points), `rows`; grows to 8 rows, then scrolls | 08 |
| `Select` | `fields.tsx:100-111` | native `<select>`, `error` | 08 |
| `NumberField` | `fields.tsx:132-177` | `value` (or null), `onCommit` (valid values only, on blur or Enter), `min`, `max`, `step`, `unit`, `label`, `disabled`, `error` | 08 |
| `SearchField` | `fields.tsx:188-227` | `value`, `onChange(string)`, `label`; Esc clears; a clear button while it has text | 08 |
| `codePointCount` | `fields.tsx:52-56` | counts code points, not UTF-16 units | — |

### 2.3 Choices

| Primitive | File | Props M1 will use | § |
|---|---|---|---|
| `Segmented<V>` | `Segmented.tsx:30-104` | `value`, `options` (`value`, `label`, `icon`, `title`, `disabled`), `onChange`, `label` (group name), `size` (`sm`, `md`), `disabled`; a `radiogroup` with a roving tabindex, arrows wrap, Home and End, disabled options skipped | 09 |
| `Switch` | `Switch.tsx:14-41` | `checked`, `onChange`, `label`, `disabled`, `busy` (spinner) | 09 |
| `Checkbox` | `Checkbox.tsx:12-36` | `label`, `indeterminate`, native props | 09 |
| `Slider` | `Slider.tsx:31-63` | `value`, `min`, `max`, `step`, `onChange`, `label`, `unit`, `defaultValue` (tick, and "Reset to {default}"), `format`, `hint`, `disabled`; Page Up/Down move 10 steps | 10 |

### 2.4 Overlays

| Primitive | File | Props M1 will use | § |
|---|---|---|---|
| `Modal` | `Overlay.tsx:31-92` | `open`, `onClose`, `title`, `icon`, `width` (400, 560 default, 720), **`dirty`** (Esc and the close button ask "Discard changes?"), `footer`; native `<dialog>` with `showModal()`; first focus on `[data-autofocus]`, else the first control in the body; focus returns to the opener | 13 |
| `confirm(opts)` | `Overlay.tsx:148-162` | `title`, `body`, `confirmLabel`, `cancelLabel`, `tone` (`danger` puts focus on the safe choice) → `Promise<boolean>`; renders into its own React root | 13 |
| `PopoverButton` (also exported as `Popover`) | `Overlay.tsx:179-218` | `label`, `icon`, `variant`, `size`, `title`, `disabled`, `onOpen` (load on demand), `panelClassName`, `children(close)`; `popover="auto"` anchored below the button | 13, 20 |
| `Drawer` | `Drawer.tsx:20-48` | `open`, `onClose`, `title`, `returnFocusTo`; non-modal `<aside role="dialog" aria-modal="false">` under the top bar; focuses its heading; Esc comes from the global key handler | 17 |

### 2.5 Status pieces, meters and the on-air light

| Primitive | File | Props M1 will use | § |
|---|---|---|---|
| `Badge` | `Badge.tsx:27-34` | `look` (`pass`, `amber`, `fail`, `plain`, `dashed`, `surface`; `plain` and `dashed` are identical, `:12-13`), `icon`, `title` (the reason) | 11 |
| `VerdictBadge` | `Badge.tsx:45-52` | `verdict` (`pass`, `listen`, `retry`, `not_run`, `not_measurable`), `title` | 11, 20 |
| `LicenceBadge`, `PilotBadge`, `FakeModeBadge` | `Badge.tsx:61-84` | `licence` (`production`, `conditional`, `evaluation_only`); `title` | 11, 17 |
| `Kbd` | `Badge.tsx:87-93` | children: one key cap | 11 |
| `ProgressBar` | `Progress.tsx:13-30` | `value` (omit for indeterminate), `max`, `label`; `aria-valuetext` "{v} of {max}" with comma thousands | 12 |
| `Meter` | `Meter.tsx:24-44` | `parts` (`name`, `amount`, `tone`: `ink-3`, `amber`, `sunken`, `teal`, `fail`), `total`, `label`; `role="img"` with every part in words | 12 |
| `Timecode` | `Timecode.tsx:4-8` | `seconds`, `tenths` (`0:04.2`; `h:mm:ss` from an hour; truncates) | 02, 20 |
| `EmptyState` | `EmptyState.tsx:6-15` | `icon`, `title`, `line`, `action` (at most one) | 19 |
| `LoadFailed` | `src/shell/LoadFailed.tsx:11-23` | `what`, `message`, `retry` | 19 |
| `OnAirTally` | `OnAirTally.tsx:2-16` | `live`; unwired until M3 (SPEC §18.7.1) | 18 |
| `Icon` | `Icon.tsx:14-36` | `name`, `size` (stroke scales to 1.75 at 20 px), `className`, `title` (without it the icon is `aria-hidden`) | 06 |

### 2.6 The gallery

- `src/gallery/Gallery.tsx` renders sections 01-20 in SPEC §18.11.2's order (`:916-935`). Sections 01-12 are plain
  primitives; 13-20 mount the real shell components: `StatusChip` for all 26 chip fixtures, five `ChipPopover`s,
  `SettingsDrawer` with Advanced opened by a click after mount, `Toasts` and `MessageLog`, `SessionScreen` for the
  four statuses, `LoadFailed`, and the real `BoothPreview` with 9 fixture rows (`:737-864`).
- No request leaves the page: `installFixtureApi` replaces `fetch` for `/api/` with `fixtureApi`, which answers
  `state`, `settings`, `engines`, `booth/segments` and takes, and 503 for anything else (`Gallery.tsx:633-643`;
  `src/gallery/fixtures.ts:300-315`). The stores are seeded directly (`Gallery.tsx:646-658`).
- `?motion=reduce` sets `data-motion="reduce"` (`src/gallery/main.tsx:8-9`). After the six font faces load and one
  frame, `<html>` gets `data-gallery-ready="true"` (`Gallery.tsx:877-893`, through `dataset['galleryReady']`).
- Hover, focus and pressed demos carry `data-demo-state` for the shooter (`Gallery.tsx:388-390`, `:421-423`).
- `chip-fixtures.json` is the engine's output (SPEC §18.8.8): 26 chips, of which 4 are previews of later
  milestones: `quiet_room` (M3), `rendering_run`, `checking_run` and `mastering` (M1b), shown with "preview (later
  milestone)" (`Gallery.tsx:755-773`; `src/gallery/fixtures.ts:112-114`).
- Side effect: the mounted `BoothPreview` installs its global Space, Ctrl+Enter and J/K keys on the gallery page too
  (spec-errata `ui-gallery-shell.md`, "Known side effects").

### 2.7 What the kit lacks for M1

SPEC §18.1's "arrives later" column, and what M1's screens (PLAN §4.2, line 178; §15 M1, line 1641) need:

| Missing | Needed by | Evidence |
|---|---|---|
| Waveform with markers; take card | M1a Booth ("takes stack up as waveform cards", PLAN §4.2, line 182); M1c Review | SPEC §18.1 tags both M1a. The player already publishes its position every animation frame (`src/audio/player.ts:42-50`); the mock has a `peaks()` helper (`ui/mock/audio.ts:155`); the engine's peaks route still uses the old JSON-pair form (`docs/build/followups-open.md:154-155`) |
| Virtual list | M1b chapters with hundreds of lines | SPEC §18.1 tags it M1b; the Booth renders every row (`BoothPreview.tsx:305-309`) |
| Engine-room controls built from `ParamSpec` | M1a | SPEC §18.7.4 maps types to Slider, NumberField, Switch, Segmented, Select and TextInput, which exist; there is no `ParamSpec` type: `EngineView.params` is `View[]` and `capabilities` is `View` (`src/api/types.ts:249-250`) |
| Disclosure | the "Engine room" disclosure (PLAN §4.3, line 219) | Settings' Advanced is an inline button with `aria-expanded` (`SettingsDrawer.tsx:242-252`) |
| Tabs or stepper | the rail, Script → Cast → Perform → Review → Deliver (PLAN §4.2, line 187) | the Rooms tablist is inline in `src/shell/TopBar.tsx:36-75` |
| Menu | take actions (export, send to the Lab) | the gallery's "menu" is a popover of `quiet` Buttons (`Gallery.tsx:718-729`); `src/lib/keyboard.ts:110` knows `role="menuitem"`, but no menu exists |
| File upload or drop zone | Voices "upload clips", Projects "Drop a manuscript" (PLAN §4.4, line 260) | none |
| Selectable list row | takes, lines, flags | Booth rows are `<li onClick>` with no key handling of their own (`BoothPreview.tsx:135-141`) |
| Search palette, breadcrumb | Ctrl+K and `project ▸ step` (SPEC §18.6.1, M1b) | `SearchField` exists; no palette, no breadcrumb |
| Keyboard help | `?` (SPEC §18.10.3, M1) | `Kbd` and the `keyboard` icon exist; no help panel |
| Meter in other units, budget tones | the spend block (M2) and any non-memory meter | `Meter` words every part in GB (`Meter.tsx:28`), so the gallery's spend meter reads its percentages as GB; budget tones are open (`docs/build/followups-open.md:90`) |
| Loading placeholders | every list that loads | none; the Booth shows nothing while it loads |

## 3. State, data, keys and look

### 3.1 Stores (zustand)

| Store | File | Holds | Written by | Read by |
|---|---|---|---|---|
| `useSession` | `src/state/session.ts:20-24` | `status`, `detail` | `bootstrap`, the 401 handler | `App`, `SessionScreen` |
| `useServer` | `src/state/server.ts:35-67` | `version`, `fake`, `auth`, `settings`, `work`, `gpu`, `chip`, `engines` | `applyState` (from `GET /state` and every `hello`), the `settings`, `gpu`, `chip`, `work.summary` and `engine` events, `upsertEngine` after a check | `TopBar`, `ChipPopover`, `SettingsDrawer`, `BoothPreview` |
| `useLink` | `src/state/live.ts:29` | `status`: `connecting`, `open`, `down` | `live.ts` only | `useChip` |
| `useToasts` | `src/state/toasts.ts:40-57` | `toasts` (at most 5), `log` (last 100), `unseenErrors` | `toast()`, `reportError()` (401s are not toasted, `:67-73`), `useAction` failures (`:76`) | `Toasts`, `MessageLog` |
| `useUi` | `src/state/ui.ts:35-52` | `room`, `settingsOpen`, `reduceMotion`, and `logOpen`, which nothing uses | the shell, `SettingsDrawer` | the shell |
| `useBooth` | `src/state/booth.ts:90-180` | `byId` (lines), `order` (newest first), `takes` by line, `workItems` (at most 100, finished ones pruned first), `loaded`, `loadError`, `nextCursor`, `total` | REST loaders and the live events (§3.3) | `BoothPreview` |
| `usePlayer` | `src/audio/player.ts:23-30` | `takeId`, `playing`, `buffering`, `loop`, `position`, `duration` | the player module | `TakeRow` |

- `applyState` is tolerant: a missing or malformed field becomes `null` or empty (`src/state/server.ts:44-56`).
  The engine's `chip` is read with casts (`:53`; `src/state/live.ts:205`).
- The **Booth store's race guard** (`src/state/booth.ts:6-36`): `liveMark()` is read before a request; a REST reply
  does not overwrite a record that a live event touched after the mark (`fromReply`, `setPage`, `setTakes`,
  `cancelWorkItem`). `segments.delta` events older than the held `updated_at` are ignored (`:100-122`); progress
  for a finished item is ignored (`:134-139`); a delta for a line the store never loaded is read once with
  `GET /segments/{id}` (`adoptUnknown`, `:229-238`). The guard's counters are module-level, so only this store can
  use them.
- Loaders: `loadBooth` (first page of 50, `:183-192`), `loadMoreBooth` (next page, `:195-201`, no caller),
  `loadTakes` (`:204-208`), `performLine` (`:211-216`), `cancelWorkItem` (`:219-224`). `initBooth()` subscribes to
  four events, sets the topics to `['booth']` and re-reads on resync; it is idempotent (`:252-270`).

### 3.2 The API client

`src/api/client.ts` is the one place where HTTP and SSE are decoded (`:1-9`).

- `request(method, path, body?, timeoutMs = 30 s)` (`:83-116`): same-origin cookies, `no-store`, JSON bodies,
  `AbortSignal.timeout`. Errors become `ApiError(status, code, message)` (`:29-39`): the engine's
  `{"error","message"}`, else a fallback sentence per status (`:56-66`); status 0 with code `timeout` or `network`
  for transport failures. Every 401 calls the unauthorised handler (`:105`). 204 or an empty body gives `null`.
- Shape helpers: `pick` (a wrapper key must exist and be an object or list, `:123-129`), `expectRecord`
  (`:131-134`), `optionalRecord` (`:141-143`), `toPage` (`{"<key>": [...], "next_cursor", "total"}`, `:167-173`),
  `query` (drops empty values, `:145-153`), `enc`, `API_BASE = '/api/v1'` (`:158`). `LONG_TIMEOUT_MS = 180 s`
  for mastering and export routes exists but nothing uses it yet (`:54`).
- The `api` object has 29 members: 28 HTTP calls and the take-audio URL builder (`:180-291`). The unit test calls 26
  of them against recorded replies and checks each method and path against `docs/api/openapi-v1.json`
  (`tests/client.test.ts:174-252`). Who calls what in the app as built:

| Called by mounted code | Called only by the unmounted Settings drawer | Not called |
|---|---|---|
| `startSession`, `state` (`bootstrap.ts`); `setTopics` (`live.ts`); `boothSegments`, `segment`, `segmentTakes`, `perform`, `cancelWorkItem` (`booth.ts`); `pauseQueue`, `resumeQueue`, `resumeGpuLane`, `decideGuard`, `decideHost`, `incident`, `revealIncident` (`ChipPopover.tsx`) | `settings`, `patchSettings`, `engines`, `checkEngine` (and `state`, `decideGuard` again) | `health`, `engine`, `take`, `takeAudioUrl`, `queue`, `workItem`, `gpu`, `unloadGpu`, `checkGuard`, `incidents` |

  The player reads a take with `request` directly and builds its own audio URL (`src/audio/player.ts:33-35`,
  `:86`), so `api.take` and `api.takeAudioUrl` duplicate it.

- New routes are added to `api` "or beside it" through `request` and the shape helpers
  (`src/api/client.ts:160-164`).
- `src/api/types.ts` holds the wire types the UI reads (SPEC §6.16, §6.7, §6.8, §7.3) and no runtime code, so the
  mock imports it too (`:1-10`). Main types: `SegmentView` (`space` already allows `project`, `lab`, `client`;
  `project_id` and `chapter_id` exist, `:55-73`), `TakeView` (full provenance, `circled`, `stale`, `nq`,
  `:97-132`), `WorkItemView` (`:141-160`), `WorkSummary` (`:172-179`), `GpuStatus` (`:194-209`), `EngineView`
  (`:236-253`), `Settings` (`:256-263`), `StateView` (`chip` optional, `chapters: View[]`, `spend`, `:266-280`),
  `PerformBody` (`model_key`, `params`, `seed`, `when`, `fault`, `confirm`, `:290-300`), and the event payloads
  (`:330-351`). `EngineView.health.state` omits `not_measurable` (`:246`), which `SettingsDrawer` handles anyway.

### 3.3 Live event handling

- `openEventStream(handlers, topics)` opens one `EventSource` on `/api/v1/events?topics=...` with credentials and
  listens for 13 named events (`src/api/client.ts:297`, `:340-364`). Each frame is JSON-parsed and checked for its
  discriminating fields (`validEvent`, `:300-330`); a bad frame goes to `onBadEvent` and is never half-applied.
- `src/state/live.ts` owns the link:
  - `startLive`/`stopLive` (`:95-116`); `connect` (`:118-146`) sets `connecting` and opens the stream;
  - when the browser gives up, `recover` probes `GET /state` (a 401 ends the session) and reconnects with back-off
    from 1 s to 15 s (`:32-33`, `:148-161`);
  - a watchdog reopens the stream after 45 s without a frame (`STALE_MS`, `:31`, `:101-106`);
  - the first malformed frame raises one toast, "The engine sent a ... update the UI could not read" (`:137-144`).
- `handle` (`src/state/live.ts:175-221`): `hello` applies the whole `StateView`, sets the link `open` and records the
  stream id. After every later `hello`, or a first one whose topics differ, it PUTs the wanted topics; after every
  later `hello`, or one that carries `resync`, it then runs every resync listener, so a re-read never misses a delta
  (`:177-194`). `settings`, `gpu`, `chip`, `work.summary` and `engine` update the server store; `notice` becomes a
  toast at its level (`:213-215`); `bye` does nothing. Then every listener registered with `onLiveEvent(name, fn)`
  runs (`:51-56`, `:219-220`).
- Consumers: only the Booth store registers listeners (`segments.delta`, `take`, `work_item`,
  `work_item.progress`, `src/state/booth.ts:256-262`). The `incident` event is decoded but nothing consumes it; the
  chip and the popover learn of incidents through `gpu.incidents.last_id`.
- Topics: one module-level list, initially `['booth']` (`src/state/live.ts:44`). `setTopics(next)` **replaces**
  the whole list and PUTs it when it changed (`:59-63`, `:69-78`). Two screens that each call it would undo each
  other.
- The live stream is also the launcher's "window is open" signal (§5): the engine counts SSE streams as
  `ui_clients`.

### 3.4 Keyboard

- `src/lib/keyboard.ts` holds one key map and one pure decision function (SPEC §18.10.1 rule 1):
  - `KEY_MAP` (`:32-52`): Esc `closeOverlay` and Ctrl+, `toggleSettings` everywhere (M0); Ctrl+Enter `perform`,
    Space `playPause`, J `nextTake`, K `prevTake` in the Booth (M0); Ctrl+K `search` (M1b) and `?` `help` (M1)
    everywhere; Review triage in scope `review` (M1c): Space/P play, J/K, Enter accept, X reject, R redo, E edit,
    C comment, A audition. The Review letters are a guess the unit recorded (spec-errata `ui-keyboard.md`); PLAN
    §4.3 (line 233) gives C as "circle a take" and A as "A/B between takes".
  - `resolveKey(input, ctx)` (`:76-92`): nothing while a modal is open; Esc only when no popover is open; single
    keys never while typing, never with Ctrl/Alt/Meta, never a focused control's own Space or Enter (`isTyping`,
    `activatesOnSpace`, `:96-112`).
  - `installShortcuts(handlers, scope = () => 'booth')` (`:115-129`) adds one `keydown` listener per call; a
    handler that returns `false` declines the key.
- Two installs exist: the shell's (`closeOverlay` closes the drawer, `toggleSettings`; `src/App.tsx:42-56`) and the
  Booth's (`perform`, `playPause`, `nextTake`, `prevTake`; `BoothPreview.tsx:226-246`). Neither passes a scope, so
  the scope is always `booth`. Scopes are `booth`, `review` and `lab` (`src/lib/keyboard.ts:12`): there is no
  `voices` or `projects` scope.
- `aria-keyshortcuts` and titles come from each control's `shortcut` prop, not from `KEY_MAP` (for example
  `Button shortcut="Control+Enter"`, `BoothPreview.tsx:301`).

### 3.5 Tokens, styles and motion

- `src/index.css` imports Tailwind (`:6`) and declares every token in `@theme static` after resetting Tailwind's
  defaults (`:22-97`): 27 colour tokens (surfaces, lines, three inks, amber, teal, pass, fail, on-air, backdrop and
  four washes made with `color-mix`), the two font stacks, seven text sizes from 12 to 32 px, `--spacing: 4px`,
  four radii, one shadow, three easings, six `--vp-dur-*` durations, and the drawer and toast layers 30 and 40.
- `src/lib/tokens.ts` gives code `cssVar(name)` and `MOTION_MS`; no `.ts` or `.tsx` file holds a hex colour
  (tested, §4.1). The launcher's `Tokens` class holds the same values for the splash (`launcher/VoxPop.cs:3331-3350`;
  SPEC §18.3.5).
- Base styles: dark `color-scheme`, Inter at 14/20 px, an amber selection, one focus ring (`:focus-visible`, 2 px
  amber, 2 px offset), tabular figures on `.tabular`, tables, outputs, meters and progress (`src/index.css:99-138`).
- `vp-` classes exist only for what utilities can't express: `vp-spinner`, `vp-check`, `vp-slider`, `vp-dialog`,
  `vp-popover`, `vp-drawer`, `vp-progress`, `vp-meter` and `vp-onair` (`src/index.css:151-311`). They are plain rules,
  not in `@layer components`, and the kit's variants are utility strings in `.tsx` files, not `data-variant`
  attributes as SPEC §18.2 describes. Two shell files still use a `vp-btn` class that no rule defines
  (`src/shell/LoadFailed.tsx:18`, `src/shell/MessageLog.tsx:26`; spec-errata `skel-ui-state.md`).
- Motion: the `reduced:` variant and a rule that turns every animation and transition off key only on
  `[data-motion='reduce']` (`src/index.css:19`, `:142-149`, `:308`); there is no `@media (prefers-reduced-motion)`
  rule. `src/lib/motion.ts` has `setReduceMotionSetting` and a `useReducedMotion()` hook that combines the OS query
  and the setting (`src/lib/motion.ts:17-39`), but no app code calls the hook. `applyMotion(on)` writes `data-motion`
  (`src/state/ui.ts:27-33`) and is called only from the Settings drawer (`SettingsDrawer.tsx:187-194`), which the app
  does not mount. So in the app, `data-motion` is never set (debt D2).
- The chip's pulse keyframes are injected by `ChipDot` as an inline `<style>` (`src/shell/ChipPopover.tsx:39-51`),
  because `index.css` had none (spec-errata `ui-chip.md`).

### 3.6 Fonts

- Inter 4.1 (variable, roman and italic) and JetBrains Mono 2.304 (400 and 500), WOFF2 files vendored unmodified
  under `src/assets/fonts/`, with the OFL texts and `fonts.lock.json` (archive URL and SHA-256, each file's bytes
  and SHA-256) (`src/assets/fonts/fonts.lock.json:1-49`).
- Four local `@font-face` rules with `font-display: block` (`src/index.css:9-16`). No font comes from a CDN or an
  npm package (tested, §4.1). No e2e checks `document.fonts` yet (`docs/build/followups-open.md:86`).

### 3.7 Icons and pictures

- UI icons: 26 stroked paths on a 24-unit viewBox in `src/kit/icons.ts:5-60` (`play`, `pause`, `stop`, `close`,
  `check`, `cross`, `minus`, `plus`, `warning`, `info`, `chevron-down`, `chevron-right`, `settings`, `search`,
  `mic`, `headphones`, `retry`, `reset`, `folder`, `copy`, `external`, `more`, `gpu`, `clock`, `messages`,
  `keyboard`). `IconName` is the key type (`:62`). New screens add icons here, under the path rule `icons.test.ts`
  enforces.
- The mark: `ui/public/voxpop.svg` and `voxpop-small.svg`, written by `setup/make_icon.py`; the favicon of both
  entries; 20 px in the top bar, 48 px on session screens. `src/lib/appIcon.ts:32-40` turns `voxpop.svg` into a
  cached 128 px PNG data URL for Chrome notifications; nothing calls it yet.
- No raster pictures are used anywhere in the UI. The owner's permission to make new pictures locally with FLUX
  through ComfyUI (`docs/STATUS.md:132-133`) does not cover the icon, the splash or the UI icons, which stay
  code-drawn (SPEC §18.5). A picture would be a new asset type for the UI (for example cover art), with GPU rules.

### 3.8 The audio player

Bare `:n` in this section are lines of `src/audio/player.ts`.

- One module-level `Audio` element, so only one sound plays (`:37-38`). It streams
  `GET /api/v1/takes/{id}/audio` with Range (`:33-35`).
- Calls: `play(takeId, from?)`, `pause()`, `stop()`, `toggle(takeId)`, `setLoop(loop)`, `seek(takeId, s)` and
  `release(takeId?)` (`:99-168`). A rAF ticker publishes `position` while playing (`:42-55`).
- Failures are explained: it re-reads the take (a 401 ends the session, a 404 says it is gone), else says the
  audio could not be decoded or was interrupted; Chrome's autoplay block gets its own sentence (`:78-96`,
  `:111-122`).
- It knows only takes, keyed by take id. A chapter master, a range of a chapter, or an A/B pair has no place in it
  yet.

### 3.9 Other helpers

| File | What it offers | Used by the app |
|---|---|---|
| `src/lib/chip.ts` | the UI's own chips, `effectiveChip`, action whitelist and labels, accessible name, title, hooks, dots, `Announcer`, SPEC §18.8.4's `fmtAbout`/`fmtLeft`/`fmtFor`, `gb`, `fmtMss` | yes |
| `src/lib/format.ts` | `fmtTimecode`, `fmtCount`, `fmtTimeOfDay` (used); `fmtSeconds`, `fmtClock`, `fmtEta`, `fmtCountdown`, `fmtGb`, `fmtBytes`, `fmtDb`, `fmtRelative`, `fmtDateTime`, `wordCount`, `plural`, `baseName`, `randomSeed`, `roundTo`, `clamp` (LyreBird helpers, tested but unused) | partly |
| `src/lib/useAction.ts` | `useAction(fn, context)` → `[run, busy]`: ignores re-entry, toasts failures (`:22-59`) | yes |
| `src/lib/storage.ts` | `voxpop.*` keys in `localStorage`, guarded, with a debounced saver (`:11-40`) | no (SPEC §18.2 names the Booth's line draft; it isn't saved) |
| `src/lib/notify.ts` | Chrome notifications while the window is hidden (`:23-45`) | no (SPEC §18.6.5: arrives with the render queue in M1b) |
| `src/lib/motion.ts`, `src/lib/appIcon.ts` | §3.5, §3.7 | no |

## 4. The tests

### 4.1 Unit tests (`npm test`)

`node --import ./tests/setup.ts --test "tests/**/*.test.ts"` (`ui/package.json:15`). `tests/setup.ts` adds the
`.ts` extension the app's imports leave out and gives Node a minimal `window` and an in-memory `localStorage`
(`ui/tests/setup.ts:9-48`). There is no DOM and no React renderer, and Node can't import JSX, so **no `.tsx` file is
unit-tested**: pure helpers were moved into `.ts` files where a test needed them (spec-errata `ui-shell.md`, last
bullet; `docs/build/done/ui-booth.md`). Run on 2026-12-22: 96 tests, 96 pass.

| File | Tests | What it checks |
|---|---|---|
| `tests/chip.test.ts` | 6 | `connecting` then `offline` and the stale chip ignored; window titles for the UI chips and all 26 fixtures; accessible name, title, `data-chip-*` hooks, dots; the announcement throttle; unknown reasons and actions; SPEC §18.8.4's durations against the engine's shared `engine/tests/fixtures/format_vectors.json` (`:103-116`) |
| `tests/client.test.ts` | 11 | JSON bodies under `/api/v1`; engine errors and non-JSON errors as `ApiError`; network failures; the 401 handler on every 401; missing wrapper keys; query strings; 204 as `null`; SSE decoding of good and bad frames; 26 calls against recorded replies, each method and path present in `docs/api/openapi-v1.json`, with bodies and queries checked (`:174-252`); topics on the stream URL |
| `tests/fonts.test.ts` | 6 | the lock's schema and families; every file's size and SHA-256; the OFL texts; no unlocked font file; `@font-face` URLs name exactly the locked files; no remote URL |
| `tests/format.test.ts` | 5 | rounding, lengths, clocks, ETAs, countdowns, GB, bytes, words, plurals, base names, seeds, timecodes |
| `tests/icons.test.ts` | 27 | every M0 icon name exists; one path-rule test per icon (absolute commands, numbers 0-24) |
| `tests/keyboard.test.ts` | 10 | no clash within a scope; every binding resolves in its scope and not in others; the M0 keys; typing blocks single keys; chords and Esc work while typing; modifiers; a focused control keeps Space and Enter; handled and composing events; a modal owns the keyboard and an open popover keeps Esc |
| `tests/shell.test.ts` | 4 | window titles, hash routes, tab-key wrapping, the "9+" label |
| `tests/storage.test.ts` | 3 | the `voxpop.` prefix; LyreBird and MusicPrompter keys are not adopted; rejected or broken values read as `null` |
| `tests/stores.test.ts` | 15 | toasts (cap, log, unseen errors, lifetimes, 401 silence); session; server `applyState` and `upsertEngine`; `applyMotion` on a stub document; the Booth store's `liveMark` guard, delta ordering, unknown lines, take order, progress after finish, load and perform, load failure; the live link with a fake `EventSource`: topics on the URL, the PUT after a later `hello`, resync, frames applied to the Booth store, the 45 s watchdog (`:205-277`) |
| `tests/tokens.test.ts` | 9 | the exact colour token list; contrast of every text pair on every surface, ink on fills, the tally, washes; type, radius, motion and layer tokens; no text under 12 px; the reduced-motion rule exists; no hex colour in any `.ts` or `.tsx` under `ui/` |

Not covered by a unit test: every component; `BoothPreview`'s helpers (`statusOf`, `buildRows`, `verdictOf`);
`SettingsDrawer`'s `healthText` and `roleText`; the chip popover's actions; the player; `bootstrap()` (the e2e
`auth` suite covers it); `StateView.chip` and the `chip` event (`docs/build/followups-open.md:82`).

`npm run typecheck` checks the four TypeScript projects; `mock/data.ts` is typed against `src/api/types.ts`, so a
contract change that the mock doesn't follow fails the typecheck (`ui/mock/data.ts:1-5`).

### 4.2 The e2e suites (`npm run e2e`)

Real engine in fake mode inside WSL, the installed Chrome headless through `playwright-core`, one suite at a time
(`ui/package.json:16`). Needs `npm run build` first. Last recorded run: 10 pass, 0 fail, 94 s
(`docs/build/done/e2e-slice-status.md`, Tests).

**Harness** (`ui/e2e/harness.ts`; bare `:n` in these bullets are its lines):

- `Engine.start({auth: 'dev' | 'launcher', port, fakeSecPerSec, timeScale, crashAt})` (`:192-232`) runs
  `engine/run-engine.sh --fake` with `--dev-no-auth` or `--launcher-stdin` (the secret as the first stdin line),
  on 8694 by default (8691-8693 allowed, `:32-38`), with its own home under WSL `/tmp`, its own library under the
  Windows temp folder, its own lease and models folders, and the variables passed through `WSLENV` (`:198-214`). It
  waits for `VP_READY`, then for `/api/health` from Windows.
- `engine.device(patch)` scripts the fake device (`:296-306`); `engine.ledger()` reads the section ledger
  (`:309-321`); `engine.api()` calls as the launcher with `X-VP-Launcher` (`:329-343`).
- `engine.stop('admin' | 'stdin')` shuts down through the admin route or by closing stdin, escalates to SIGTERM and
  SIGKILL of the `VP_READY` pid only if needed, then lists leftovers of that home with `wsl-procs.sh` and removes
  the guarded temp folders (`:362-392`; `ui/e2e/wsl-procs.sh:1-33`).
- `rawRequest` sends arbitrary Host and Origin headers (`:415-428`); `launchChrome()` uses the installed Chrome,
  headless, muted, with scrollbars kept (`:435-445`); `openPage()` collects uncaught errors and console errors
  (`:453-462`); `untrackedInRepo()` proves a run wrote nothing into the repo (`:518-522`).

| Suite | Tests | What it proves through the page |
|---|---|---|
| `ui/e2e/auth.e2e.ts` | 5 | only `/api/health` and `/api/session` are public and `/api/admin` needs the launcher secret, with the admin status fields the launcher parses (`:57-81`); a nonce link signs Chrome in, drops the fragment, sets an `HttpOnly`, `SameSite=Strict` cookie, counts one UI client, survives a reload, and is single-use (`:83-122`); a fresh profile without a nonce shows "Open VoxPop from its desktop icon" (`:124-134`); Host and Origin checks with no CORS (`:136-155`); dev mode keeps those checks and writes nothing into the repo (`:158-182`) |
| `ui/e2e/slice.e2e.ts` | 3 | the M0 slice (SPEC §9.10): Resume from the chip popover, perform in the Booth, events in order, one ledger pair, one take with provenance, FLAC header matches, no temporary files, NQ pass, Range 206, muted playback to the end (`:153-246`); the `{{fault:garble}}` take and its non-pass badge (`:248-270`); idle at the end, lease free, chip `idle` (`:272-279`) |
| `ui/e2e/status.e2e.ts` | 2 | another app on the lease: the chip reads "Waiting for the GPU: otherapp is using it", the popover names its pid, the chip clears when it lets go, the ledger never overlaps (`:86-134`); a `{{fault:cuda}}` incident reaches the admin status alerts and the open window as an error toast (`:156-182`) |

The selectors these suites rely on are contracts that M1a's Booth must keep or change together with the tests:
the `Rooms` tablist, `textbox "Line"`, `button "Perform"`, `combobox "Engine"` with value `chatterbox`,
`li[data-take-status]`, `li[data-take-id]`, `data-nq-verdict`, `button /^Play take 1/`, `[data-chip-state]`,
`[data-chip-reason]`, `.vp-popover:popover-open`, `button "Resume"`, `[role="alert"]` toasts, and the session
screen's heading and "sign-in link was not accepted" text.

Not yet in any suite, though SPEC §18.12's e2e row lists them: Esc and focus return for the drawer and dialogs;
typing never triggering Space or J/K in the page; fonts loaded; `data-motion` following emulated media and
`reduce_motion`; at most one visible primary button per screen (also `docs/build/followups-open.md:86-87`). Of the
chip's fault states, only `waiting`/`lease` is checked through the page.

### 4.3 The mock engine (`npm run mock`)

- `ui/mock/server.ts`: 127.0.0.1:8696 (SPEC §1.7.1); serves `ui/dist` and every route the client calls, plus
  health, session, the SSE stream and its topics route (`:384-541`). A fake pipeline makes a take in three 140 ms
  progress steps, then a check item and a `pass` verdict (`:169-244`); three seeded lines with takes
  (`:267-286`; `ui/mock/data.ts:265-269`); `#fail` in a line fails it (`ui/mock/server.ts:193-197`).
- `--auth` needs the cookie `vp_mock_session`, which any non-empty nonce gets; `POST /api/__mock/expire` ends every
  session (`ui/mock/server.ts:393-405`). `--selfcheck` starts it on a free port and runs 50 checks, including
  `--auth` and expiry (`ui/mock/server.ts:603-738`).
- Drift from the engine: the mock's state has no `chip` and it never sends a `chip` event
  (`ui/mock/data.ts:146-160`), so the app on the mock always shows the UI's own "Ready" chip; take audio is WAV
  while the take says FLAC (`ui/mock/server.ts:445`; spec-errata `ui-mock.md`); `ui/mock/audio.ts:1-5` still
  describes LyreBird's music and SFX.

### 4.4 The shooter (`npm run shots`)

`ui/mock/shoot.ts` (SPEC §18.11.3): needs `ui/dist`; starts the mock on 8696 and the installed Chrome headless
through the DevTools protocol with a fresh profile (`:86-174`); shoots three parts:

- **gallery**: each size in `full` and `reduced` motion, forced `data-demo-state` pseudo-classes, animations
  paused at 400 ms in `full`, one PNG per section (`shoot.ts:303-332`);
- **app**: six steps, each `pending` (not failed) when its control is absent (`shoot.ts:334-380`);
- **session**: the four screens on an `--auth` mock, holding requests with the Fetch domain for `booting` and
  `unreachable` (`shoot.ts:382-454`);

then copies the icon PNGs, runs `launcher\VoxPop.exe --render-splash`, writes `manifest.json` with every file's
SHA-256, `missing` and `pending`, and cleans up by pid and by profile path (`shoot.ts:456-564`).

Where it no longer fits the app:

- The `reduced` gallery pass loads `/gallery.html?shoot=<size>-reduced` (`shoot.ts:310`) and relies on emulated
  `prefers-reduced-motion` (`shoot.ts:284-286`); the gallery only reduces motion for `?motion=reduce`
  (`src/gallery/main.tsx:8-9`) and its CSS ignores the media query (§3.5). So the reduced shots show full motion,
  unpaused: in the 2026-12-10 pack, `1440x900-reduced-04-motion.png` shows the easing bars and the indeterminate
  bar mid-slide.
- App step 02 clicks "Perform" without typing a line, though Perform is disabled while the line is empty
  (`BoothPreview.tsx:212`, `BoothPreview.tsx:301`), and then waits for `[data-take-card], [data-take-row]`, which the
  rows don't have (they carry `data-take-id`) (`ui/mock/shoot.ts:369`; `BoothPreview.tsx:136`). Since the Booth is
  mounted, the step is no longer `pending`; it would be `missing`.
- Step 01, "booth-empty", is not empty: the mock seeds three lines.
- Step 05 shoots whatever drawer the app mounts: today the placeholder.

The last pack is `%LOCALAPPDATA%\VoxPop\shots\20261210-095312Z\`: 101 files, 0 missing, 4 pending, taken at
`4bbbbcc` with a dirty tree, before the Booth and the real chip were mounted; its `1440x900-app-05-settings-drawer.png`
shows "Settings arrive with the Settings drawer unit." The owner's sign-off of the pack (SPEC §18.11.4) is still open
(`docs/build/followups-open.md:148`). SPEC §18.11.4 says M1's walkthrough reuses the shooter "with room scripts
added".

## 5. The launcher parts the UI relies on

All in `launcher/VoxPop.cs` (C# 5, built by `launcher/build.ps1`; header `:1-22`).

### 5.1 The window

- `Chrome.Find()` takes `chrome.exe` from App Paths (HKLM, then HKCU, both registry views), then the Program Files
  folders and Local AppData, and refuses anything under `\Microsoft\Edge` (`:2716-2795`). Without Chrome it shows a
  message and opens nothing (`:4505-4514`).
- `Chrome.Launch()` opens `--app=<engine URL>/#k=<nonce>` with `--user-data-dir=%LOCALAPPDATA%\VoxPop\chrome-profile`,
  `--no-first-run`, `--no-default-browser-check` and `--window-size=1440,920` (`:2798-2816`; profile path
  `:354-356`). The UI is designed at 1440×900 CSS px and must work down to 1280×720 (SPEC §18.2).
- The page and the API share one origin: the engine on 8680-8685 (`:218-219`), or the launcher's TCP relay on the
  same port when WSL's localhost forwarding fails (`:13-15`). The dedicated profile is where `voxpop.*`
  `localStorage` keys live.
- `--no-browser` starts everything but the window (`:252-253`, `:4161`); `--fake` runs the engine on fake workers,
  which the UI shows as "Fake workers" from `StateView.fake`. The desktop shortcut is on demo mode (`--fake`) until
  M1a adds voices (`docs/STATUS.md:125-129`).

### 5.2 The nonce

- `OpenWindowAsync()` (`:4487-4562`): requests within 3 s of the last are ignored (`:4494-4498`). If a UI is
  connected and Chrome's window can be found, it is brought forward instead (`:4500-4504`, `FocusChrome`
  `:4564-4589`). Otherwise the launcher makes a 16-byte token, registers it with `POST /api/v1/admin/nonces` using
  its secret (`:4515-4527`), and opens Chrome on `/#k=<nonce>` (`:4535`).
- Ways in: the tray icon's left click (`:4032-4038`), the menu's "Open VoxPop" (`:4017`), a second launcher start,
  which signals the first through a named event (`:4046-4048`), and the close dialog's "Reopen" (`:4684-4686`).
- The UI side is `bootstrap()` (§1.3). The `auth` e2e suite proves the nonce is single-use and leaves the URL
  (`ui/e2e/auth.e2e.ts:83-122`).

### 5.3 "Window open" is the UI's live stream

- Every 2 s the launcher reads `GET /api/v1/admin/status` (`:4041-4042`, `:4747-4796`): `ui_clients`, `busy`,
  `close_behaviour`, `work.paused`, `work.left`, `tooltip` and `alerts` (`EngineStatus.Parse`, `:2522-2573`).
  `ui_clients` is the engine's count of open event streams (`ui/e2e/auth.e2e.ts:98-99`).
- The window counts as closed when Chrome's process has gone and no UI has been connected for 5 s, after a 30 s
  grace for a new window (`:3943-3946`, `:4595-4620`). Then: quit if nothing is running; otherwise follow
  `close_behaviour`: keep working in the tray ("Finishing in the background"), pause and quit, or ask with a native
  dialog (`:4622-4698`, `AskCloseForm` `:3727`).
- So each window must hold exactly one event stream for as long as it is open. The `auth` suite expects `ui_clients`
  to be exactly 1 for one window (`ui/e2e/auth.e2e.ts:99`, `ui/e2e/auth.e2e.ts:105`); a second `EventSource` per
  window would break that test and blur the count.

### 5.4 Tray, tooltip and alerts

- Menu (`:4011-4026`): a disabled status line; "Open VoxPop" (bold); "Pause work" or "Resume work"; "Unload models
  (free VRAM)"; "Open library folder"; "Open logs"; "Restart engine"; "Quit".
- Tooltip and status line: "VoxPop — {tooltip}", cut to 63 characters (`:5020-5064`). `tooltip` is the chip's
  short wording from the engine (`:2512-2513`, `:2534`), else "{n} jobs left" with "(paused)" (`:2576-2583`). So the
  tray and the chip say the same words (SPEC §18.8.1).
- `ShowAlerts()` (`:4802-4830`): each alert key once per launcher run, as a balloon (`:5103-5106`); skipped, and
  marked seen, while a UI is connected, except `gpu_wedged`, which always shows (`AlertItem.AlwaysShow`,
  `:2495-2499`); more than two new alerts become one balloon, "{n} notices: open VoxPop to see them".
- In the window, the engine's notices arrive as `notice` events and become toasts (`src/state/live.ts:213-215`;
  proved by `ui/e2e/status.e2e.ts:174-177`).
- Gap: with the window open but minimised, an alert other than `gpu_wedged` gives only an in-window toast. The tray
  skips it because a UI is connected, and the UI raises no Chrome notification (`src/lib/notify.ts` is unused).
  SPEC §18.6.5 brings Chrome notifications in M1b, for finished runs and the overnight summary only. Also open:
  `ShowAlerts` should honour an alert's `tray` field (`docs/build/followups-open.md:83`).
- Keep-awake follows `busy` (`:4704-4717`).

### 5.5 Other launcher parts with a UI face

- The splash (`SplashArt` `:3376`, `SplashForm` `:3595`) is GDI-drawn with the shared colour values (`Tokens`,
  `:3331-3350`; SPEC §18.3.5) and renders to PNGs with `--render-splash DIR` for the sign-off pack (`:3565`).
- The quit chain's dialogs (`AskCloseForm` `:3727`, `ChoiceForm` `:3806`) are native WinForms, not UI.
- No automated test covers the tray, the quit dialogs or the hung-choice dialog with a live drain
  (`docs/build/followups-open.md:94`); the owner's double-click check (step D17 in `docs/STATUS.md`, not a debt of
  §7) did, in real mode on 2026-12-18 (`docs/STATUS.md:96-99`).

## 6. Seams for M1

Where each M1 part plugs into what exists. "Has" is what is already there to reuse; "Needs" is what is missing.
Milestone tags are PLAN §15 M1's (line 1641) and SPEC §18's.

### 6.1 Every new room or screen

| Seam | Where | Has | Needs |
|---|---|---|---|
| Room tab | `src/shell/TopBar.tsx:16` (`ROOM_TABS`) | ids and labels; the tablist logic | Voices (M1a) and Projects (M1b) entries (SPEC §18.6.1) |
| Room content | `src/App.tsx:62-73` | mounted, hidden panels with `role="tabpanel"` | a room-to-component map instead of `tab.id === 'booth' ? <BoothPreview /> : null` (`:71`) |
| Routes | `src/shell/title.ts:34-47`; `src/state/ui.ts:37-42`; `src/App.tsx:19-29` | `#/<room>` with `replaceState` | sub-routes for M1b (project, step, chapter): today `roomFromHash` turns `#/projects/p_1/review` into the Booth (`src/shell/title.ts:40-42`) |
| Keyboard scope | `src/lib/keyboard.ts:12`, `:115-129` | a scope getter parameter; scopes `booth`, `review`, `lab` | the room (or step) as the scope, passed by every `installShortcuts` call; hidden rooms must not act (debt D3) |
| Live topics | `src/state/live.ts:44`, `:59-78` | topics on the URL, the PUT after reconnects | a union of what the mounted screens want (debt D4); topic names for projects and chapters from SPEC §7 |
| Live events | `src/api/client.ts:297-330`; `src/api/types.ts:330-351`; `src/state/live.ts:51-56`, `:81-84` | `onLiveEvent(name, fn)`, `onResync(fn)`, frame validation | each new M1 event added to `EVENT_NAMES`, `validEvent` and `EventPayloads`; a store per screen that registers its listeners and its resync re-read |
| Race guard | `src/state/booth.ts:20-36` | `liveMark()`/`touch()`/`newerLive()` | the same guard for chapter lines and runs; today it is private to the Booth store |
| API calls | `src/api/client.ts:160-164`, `:180-291` | `request`, `pick`, `toPage`, `query`, `ApiError` | M1's routes (voices, projects, chapters, runs, search, circle, export), each with a recorded-reply test in `tests/client.test.ts` |
| Mock | `ui/mock/server.ts:384-541`; `ui/mock/data.ts` | every M0 route, a fake pipeline, `--auth`, `--selfcheck` | every M1 route and event, typed against `src/api/types.ts`, and the `chip` it lacks today (debt D11) |
| Gallery | `src/gallery/Gallery.tsx:895-935`; `src/gallery/fixtures.ts` | 20 sections, fixture API, seeded stores | a section per new primitive (waveform, take card, list, menu, disclosure, upload) |
| Shooter | `ui/mock/shoot.ts:355-380` | six app steps | "room scripts" for M1's walkthrough (SPEC §18.11.4; PLAN §15 M1, line 1683-1686) |

### 6.2 Projects and the rail (M1b)

- **Tab and route:** `projects` is already a `RoomId` (`src/shell/title.ts:34`); it needs a tab, a panel and
  sub-routes (§6.1).
- **Breadcrumb:** SPEC §18.6.1 puts `project ▸ step` in the top bar; the slot is between the tablist and the
  spacer (`src/shell/TopBar.tsx:87-88`). PLAN §4.3's sketch (line 238) shows it beside the brand.
- **The rail** (Script → Cast → Perform → Review → Deliver, PLAN §4.2, line 187): no tabs or stepper primitive
  (§2.7).
- **Data:** `SegmentView` already carries `project_id`, `chapter_id` and `space: 'project'`
  (`src/api/types.ts:55-73`); `StateView.chapters` is an untyped `View[]` that nothing reads (`:278`). The Booth's
  rows filter `space === 'booth'` (`BoothPreview.tsx:72`), so chapter lines need their own store.
- **Import:** "Drop a manuscript or script" as the empty room's one action (PLAN §4.4, line 260); no upload or drop
  primitive. Long lists need the virtual list (SPEC §18.1).

### 6.3 Ctrl+K search (M1b)

- The key is mapped (`src/lib/keyboard.ts:39`: `search`, everywhere, also while typing) but no handler is
  registered; the shell's `installShortcuts` call is the place (`src/App.tsx:42-56`).
- The top bar needs "Search (Ctrl+K)" (SPEC §18.6.1); the `search` icon exists (`src/kit/icons.ts:26`), and
  `Button`/`IconButton` take `shortcut`.
- `SearchField` (`src/kit/fields.tsx:188-227`) can sit in a `Modal` (`src/kit/Overlay.tsx:31-92`); a result list
  and a search route in the client are missing. PLAN §4.2 (line 211): it finds lines, takes, voices and projects.

### 6.4 The Booth (M1a)

- **Replace `BoothPreview`** (SPEC §18.6.6: "the Booth replaces it in M1a") in the room slot (`src/App.tsx:71`).
  Keep, or change together with the tests, the e2e selectors of §4.2.
- **Reuse:** the Booth store (`src/state/booth.ts`), the player (`src/audio/player.ts`), `VerdictBadge`,
  `Timecode`, `PlayButton`, the Details provenance list (`BoothPreview.tsx:96-123`), and `PerformBody`, which
  already has `params`, `seed`, `when` and `confirm` (`src/api/types.ts:290-300`).
- **Voices in the Booth:** today the Voice select lists engine presets (`BoothPreview.tsx:92-94`, `:180-181`); M1a's
  real voices use `voice: {voice_id}` (`src/api/types.ts:43-46`) from a voices route.
- **Waits on the button** (PLAN §4.3, line 221): `Button`'s `note` (`src/kit/Button.tsx:66`, `:108-113`); its text
  must come from the engine, never the UI (SPEC §18.7.2).
- **Takes as waveform cards; circle, export, compare, send to the Lab** (PLAN §4.2, line 182): no waveform or take
  card (§2.7). `TakeView.circled` and `SegmentView.circled_take_id` exist (`src/api/types.ts:66`, `:127`); the
  mock already circles each new take (`ui/mock/server.ts:201-202`). A row could show `WorkItemView.progress`, which
  the store keeps (`src/state/booth.ts:134-139`) but no row draws.
- **Empty state:** "Upload a reference clip" (PLAN §4.4, line 258) instead of today's "The first voice can be added
  in M1." with no action (`BoothPreview.tsx:257-259`).
- **Continue card** (PLAN §4.4, line 262): none.
- **Line draft:** `debouncedSaver` (`src/lib/storage.ts:32-40`) is ready; SPEC §18.2 names the Booth's draft.

### 6.5 Voices (M1a)

- `voices` is a `RoomId` (`src/shell/title.ts:34`); there is no tab, store, API call or view type beyond `Voice`
  (`src/api/types.ts:43-46`).
- A first voice (PLAN §15 M1a, line 1647-1648): upload clips (no upload primitive), the clip gate's results,
  Whisper-checked transcripts, and a one-tick rights record (`Checkbox`, inside a `Modal` with `dirty`).

### 6.6 The Engine room (M1a)

- PLAN §4.3 (line 219-220): a disclosure, closed by default, with only controls the engine honours. SPEC §18.7.4
  maps `ParamSpec` types to the kit's `Slider`, `NumberField`, `Switch`, `Segmented`, `Select` and `TextInput`.
- Missing: a disclosure primitive (§2.7) and a typed `ParamSpec`: `EngineView.params` is `View[]`
  (`src/api/types.ts:249`). Values go out in `PerformBody.params` (`:295`).

### 6.7 The render queue's progress (M1b)

- **Chip:** `progress` is in the chip object (`src/shell/title.ts:16`); the window title already turns it into
  "{pct}% · VoxPop" (`:26-29`). The chip fixtures `rendering_run`, `checking_run` and `mastering` are previews on
  the gallery (§2.6).
- **Popover Work block:** today one indeterminate `ProgressBar` (`src/shell/ChipPopover.tsx:219`); SPEC §18.8.6
  wants the current item, a determinate bar, ETA, the CPU lane (M1b), `pause` and `cancel_run`.
- **`cancel_run`:** shown by the chip, does nothing (`src/shell/ChipPopover.tsx:135-138`); SPEC §18.8.5 gives its
  confirmation wording.
- **Data:** `WorkSummary` arrives through `work.summary` (`src/state/live.ts:207-209`; `src/api/types.ts:162-179`).
  `work_item.progress` feeds only the Booth store and is ignored for unknown items (`src/state/booth.ts:134-136`,
  `:261`).
- **Notifications** (SPEC §18.6.5, M1b): `notifyDesktop()` and `requestNotificationPermission()`
  (`src/lib/notify.ts:23-45`); `Settings.notify_desktop` exists (`src/api/types.ts:259`). `notifyDesktop` uses
  `/voxpop-small.svg` as its icon (`src/lib/notify.ts:33`), while SPEC §18.5.3 names `appIconDataUrl()`'s 128 px PNG
  (`src/lib/appIcon.ts:32-40`).
- **Long requests:** `LONG_TIMEOUT_MS` (180 s, `src/api/client.ts:54`) for mastering and export routes.
- PLAN §15 M1 (line 1684-1685): every long job shows progress and can be cancelled.

### 6.8 Review (M1c)

- A rail step inside Projects (PLAN §4.2, line 196-200), not a room. The scope `review` and its triage keys exist
  (`src/lib/keyboard.ts:42-51`), but no `installShortcuts` call passes a scope (debt D3). The unit's letters for C
  and A (comment, audition) differ from PLAN §4.3 (line 225-234: circle, A/B); spec-errata `ui-keyboard.md` calls
  them guesses.
- **Player:** take-only (`src/audio/player.ts:33-35`, `:99-123`); Review plays the mastered chapter straight
  through, with text following the audio and A/B. `seek` and `setLoop` exist (`:143-157`). The playhead keeps
  moving under reduced motion (SPEC §18.3.4 rule 6); `useReducedMotion()` exists for canvas drawing
  (`src/lib/motion.ts:37-39`).
- Missing: waveform with markers, flags list with the "why?" panel, QC sheet, approval, a virtual list; edits use
  `Modal` with `dirty` and must say where they apply (PLAN §15 M1c, line 1669-1671).

### 6.9 Settings (M1)

- **Mount it:** replace the placeholder (`src/App.tsx:75-77`) with `SettingsDrawer` (`SettingsDrawer.tsx:150-156`),
  and give the gear a ref for `returnFocusTo` (`src/App.tsx:36`; the gear in `src/shell/TopBar.tsx:91-97` has
  none).
- **`openSettings(section)`** (SPEC §18.9.1): missing. "GPU settings" only opens the drawer
  (`src/shell/ChipPopover.tsx:350-352`), and Advanced is the drawer's private state (`SettingsDrawer.tsx:164`).
- **M1 sections** (SPEC §18.9.2): Engines' "Not yet piloted" tag (already drawn when `pilot` is
  `not_yet_piloted`, `SettingsDrawer.tsx:95`); Paths becomes changeable with the first-run checklist; Defaults (the
  default narrator); General gains Desktop notifications (M1b) and "Open the first-run checklist"; Keyboard (the key
  map).
- **Engine data it already reads tolerantly** but the engine doesn't send: `paths`, `schema_version`,
  `weights_missing`, `reduce_motion`, an open-folder route (`SettingsDrawer.tsx:85-86`, `:199-213`;
  `docs/build/followups-open.md:89`).

### 6.10 First run, empty rooms, Continue card, keyboard help (M1)

- PLAN §4.4 (line 249-266): a one-page first-run checklist, one action per empty room, the Continue card. None
  exists; `EmptyState` takes one action (`src/kit/EmptyState.tsx:6`). SPEC §18.9.2 says the checklist reuses the
  Engines rows.
- Keyboard help (`?`, SPEC §18.10.3, M1): the `help` action is mapped (`src/lib/keyboard.ts:40`) with no handler;
  `Kbd` exists (`src/kit/Badge.tsx:87-93`); rule 19 wants every shortcut listed (SPEC §18.10.2).

## 7. Debts

Half-built parts that M1 should finish before, or as the first step of, the screens that depend on them. D1 to D5
block a second room or a usable Settings; D6 to D11 and D14 belong in M1a; D15 goes with M1b's notifications; D12
and D13 can go in passing; D16 is a decision to record. Items already in `docs/build/followups-open.md` cite it;
those marked "(New.)" are not there.

**D1. The Settings drawer is built but not mounted.**
- `src/App.tsx:75-77` renders a placeholder `Drawer` ("Settings arrive with the Settings drawer unit."); the real
  `SettingsDrawer` is mounted only by the gallery (`src/gallery/Gallery.tsx:807`). The unit asked for the swap
  (`docs/build/done/ui-settings.md:12`); still open (`docs/build/followups-open.md:80`). The last app shot of the
  drawer shows the placeholder (§4.4).
- With it: `openSettings(section)` for the chip's "GPU settings" (SPEC §18.9.1; `src/shell/ChipPopover.tsx:350-352`),
  and a ref on the gear so focus returns to it (`src/App.tsx:36`; `src/shell/TopBar.tsx:91-97`).
- The engine doesn't yet send what the drawer can show: `paths`, `schema_version`, `weights_missing`, a
  `reduce_motion` setting (a PATCH with it would be refused), an open-folder route (spec-errata `ui-settings.md`;
  `docs/build/followups-open.md:89`).

**D2. Reduced motion does not work in the app.** (New: raised by `docs/build/done/ui-tokens.md:6` and
spec-errata `ui-tokens.md`, `skel-ui-state.md`, but missing from `followups-open.md`.)
- SPEC §18.3.4 rule 4: reduced motion is on when Windows asks or `reduce_motion` is true, mirrored onto
  `<html data-motion>`. No mounted code calls `useReducedMotion()` (`src/lib/motion.ts:37-39`) or `applyMotion()`
  (`src/state/ui.ts:27-33`; its only caller is the unmounted drawer, `SettingsDrawer.tsx:187-194`), and the CSS keys
  only on `[data-motion='reduce']`, with no `@media` rule (`src/index.css:19`, `:142-149`, `:308`).
- Effects: the chip's pulse, the spinner, the drawer's slide and indeterminate bars always animate; the drawer's
  hint "VoxPop also follows Windows' animation setting." is untrue (`SettingsDrawer.tsx:239`); the shooter's reduced
  gallery shots show full motion (§4.4). SPEC also wants `"full"` written when off; `applyMotion` removes the
  attribute instead (`src/state/ui.ts:31-32`).

**D3. One keyboard scope, and hidden rooms keep their keys.** (New.)
- `installShortcuts` defaults to scope `booth` (`src/lib/keyboard.ts:115`), and neither call passes a scope
  (`src/App.tsx:43-55`; `BoothPreview.tsx:226-246`). Rooms stay mounted while hidden (`src/App.tsx:63-72`), so once
  a second room exists, Space, J, K and Ctrl+Enter still play and perform in the hidden Booth. The gallery already
  shows the effect (spec-errata `ui-gallery-shell.md`).
- Each call adds its own `keydown` listener (`src/lib/keyboard.ts:127`); SPEC §18.10.1 rule 1 wants one handler
  that screens register with. When two listeners handle the same action, the first to run calls `preventDefault`
  and the others then ignore the key (`resolveKey` drops handled events, `src/lib/keyboard.ts:77`), so which
  screen wins depends on mount order.
- Fix before Voices lands: one listener, a registry of handlers per screen, the scope taken from the visible room or
  rail step, and only visible screens' handlers active.

**D4. Live topics are one list that any caller replaces.** (New.)
- `setTopics(next)` replaces the whole list (`src/state/live.ts:59-63`); the Booth sets `['booth']`
  (`src/state/booth.ts:254`). A Projects screen that sets its chapter's topic would drop the Booth's, and the Booth
  would stop receiving deltas while hidden.
- Fix: add and remove topic subscriptions per screen, merged into one list and one PUT.

**D5. Room ids that have no room.** (New.)
- `roomFromHash` accepts `voices`, `projects` and `lab` (`src/shell/title.ts:34-43`), but `ROOM_TABS` holds only the
  Booth (`src/shell/TopBar.tsx:16`). `#/lab` (until M4a) and today `#/voices` and `#/projects` give an empty window
  and a tablist with no tab stop (`src/shell/TopBar.tsx:64`).
- Fix: route only to rooms that have a tab, else the Booth.

**D6. Load failures are silent in the Booth, and `LoadFailed` is unused and unstyled.**
- `loadBooth` records `loadError` (`src/state/booth.ts:189`) but the Booth never shows it
  (`BoothPreview.tsx:191`); failed take loads are swallowed (`:198`, `:206`). `LoadFailed` is mounted only in the
  gallery (`src/gallery/Gallery.tsx:836`; `docs/build/followups-open.md:90`).
- `LoadFailed`'s button uses a `vp-btn` class that no CSS rule defines, so it renders as a bare native button
  (`src/shell/LoadFailed.tsx:18`); its text, "Could not load {what}", differs from SPEC §18.7.1's "Couldn't load
  {what}: {message}" (`:16`).

**D7. Work-item state words are guessed.** (`docs/build/followups-open.md:81`.)
- `statusOf` uses guessed sets of state names (`BoothPreview.tsx:36-51`; spec-errata `ui-booth.md`) and shows any
  other state raw, such as `dispatched`, which the engine sends (`ui/e2e/slice.e2e.ts:193`).
- Fix: one words table from SPEC §12's state list, shared by the Booth and M1b's screens.

**D8. The chip popover is half-wired.**
- "GPU settings" opens the drawer, not Advanced › GPU (D1). "Messages" clicks `[title="Messages"]` through the DOM
  (`src/shell/ChipPopover.tsx:353`), while `useUi.logOpen` is unused (`src/state/ui.ts:17-21`, `:43-46`;
  `docs/build/followups-open.md:91`).
- `cancel_wait` calls the queue-pause route, so all GPU work pauses, not only the waiting item
  (`src/shell/ChipPopover.tsx:94-97`; spec-errata `ui-chip.md`). `cancel_run` does nothing
  (`ChipPopover.tsx:135-138`). The Work block has only an indeterminate bar (`ChipPopover.tsx:219`).
- The engine feeds only some chip rows (`docs/build/followups-open.md:61`); `chip` is missing from the OpenAPI file
  and SPEC §6/§7 (`:115`); no unit test covers `StateView.chip` or the `chip` event (`:82`); the client keeps it as
  an untyped, optional `View` (`src/api/types.ts:276`, `:336`).

**D9. The shooter and the sign-off pack are out of date.**
- App step 02 can't pass: it clicks a disabled Perform and waits for row hooks the Booth doesn't have
  (`ui/mock/shoot.ts:369`; `BoothPreview.tsx:136`, `:212`, `:301`). The reduced gallery pass isn't reduced
  (`ui/mock/shoot.ts:284-286`, `:310`; `src/gallery/main.tsx:8-9`). "booth-empty" shows three seeded lines.
- The last pack (2026-12-10) predates the mounted Booth and chip; the owner's sign-off (SPEC §18.11.4) is open
  (`docs/build/followups-open.md:148`); only the 256 px icon PNG exists (`:85`; spec-errata `ui-shooter.md`, item 4).
- Stale follow-up: `docs/build/followups-open.md:84` says the gallery never sets `data-gallery-ready` "(checked:
  absent)". It does, as `dataset['galleryReady']` (`src/gallery/Gallery.tsx:888`); a search for the hyphenated name
  misses it. The item can be closed.

**D10. Tests can't see components.**
- No DOM harness: no `.tsx` file has a unit test (§4.1; `docs/build/done/ui-settings.md:14`). The e2e suites lack
  SPEC §18.12's checks for focus, typing, fonts, `data-motion` and one primary button (§4.2;
  `docs/build/followups-open.md:86-87`).
- M1 adds most of the UI. How its screens are tested (a DOM test environment, more e2e on the mock, or both) is a
  planning decision for the unit plan.

**D11. The mock lags the engine.** (New.)
- No `chip` in its state or events (`ui/mock/data.ts:146-160`), so the app on the mock always reads "Ready"; WAV
  audio for takes that say FLAC (`ui/mock/server.ts:445`); LyreBird wording in `ui/mock/audio.ts:1-5`.
- Every M1 route and event needs a mock twin, or the shooter's room scripts and UI work without WSL stall.

**D12. Unused and duplicated code.** (Tidy in passing.)
- Unused: `src/lib/notify.ts`, `src/lib/appIcon.ts`, `src/lib/storage.ts` (in the app), `useReducedMotion`,
  `LONG_TIMEOUT_MS`, `loadMoreBooth`, `useUi.logOpen`, ten `api` members (§3.2), and most of `src/lib/format.ts`.
- Duplicated: `OFFLINE_AFTER_MS` (`src/shell/TopBar.tsx:19`, `src/lib/chip.ts:16`); `Spinner`
  (`src/kit/Button.tsx:60-62`, `src/kit/Progress.tsx:33-39`); the take audio URL (`src/api/client.ts:233-235`,
  `src/audio/player.ts:33-35`); `Badge` looks `plain` and `dashed` (`src/kit/Badge.tsx:12-13`).
- The Slider's reset button still uses the `close` icon "until a reset icon is added" (spec-errata
  `kit-choices-overlays.md`; `src/kit/Slider.tsx:49-55`); `reset` now exists (`src/kit/icons.ts:38`).
- `ui/tsconfig.tsbuildinfo` is tracked in git; `.gitignore` ignores `ui/dist` and `ui/node_modules` only.
- Minor follow-ups already listed: drop `tests/setup.ts` from `tsconfig.e2e.json` (`docs/build/followups-open.md:92`).

**D13. Stale words in comments and the README.** (New.)
- `ui/README.md:15-17` ("later unit"); `src/state/ui.ts:5` ("There are no tabs"); `src/state/toasts.ts:3` ("read
  from the status bar"); `src/shell/Toasts.tsx:3-4` (the log "is a plain panel here"); `src/shell/SessionScreen.tsx:4`
  ("the kit's primitives replace the buttons when they land"); `src/lib/useAction.ts:4` ("a later unit");
  `src/audio/player.ts:4-6` (a waveform that doesn't exist); `EngineView.health.state` without `not_measurable`
  (`src/api/types.ts:246`).

**D14. The Booth's empty state in real mode.** (New here; the owner's words are in `docs/STATUS.md`.)
- SPEC §18.6.6's M0 text, "No voices yet" / "The first voice can be added in M1.", with no action
  (`BoothPreview.tsx:257-259`), is all a real-mode window shows; the owner called it "mostly a blank screen"
  (`docs/STATUS.md:96-98`). PLAN §4.4 (line 258) wants "Upload a reference clip" as the one action. This is M1a's
  first visible change.

**D15. Alerts while the window is minimised.**
- The tray skips every alert but `gpu_wedged` while a UI is connected, and the UI raises no Chrome notification
  (§5.4). `ShowAlerts` should also honour an alert's `tray` field (`docs/build/followups-open.md:83`).

**D16. The styling convention differs from SPEC §18.2.** (A decision to record, not a fix.)
- SPEC §18.2 puts components in `@layer components` with `vp-` classes and variants in `data-variant`,
  `data-size` and `data-state`. The kit keeps its looks in Tailwind utility strings inside the `.tsx` files (for
  example `src/kit/Button.tsx:21-38`) and has a handful of plain `vp-` rules (§3.5). Only the shell's errata records
  the switch (spec-errata `ui-shell.md`). Before M1 adds many components, either the SPEC adopts the utilities or
  the kit moves to `vp-` classes.
