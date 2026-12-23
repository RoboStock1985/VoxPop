# Errata folded into SPEC §18 (spec-work/18.md)

Folder for §18 (Studio shell). Started 2026-12-22. Only `docs/build/m1-planning/spec-work/18.md`
and this ledger are edited.

**Status: complete (2026-12-22).** All 107 items have a row: 41 applied (4 with an owner-review
marker), 8 secondary items partly applied (§18's part only; 1 with an owner-review marker), 0
rejected, 21 code follow-ups (3 flagged for owner review) and 37 with no change in §18 (already in
the spec, superseded, or secondary items whose part is another section's). Four owner-review markers
were added: icon-mark (§18.5.1, shared by two items), admission (§18.8.3), ui-chip (§18.8.5) and
ui-settings (§18.9.3); the markers for host-pool and arbiter-lane belong in §10. All 15 "*Decided
here:*" markers (15 before, 15 after) and every M1+ tag and reservation are kept. Nothing outside
`spec-work/18.md` and this file was changed.

**Resumed 2026-12-23.** The first run ended before it reported back. This run re-checked every
applied and partly applied row against the code (the cited lines hold) and made five small
corrections in §18: the `proceed_unproven` confirmation in §18.8.5 read "{app} keeps {gb} GB on the
GPU", which under chip-engine 4's unit-included `{gb}` would print "GB" twice, so it now reads "{app}
keeps {gb} on the GPU" (`ui/src/shell/ChipPopover.tsx:101-103`, where `gb()` returns "9.6 GB");
"(6.16)" became "(§6.16)" in §18.8.5's route list; the §18.3 intro's list of what the reset
namespaces hold now names the colours too; §18.10.1 rule 4 says "a one-character key lower-cased",
since named keys such as Enter and Escape are matched as they are (`lib/keyboard.ts:79`); and
§18.9.3's "Apps you allowed" now also cites §10.8.6 for the missing date, which the §10 fold has
since aligned with `gpu_guard_decisions` (`spec-work/10.md:1338-1343`). The status line above
still holds.

Outcomes: **applied**, §18 now states the as-built rule; **partly**, §18's part of a secondary item
is applied and the rest is listed under cross-section; **code follow-up**, the code is wrong or
unfinished, so §18 stays the contract and the fix is named; **no change**, already in §18 as built
(checked against the code), superseded by a later unit, or nothing of the item falls in §18.

## Ledger

| Errata file and item | Kind | Outcome | Where | Note |
|---|---|---|---|---|
| ui-shell.md: pure helpers live in `shell/title.ts` | spec_gap | applied | §18.2 (files block, new **Testable logic** bullet) | `node --test` can't import JSX; `shell/title.ts` holds `windowTitle`, `roomFromHash`, `hashForRoom`, `nextTabIndex`, `unseenLabel` (tested by `ui/tests/shell.test.ts`); `lib/chip.ts` and `lib/keyboard.ts` follow the same rule. |
| ui-tokens.md: theme resets (`--font-*`, `--ease-*`) | spec_gap | applied | §18.3 intro | `ui/src/index.css:23-83` resets six namespaces; the sentence now names them and says only §18.3's tokens remain in them. |
| launcher-look.md 1: `Tokens`, not `Palette` | spec_change | applied | §18.3.5 | `launcher/VoxPop.cs:3331-3350`, 12 fields; `test_palette.py:12-48` (field set fixed, no `Palette.`/`PixelFont` left) added to the test bullet. §18.5.4's "LyreBird's pixel `Palette`" left as is (it names LyreBird's class). |
| launcher-look.md 4: hung and backstop dialogs are `ChoiceForm` with `Tokens` | spec_gap (secondary) | partly: §18's part applied | §18.3.5 | Added that the splash and the launcher's two-button dialogs are drawn with `Tokens` (`VoxPop.cs:3806-3860`: `Raised`/`Ink`, default `Amber`/`AmberInk`, other `Surface`/`LineStrong`/`Fail`). The §4.11 table row is §4's (cross-section). |
| ui-fonts.md: versions confirmed | spec_change | applied | §18.4 **Version** | Inter 4.1, JetBrains Mono 2.304, as `fonts.lock.json` records. |
| ui-fonts.md: the no-URL build check | spec_change | applied | §18.4 **Tests** | `fonts.test.ts:73-79` checks `ui/src/index.css` and `ui/index.html` (remote `url(`, remote `@import`, Google Fonts hosts); no test scans `ui/dist`; a future dist check must skip Tailwind's licence comment. |
| icon-mark.md: inner edge of white at 6% | spec_gap, owner review | applied, owner-review marker | §18.5.1 Tile row; marker under the table | `make_icon.py:79` (`frame` layer) and `:139-141` (between the tile and its inset by 2, radius 54). One marker shared with the mesh item. |
| icon-mark.md: mesh spacing | spec_gap, owner review | applied, owner-review marker | §18.5.1 Mesh row; same marker | `_mesh_hit` (`make_icon.py:118-124`): perpendicular distance `u/√2`, lines every 10 units; both families pass through (100,140). The fold said "one family through the centre"; as built both do. |
| icon-mark.md: gradient sampling | spec_gap | applied | §18.5.2 **Rendering** | Colour from `_paint_at` at the pixel row's centre (`make_icon.py:198`); coverage 4×4 (`:189-196`). |
| icon-mark.md: `--check` and CRLF | spec_gap | applied | §18.5.2 table, `--check` row | `make_icon.py:419` compares after CRLF→LF. Also stated that a missing committed SVG fails the check (`not p.is_file()`). |
| icon-mark.md: validation, tier C amber | spec_gap | applied | §18.5.2 **Validation** | Opaque and each channel < 24 from `#F2A93B` (`make_icon.py:226-231`). |
| launcher-look.md 2: the splash icon, no 96 px frame | spec_change | applied | §18.5.4 Icon row | `LoadLogo` (`VoxPop.cs:3407-3441`): the 128 px PNG entry read from the ICO directory, drawn into the 96×96 box (so scaled down at 100%, slightly up at 150%); 48 px frame fallback. The fold's "scaled down at every scale" isn't true above 133%, so the row says "drawn into the 96×96 box at every scale". |
| ui-booth.md: "a Select of the voices §6 lists" | spec_change | applied | §18.6.6 **Voice**, **Line** | Engine select over installed engines with presets, Voice select over its `presets`; Perform sends `voice: {"preset": <key>}`; limit = the default model's `max_chars`, else 350 (`BoothPreview.tsx:24`, `:92-94`, `:180-183`, `:218`). Added that a real engine lists no preset in M0 (§6.8 as folded, §15.8), so with real engines the room shows the EmptyState. |
| e2e-slice-status.md 1c: fake mode lists one preset, `default` | spec_gap (secondary) | partly: §18's part applied | §18.6.6 **Voice** | Named the fake preset `{"key": "default", "label": "Built-in voice"}` (`envs.py:229`) as the voice §18.6.6 needs. The §9.3.1 sentence is §9's (cross-section); §6.8's row already says it. |
| ui-booth.md: take numbering | spec_gap | applied | §18.6.6 takes table, Name | `buildRows` numbers oldest first across Booth lines, take-less generate items included (`BoothPreview.tsx:63-89`). |
| ui-booth.md: "take (unmastered)" in the PlayButton label | spec_gap | applied | §18.6.6 takes table, Play | `PlayButton what="take {n} (unmastered)"` (`BoothPreview.tsx:149`) → "Play take 2 (unmastered)". |
| ui-booth.md: §12 work-item state words | code_followup | code follow-up | §18.6.6 Status row (unchanged) | Spec stays. `statusOf` (`BoothPreview.tsx:36-50`) maps guessed words (`running`, `checking`, `pending`…) and shows unknown states raw, so a `dispatched` item reads "dispatched" and `quarantined` isn't "Failed". Follow-up: map §12.6.2's states (`queued`/`waiting` → Waiting; `dispatched` → Performing, or Checking for a check item; `quarantined` → Failed with its reason), and change the gallery's fixture work items, which use `running` and `checking` (`gallery/fixtures.ts:280-290`), to match. |
| e2e-slice-status.md 1d: a take's `voice` is null | code_followup (secondary) | code follow-up | — | No §18 change (Details shows "none", `BoothPreview.tsx:98`). Follow-up is §12's: record the preset in the recipe's `provider_voice_id` so TakeView.voice is `{"preset": "default"}` (`scheduler.py:878-887`). |
| e2e-slice-status.md 1a: the page wasn't assembled | already_in_spec | no change | §18.6.6, §18.6.1 | `App.tsx` mounts `BoothPreview`; `TopBar` uses `StatusChip` and `effectiveChip`. |
| e2e-slice-status.md 10: accessible name "Line" is ambiguous | already_in_spec | no change | §18.6.6 | Test-side only (`getByRole('textbox', {name: 'Line'})`); the TextArea is labelled "Line" as specified. |
| kit-buttons-fields.md 3: TextArea "grows to 8 rows" | spec_gap | applied | §18.7.1 `TextInput, TextArea, …` row | `rows = min(8, max(rows ?? 3, newline-separated lines))` (`kit/fields.tsx:66-71`); wrapping alone doesn't grow it. |
| kit-choices-overlays.md: Modal width prop and the close button | spec_gap | applied | §18.7.1 `Modal` row | `ModalWidth = 400 \| 560 \| 720`, default 560 (`Overlay.tsx:14`, `:31`); the close button dispatches the same `cancel` event as Esc, so `dirty` asks "Discard changes?" (`:61-69`, `:81-84`). |
| kit-choices-overlays.md: Popover | spec_change | applied | §18.7.1 `PopoverButton` row | `export { PopoverButton as Popover }` (`Overlay.tsx:218`); no bare panel. |
| kit-status.md: PilotBadge and FakeModeBadge | spec_gap | applied | §18.7.1 `Badge` row | `kit/Badge.tsx:71`, `:78`; §18.7.3's two rows are these components. |
| kit-status.md: ProgressBar indeterminate valuetext "Working" | spec_gap | applied | §18.7.1 `ProgressBar` row | `Progress.tsx:23`; also stated that no `aria-valuenow` is set then (`:22`). |
| kit-status.md: Meter parts | spec_gap | applied | §18.7.1 `Meter` row | `MeterPart {name, amount (MiB), tone}`, tones `ink-3`, `amber`, `sunken`, `teal`, `fail`; free = total − parts; `aria-label` "{label}: {name} {x} GB, …, free {y} GB, of {total} GB" (`Meter.tsx:3-44`). That the label is always GB, wrong for spend, is ui-gallery's code follow-up below. |
| kit-status.md: Timecode, no vectors | spec_gap | applied | §18.7.1 `Timecode` row; §18.8.4; §18.12 | `fmtTimecode` (`lib/format.ts:129-138`): truncates, negatives 0, non-finite "—"; its own vectors in `ui/tests/format.test.ts:62-71`. §18.8.4 now says timecodes are UI-only (see the chip-engine 2 row). |
| kit-buttons-fields.md 1: Field `error` | already_in_spec | no change | §18.7.1 `Field` | Checked `kit/Field.tsx:12-60`: error linked by `aria-describedby`, controls marked invalid through context, as the row says; the prop names are implementation. |
| kit-buttons-fields.md 2: Spinner in Button.tsx | code_followup | code follow-up | §18.7.1 `ProgressBar`, `Spinner` (unchanged) | `kit/Button.tsx:60-61` keeps a local Spinner (used at `:106`, `:155`) while `kit/Progress.tsx:32-38` exports the one §18.7.1 assigns there; both use `.vp-spinner`. Follow-up: import Progress's Spinner and drop the copy. |
| kit-choices-overlays.md: Slider Page Up and Down | already_in_spec | no change | §18.7.1 `Slider` | Slider handles PageUp/PageDown itself as ±10 × step, clamped, which is the row's "Page Up and Down ten". |
| kit-choices-overlays.md: Slider reset icon | code_followup | code follow-up | §18.7.1 `Slider` (unchanged) | `kit/icons.ts:38` has `reset` (§18.5.5); `kit/Slider.tsx:50` still passes `icon="close"`. Follow-up: use `reset`. |
| kit-choices-overlays.md: Drawer Esc and the top offset | already_in_spec | no change | §18.9.1, §18.10.1 rule 7 | The global handler closes the drawer (`App.tsx` `closeOverlay`); `kit/Drawer.tsx` takes `onClose`; `top: var(--vp-topbar-h, 48px)` (`index.css:285`); nothing sets the variable, so 48 px applies, matching the 48 px top bar. |
| chip-engine.md 3: inputs and `since_at` | spec_gap | applied | §18.8.1 first bullet; §18.8.2 `since_at` row | `compose(ChipInputs)` over plain data (`chip.py:122-163`, `:204`), filled by `routes/state.py:45-78` `chip_view`; `since or i.now_at` (`chip.py:184`). |
| e2e-slice-status.md 1b: `chip` in StateView and a `chip` event | spec_gap (secondary) | partly: §18's part applied | §18.8.1 first bullet | Now names §6.7's StateView `chip` and §7.3's `chip` event (both already folded by the §6/§7 ledger: 06.md:209, 07.md:75) and lists `detail` and `gpu_text` among the compared fields, checked on the 250 ms tick (`wiring.py:61`, `:527-560`). |
| chip-engine.md 4: `gpu_text` and `{gb}` | spec_change | applied | §18.8.2 `gpu_text` row; §18.8.3 rows 13 and 14, Placeholders, `foreign_app` and `memory` details; §18.8.5 `proceed_unproven` confirmation (resumed run) | `fmt_gb` returns "14.2 GB" (`chip.py:48-51`); "has {gb} loaded", "({gb})", "· {gb} short"; `gpu_text` null unless both readings (`chip.py:170-172`); and §18.8.5's "{app} keeps {gb} on the GPU" (`ChipPopover.tsx:103`, added on resuming). The `memory` detail itself is replaced by admission's four forms (next row). |
| admission.md: §10.7.3 the notice and the messages | spec_gap (secondary), owner review | partly: §18's part applied, owner-review marker | §18.8.3 row 14 and the `memory` detail; marker under the detail table | Row 14 covers VRAM, RAM and Windows; a Windows shortfall uses the RAM form; `{gb}` rounded up to 0.1 GB (`admission.py:305-308`, `:457-459`). The detail gives admission's four sentences with the unit-included placeholders of chip-engine 4 (the fold's "{need} GB … {free} GB" would have read "GB GB"), plus the ", plus {idle} from the idle models it unloads" clause (`admission.py:462-477`). The §10.7.3 sentence (one `memory_short` notice per episode, the lane message updated at each re-check) is §10's (cross-section). Code follow-up: `chip.py:285-291` composes row 14 with only the start sentence for VRAM and RAM and rounds the shortfall half up; when the chip's memory row is fed (e2e-slice-status 2), it should carry admission's message and detail. |
| e2e-slice-status.md 8: the status suite; holder shown while a line waits | spec_change (secondary) | partly: §18's part applied | §18.8.3 row 12 "When"; §18.12 e2e row | `chip_view` builds the lease row only when the lane is `waiting_lease` (`routes/state.py:56-67`); the pid is in the popover's Needs you block (`ChipPopover.tsx:168-175`), as §18.8.6 already says. The §9.9.2 row is §9's (cross-section). |
| chip-engine.md 2: vector kinds | spec_gap | applied | §18.8.4 last bullet | Kinds `count`, `gb`, `duration`, `about`, `eta`, `for`, `app` (`format_vectors.json`; `FORMATTERS`, `chip.py:99-107`). Named the UI test that reads the file: `ui/tests/chip.test.ts:103-116`, not `format.test.ts`. Contract kept: both suites run every vector. Code follow-up: the UI test runs only `about`, `eta` and `for`; `count`, `gb`, `duration` and `app` aren't checked on the UI side (its `gb()` in `lib/chip.ts` rounds with `toFixed`, and `actionLabel` doesn't apply the 24-character `{app}` cut). |
| chip-engine.md 5: `detail` for alert and waiting | already_in_spec | no change | §18.8.2 `detail` row | Rows 1 and 15-20 have a null detail (`chip.py:201`, fixtures); the `text` fallback (`chip.py:173-174`) only guards future rows. |
| chip-engine.md 8: duration vectors | already_in_spec | no change | §18.8.4 | 3,900 s → "1 h 10 min" follows the rule (half up, 60 carries), as the 4,320 s example does. |
| host-pool.md: hung hosts, the notice | spec_change (secondary), owner review | no change in §18 | — | §18.8.5's `keep_waiting`/`stop_hung` rows already name the two actions. The notice's second label "Stop it (it hasn't used the GPU)" (`host_pool.py:108-112`, `:274-290`) is the §10.4.2 notice's; the chip's `stop_hung` label is the UI's fixed one (`lib/chip.ts` LABELS) and the published notice carries no actions (fault-hung-host 2), so nothing in §18 shows it. Marker belongs in §10.4.2 (cross-section). |
| arbiter-lane.md: §10.5.6 messages | spec_gap (secondary), owner review | no change in §18 | — | The lane's own messages (`arbiter.py:113-125`, `:763-814`) are §10.5.6's; the erratum itself says "the chip writes its own words (§18.8.3)". Marker belongs in §10.5.6 (cross-section). |
| ui-shell.md: §18.8.1/§18.6.3 the chip wasn't in the UI state yet | superseded | no change | §18.8.1, §18.6.3 | `TopBar.useChip()` reads the engine's chip with `connecting`/`offline` (`TopBar.tsx:21-34`); `ChipPopover.tsx:68-141` runs the engine actions; `windowTitle` in `shell/title.ts`. |
| ui-chip.md 2: action routes | spec_gap | applied | §18.8.5 (new route list under the table) | `runAction` (`ChipPopover.tsx:68-141`): `pause`/`cancel_wait` → `pauseQueue`; `resume` → `resumeGpuLane` after `breaker` (confirmed), else `resumeQueue`; `keep_waiting`/`stop_hung` → `decideHost(host, 'keep_waiting' \| 'stop')`, host = lease holder's `host_key` ?? first host with `bound_s` ?? `hosts[0]`; `proceed_unproven` → `decideGuard(guard.apps[0].app, …)`; `open_incident` → reveal `incidents.last_id`; `cancel_run` no call. Bodies from `api/client.ts:241-281` and §6.11. Also changed the `open_incident` row's "§6's open-folder action" to "§6.11's reveal route" (no open-folder route exists). |
| ui-chip.md 3: resume confirmation, spend, last incident, Messages | spec_change, owner review | applied, owner-review marker | §18.8.5 `resume` row and marker; §18.8.6 Last incident and Footer rows | Confirmation "There were recent GPU errors. A test line runs first." (`ChipPopover.tsx:79-86`; GpuStatus `incidents` is only `{open, last_id}`). Last incident read with `GET /api/v1/incidents/{id}` on open, hidden past 86,400 s (`:274-285`); footer Messages opens the top bar's log (`:353-354`). Spend's absence already matches its M2/M4b tag. Code follow-up: the block shows the time and the incident's id, not the engine and kind (IncidentView has `engine_key` and `summary`); see also the "noticed" list. |
| fault-hung-host.md 2: the lane is hung, not paused | spec_change (secondary) | partly: §18's part applied | §18.8.5 `keep_waiting` row | "the paused lane" → "the hung lane (§10.5.6)" (`arbiter.set_host_hung`; `test_fault_hung_host.py:142`, `:166`). The §9.11 test 5 text is §9's (cross-section). |
| ui-chip.md 1: announcements, the first chip | spec_gap | applied | §18.8.7 **Accessibility** | `Announcer.offer` records the first state\|reason key silently (`lib/chip.ts:115-140`); tested in `chip.test.ts:73`. |
| ui-chip.md 4: pulse keyframes | code_followup | code follow-up | §18.8.7 (unchanged) | Behaviour matches (opacity 1 → 0.45 over `--vp-dur-pulse`, off under reduced motion via `index.css:142-149`), but `ChipDot` injects its own `<style>@keyframes vp-chip-pulse` (`ChipPopover.tsx:39-50`). §18.2's Styling rule puts it in `index.css`'s component layer; follow-up: move it there. |
| chip-engine.md 1: fixtures shape | spec_gap | applied | §18.8.8 | `{row, key, preview, chip}`, 26 entries; two per row for 1, 10, 14, 15, 17, 18; preview for 9, 19 and the run wordings of 17/18 (`chip.py:319-367`); no `connecting`/`offline`. |
| chip-engine.md 7: hygiene, example app names | spec_gap | applied | §18.8.8 | "Narrator Pro", "Image Studio" in `chip.py`'s canonical rows; `test_hygiene.py` forbids the sister app's name outside `docs/`. §18.8.2's example (which names it) stays, since it is in `docs/`. |
| ui-settings.md: Paths, About, Weights, lease directory "as §6 reports them" | spec_change | applied | §18.9.3 (new paragraph under the Engines table) | GET /state and EngineView carry none of them, so the rows are absent in M0; the optional fields the drawer reads (`SettingsDrawer.tsx:86`, `:198-213`; `lease_dir` top-level or under `paths`). The drawer is mounted only in the gallery (see ui-shell's code follow-up). |
| ui-settings.md: the Paths "Open" button | spec_change | applied | §18.9.3 **Paths** | Copy only (`SettingsDrawer.tsx:130-146`); no open-folder route besides an incident's reveal (`routes/gpu.py`). |
| ui-settings.md: GPU: Apps you allowed, Forget, Always kept free, Error breaker | spec_change, owner review | applied, owner-review marker | §18.9.3 Advanced › GPU table and marker | Decisions equal to `proceed_unproven` (`:208`), Forget → `decideGuard(app, 'wait')` (`:195-197`), fixed rows (`:261-262`). Cites §6.7 for the setting and, since the §10 fold now says "the setting keeps no instant" (`spec-work/10.md:1338-1343`), §10.8.6 for the missing date (added on resuming; the first run had cited only §6.7 while §10.8.6 still named `gpu.proceed_while_loaded` with an instant). |
| ui-settings.md: role "Checker (NQ)" | spec_gap | applied | §18.9.3 Engines, Name and role | `roleText` (`SettingsDrawer.tsx:38-42`). Added that §6.8 lists only engines with a `tts` model (`envs.py:187-191`), so the checker never gets a row and M0's one row reads "Narration". |
| ui-settings.md: the engine should report paths, schema, weights | code_followup (secondary) | code follow-up | — | Spec stays (§18.9.3's rows are the M1 contract once §6 carries the fields); `views.py`/`routes/state.py` send none (followups-open.md:89). |
| ui-settings.md: General `reduce_motion` | code_followup | code follow-up | §18.9.3 **General** (unchanged) | Spec stays. `settings.py:113-131` has no `reduce_motion`, so the drawer falls back to the local `useUi.reduceMotion` (`SettingsDrawer.tsx:186-194`). Follow-up: register `reduce_motion` (bool, default false), which §6.7's "other sections may add keys" allows. |
| ui-settings.md: About "Third-party notices" | code_followup | code follow-up | §18.9.3 **About** (unchanged) | `THIRD_PARTY_NOTICES.md` now exists (tools/make_notices.py), but the drawer has no row and nothing bundles it. Follow-up: the Modal with the bundled text. |
| ui-settings.md: `idle_unload_s` and "Closing the window" | already_in_spec | no change | §18.9.2, §18.9.3 | Read-only "Idle engines unload after" (`:209`); General shows only Reduce motion in M0, as §18.9.2 tags. |
| ui-shell.md: §18.6.1 the Settings drawer opens with a placeholder | code_followup, owner review | code follow-up (owner review flagged) | §18.1, §18.9 (unchanged) | Spec stays. `App.tsx:75-77` mounts kit `Drawer` with "Settings arrive with the Settings drawer unit."; `shell/SettingsDrawer.tsx` is mounted only in the gallery (followups-open.md:80). Until it is mounted, the app also never calls `applyMotion` from the stored setting. |
| ui-keyboard.md 3: keys match on `key`; Shift is never checked | spec_gap | applied | §18.10.1 rule 4 | `resolveKey` lower-cases a one-character `key` and has no `shiftKey` test (`lib/keyboard.ts:76-92`); `?` is in `KEY_MAP` (`:40`). |
| ui-keyboard.md 4: Meta counts as Ctrl for chords | spec_gap | applied | §18.10.1 rule 4 | `ctrl = ctrlKey \|\| metaKey`; a binding matches only when `Boolean(b.ctrl) === ctrl`; Alt never matches (`keyboard.ts:80-85`). A single-key shortcut therefore still never fires with Meta held. |
| ui-keyboard.md 1: Review key map guessed; Lab has none | code_followup | code follow-up | §18.10.3 (unchanged) | Spec stays: "as PLAN §4.3 lists them" is right (PLAN.md:225-234). `KEY_MAP`'s M1c entries (`keyboard.ts:41-51`) contradict PLAN for J/K (flags, not takes), X (mark an issue at the playhead, not reject), C (circle, not comment), A (A/B, not audition) and P (pickup, not play). Follow-up for M1c: rename them to PLAN's actions. No Lab bindings, as §18.10.3 leaves them to M4a. |
| ui-keyboard.md 2: rule 6 uses `dialog:modal` | already_in_spec | no change | §18.10.1 rule 6 | `installShortcuts` tests `document.querySelector('dialog:modal')` (`keyboard.ts:121`). |
| ui-gallery-shell.md: §18.11.1 "no API call" versus real components | spec_change | applied | §18.11.1 first bullet | `installFixtureApi` and `seedStores` (`Gallery.tsx:626-661`); `fixtureApi` with the 503 fallback (`fixtures.ts:299-315`); fonts and icons use the real `fetch`. The fold said "sections 15-20"; as built the shell sections are 14-17, 19 and 20 (18 is the kit's tally). |
| ui-gallery-shell.md: section 16, five popovers, one gpu store | spec_gap | applied | §18.11.2 row 16 | `POPOVER_KEYS` and `GALLERY_NOW` (`fixtures.ts:103`, `:116`); `ChipPopover now={GALLERY_NOW}` over one `STATE_VIEW` (`Gallery.tsx:775-791`). |
| ui-gallery-shell.md: section 20, Booth | spec_gap | applied | §18.11.2 row 20 | `<BoothPreview />` in a frame (`Gallery.tsx:853-864`), nine `BOOTH_ROWS`, work items seeded with `upsertWorkItem` (`:646-648`). "The Details popover" kept: it opens from each take's Details button (see the "noticed" list on laid-out overlays). |
| ui-gallery-shell.md: section 17, "Advanced open" | already_in_spec | no change | §18.11.2 row 17 | The gallery clicks the disclosure after mount inside a transformed frame (`Gallery.tsx:664-667`, `:797-810`); the result is what row 17 says. |
| ui-gallery-shell.md: section 14, toasts | already_in_spec | no change | §18.11.2 row 14 | `seedStores` writes `toasts` and `log` straight into the store (`Gallery.tsx:649-657`), so they stay. |
| ui-gallery-shell.md: known side effects | code_followup | code follow-up | — | Mounting `BoothPreview` installs the global Space/Ctrl+Enter/J/K shortcuts on the gallery (`BoothPreview.tsx:228`), so Space tries to play a fixture take whose audio route isn't a fixture (it gets the 503); SessionScreen and the drawer bring several headings. No rule broken (no request leaves the page). `FIXTURE_PATHS` fixed (`fixtures.ts:71`). |
| ui-shooter.md 2: the manifest's `pending` list | spec_gap | applied | §18.11.3 steps 4 and 7; exit-code sentence | `appStep` records an absent control as pending (`shoot.ts:334-353`), `pending` beside `missing` in the manifest (`:499-518`); exit is `missing.length === 0 ? 0 : 1` (`:563`). |
| ui-shooter.md 3: `unreachable` with the mock stopped; `booting` | spec_change | applied | §18.11.3 step 5 | `Fetch.enable` on `*/api/v1/session*` for `booting`, continued after the shot; `*/api/v1/*` held, mock stopped, held and later requests failed `ConnectionRefused` for `unreachable` (`shoot.ts:382-454`). |
| ui-mock.md 2: the mock's expiry route | spec_gap | applied | §18.11.3 step 5 | `POST /api/__mock/expire` clears the sessions, ends the open streams only under `--auth`, answers 200 `{ok, expired, sessions}` (`ui/mock/server.ts:393-398`); `shoot.ts` calls it for `expired`. |
| ui-mock.md 3: `--auth` sign-in, any nonce, cookie `vp_mock_session` | spec_gap (secondary) | partly: §18's part applied | §18.11.3 step 5 | Named the shooter's `#k=demo-nonce` and that the mock accepts any non-empty nonce (`server.ts:399-405`). The cookie name and the 401 for an empty nonce belong in §9.13's mock row (cross-section). |
| ui-mock.md 1: §9.13 the mock's routes | spec_gap (secondary) | no change in §18 | — | §18.11.3 step 2 already says "§9's UI mock on 8696" and `VP_MOCK_READY`; the route list is §9.13's (cross-section). |
| ui-api-state.md 1: OpenAPI vs §6.16, response typing | spec_gap (secondary) | partly: §18's part applied | §18.12 (new `client.test.ts` row) | `client.test.ts:153-156` loads `docs/api/openapi-v1.json`, `:244` asserts each call's method and path; `pick()` reads wrapper keys (`client.ts:180-282`). The §6.1 Documentation sentence is §6's (cross-section). |
| ui-shooter.md 1: `data-gallery-ready` never set | superseded | no change | §18.11.1, §18.11.3 step 3 | The gallery sets it after the font faces load and one animation frame (`Gallery.tsx:879-888`); `shoot.ts:311-313` keeps a section-count fallback. Steps stand. |
| ui-shooter.md 2: the Booth selectors to confirm | code_followup | code follow-up | §18.11.3 step 4 (unchanged) | The Booth is mounted, so `line-performed` now runs, but it waits for `[data-take-card], [data-take-row]` (`shoot.ts:369`), which nothing in `ui/` renders (rows carry `data-take-id`, `BoothPreview.tsx:136`): the step times out and is recorded missing. Follow-up: wait for `[data-take-id]:not([data-take-id=""])`. |
| ui-shooter.md 4: icon sizes | code_followup | code follow-up | §18.11.3 step 6 (unchanged) | Spec stays ("a missing file is recorded … never skipped silently"). `addIconsAndSplash` copies whatever `voxpop-<n>.png` exist and records `icons` missing only when there are none (`shoot.ts:456-463`); only `voxpop-256.png` exists. Follow-up: record each absent §4.13 frame size, and run `make_icon.py --frames` before shooting. |
| ui-shooter.md 5: the Chrome profile path | already_in_spec | no change | §18.11.3 steps 2 and 8 | `join(OUT, 'chrome-profile')`, removed in the clean-up (`shoot.ts:522`, `:538-555`). |
| ui-mock.md 5: `shoot.ts` auth mock on 8697 | superseded | no change | §18.11.3 step 5 | Fixed by ui-shooter: `MOCK_PORT = 8696` (`shoot.ts:24`) and the session part restarts the one mock with `--auth` on it (`:387-391`). |
| skel-ui-e2e-mock.md 4: `shoot.ts` auth mock on 8697 | superseded | no change | §18.11.3 step 5; §18.13 item 5 | Same fix as above; no 8697 left in `ui/mock`. |
| skel-ui-e2e-mock.md 6: `shoot.ts` spawns `mock/server.ts`, not copied | superseded (secondary) | no change | §18.11.3 step 2 | `ui/mock/server.ts` exists (unit ui-mock) and prints `VP_MOCK_READY` (`server.ts:759`); `package.json` has `mock` and `shots`. |
| e2e-harness.md: `Rooms`, not `Screens`; no "Live link" element | already_in_spec (secondary) | no change | §18.6.1 | The tablist is labelled "Rooms" (`TopBar.tsx:50`), as §18.6.1 says; how the suite waits is §9's harness detail. |
| skel-ui-state.md: §18.2/§18.6.4-5 no kit yet; plain markup with `vp-` classes | superseded | no change | §18.2, §18.6.4, §18.6.5 | The kit exists; `SessionScreen.tsx` and `Toasts.tsx` use kit Button/Spinner/Icon with the 48 px logo and the sunken well. Leftover (code follow-up): `shell/LoadFailed.tsx:18` and `shell/MessageLog.tsx:26` still carry class `vp-btn`, which `index.css` doesn't define (LoadFailed shows only in the gallery). |
| ui-shell.md: §18.6.1 only the Booth tab | already_in_spec | no change | §18.6.1 | `ROOM_TABS` has the Booth only (`TopBar.tsx:16`), its tabpanel holding `BoothPreview` (`App.tsx:62-74`). |
| ui-shell.md: §18.6.5 the message log popover; unused `logOpen`; `vp-*` never defined | already_in_spec | no change | §18.6.5, §18.2 | `MessageLog.tsx` is the popover on the Messages button, as decided. §18.2's `vp-` rule is about the kit's component classes, which `index.css` defines (`.vp-dialog`, `.vp-popover`, `.vp-drawer`, …). Leftovers (code follow-up): `useUi.logOpen` unused (`state/ui.ts:17`, `:43`, `:46`); the `vp-btn` class above. |
| skel-ui-state.md: `ui.ts`, reduce motion isn't applied at start-up | code_followup | code follow-up | §18.3.4 rule 4 (unchanged) | Spec stays. Only the unmounted `SettingsDrawer` calls `applyMotion` (`SettingsDrawer.tsx:186-192`); nothing mirrors the OS `prefers-reduced-motion` onto `<html data-motion>` (no `matchMedia` outside `lib/motion.ts`, no `prefers-reduced-motion` rule in `index.css`), and `applyMotion` removes the attribute instead of setting `"full"` (`state/ui.ts:27-33`). So under Windows' "Animation effects" off alone, nothing is reduced. (`ui.ts` now also holds `room`, which supersedes its "no tabs" comment.) |
| ui-tokens.md: §18.3.4 rule 4, `data-motion` on `<html>` | code_followup | code follow-up | §18.3.4 rule 4 (unchanged) | Same follow-up as above: mirror `useReducedMotion()` (OS or setting) onto `<html data-motion="reduce" \| "full">` from the app shell, as LyreBird's `App.tsx:24-30` did. §18.12's e2e "`data-motion` follows emulated media and `reduce_motion`" can't pass until then. |
| ui-tokens.md: §18.3.4 rule 5, `scroll-behavior` | already_in_spec | no change | §18.3.4 rule 5 | `index.css:142-148`, with `!important`. |
| ui-tokens.md: contrast pairs recomputed | already_in_spec | no change | §18.3.1 | `ui/tests/tokens.test.ts` uses the table's thresholds (4.5; 3.0). |
| e2e-slice-status.md 2: chip rows not yet fed | code_followup, owner review | code follow-up (owner review flagged) | §18.8.1, §18.8.3 (unchanged) | Spec stays. `chip_view` (`routes/state.py:45-78`) feeds only device memory, stopping, a section in flight, the owner's or `restart` pause, lines waiting, the lease holder (while the lane waits) and rendering, so the chip can show only rows 1, 10, 11, 12, 17 and 20; `wedged`, `hung`, `incident`, `breaker`, `checker_down`, `sleep`, `after_sleep`, `foreign`, `memory`, `loading`, `unloading` and `checking` (`chip.py:122-162`) are never set, and a queue paused for `restart_recovery` or `<check>_failed` doesn't show row 11. Follow-up: feed every M0 row of §18.8.3 from the arbiter, pool, incident procedure, admission and NQ worker. |
| routes-admin.md: tooltip from memory-only `ChipInputs` | code_followup (secondary), owner review | code follow-up (owner review flagged) | — | Same gap as above for the tray tooltip (`routes/admin.py:146-156`); the §6.6 row is §6's (the §6/§7 ledger records it). |
| skel-launcher.md 1: `make_icon.py` frame list | superseded (secondary) | no change | §18.5.2 | `FRAME_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)` (`setup/make_icon.py:31`), as §4.13 says. |
| skel-launcher.md 3: splash tagline and assembly description | superseded | no change | §18.5.4 | The tagline is "Voice studio" (`VoxPop.cs:3478`), as §18.5.4's table says; the assembly description is §2.3's rename. |
| icon-mark.md: §18.5.3 "both entries" | superseded | no change | §18.5.3 | `ui/index.html:8` and `ui/gallery.html:8` both link `/voxpop-small.svg`. |
| icon-mark.md: `.gitattributes` | code_followup | code follow-up | — | `.gitattributes` still has no `*.svg` rule (only `* text=auto`). Follow-up: add `*.svg text eol=lf` (the `--check` CRLF tolerance stays harmless). |
| icon-mark.md: stdout with `--frames` | code_followup | code follow-up | §18.5.2 (unchanged) | Spec stays ("one stdout line per file"). With `--frames`, `voxpop-256.png` is written and reported twice (`make_icon.py:428`, `:429-431`). Follow-up: skip the 256 frame in the `--frames` loop or report it once. |
| skel-ui-lib.md: the `api` object | superseded | no change | §18.2 | Screen units added their routes to `api` (`api/client.ts:180-290`). |
| skel-ui-lib.md: keyboard, motion, useAction, notify injection points | superseded | no change | §18.2, §18.6.5 | Wired: `installShortcuts` (`App.tsx:44`, `BoothPreview.tsx:228`), `setActionErrorReporter` (`state/toasts.ts:76`), `setReduceMotionSetting` (`state/ui.ts:28`). `notifyDesktop` unused, which §18.6.5 allows (Chrome notifications in M1b). |
| skel-ui-lib.md: `format.ts` copied whole | already_in_spec | no change | §18.2 | `randomSeed`/`MAX_SEED` kept, unused (`lib/format.ts:117-123`). |
| skel-ui-build.md: mock, shots and e2e scripts without their folders | superseded | no change | §18.2 | `ui/mock/` and `ui/e2e/` exist; `tsconfig.e2e.json` still includes `tests/setup.ts`, a harmless leftover. |
| skel-ui-build.md: `index.css` as a minimal stub | superseded | no change | §18.3 | `index.css` now holds the §18.3 tokens, fonts and motion; hex only in CSS. |
| ui-gallery.md: §18.11.1 `chip-fixtures.json` | superseded | no change | §18.11.1, §18.8.8 | The file exists (chip-engine, ui-gallery-shell). |
| ui-gallery.md: §18.11.2 section 04, demo keyframes | code_followup | code follow-up | §18.11.2 row 04 (unchanged) | `Gallery.tsx:48-53` still defines `g-enter`, `g-dot` (its own `g-pulse`, 1 → 0.3 → 1) and `g-slide`; the real dot is `ChipDot` (`vp-chip-pulse`, 1 → 0.45). Follow-up: show the chip's dot in section 04 (and its keyframes in `index.css`, ui-chip 4). |
| ui-gallery.md: §18.11.2 section 05, "on white" | already_in_spec | no change | §18.11.2 row 05, §18.12 | CSS keyword `white` (`Gallery.tsx:343`), since §18.12 forbids hex in `.tsx`. |
| ui-gallery.md: §18.11.2 section 12, the spend Meter | code_followup | code follow-up | §18.7.1 `Meter`, §18.8.6 Spend (unchanged) | `Meter` has no unit prop and always writes GB in its `aria-label` (`kit/Meter.tsx:24-32`). Also found: `SpendMeter` (`Gallery.tsx:585-592`) fills teal under 85%, amber from 85% and fail at 100%, against §18.8.6 (`ink-2`, `amber` from 80%, `fail` at 100%) and §18.3.1 rule 2 (teal means playback only). Follow-up when spend is wired (M2): a format prop on Meter, and §18.8.6's fills. |
| ui-gallery.md: §18.11.1 `data-demo-state` | already_in_spec | no change | §18.11.1 | On the button element (`Gallery.tsx:388-390`, `:421-423`), the pressed demo with `aria-pressed`. |

## Cross-section (not changed here)

| Item | Section | Note |
|---|---|---|
| host-pool.md: hung hosts, the notice | §10.4.2 | Step 4's wording ("a process that has never been sent a GPU command"), the notice `host_hung` with alert key `host_hung:<host key>:<YYYYMMDD-HHMMSSZ>` and the actions `keep_waiting`/`stop_hung`; owner-review marker there. |
| fault-hung-host.md 2: the lane is hung, not paused | §9.11 test 5 | "the GPU lane's state is `hung` (§10.5.6), and a `host_hung` notice is published (§7.3's payload …)". §18.8.5's part done. |
| admission.md: the notice and the messages | §10.7.3 | One `memory_short` notice (level `info`) per episode, its text the decision's detail; the lane message updated at each re-check; owner review. §18.8.3's part done (with its marker). |
| arbiter-lane.md: lane messages | §10.5.6 | `lane.message` per `pause_reason`, `waiting_lease`, `hung` and `wedged`; owner review. §10.8.6 now names `gpu_guard_decisions` (no instant kept), as §6.7 and the code do, so §18.9.3 cites both; the incident card's `proceed_while_loaded: {app: instant}` (`spec-work/10.md:1658`) is §10's to check. |
| launcher-look.md 4: the hung and backstop dialogs | §4.11 | The table row for the two-button `ChoiceForm` drawn with `Tokens`. §18.3.5's part done. |
| e2e-slice-status.md 1c: fake mode lists one preset | §9.3.1 | The sentence on the fake `default` preset ("Built-in voice"); §6.8 already has it. §18.6.6's part done. |
| e2e-slice-status.md 8: the status suite | §9.9.2 | The `status.e2e.ts` row: the chip names the holder while a performed line waits, the popover its pid. §18.8.3 and §18.12 parts done. |
| ui-mock.md 1: the mock's routes | §9.13 | A row for `ui/mock/server.ts` (routes, `VP_MOCK_READY`, `#fail` → `fake_fault`). |
| ui-mock.md 3: `--auth` sign-in | §9.13 | The cookie `vp_mock_session`, any non-empty nonce, 401 `unauthorized` for an empty one. §18.11.3's part done. |
| ui-api-state.md 1: response typing | §6.1 | The Documentation bullet: replies typed as open objects; view types written by hand in `ui/src/api/types.ts`; `client.test.ts` checks method and path. §18.12's row done. |
| e2e-slice-status.md 1d: a take's voice is null | §12.5.2 | Code follow-up already in the §12 ledger (record the preset as `provider_voice_id`). |
| routes-admin.md: the tooltip | §6.6 | Code follow-up already in the §6/§7 ledger. |

## Code follow-ups (the spec stays)

1. Mount `SettingsDrawer` in `App.tsx` instead of the placeholder drawer (ui-shell; owner review).
2. Feed every M0 row of §18.8.3 in `chip_view` and the admin tooltip: wedged, hung, incident,
   breaker, checker, sleep, after sleep, foreign app, memory, loading, unloading, checking, and row
   11 for `restart_recovery` and `<check>_failed` (e2e-slice-status 2, routes-admin; owner review).
   Row 14 should then carry admission's message and detail (`chip.py:285-291` has only the start
   sentence and rounds the shortfall half up).
3. Mirror reduced motion onto `<html data-motion="reduce" | "full">` from both the OS preference and
   the setting, from the app shell at start-up (skel-ui-state, ui-tokens), and register the
   `reduce_motion` setting in `settings.py` (ui-settings).
4. The engine should report paths, `schema_version`, weights and the lease directory (ui-settings);
   add the Third-party notices Modal with the bundled text (ui-settings).
5. The Booth's state words: map §12.6.2's states (`dispatched`, `quarantined`) and fix the gallery's
   fixture work items (`running`, `checking`) to match (ui-booth).
6. The shooter: wait for `[data-take-id]:not([data-take-id=""])` after Perform (ui-shooter 2);
   record each absent icon frame size as missing and run `make_icon.py --frames` first (ui-shooter 4).
7. `ui/tests/chip.test.ts` should run every kind in `format_vectors.json`, not only `about`, `eta`
   and `for`; the UI's `gb()` (`lib/chip.ts`, `toFixed`) and `{app}` labels (no 24-character cut)
   should then match the engine (chip-engine 2, found while folding).
8. Review keys for M1c: rename the `KEY_MAP` review actions to PLAN §4.3's (ui-keyboard 1).
9. Kit tidy-ups: Button imports Progress's `Spinner` (kit-buttons-fields 2); Slider's reset uses the
   `reset` icon (kit-choices-overlays); `vp-chip-pulse` moves into `index.css`'s component layer
   (ui-chip 4); drop the undefined `vp-btn` class and the unused `useUi.logOpen` (skel-ui-state,
   ui-shell).
10. The gallery: section 04 shows the chip's real dot (ui-gallery); the spend Meter needs a format
    prop and §18.8.6's fills, never teal (ui-gallery); BoothPreview's global shortcuts on the gallery
    page (ui-gallery-shell).
11. `make_icon.py --frames` reports `voxpop-256.png` twice (icon-mark); add `*.svg text eol=lf` to
    `.gitattributes` (icon-mark).
12. Last incident in the chip popover shows the time and the incident's id, not the engine and kind
    (ui-chip 3, found while folding).

## Noticed while checking (not in the item list; the spec is unchanged)

Each is a place where the code falls short of §18 as written, found while reading the code for the
items above. None was folded; each is a candidate code follow-up.

- §18.4 **Tests** and §18.12's e2e row: the e2e suites (`ui/e2e/slice.e2e.ts`, `status.e2e.ts`,
  `auth.e2e.ts`) check the slice, the lease chip and the incident toast only. Nothing checks the four
  font faces, Esc and focus return, that typing never triggers Space or J/K, `data-motion`, one
  primary button per screen, or the `host_hung` and `gpu_wedged` chips (which can't show until
  follow-up 2).
- §18.8.8: "The gallery and §9's UI mock both read this file", but `ui/mock/server.ts` sends no
  `chip` at all, so the app under the mock always shows "Ready".
- §18.11.1: "Overlays (sections 13, 16 and 20) are shown as their panels laid out in the page …
  each with a button that opens the real overlay". As built, section 13 has only the buttons,
  section 16 only the laid-out panels, and section 20's Details opens from its button, so the
  sign-off pack shows no Modal, ConfirmDialog, popover menu or Details panel.
- §18.11.3 step 6: the shooter runs `VoxPop.exe --render-splash <out>\splash` (`shoot.ts:470-473`),
  so the splash PNGs land in a `splash\` folder, not in `<out>` itself.
- §18.8.5 `stop_hung`: the confirmation's title is "Stop {host_key}?" (`ChipPopover.tsx:119`), not
  the engine's display name.
- §18.8.6 Footer and §18.9.1: there is no `openSettings(section)`; "GPU settings" calls
  `setSettingsOpen(true)` (`ChipPopover.tsx:349`), so the drawer opens at the top with Advanced
  closed.
- §18.9.2: the drawer already shows the "Not yet piloted" badge (tagged M1) for an engine whose
  `pilot` is `not_yet_piloted` (`SettingsDrawer.tsx:95`); M0's `chatterbox` is `baseline`, so it never
  shows in practice.
- §18.9.3 Health: the drawer reads "Checking…" while a check runs (`SettingsDrawer.tsx:25`), which
  the Health row doesn't list; "The checker runs on" says "The GPU (fp16)" without "set by the probe
  on {date}" (`:258`).

## Check (independent, 2026-12-23)

A second editor re-derived each applied and partly applied row from its erratum and the code, read
the new text in `spec-work/18.md`, judged every code follow-up, and read the whole section for
contradictions. Only `spec-work/18.md` and this section were edited; no row above was changed.

**Method.** For the 49 applied and partly applied rows: the erratum, the cited code (UI, engine,
launcher, `setup/make_icon.py`, `ui/mock/`), then the folded text. For the 21 code follow-ups: does
the code really fall short, and is the spec the right contract. The 37 no-change rows were
spot-checked against the code they cite (all hold). Afterwards: every table in 18.md has its
header's column count; 15 "*Decided here:*" markers, the 4 owner-review markers and every M1+ tag
are still there.

### Verified (held as folded)

41 of the 49 rows hold as written: title.ts' functions; the six reset namespaces
(`index.css:23-83`); `Tokens` (`VoxPop.cs:3331-3350`, 12 fields) and `test_palette.py`'s three
checks; the `ChoiceForm` look (`VoxPop.cs:3806-3860`); the font versions (`fonts.lock.json`); the
tile band, mesh, gradient sampling, `--check` CRLF and amber rule (`make_icon.py:79`, `:118-124`,
`:139-141`, `:189-198`, `:226-231`, `:414-422`); the splash's 128 px frame drawn into the 96 × s box
(`VoxPop.cs:3412-3441`, `:3474`); the Engine and Voice selects, the fake preset, take numbering and
the play label (`BoothPreview.tsx:63-94`, `:149`, `:180-181`, `:218`); TextArea, Modal, Popover,
the two badges, ProgressBar and Timecode; `compose(ChipInputs)` and the `chip` field and event
(`wiring.py:549-560`; 06.md:209, 07.md:75); `gpu_text` and the unit-included `{gb}`; admission's
four sentences, row 14's text and the rounding up (`admission.py:305-308`, `:457-477`); row 12's
"while VoxPop's work waits" (`routes/state.py:56-68`); the vector kinds (`FORMATTERS`,
`chip.py:99-107`); every action route (`ChipPopover.tsx:68-141`, `api/client.ts:241-283`) and the
`breaker` confirmation; the hung lane; the Last incident read on each opening (the popover body
mounts only while open, `StatusChip.tsx:64`) and its 24 h limit; the footer's Messages; the
fixtures' shape (26 entries, previews 9, 17-run, 18-run, 19); the invented app names; the drawer's
optional fields, its missing Open button, its derived role and its fixed GPU rows (§10.12:
3,072 MiB and 4,096 MiB; B1 3 in 10 min); rule 4's key matching (`keyboard.ts:76-92`); the
gallery's fixture API, its shell sections (14-17, 19, 20) and sections 16 and 20; and the shooter's
pending list, `booting` and `unreachable` handling, the expiry route and `#k=demo-nonce`
(`shoot.ts:334-353`, `:382-454`, `:499-518`, `:563`; `server.ts:393-405`).

### Corrected in 18.md

1. **§18.6.6 Line (ui-booth, "a Select of the voices").** The fold made the limit "the `max_chars`
   of the chosen engine's default model, else 350 (the parity engine's per-call limit)". As built,
   EngineView's `max_chars` is the host's hard limit, 1,000 for Chatterbox (`registry.py:311`,
   `envs.py:227`; §6.8 says so at 06.md:274), while the engine holds a line to the safe call length,
   350 (`scheduler.py:761`, `registry.py:417`; §6.9, §15.8). So the folded text made a counter of
   `{n} / 1000` the contract, and its "350 (the parity engine's per-call limit)" contradicted §6.8.
   The UI's own mock and gallery give `chatterbox-en` a `max_chars` of 350 (`ui/mock/data.ts:51`,
   `gallery/fixtures.ts:125`), so 350 was what the unit meant. The code is wrong: the spec keeps the
   safe call length (350) as the limit, and the as-built gap is stated inline as a code follow-up.
   §6.8 reports no safe call length, so it needs a decision there (cross-section).
2. **§18.6.6 Status (ui-booth, §12 state words; the code follow-up stands).** The row named no
   §12.6.2 state per word, so the follow-up wasn't testable, and the follow-up's "Checking for a
   check item" can't work: the Booth's rows hold only `generate` items (`BoothPreview.tsx:79`). The
   row now maps §12.6.2's states (`queued`/`waiting` "Waiting", `dispatched` "Performing",
   `cancelled`, `failed`/`quarantined` "Failed: {reason}", `done` nothing) and takes "Checking" from
   the take's `nq.check_state` `queued` or `running` (§6.16, 06.md:594), with the as-built gap inline
   (a `dispatched` item reads "dispatched" and has no Cancel button, `BoothPreview.tsx:36-51`,
   `:130`). §18.11.2 row 20 now says the gallery's `checking` and `running` work items aren't
   §12.6.2 states (`gallery/fixtures.ts:280-290`); its checking take already has `nq.check_state`
   `running` (`:273`).
