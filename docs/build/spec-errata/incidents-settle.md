# Errata: incidents-settle (SPEC §10.9.5, §10.9.6, §10.9.8, §10.9.9)

Decisions made while building the settle, the wedged GPU's marker, sleep and resume, and the engine-start check in `engine/voxpop_engine/incidents.py`. Claude made them while the owner was away ("make sensible decisions without asking - we can always fix later"). The owner should review them.

## §10.9.5 Settle

- **"At least 2 s after the reap".**
  - **Decision:** a minimum length for the settle. Flat is judged at each reading taken 2 s or more after the reap, over the last 4 readings, which may include earlier ones. A card that is flat at once settles at 2.0 s, not 1.5 s.
  - This matches §10.12, which lists 2 s as the settle's "minimum".
- **Flat but not back, and the guard doesn't name another app.** Step 4 says `settle_failed` (`vram_not_returned`) at once. That would wedge the GPU, and ask the owner for a WSL restart that also stops the other WSL apps, whenever the driver is slow to give memory back.
  - **Decision:** the guard runs once, at the first flat-but-not-back reading.
    - `shared` settles at once with `vram_unexplained`, as SPEC says.
    - Otherwise the settle keeps reading until 120 s. Memory that comes back meanwhile still settles. At 120 s, flat but not back is `vram_not_returned` and not flat is `vram_not_flat`.
  - So a true failure takes the full 120 s (rare), and a slow driver doesn't cause a false wedge. GPU window 1's real curves may move this (§17).
- **`before_mb`.** "The highest of the last three device readings before the stop was sent or the failure detected" needs readings from before, which settle can't take afterwards.
  - **Decision:** `DeviceHistory` keeps the engine's device readings with their wall-clock times. `history.watch(device)` wraps the `DeviceMemory` that admission and settle share, so every good reading is kept. The settle's own readings are kept too.
  - For an incident, "before" means before its `detected_at`. For a planned stop (`PlannedStop`), it means before the stop was sent.
- **`host_mb` for an incident.** Step 3 stops *every* VoxPop GPU host, so the memory returned is all of theirs.
  - **Decision:** `host_mb` is the sum of the VRAM (§10.7.2) of every host step 3 stops, plus the failing host if the pool no longer lists it. The procedure's new `host_vram(host)` provider reads it before stopping them. It is stored on the record (`Incident.host_mb`, `Incident.stopped`).
- **Unknown `before_mb` or `host_mb`** (no reading before the failure, or no VRAM figure wired).
  - **Decision:** the "half back" test can't be judged, so a flat card settles, with `released_mb` null when `before_mb` is unknown. The canary and admission still check the card before any work.
- **Failed readings.**
  - Only good readings count toward the 4 flat ones. A failed reading doesn't break the window, and a good one resets the failure count.
  - At the third failure in a row, the settle stops reading. It holds the lease until the 120 s deadline (counted from the reap) and returns `not_measurable`, which lets the procedure go on (§10.9.5 step 6). `after_mb` is the last good reading.
- **The guard during settle** is an injected callable (`Guard.run` with trigger `settle_unaccounted` when wired). It gets `voxpop_mb=0`, because every VoxPop host has been stopped. It runs in a thread because it blocks for about 5 s, and so does the device reading.
  - A guard that raises, or no guard wired, counts as `not_measurable`, which is not `shared`.
  - The verdict goes into `SettleResult.guard` and the note's `settle` step detail. The note's `settle` object keeps §10.10.6's six fields.
- **Fake time.** `scale` (§9.6.5) scales the interval, the minimum and the deadline. The 16 MiB band and the 50% share aren't times, so they don't scale.
- **The lease log** ("every settle records `before_mb`, `after_mb`, `released_mb` and its duration in the lease log"): `VramSettle(on_result=…)` gets every result. Writing it into the teardown section's lease-log line is left to `arbiter-hosts`, which owns the sections.
- **Planned stops.** The settle port takes an `Incident` or a `PlannedStop` (`id`, `detected_at` = when the stop was sent, `host_mb`). The procedure's `settle` parameter is now typed `Callable[[Any], …]`.

## §10.9.6 The wedged GPU

