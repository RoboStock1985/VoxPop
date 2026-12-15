# Errata: e2e-slice-status

- **§9.9.2 / §9.10 vs reality: the page was not assembled.** `App.tsx` did not mount `BoothPreview`, `TopBar` still had the
  placeholder chip, the engine's `/state` and event stream carried no `chip`, and the fake `chatterbox` engine listed no
  preset (so the Booth said "No voices yet"). The e2e cannot pass without these, so I made the minimum edits in files
  owned by other units (done units; no SPEC change): `ui/src/App.tsx` (mount Booth), `ui/src/shell/TopBar.tsx`
  (use `StatusChip` and `effectiveChip` from ui-chip), `ui/src/state/server.ts`, `ui/src/state/live.ts`,
  `ui/src/api/types.ts`, `ui/src/api/client.ts` (a `chip` field and `chip` event), `engine/voxpop_engine/routes/state.py`
  (`chip_view`, `chip` in `StateView`), `engine/voxpop_engine/wiring.py` (publishes `chip` when state, reason, text,
  detail, actions or gpu_text change), `engine/voxpop_engine/envs.py` (fake mode lists one preset, `default`, "Built-in voice"; §18.6.6
  says "in fake mode §9 provides at least one"), and `ui/src/screens/booth/BoothPreview.tsx` (Details crashed the page:
  the engine sends `voice: null` on a take).
- **Chip rows wired.** `chip_view` fills only the rows the engine can see today: stopping, paused (user, restart), lease wait
  (lane `waiting_lease` plus the lease holder), rendering, idle. Hung host, incident, breaker, checker, sleep, memory, foreign
  app, loading and mastering rows are composed by `chip.py` but not fed yet. In the incident test the chip stays "Ready"
  while the breaker has paused the lane.
- **§9.10 step 3, device.** `cuda` (not `fake`), as slice-t0 decided.
- **§9.10 step 2, state words.** Work item states are `queued`, `dispatched`, `done` for the generate item (not "running");
  the NQ check is its own `kind` item on the same segment, so the e2e filters on `kind === 'generate'`.
- **§9.10 step 4, audio key vs sidecar.** Not checked in e2e (the sidecar is on the engine's disk; T0 covers the decode).
  The e2e checks the FLAC STREAMINFO rate and length against the take's `sample_rate` and `duration_s`.
- **§9.10 step 6.** The NQ check count is read from the take's `nq` object (`check_id`, `judge_id`, `verdict`), not the SQLite table.
- **§9.10 step 9, lease probe.** The harness removes the engine's directories inside `stop()`, so a post-exit probe is
  impossible. The e2e probes `LOCK_EX|LOCK_NB` while the engine is idle, before `stop()`. Exit 0, `stdin_eof` and no leftovers are
  asserted after `stop()`.
- **§9.9.2 status suite.** The chip names the holder only while a line waits (row 12 is "Waiting for the GPU"), so the test performs a
  line while `lease_holder` holds the lease. The pid is in the popover ("otherapp, pid N"), not the chip's text.
- **Untracked-files check.** `untrackedInRepo()` also sees source files other units add while a run is going, so the suites
  fail only on new data files (not .ts, .py, .json, .sh, .md, .tsbuildinfo).
- **Accessible names.** The chip's aria-label contains "lines", so `getByLabel('Line')` is ambiguous; the suites use `getByRole('textbox', { name: 'Line' })`.
