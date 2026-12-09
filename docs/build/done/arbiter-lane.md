# Done: arbiter-lane

**Built.** The GPU lane states, the GPU status, switch costs with announced waits, and the guard's verdict actions (SPEC §10.5.5, §10.5.6, §10.8.6), in `engine/voxpop_engine/arbiter.py`, on top of arbiter-core's loop.

**Lane states and their precedence (§10.5.6).** Every state is now a condition with its own reason. The lane shows the first that applies in §10.5.6's order (`shown_state`):
- **`wedged`:** `wedge(message)`. Nothing is dispatched for the rest of the engine's life, a section in progress keeps the lease, and `resume()` doesn't clear it.
- **`hung`:** a command past its timeout. It ends when the host answers.
- **`recovering`:** the incident hook running, or `begin_recovery()` until `end_recovery()`. While it lasts, only `recovery` requests (the canary) are dispatched, and `canary_pending` is in the lane object.
- **`paused`:** each `pause_reason`, with words from `PAUSE_MESSAGES`. `pause_reason` stays set while a state that comes first is shown.
- **`switching`:** teardown, settle, spawn and the new host's first load.
- **`waiting_memory`** and **`waiting_card`:** their episodes, with `retry_at`.
- **`waiting_lease`:** "Waiting for the GPU: <holder> is using it". It ends at acquisition.
- **`running`:** from VoxPop's section, sticky between consecutive sections.
- **`idle`:** with a message when queued work is held by a §10.5.3 rule.

**The GPU status.** `gpu_status(lease_state=, device=, hosts=, tier=, incidents=)` builds §10.5.6's object. It fills `lane`, `lease` (with `waiting`, the arbiter's own wait), `guard` (with `remembered` per app) and `in_flight`. `lease_status()` and `guard_status()` are its parts.

**The verdicts' actions (§10.8.6).** `card_action` is the table as a pure function:
- `clear` proceeds.
- Activity always waits, whatever has been remembered.
- Residency proceeds when every app listed has a remembered "proceed while loaded" choice. These come from `decisions()`, the `gpu_guard_decisions` setting, and `unknown` never has one.
- `not_measurable` is `shared` with `unknown` added. A guard run that fails counts as `not_measurable`.
- Anything else releases the lease and shows `waiting_card`, e.g. "Waiting for the GPU: ChapterStream's Chatterbox has about 9.8 GB loaded". It raises one `card_shared` notice per episode, with a button per app and its hint, and checks again every `card_recheck_s` (30 s).
- **"Proceed once (unproven)":** `proceed_once(app)` covers the current episode once, re-checks at once, and is never remembered.
- **Lease log:** each section record gains `guard_verdict` (`skipped`, `clear`, `shared`, `not_measurable` or `proceeded_unproven`) and `proceeded_unproven` (the apps). Each guard entry gains its `action`.
- **Incident notes:** `card_record()` gives the note's `card`: the last verdict, `proceed_while_loaded` and `used_unproven`.

