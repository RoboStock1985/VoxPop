# Errata: arbiter-core

Decisions made while building `engine/voxpop_engine/arbiter.py` (SPEC §10.5.1–§10.5.4). Each one gives the SPEC section, the problem and the decision.

## Who waits for the lease
**§8.6 / §8.10 against §10.3.2 / §10.3.4.** This settles the lease-locking follow-up.
- **Decision:** the engine waits, through the host's OFD, on a `vp-lease` thread (`LeaseClient.start_wait`). Hosts never wait, and the arbiter sends a command only while it holds the lease.
- The arbiter doesn't use a command's `lease_wait_s`.
- The arbiter passes §8.10's lease events on through `on_lease_event`, built with `protocol.lease_event(req_id, ...)`:
  - `waiting` and `holder` come from the wait itself;
  - `acquired` carries the step's `max_hold_s` from §10.4.1's table;
  - `released` carries `held_s`.

## The dispatch loop (§10.5.4)
- **A cold request.** It needs a load, but the loop only gets "the host alive and ready" before taking the lease.
  - **Decision:** the request's model is loaded first, in its own section (`load`, req_id `arb:load:<n>`). The request keeps its place in the queue.
  - Its own command then goes in a new section, picked again by the order. A higher-priority arrival can therefore go in between.
  - Each attempt gets a new lifecycle req_id. Request ids that start with `arb:` are refused.
- **The "turn-taking check" line.** No extra step is needed. The lease client's next `acquire` yields first (§10.3.7), and the loop asks for the next section straight after a release.
- **Withdrawal.**
  - A wait is withdrawn only when the newcomer would be picked now: it is eligible and of a lower rank. Otherwise the restart would just pick the same request again.
  - The lock may be taken just as the wait is withdrawn. It is then released at once and the loop restarts; turn-taking applies.
  - The kept waiter note is deleted (`end_wait`) when no wait follows at once: before a switch or spawn, an idle or paused lane, or a re-check wait.
- **"Re-check in 30 s / 10 s".** The whole lane waits until the re-check time, and new arrivals don't trigger an earlier check.
  - `recheck_now()` cuts the wait short, for the owner's "proceed" or for freed memory.
  - When the queue empties, the episode ends (`MemoryWait.end()`). A guard re-check that is owed stays owed.
- **Lane states.** SPEC has no state for "everything queued is held by a §10.5.3 rule".
  - The core shows `idle`, with a message naming the hold.
  - During the guard and admission after acquiring, the lane keeps its previous state (`waiting_lease` changes at the send).
  - arbiter-lane refines these.

## Order and fairness (§10.5.3)
- **`switch: queue`** gets no rule of its own in SPEC.
  - **Decision (literal reading):** `queue` is the normal order with the minimum residency. Only `now` and the `recovery` class skip the residency, and only `after_chapter` waits for the chapter.
  - *Alternative for the owner:* "Queue" could mean "behind all of the current host's work". As written, an interactive request switches once the residency ends.
  - A request that needs a switch but has `switch: null` is treated like `queue`.
- **Switch rules apply only while a switch is still needed,** judged at pick time. A request whose host has become the current one waits for nothing.
- **`after_chapter`.**
  - When the last production command had a null `chapter_id`, nothing is held, since there is no chapter to finish.
  - Only *queued* production requests hold the switch. See the scheduler follow-up in the done file.
- **`long_call`.** A long call waits only for interactive requests that are not long calls themselves. Otherwise two interactive long calls would hold each other forever.
- **What counts as warm.**
  - A command with no model (`unload`): its host is alive and no switch is needed.
  - A `load` request: warm only when its model is already loaded.
  - With no host alive, every request is cold.
- **Residency.** A host that is alive but has never loaded anything is not inside a minimum residency.
- **The warm preference.** A cold request that has waited at least `warm_bound_s` is ordered among the warm ones by `enqueued_at`. Ties go by submission order.

