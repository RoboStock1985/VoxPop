# Errata: arbiter-lane

Decisions made while building the lane states, switch costs and verdict actions in `engine/voxpop_engine/arbiter.py` (SPEC §10.5.5, §10.5.6, §10.8.6). Each one gives the SPEC section, the problem and the decision. Decided by Claude while the owner was away ("make sensible decisions without asking"); owner to review.

## §10.5.6: lane states and their precedence
- **How the shown state is chosen.** Each state is a condition with its own reason, and the lane shows the first that applies in §10.5.6's order (`shown_state`). The conditions are:
  - `wedged`: `wedge()`;
  - `hung`: a command past its timeout;
  - `recovering`: the incident hook running, or `begin_recovery()` until `end_recovery()`;
  - `paused`: `pause(reason)`;
  - `switching`: a Tier 1 switch;
  - `waiting_memory` and `waiting_card`: their episodes;
  - `waiting_lease`: a lease wait that found the lease held;
  - `running` and `idle`: the loop's own activity.
- **`pause_reason`.** SPEC pairs it with `paused` but doesn't say what happens when a state that comes first is shown. **Decision:** it is set whenever the lane is paused, so `hung` with `pause_reason: "owner"` says both.
- **`since`.** It is when the *shown* state last changed (arbiter-core's rule). A message change within the same state keeps it.
- **`running`.** SPEC says "a GPU command is in flight".
  - **Decision:** the lane shows `running` from VoxPop's lease acquisition (its section: the guard, admission, then the command), and keeps showing it between consecutive sections until the loop has nothing left to send.
  - Consecutive lines therefore don't flicker through `idle`, and `waiting_lease` ends when the lease is acquired, as §10.5.6 says.
  - `in_flight` is still set only at the send.
- **Queued work held by a §10.5.3 rule** (an arbiter-core follow-up). SPEC has no state for it. **Decision:** no new state. The lane shows `idle` with a message naming the hold, for example "Work for b waits for a's minimum residency".
- **`switching`.** It is shown from the start of the switch until the dispatch that started it ends.
  - That dispatch's section is the new host's first load, so `switching` covers teardown, settle, spawn and the load, as "The new host has loaded" requires.
  - A lease wait or a guard check during the switch is shown under it, by precedence. The lease status still shows `waiting`.
  - A switching dispatch that is withdrawn for a lower-rank arrival ends `switching` early. The next dispatch shows its own states.
- **`recovering`.**
  - `begin_recovery(message, canary_pending=True)` and `end_recovery()` are for the incident procedure (§10.9.2: back-off, then the canary) and for a resume from sleep.
  - While recovering, only `recovery` requests are dispatched, so the canary goes first. Other requests keep their place.
  - The incident hook's own run also shows `recovering`. If the hook doesn't call `begin_recovery()`, the lane moves on when the hook returns, which is arbiter-core's behaviour.
  - `canary_pending` in the lane object is `begin_recovery`'s flag.
- **`wedged`.** `wedge(message)` holds for the rest of the engine's life ("the owner restarts WSL and VoxPop").
  - Nothing is dispatched.
  - A section in progress keeps the lease, as §10.11.2 test 3 requires ("the lease stays held"). A lease wait is cancelled.
  - `resume()` doesn't clear it. The next start's `wedged_previous_run` pause is the engine's to set.
- **Messages.** SPEC gives none for the paused lane, so `PAUSE_MESSAGES` has one per `pause_reason`. The chip writes its own words (§18.8.3).
  - `waiting_lease` uses the chip's wording: "Waiting for the GPU: <holder> is using it". A VoxPop process from an earlier run is "a VoxPop host from an earlier run"; an unidentified holder is "another app".
  - `hung` says "The <host> host hasn't answered for <time>", with seconds under 90 s.

## §10.8.6: the verdicts' actions
- **Where remembered choices live.** There is a conflict.
  - §10.8.6 names the setting `gpu.proceed_while_loaded` = `{app key: instant chosen}`.
  - §6.7 and §12.8 name it `gpu_guard_decisions` = `{app key: "wait" | "proceed_unproven"}`, and `settings.py` implements that one.
  - **Decision:** the arbiter takes a `decisions()` callable returning the setting, and accepts both forms. `proceed_unproven` or an instant counts as a remembered proceed; `wait` and anything else don't.
  - The incident note's `proceed_while_loaded` (`card_record()`) carries the instant when one is stored, and null otherwise. See the follow-ups.
- **`unknown` is never remembered.** A stored choice for `unknown` is ignored, and the GPU status shows it with `remembered: false`.
- **"Proceed once (unproven)".** It is `proceed_once(app)`.
  - It is valid only while a `waiting_card` episode lists `app`; otherwise it returns False, which the route can answer with 409.
  - It holds for the rest of that episode. The proceed it allows ends the episode, which spends it. An episode that ends otherwise (the queue empties) drops it.
  - It re-checks at once with a fresh guard run, not the stale verdict, so new activity still stops it.
  - It works for any app the episode lists, but the notice offers it only for `unknown`. Named apps get the remembered choice.
- **Activity.** A verdict with activity always waits: not even a remembered choice, a one-off proceed or the `covers` hook passes it. The notice offers no proceed button under activity (`action: null`).
- **`not_measurable`** is `shared` with `unknown` added, so only a one-off proceed can pass it.
  - A guard that fails to run (it raises) counts as `not_measurable`, with `unknown` and the error as its reason ("VoxPop couldn't run its GPU check (…)").
  - The owner can therefore still proceed once when the card can't be read. Without that, an unreadable card would block VoxPop for good.
- **`covers`** (arbiter-core's hook) is kept for compatibility. It is consulted only for residency verdicts that the remembered rule didn't pass. A section it lets through isn't recorded as `proceeded_unproven`.
- **One notice per episode.** The episode runs from the first verdict that neither proceeds nor is covered until a verdict proceeds or the queue empties.
  - The notice is §10.10.7's `card_shared` kind (the chip's reason for the same wait is `foreign_app`, §18.8.3): `{"level": "info", "code": "card_shared", "message", "req_id", "apps": [{"app", "label", "hint", "action"}]}`.
  - `req_id` is the waiting request's id, so the notifier can build the tray's `card_shared:<req id>` alert after 15 minutes of waiting (§10.10.7). That escalation belongs to the notifier, not to the arbiter.
  - `action` is `proceed_unproven` for a named app, `proceed_once` for `unknown`, or null under activity.
  - Re-checks within the episode update the lane message but send no new notice.
- **The `waiting_card` words** follow SPEC's example: "Waiting for the GPU: ChapterStream's Chatterbox has about 9.8 GB loaded" (MiB ÷ 1024, one decimal).
  - With several apps the total is given: "… and … have about X GB loaded".
  - Under activity: "… is computing on it". With no memory figure: "… is on the card".
  - For `not_measurable`, the reason is given. `unknown` reads as "another app".
- **The lease log** (§10.10.4) needs the choices used.
  - Each section record gains `guard_verdict` (`skipped`, `clear`, `shared`, `not_measurable` or `proceeded_unproven`; the last guard run in the section) and `proceeded_unproven` (app keys).
  - Each guard entry gains `action`.
  - `GpuArbiter.proceeded_unproven` holds the apps a section is running beside on a choice. It lasts until a later verdict proceeds without one, and the incident note's `used_unproven` uses it.
- **Both memory and card waits can apply.** When admission's shortfall guard run finds another app, the lane shows `waiting_memory`, which comes first. The card episode, its notice and the owed guard run still happen.

## §10.5.5: switch costs and announced waits
- **Before there are measurements.** There is a conflict.
  - §10.5.5 says to use "the host bounds (§8)".
  - §6.12 says `min_s` and `max_s` are null, with `source: "none"`, until something is measured.
  - **Decision:** a `Span` has `source` = `measured`, `bounds` (some part's bound stood in for its measurements) or `none` (some part has neither, so both ends are null). The estimate route may show a `bounds` span as "up to", or as null.
- **Settle has no host bound.** §10.12's settle deadline (120 s) stands in until settle is measured.
- **The range.** The low end is the sum of the medians: the perf store's rule, the median of the window. The high end is the sum of the nearest-rank 90th percentiles (`guard.percentile`). An unmeasured part counts its bound at both ends.
- **ZONOS3's first-start compile.** `CostBook.part("compile", host)` is None when no compile is pending. A pending one adds to the new host's start.
- **Wait kinds** (§6.12's): `switch` when a switch is needed; else `compile` when the host isn't alive and a compile is pending; else `load` (any reload, an idle unload's included); else `queue` when anything is ahead, in flight or holding VoxPop's section; else `none`. `switch`, `load` and `compile` are announced.
- **The estimate.** It is computed for any class, not only interactive. It adds:
  - what remains of the command in flight: its expected time, or its timeout when unknown, minus the time elapsed;
  - the requests ahead in §10.5.3's order (holds ignored), each at its `expected_s`, else §10.4.1's default, else the cap;
  - the request's own switch, load or compile at the medians.
  - It is null with a reason when another app holds the lease. The holder comes from the `LeaseState` passed in, or from the arbiter's own lease wait.
  - It is also null when a part of the cost is unknown.
- **`pauses`.** It lists the current host's queued production work (as `render`, grouped by chapter) and background work: `{"kind", "host", "chapter_id", "requests"}`. §6.12's `project_id` is the route's to add, since the arbiter doesn't know projects.

## §10.5.6: the GPU status
- **What fills it.** `gpu_status()` fills `lane`, `lease`, `guard` and `in_flight`. The caller passes `device`, `hosts`, `tier` and `incidents`, which other units own.
- **Defaults when nothing is passed:** `device` null, `hosts` empty, `tier` `{"mode": "tier1", "pairs": []}`, `incidents` all zero.
- **The lease object.** It comes from a `LeaseState` the caller reads off the loop (`LeaseClient.read_state()` reads `/proc`). Without one, it is what the arbiter knows: its own section, or the holder its current wait saw. The arbiter adds `waiting`; the guard adds the sharing field.
- **The guard object.** It is all null before the guard has run. A guard run that failed leaves the last good verdict in place; the lane message names the failure.