3. **§18.8.2 `since_at` (chip-engine 3).** The folded fallback ("the snapshot's own time",
   `chip.py:184`) isn't what M0 does: `chip_view` never passes `now_at` (`routes/state.py:72-77`), so
   the fallback is `ChipInputs`' default, the fixtures' `2026-12-08T18:15:00.000Z` (`chip.py:19`,
   `:123`), and the popover's headline counts "for {for}" from that day. Row 12's `since_at` is the
   holder's `since` (`routes/state.py:58`, `:68`), so the Needs you block's "VoxPop has waited" equals
   "held for" (`ChipPopover.tsx:172-174`). The contract stays; both gaps are stated inline as code
   follow-ups.
4. **§18.8.7 announcements (ui-chip 1).** The baseline is the first chip the button shows, which is
   normally the UI's `connecting` chip: the session turns ready before the stream starts
   (`state/bootstrap.ts:90-91`) and the link starts `connecting` (`state/live.ts:29`). So the
   engine's first chip is announced when the link opens. The parenthesis now says so.
5. **§18.9.3 "Apps you allowed" (ui-settings GPU).** "{app}" is §18.8.3's display-name placeholder,
   but the drawer prints the stored key (`SettingsDrawer.tsx:268-270`); now "{key}", saying so.
6. **§18.7.1 `Meter` (kit-status).** Named the default tone (`ink-3`, `Meter.tsx:38`) and that
   §18.8.6's budget fill `ink-2` isn't among the tones, which the row's "budgets: §18.8.6" otherwise
   contradicted.