## The guard (§10.8.1, §10.8.6)
- **Detecting a handover.**
  - The lease directory's mtime is taken just before each wait starts. It is compared with the mtime noted after VoxPop's last write of its own: a release, an `end_wait`, or a cancelled wait.
  - Other evidence also counts: a foreign holder identified, a turn-taking yield, or a failed try that wasn't VoxPop's own overlap.
  - Evidence from withdrawn or cancelled waits carries over to the next acquisition.
  - The first acquisition has nothing to compare with, so it counts as foreign (the guard's own rule).
  - `previous_holder` is the last foreign app seen since the last section, or null. So a reused verdict never rests on mtime evidence alone.
- **Which trigger runs.**
  - The order is: `context` (always a full run), then an owed re-check, then `handover`.
  - A verdict that isn't clear and isn't covered leaves the guard owed. Every dispatch then runs it first until a verdict is clear or covered, using the episode's trigger.
  - A guard that fails to run counts as not clear, and the lane waits (the safe side).
  - `covers(result)` is a hook for §10.8.6 (arbiter-lane). By default only `clear` proceeds.
- **Cost.** Each new attempt at a host's first load runs the context guard again, including after `waiting_memory` refusals. That is about 5 s of samples per attempt.
  - *Possible refinement:* reuse a clear context verdict for 30 s or less.

## Admission (§10.7.3, §10.7.5)
- **After a refusal:**
  1. the guard runs, if `run_guard`, while the lease is still held;
  2. `evict` is unloaded inside the same section (holder `purpose` rewritten to `unload`);
  3. the lease is released;
  4. the lane shows `waiting_memory`.
  - This saves a lease round trip, and commands still go one at a time. (The admission done file listed "release, …, unload".)
- **`oom` (§10.7.5, wired here because the admission unit asked for it).**
  - **The retry:** all of the host's idle models are unloaded (`oom_eviction` without figures), least recently used first. The figures admission passed on were evidently wrong, and the retry is the command's only one. The request goes back to its place and is sent again in a new section.
  - **The second `oom`:** the request fails with `oom_message(need, free)`, using the section's admission figures. The guard (`second_oom`) runs while the lease is held.
  - **Three in a row:** the lane pauses with reason `oom` and the `gpu_paused` notice.
  - An `oom` from a lifecycle load isn't retried. The request fails with `cmd: "load"`.

## Timeouts, hung hosts and incidents (§10.4.1, §10.4.2, §10.9)
- **The timeout table.** §10.4.1's table lives in `arbiter.STEP_LIMITS`.
  - `Timers.scale` (VOXPOP_FAKE_TIME_SCALE) scales the floors, the caps and the default `expected_s`. §9.6.5 names only "maximum hold". But scaling the cap and not the floor breaks the clamp, and unscaled defaults would refuse fake loads as `gpu_call_too_long`.
  - `asr.transcribe` with no `expected_s` gets the cap (600 s), since only the caller knows the audio's length.
  - `gpu_call_too_long` is checked at submission, against the given `expected_s` or else the default.
- **Hung hosts.**
  - After the timeout, the lane is `hung` and the lease stays held. The arbiter then waits for the command's end with no limit and dispatches nothing.
  - A late answer is accepted, with `overrun_s`.
  - "Stop it" (host-pool) is expected to end the client's send with `exit`. `on_hung` is called once; repeating it for "Keep waiting" is host-pool's job.
- **Incidents.**
  - `on_incident(in_flight, outcome)` is awaited with the lease held. The lease is released afterwards, if still held.
  - Without a hook, the arbiter logs a warning and releases.
  - An exception from the client's `send` counts as `exit` (fatal).

## Requests and cancels (§10.5.1, §10.4.3)
- **The request's `command`** is the §8 command without `req_id`. The request's own command is sent with `req_id` = the request id.
- **Ids** are unique for the engine's life; a reused id is refused. A given `enqueued_at` is kept, so a requeued request can keep its place.
- **Cancel.**
  - A queued request ends with `cancelled_at: queued`.
  - One waiting for the lease, the guard or admission ends with `lease_wait`.
  - One in flight gets `cancel`, and ends with the host's own `at`.
  - A request cancelled while its model's load was in flight has that load cancelled. If the load finished first, the request ends `cancelled` with `cancelled_at: queued`.