- **`gpu.wedged_at` isn't in `settings.py`'s registry** (another unit's file). The same is true of `gpu.idle_baseline` and `gpu.versions`.
  - **Decision:** `DbWedgeMarker` writes the row `gpu.wedged_at` in the `settings` table directly, as SPEC names it. Its value is the wedge record's instant. The procedure takes it as `wedged_at=` (a `WedgeMarker`).
  - Side effect until the settings unit registers it as an internal, read-only key: `get_settings` logs "ignoring stored setting 'gpu.wedged_at': unknown key" while a wedge is recorded. It doesn't change the result.
- **When it is cleared.** SPEC says only that the next start comes back paused.
  - **Decision:** it is cleared when a canary passes, which proves the GPU again. It isn't cleared when the next start reads it. So an engine that restarts again before the owner resumes still starts paused (`wedged_previous_run`) and still owes the canary.
  - A value that isn't an instant reads as "wedged now", the safe side.
- **Wedging from outside an incident:** `IncidentProcedure.wedge(kind, host=, pid=, detail=, settle=)`.
  - It covers a leftover from an earlier run still in state `D` (§10.4.8; the sweep's `leftovers.poll()` reports these) and a planned stop that doesn't settle or whose host won't die.
  - The record kind is `stuck_host` for a host, and `settle_failed` (with its settle result) for memory.
  - It takes and releases no lease. A leftover holds its own lease fd, and a planned stop's section is the arbiter's, which keeps a wedged section's lease.
  - A second cause on a wedged GPU makes no new record or notice.
- **A planned teardown** (`tear_down_hosts`) that finds a stuck host or a failed settle wedges the same way. It keeps the lease it took.

## §10.9.8 Sleep and resume

- **Where it lives:** `SleepWatch` (lane, procedure, `in_flight`, clock). §6's `POST /api/v1/admin/power` (`routes-admin`) calls `suspend()` and `resume("launcher")`, and the engine starts the backstop with `start()`.
- **The teardown is under the lease.** SPEC says "tears down every GPU host". VoxPop tears hosts down under the lease (§10.3.5), and "planned stops settle too" (§10.9.5).
  - **Decision:** `IncidentProcedure.tear_down_hosts("sleep")` does it:
    - it takes the lease unless VoxPop holds it;
    - it stops and reaps each host, one at a time;
    - it settles;
    - it releases what it took.
  - A stuck host or a failed settle wedges instead, and the lease is kept. With no host alive there is nothing to stop or settle.
  - If the engine shuts down mid-teardown, a lease it took is released only once no host is left unreaped.
- **"Waits for the in-flight command (bounded by its timeout)".** The bound is the command's own `timeout_s`, counted from its start on the monotonic clock, since the wall clock jumped during the sleep.
  - **Decision:** a command still running at its bound is hung (§10.4.2), and the hang procedure governs it: no host is signalled or torn down without the owner's action (§10.11.2 test 5). The lane stays paused (`suspend`) with the canary owed. The owner's Stop it starts an incident, and the owner's resume runs the canary first.
- **A lane already paused for another reason** (the owner, a breaker, a failed canary, `restart` and so on), before the sleep or during it (a breaker that trips from the command in flight).
  - The arbiter has one pause reason, so `suspend` overwrites it, and unpausing after the sleep would lose it.
  - **Decision:** the resume restores that reason, and the canary is owed for the owner's resume. It doesn't unpause.
  - `require_canary` likewise only owes the canary while the procedure is paused (a breaker or a failed canary).
  - The new `owe_canary()` owes it without starting anything.
- **Duplicates and lost events.**
  - Every resume re-bases the backstop's clock offset, so the backstop doesn't fire again for the same jump.
  - A launcher resume within 60 s of one the backstop started (while awake) is the same event, and is ignored.
  - A backstop resume with no suspend event pauses the lane first (`suspend`), then goes on as usual.
- **Asleep again before the resume ended:** the running resume isn't cancelled, so a lease it took can't leak. It finishes its teardown, leaves the lane paused and owes the canary. The next resume goes on from there.
- **The backstop's 30 s jump isn't scaled** by the fake time scale. It detects a real VM suspend, and a scaled threshold would mistake small clock adjustments for one. The 5 s check interval is scaled.
- **During an incident's recovery** the resume only moves `fresh_since` (`require_canary` defers to the running recovery), so one canary covers both. An error from the command in flight goes to the incident procedure through the arbiter's hook. The resume waits for its steps 1–6 (the procedure's lock).

## §10.9.9 At engine start

- **Several pause reasons.** The arbiter keeps one `pause_reason`, and SPEC gives no order between them.
  - **Decision:** the lane shows the first of `wedged_previous_run`, `lease_problem`, `versions_changed`, `restart` (the most serious first). `StartCheck.reasons` lists all of them, and one owner resume clears them all.
- **The canary owed with nothing pausing the lane** (an open incident, nothing queued). "The first GPU work after resuming runs the canary" assumes a pause.
  - **Decision:** the canary is still pending (`require_canary`), so the next GPU request runs it first.
- **Incidents the last run left `open`** are adopted at start: rows from `start_rows` (state `open`, or opened in the last hour), with their notes reloaded (`IncidentNote` over the existing `incident.json`). This run's canary ends them `recovered` (or `paused_canary` or `paused_breaker`, as for this run's), so no row stays open for ever.
  - A record whose note is gone keeps its row's note-derived columns (`base_row`).
  - Its quarantined items are kept.
- **The breakers' history at start** is the device incidents opened in the last 60 minutes (B2's and the back-off's window; B1's 10 minutes is inside it).
  - `host_died` counts only when its note's `device_incident` is true.
  - An unreadable note counts it, the breakers' safe side.
  - `settle_failed`, `stuck_host`, `hung` and `canary_failed` never count.
- **The canary's reasons** (`StartCheck.canary_why`) are `open_incident`, `wedged` and `versions_changed`. `restart` and `lease_problem` alone don't owe a canary (SPEC lists only the first three).