7. **§18.4 Tests (ui-fonts).** `fonts.test.ts:73-79` → `:74-80`.
8. **§18.2 Testable logic (ui-shell).** Dropped "beside its components": `lib/chip.ts` and
   `lib/keyboard.ts` aren't.

### The code follow-ups

All 21 calls hold: in each the code falls short of a rule §18 already states, and the spec is the
right contract. Refinements:

- **Follow-up 5 (Booth states)** is now the mapping in correction 2, not "Checking for a check item".
- **Follow-up 3 (reduced motion)** must cover the gallery entry too. `gallery/main.tsx:9` sets
  `data-motion` only for `?motion=reduce`, and nothing reads the media query, so the shooter's
  `reduced` pass, which only emulates `prefers-reduced-motion` (`shoot.ts:284-286`), shoots full
  motion. Its animations also run unpaused, since `shoot.ts:315-317` pauses only in `full`. Until
  this is fixed, the sign-off pack's reduced shots aren't reduced.
- **Follow-up 10 (spend Meter)**: Meter also needs an `ink-2` tone (correction 6).

New code follow-ups found while checking (no erratum):

- A. **The Booth's limit**: count against the safe call length the engine enforces, once §6.8
  reports one (correction 1). `ui/mock/data.ts:51` and the gallery should then match the engine.
