# Done: arbiter-core

**Built.** `engine/voxpop_engine/arbiter.py`, the GPU arbiter (SPEC §10.5.1–§10.5.4). It runs on the engine's event loop (§3.5) and sends at most one GPU-heavy command at a time across all of VoxPop's hosts.

**Requests (§10.5.1).** `GpuRequest` has every SPEC field. `command` is the §8 command without `req_id`.
- `check_request` refuses bad requests at submission with `GpuRefused`:
  - code `bad_request` for an unknown class, a non-GPU command, a bad switch, a bad id or a reused id;
  - code `gpu_call_too_long` when `expected_s` is over the step's maximum hold (§10.4.1);
  - code `shutting_down` after `close()`.
- §10.4.1's table is in `STEP_LIMITS`. `timeout_s` computes `clamp(3 × expected_s, floor_s, max_hold_s)`, and `default_expected_s` gives the defaults.

**Priority classes (§10.5.2).** `PRIORITIES` holds the four ranks: recovery, interactive, production, background.

**Order and fairness (§10.5.3).** These are pure functions over a `HostSnapshot`:
- `order_key`, `ordered` and `pick` order requests by rank, then warm before cold within a rank (unless the cold one has waited `warm_bound_s`), then `enqueued_at`.
- `hold_reason` gives the holds:
  - the minimum residency for a Tier 1 switch, unless `switch` is `now` or the class is `recovery`;
  - `after_chapter`;
  - a `long_call` while interactive work waits.
- `residency_ends` tells the idle loop when to look again.

**The dispatch loop (§10.5.4).** `GpuArbiter.start()` runs it as task `vp-arbiter`; `submit`, `cancel`, `pause`, `resume`, `recheck_now`, `poke`, `waiting`, `status` and `close` control it. For each request:
1. **Ready.** `HostPool.ensure_ready` makes the host alive and ready. The lane shows `switching` for a Tier 1 switch.
2. **Model.** A cold request's model is loaded first, in its own section.
3. **Lease.** It waits on that host's OFD through `LeaseClient.start_wait`. A lower-rank arrival withdraws the wait; the request keeps its place and its waiter note is kept for the next wait.
4. **Guard.** It runs where §10.8.1 requires it, while the lease is held:
   - for context creation;
   - for a handover, seen from foreign holders, failed tries, a yield, or the lease directory's mtime;
   - for an owed re-check.
   If the verdict isn't clear and `covers` doesn't cover it, the lease is released, the lane shows `waiting_card`, and it checks again after `card_recheck_s`.
5. **Admission.** The real rules run through `RuleAdmission`. On a refusal: `MemoryWait.refused`, the guard once per episode when the shortfall isn't VoxPop's own, an unload of `evict` inside the held section, then release, `waiting_memory`, and a re-check after `memory_recheck_s`.
6. **Send.** The timeout starts at the send.
   - The terminal event releases the lease.
   - A fatal error or an exit runs `on_incident` with the lease held.
   - A timeout makes the lane `hung`: the lease stays held and nothing else is dispatched until the host answers (`overrun_s`).
   - §10.7.5's `oom` handling: one retry after unloading idle models; the second fails the request; three in a row pause the lane with reason `oom`.
7. **Turn-taking.** This is the lease client's next `acquire`.

**Cancel (§10.4.3).**
- A queued request ends with `cancelled_at: queued`.
- A request waiting for the lease, the guard or admission has its wait withdrawn and ends with `lease_wait`. Its waiter note is deleted.
- A request in flight gets `cancel`. The lease is released after the host answers.

**Hooks.** `on_lane`, `on_lease_event` (§8.10 events), `on_section` (one record per section, for the lease log), `on_notice`, `on_hung`, `on_incident` and `covers`.

**The hosts are protocols, with stubs for now.** `HostPool` and `HostClient` are Protocols. The tests use stub clients until arbiter-hosts.

**Files**
- `engine/voxpop_engine/arbiter.py` (new)
- `engine/tests/test_arbiter.py` (new, 50 tests)
- `docs/build/spec-errata/arbiter-core.md`

**Acceptance: met.** Everything runs on stub hosts. Each send checks that the lease section is held through that host's OFD and that the lease file really is locked (a probe OFD's `LOCK_NB` fails). The tests also use a stub guard, the real admission rules over scripted memory, and a real `LeaseClient` on the test's temporary lease directory. Another app is played by a raw `flock`.
- **One command at a time.** 60 random requests over 3 hosts, in every class and arriving while others run: `max_in_flight == 1`, with no violations. Each send was its own section, and every `acquired` had its `released`.
- **Priorities.** Requests queued behind a running command went in order:
  - recovery;
  - interactive;
  - production, the warm request before the cold one;
  - background.
  The running command was never cancelled, because nothing pre-empts.
