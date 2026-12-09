# lease-locking: done

**Built.** GPU lease v1 locking in `engine/voxpop_engine/lease.py`, on top of lease-files' notes and holder identification. It still uses the standard library only.
- **Constants (§10.12).**
  - Polling: `POLL_START_S` 0.1, `POLL_GROWTH` 1.5, `POLL_MAX_S` 1.0.
  - `HOLDER_RECHECK_S` 1.0.
  - Turn-taking: `TURN_WINDOW_S` 2.0, `TURN_CHECK_S` 0.1.
  - `CANCEL_WITHIN_S` 1.1, `WAIT_THREAD` "vp-lease", `WAIT_OUTCOMES`.
  - `poll_delays()` gives 0.1, 0.15, 0.225, ... up to 1.0 s, and restarts at 0.1 s for every new wait.
- **Acquire (§10.3.4).** `LeaseClient.acquire(fd, host=, purpose=, cancel=, on_event=, timeout_s=)` returns a `WaitResult`. It is blocking, and it refuses to run on an asyncio event loop.
  - `start_wait(...)` runs it on a daemon `vp-lease` thread and returns a `LeaseWait` handle: `cancel()`, `withdraw()`, `done`, `result(timeout)`, and an `on_done` callback.
  - Order of work:
    - Turn-taking comes first.
    - Then `LOCK_EX|LOCK_NB` tries with the poll gaps.
    - The first failure writes the waiter note and publishes `waiting` with the holder.
    - The holder is re-identified every 1.0 s, and `holder` is published only when it changed. A lease found free is tried at once.
    - Success deletes the waiter note, writes the holder note (lease-files' `try_acquire`) and publishes `acquired`.
  - Event dicts are §8.10's `lease` events without `ev` and `req_id`.
  - There is no timeout unless `timeout_s` is given. It exists only for `lease_wait_s`: one last try at the deadline, then outcome `timeout`.
  - `arbiter_overlap` (the lease held through another of this engine's OFDs) is logged with both hosts and flagged in `WaitResult.overlap`; the wait then goes on as usual.
- **Cancel (C6).** `WaitCancel.cancel()` and `withdraw()` set an event that the sleeping wait blocks on, so it wakes at once.
  - A cancel before a try means no try is made.
  - `cancelled` deletes the waiter note. `withdrawn` keeps it for the wait that follows at once (§10.5.4). The first call wins.
- **Release (§10.3.6).** `release(fd)` keeps its order: the holder note is deleted, then `LOCK_UN`.
  - It now returns `held_s` and records `released_at`, which is the start of the turn-taking window.
  - `Section.started` holds the monotonic time at acquiring.
  - `close_ofd(fd)` refuses the fd that holds the lease.
- **Turn-taking (§10.3.7).** After a release, `acquire` doesn't try while `yield_to()` lists other apps' live waiter notes. It stops yielding when 2.0 s have passed since the release or when the live holder note names that app. It checks every 0.1 s and never yields to its own app.
- **Lease-log figures (§10.10.4).** `WaitResult` carries `outcome`, `wait_s` (the yield included), `yield_s`, `attempts`, `section`, `foreign_holders` (`app`, `pid`, `purpose`, `seen_s`) and `overlap`.

**Files**
- `engine/voxpop_engine/lease.py` (edited): the constants, `Section.started`, `release`, `close_ofd`, `released_at`, `yield_to`, `acquire`, `start_wait`, `WaitCancel`, `WaitResult`, `LeaseWait` and `_Wait`. The existing API is unchanged, except that `release` now returns `held_s`.
- `engine/tests/test_lease_locking.py` (new): 26 tests. The C10 guard is armed around every test and in every child process. The sister app is played through `lease.SISTER_APP`, so the file passes copy hygiene without an exception.
- `docs/build/spec-errata/lease-locking.md`.

**Acceptance: met.** C3, C5 and C6 pass across processes on a temporary lease directory.
- **C3** (4 tests):
  - Inside one process: two OFDs exclude each other, through raw `flock` and through the client.
  - One OFD shares its lock across `dup`, and `LOCK_UN` through any fd frees it for every fd.
  - Across processes: a child's own OFD is refused, while the OFD passed to it with `pass_fds` shares the lock (§10.3.2: the host's `LOCK_EX` is a no-op).
  - The lock lasts until its last fd closes, `SIGKILL` of the test's own child included.
- **C5:** two processes, with app ids `voxpop` and the sister's, each ask again as soon as they release. Five 0.3 s sections each alternate strictly, with every handover under 2.0 s and no overlap, and the yielding is shown to happen. Other tests cover the 2.0 s window bound, the yield ending when the waiter note goes or when the holder note names that app, and own-app, dead and first-acquire notes being ignored.
- **C6:**
  - In-process: cancels at 0, 0.6 and 2.6 s into a wait (the last in the middle of a 1.0 s gap).
  - Across processes: a VoxPop wait in a child, cancelled after 2.6 s.
  - Also cancelled or timed out while yielding.
  - Every case ended in milliseconds (under 1.1 s), with the waiter note deleted and the lease never taken.
- Also tested:
  - the poll gaps (0.1 s up to 1.0 s, restarting at 0.1 s);
  - the `waiting`, `holder` and `acquired` events, and `foreign_holders`;
  - a zero timeout (one try, no note);
  - withdrawal keeping the note;
  - concurrent waits sharing the note;
  - `arbiter_overlap`;
  - the event-loop refusal and the `vp-lease` thread;
  - a failing listener;
  - bad arguments.

**Test commands and results (2026-12-09, about 18:00)**
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_lease_locking.py`: **26 passed** in 28.7 s. The 24 tests before the last two were added ran 4 times with no flake.
- With `tests/test_lease_files.py` alongside: 100 passed. lease-files' 76 tests are unaffected.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`: **1174 passed** in 106.7 s, exit 0.
  - An earlier run of `tests/test_hygiene.py` had failed only on `engine/voxpop_engine/foreign_apps.py`, another unit's file still in flight; that is cleared in the full run.

**Decisions:** see `docs/build/spec-errata/lease-locking.md`. The main ones:
- §8.10 and §8.6 (the host waits, `lease_wait_s`) contradict §10.3.2 and §10.3.4 (only the engine locks; no timeout). The waits work on any OFD; `timeout_s` serves only `lease_wait_s`; which side waits is left to protocol-loop and arbiter-core.
- The turn-taking window is measured from the release. Live notes only; never to its own app; the holder note counts only when live.
- §10.3.7's rule is implemented as written. A limit it has: sections shorter than the yielder's 0.1 s check can repeat once. A refinement for both apps is proposed.
- A free lease seen at re-identification is tried at once, and no `holder: null` event is sent.
- A kept note keeps its `purpose`, as lease-files asserts.
- A cancel after the lock was taken leaves the result `acquired`, and the caller releases.
- `release` returns `held_s`; the caller writes the lease log and publishes `released`.

**Follow-ups**
- **protocol-loop and arbiter-core:** settle who waits (§8.10 against §10.3.2).
  - Use `start_wait` or `acquire`, and `protocol.lease_event(req_id, **event)`, adding `max_hold_s` to `acquired`.
  - Publish `released` with `release()`'s `held_s`.
  - After `withdraw()` with no following wait, call `end_wait()`.
  - After a release, run the guard and admission, and release again if either says no.
- **evidence-trail:** write the lease log line from `WaitResult` (`wait_s`, `yield_s`, `foreign_holders`, outcome) and `held_s`.
- **lb-patch-lease and lb-patch-diff:** LyreBird's `gpu_lease.py` follows the same §10.3.4 and §10.3.7 rules. `tools/lease_conformance.py` should use C5 sections of at least 0.3 s (see the short-section erratum).
- **Owner:** decide whether both apps adopt the short-section turn-taking refinement (in errata). It changes the protocol the two apps share, so it wasn't done one-sided.
- **Small, lease-files:** the first holder identification in a new process takes about 150 ms, because `classify_process` imports `lifecycle` and `config` lazily from `/mnt/c`. Hosts that wait could import them up front.