- B. **`since_at`**: `chip_view` should pass the snapshot's time as `now_at`, and row 12 should start
  when VoxPop began to wait (the lane's `since`, §10.5.6) (correction 3).
- C. **Row 12's `{app}`** is the holder note's raw `app` value (`routes/state.py:66`, `views.py:401`),
  not §10.8.5's label, which the lane's own message uses (`arbiter.holder_label`,
  `arbiter.py:793-808`). So the chip can read a key where the lane reads a name.
- D. **When row 13 is fed** (follow-up 2): for the `unknown` app the chip would offer
  `proceed_unproven` for `guard.apps[0]`. §10.8.6 lets `unknown` be proceeded only once ("Proceed
  once (unproven)"), and no route reaches that (06.md:420), so row 13's actions for `unknown` need a
  decision.
- E. **When row 14 is fed**: admission also waits when memory can't be read (`waiting_memory`,
  §10.5.6, 10.md:827; "Can't read WSL memory: <reason>", 10.md:971). Row 14 has no wording for that.

### Cross-section status

The folder's items for §10.4.2, §10.7.3, §10.5.6, §4.11, §9.11 test 5, §9.3.1, §9.9.2 and §6.1 are
already in the other section files (10.md:454-460, :1022, :859-864; 04.md:640; 09.md:878, :91-93,
:783; 06.md:28-31), so they need nothing more. Still open:

- **§9.13**: no row for `ui/mock/server.ts` (ui-mock 1 and 3). 09.md lists only `npm run mock`, yet
  §18.11.3 steps 2 and 5 cite §9.13 for `VP_MOCK_READY` and the any-nonce `--auth` sign-in.
- **§6.8** (new): EngineView reports only `max_chars`. The Booth's limit (correction 1) needs the safe
  call length reported, or a decision that M0's UI uses 350.

### Left open

- §18.12 has no row for `ui/tests/stores.test.ts` (the toast, session, server, ui, live and booth
  stores) or `ui/tests/storage.test.ts` (`lib/storage.ts`: the `voxpop.` prefix and no legacy
  migration), though both are in the UI suite. Neither was in this step's items, so I didn't add
  them.
- A nit: when the guard has no figure, the `proceed_unproven` confirmation reads "{app} keeps some on
  the GPU" (`ChipPopover.tsx:103`).