- **Fairness, tested at its exact bounds:**
  - the warm preference ends at 600.0 s;
  - the residency ends at 600.0 s;
  - `now` and `recovery` skip the residency;
  - `after_chapter` holds until the chapter's last queued request is done (end to end as well);
  - a long call waits for interactive work.
- **Other cases tested:** a withdrawal during a lease wait, the guard's triggers (context, a handover by a foreign hold, a handover by an mtime change), a `waiting_card` re-check, a covered verdict, `waiting_memory` with one notice per episode, eviction on a refusal, cancel at each stage, hung and recovered, incidents for a fatal error and an exit, a failed load, a switch after the residency, OOM retry, fail and pause, pause and resume, and shutdown.

**Test commands and results (2026-12-09)**
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_arbiter.py`: **50 passed**, about 8 s per run, 5 runs in a row, no flakes.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`: **1528 passed** in 143.8 s.
  - An earlier full run failed one test in `tests/test_fake_tts_faults.py`. That is another unit's file, and it was modified during the run (18:36). It passed on its own (20 passed) and in the full re-run.
- After the last small edit (the withdraw-race release): `tests/test_arbiter.py`, `test_hygiene.py`, `test_lease_locking.py`, `test_admission.py` and `test_guard.py`: 250 passed.

**Decisions.** See `docs/build/spec-errata/arbiter-core.md`. The main ones:
- **Who waits:** the engine waits for the lease; hosts never do.
- **Cold requests:** the model load is its own section, and the request keeps its place.
- **`switch: queue`:** the normal order with the minimum residency (the literal reading; an alternative is noted for the owner).
- **Long calls** don't hold each other back.
- **Handover detection:** the directory mtime taken before each wait, compared with the one after VoxPop's own last write, plus the evidence from the wait itself.
- **The guard stays owed** until a verdict is clear or covered.
- **Evictions** happen inside the refused section.
- **OOM retry** unloads every idle model.
- **Fake time scale:** it applies to §10.4.1's floors, caps and defaults.

**Follow-ups**
- **arbiter-lane**
  - Build the full GPU status (§10.5.6) and the state precedence.
  - Add §10.5.5's switch costs and announced waits.
  - Implement `covers` for §10.8.6: remembered proceed, `unknown` proceeded once, activity always waits. Add the per-episode `waiting_card` notice with a button per app.
  - Decide whether "held by a §10.5.3 rule" needs a state of its own (the core shows `idle` with a message).
- **arbiter-hosts**
  - Implement `HostPool` and `HostClient` over the real pool. `ensure_ready` does the teardown and spawn under the engine's hold, and `last_load_at` must be on the arbiter's monotonic clock.
  - Wire `on_incident` to §10.9.2, with the canary as a `recovery` request.
  - Wire `on_hung` to SIGUSR1 evidence and the notice. "Stop it" must end the client's `send` with `exit`.
  - Give the lifecycle `load` an LRU `evict` for hosts holding several models. The arbiter now sends only `model_key`.
  - Decide whether a `load` that hits `oom` is retried.
  - Call `arbiter.poke()` when hosts change on their own, such as an idle unload.
  - Build `RuleAdmission` with real budgets: the registry guess and the perf store, with `own_mb` the sum of `host_vram_mb` and `idle` leaving out the command's model.
  - Use `Timers.scaled(fake_device.time_scale())` under `--fake`, and build the guard with `busy=arbiter.busy`.
- **evidence-trail:** write the §10.10.4 lease-log line from the `on_section` records (wait figures, guard records, `admission`, `held_s`, outcome).
- **scheduler-items**
  - Submit `GpuRequest`s, with `chapter_id` on production work.
  - Keep a chapter's remaining GPU work queued in the arbiter, so that `after_chapter` can see it. If items go in one at a time, a switch could slip in between two segments.
  - Map `gpu_call_too_long` (§6).
  - Requeue with the original `enqueued_at` to keep a request's place.
  - Use `arbiter.cancel`, `pause` and `resume`.
- **Owner**
  - Confirm what "Queue" means as a switch choice.
  - Consider reusing a clear context-guard verdict for 30 s or less. Each new attempt at a first load now pays about 5 s of samples.