**Switch costs and announced waits (§10.5.5).**
- **`switch_s`:** `switch_cost` adds teardown + settle + spawn (+ a pending compile) + load, from the medians to the nearest-rank 90th percentiles. Before measurements it uses the host bounds (settle: §10.12's 120 s), and it labels the result `source: measured | bounds | none`.
- **Where the figures come from:** a `CostBook` port, with `CostTable` as a plain-data implementation.
- **`announce(request)`:** it gives the wait kind (`switch`, `compile`, `load`, `queue` or `none`), the cost, what a switch would pause (the current host's queued chapters, and its background work), the owner's choices, and the estimate:
  - the estimate is what remains of the command in flight + the requests ahead + its own switch or load;
  - it is None with "<holder> holds the GPU lease" while another app holds the lease.
- **§6.12:** `Announcement.wait()` gives its `wait` object.

**Files**
- `engine/voxpop_engine/arbiter.py` (edited; owned by arbiter-core). Also: `InFlight.expected_s`, `Lane.canary_pending`, and the type-clean rewrite of one callback in `_acquire`.
- `engine/tests/test_arbiter_lane.py` (new, 41 tests).
- `docs/build/spec-errata/arbiter-lane.md`.

**Acceptance: met.**
- **Every lane state reached through the loop, with its reason** (stub Tier 1 pool, stub or real guard, real admission rules, real lease client on a temporary directory):
  - `idle`: no work; and with "Work for b waits for a's minimum residency".
  - `running`: `in_flight` set; consecutive lines show no `idle` in between.
  - `waiting_lease`: a holder note as the sister app writes it gives "Waiting for the GPU: <its label> is using it", with the lease status's `waiting` and holder; `running` follows at acquisition.
  - `waiting_card`: SPEC's exact message.
  - `waiting_memory`: shown before `waiting_card` when both apply.
  - `switching`: shown while another app holds the lease and while the new host's load is in flight.
  - `recovering`: the incident message during the hook, then `begin_recovery`; the canary goes first, and then `end_recovery`.
  - `paused`: each of the 10 reasons, with its message.
  - `hung`: shown before `paused`; ends when the host answers.
  - `wedged`: the lease stays held; `resume` doesn't clear it.
  - Precedence: checked for every pair of states.
- **Each verdict leads to its action.** A 15-row table test covers clear, activity, remembered, shared, unknown and not_measurable. In the loop:
  - shared → `waiting_card` with re-checks at `card_recheck_s`, one notice, then clear;
  - a remembered choice → proceed, recorded in the lease log and the incident card;
  - activity waits despite both a remembered choice and a one-off;
  - `unknown` proceeds once per `proceed_once` and is never remembered (a stored `unknown` choice is ignored);
  - `not_measurable` and a failed guard → `waiting_card` with the reason.
- **With the real `guard.Guard`** (the ChapterStream fixture table, scripted card readings, a fake clock), §10.11.2 test 12's scenario passes end to end: waiting_card → remembered proceed → activity waits → `unknown` proceeded once, twice.
- **Switch costs:** exact medians and 90th percentiles, the bounds fallback, unknown parts and compile. Announcements are tested for switch, queue, load, reload and compile, and for another app holding the lease.

**Test commands and results (2026-12-09)**
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_arbiter_lane.py`: **41 passed** (about 7.5 s).
  - Together with `tests/test_arbiter.py`: 91 passed, 3 runs in a row after the last edit; earlier, 5 runs in a row also passed. No flakes.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`:
  - **1674 passed** on the first full run.
  - The last full run: **1726 passed, 3 failed**, all outside this unit:
    - `tests/test_hygiene.py` flags `setup/make_icon.py:311`, another unit's new file, written at 19:19 during the run;
    - 2 tests in `tests/test_gpu_worker_faults.py`, another unit's file, written at 19:25 during the run. It doesn't import the arbiter, and it passes on its own (23 passed).
- pyflakes and mypy (`--platform linux --check-untyped-defs`) are clean on `arbiter.py` and the test file.

**Decisions.** See `docs/build/spec-errata/arbiter-lane.md`. The main ones:
- **`running`:** from VoxPop's lease acquisition, sticky between sections. `waiting_lease` ends at acquisition.
- **Held work:** shown as `idle` with a message (no new state).
- **`switching`:** lasts through the switching dispatch's load.
- **`pause_reason`:** set whenever the lane is paused.
- **Remembered choices:** both §6.7's `proceed_unproven` and §10.8.6's instant form count.
- **`proceed_once`:** per episode, with a fresh re-check.
- **A failed guard run:** `not_measurable` with `unknown`, so it can be proceeded once.
- **The notice:** §10.10.7's `card_shared`, carrying `req_id`.
- **Before measurements:** `source: "bounds"` (§10.5.5) rather than §6.12's null.

**Follow-ups**
- **routes-gpu**
  - `POST /api/v1/gpu/guard/decisions`: `settings.set_guard_decision(...)`, then `arbiter.recheck_now()`. For `{"app": "unknown", "decision": "proceed_unproven"}`, call `arbiter.proceed_once()` and don't store it; answer 409 when it returns False.
  - `GET /api/v1/gpu`: `arbiter.gpu_status(lease_state=<read_state() off the loop>, device=..., hosts=..., incidents=...)`.
  - `lane/resume`: 409 when `arbiter.wedged`.
- **Engine wiring**
  - `decisions=lambda: get_settings(db)["gpu_guard_decisions"]`.
  - `costs=` a `CostBook` over the perf store windows (`states.get_perf`) and each host's `ready.limits`.
  - §7 republishes `gpu_status()` on `on_lane`, `on_lease_event` and `on_section`.
  - Build the guard with `busy=arbiter.busy`.
- **settings / db:**
  - §10.8.6 wants the instant each choice was made (`{app: instant}`), but `gpu_guard_decisions` keeps only `wait` or `proceed_unproven`. Storing the instant fills the incident note's `proceed_while_loaded`, and `remembered_apps` already accepts instants.
  - The perf store needs metrics for `teardown`, `settle`, `spawn` and a first start's compile (§12.3 rule 8).
- **incidents-procedure / arbiter-hosts**
  - The incident procedure: `on_incident` calls `begin_recovery()`, the canary is a `recovery` request, and its pass calls `end_recovery()`. A breaker trip calls `end_recovery()` and then `pause("breaker")`.
  - `settle_failed` calls `wedge()`; the procedure raises `gpu_wedged` itself.
  - A resume from sleep calls `begin_recovery("Checking the GPU after sleep")`.
  - The incident note's `card` is `arbiter.card_record()`.
- **evidence-trail**
  - Build the lease-log line from the section records: `guard` is `record["guard_verdict"]`, and `proceeded_unproven` is `record["proceeded_unproven"]`.
  - Escalate `card_shared` to the tray after 15 minutes, using the notice's `req_id`.
- **Estimate route and scheduler:** use `announce()`. Add `project_id` to `pauses`, and decide how a `bounds` span is shown ("up to", or null as in §6.12).
- **Owner, to confirm:**
  - "Proceed once" re-checks before proceeding, and lasts for one episode.
  - The lane shows `running` from the lease acquisition.
  - Host bounds are shown before there are measurements.
