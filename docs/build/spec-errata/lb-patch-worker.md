# Spec errata: lb-patch-worker (LyreBird patch, part 2)

Decided by Claude while the owner was away ("make sensible decisions without asking"). Each entry
gives the SPEC section, the problem and the decision. Part 2 is built and tested only in a throwaway
clone; LyreBird itself (`c:\repos\MusicPrompter`) was never written to.

## §11.2 `worker_client.py`: sections, given part 1's "same OFD" shortcut
- **Problem:** §11.2 puts acquire and release "around `load`, `generate` and `unload` in
  `_request`, with the wait taken before `_command_lock`". Part 1's `GpuLease.acquire` returns True
  at once for a second acquire through the OFD that already holds the lease. So two of the
  client's own commands could share one section, and the first release would cut the second short.
  The same goes for a caller that gives up (a timeout aside) before the answer arrives.
- **Decision:**
  - A per-client section lock is taken before the lease. It is held until the section really
    ends: at the answer, even after the caller gave up (the answer then releases).
  - A per-worker `lease_lock` keeps every acquire through one OFD apart: a command's, the
    teardown's and the exit hold's.
  - `_request` now takes the worker explicitly and never starts one. `ping` uses it under the
    command lock only.

## §11.1 item 3, §10.3.5: a worker that never had a section
- **Problem:** §10.3.5 holds the lease for every teardown. But a LyreBird worker has no CUDA
  context before its first `load` (spawn → ready is unleased).
  - If the worker's drain took `LOCK_EX` while VoxPop held the lease, a stop of an idle worker
    would wait out VoxPop's section and then be killed after `stop()`'s 10 s.
- **Decision:** a worker that never had a section takes no lease when it stops or exits, and gets
  no settle; its OFD just closes.
  - The worker side matches this: the drain's `LOCK_EX` happens only with a context. In real
    mode that is `torch.cuda.is_initialized()`; in fake mode, after the first load.
  - VoxPop's own host drains the same way ("with a CUDA context").

## §11.1 item 3, §10.9.5: settle's inputs in LyreBird
- **Problem:** LyreBird has no rolling record of device readings for `before_mb`, and it has no
  real card in fake mode.
- **Decision on `before_mb`:** the highest of the client's last three readings of the card.
  - It reads the card after each section's release. In fake mode the card is computed, so it
    is read at once. In real mode nvidia-smi runs on a background thread, so it never delays
    anything.
  - It reads it once more right before `shutdown`, holding the teardown lease.
  - The readings are cleared at each spawn. With none, `before_mb` is None and a flat card
    settles (VoxPop's settle does the same).
- **Decision on `worker_mb`:** the worker's last reported `vram_reserved_mb`. A crash during the
  first load reports 0, so a flat card settles.
- **Fake mode:**
  - a simulated card: 1024 MiB plus the live worker's reservation, gone once it has been
    reaped;
  - timings 10× shorter: a 0.05 s interval, a 0.2 s minimum and a 12 s deadline. Real mode keeps
    the SPEC's 0.5 s, 2 s and 120 s.
- `WorkerClient` accepts `gpu_query` and `settle_timing` for tests. `WorkerPool`, which `app.py`
  builds, uses the defaults.

## §10.3.5: "taken at once" after an unexpected exit
- **Problem:** part 1's `acquire` first yields for up to 2.0 s to another app's live waiter
  (turn-taking). After a crash, that could let VoxPop start its section while the dead worker's
  context is still being torn down.
- **Decision:** `GpuLease.acquire(..., yield_turn=False)` was added to part 1's `gpu_lease.py`
  (a keyword with a default; nothing else changes). The exit hold uses it.
  - Teardowns and commands still take turns.
  - If VoxPop already holds the lease, the exit hold waits for it: the crash cover can't
    pre-empt another app's section.

## §11.1 item 4: synchronise before which answers
- **Decision:** the worker synchronises before `loaded`, `result`, `unloaded` and a non-fatal
  `error`, and also:
  - before `cancelled`, a terminal event of `generate` in §10.3.5;
  - before the side-effect `unloaded` of an exclusive load.
- A failing synchronise means a broken context. The answer becomes a fatal `cuda` error (exit 2),
  so the engine keeps the lease until the reap and settle.
- `RealBackend.synchronize()` calls `torch.cuda.synchronize()` only once CUDA is initialised, and
  never initialises it. The fake backend's is a no-op. The order is tested in-process.

## §10.3.3 step 1 in LyreBird
- **Error code:** LyreBird has no `lease_fd_invalid` code. A bad `LB_LEASE_FD` is LyreBird's
  existing start-up failure: an `error` event with code `internal`, `fatal: true`, exit 1, and a
  message naming `LB_LEASE_FD`. So the protocol doesn't change.
- **When it runs:** after argument parsing, so `test_worker_rejects_an_unknown_backend` keeps its
  message, and before the backend (torch) loads.
- **Which workers need it:**
  - A real worker refuses to start without the fd, and refuses a lease file outside the real
    directory.
  - A fake worker refuses the real file.
  - A fake worker started by hand without the fd runs without the lease. The raw-protocol tests
    do that.

## §10.4.6 in LyreBird
- **When it drains:** on `shutdown` or stdin EOF. LyreBird's worker has no SIGTERM drain, and that
  isn't added.
- **"Engine gone"** means stdin EOF without `shutdown`, or `_parent_is_gone()` at `shutdown`.
  PDEATHSIG (untouched) usually kills the worker first when the engine dies.
- **The `LOCK_EX` wait** is one try, then §10.3.4's polling with no waiter note, as VoxPop's
  `HostLease.teardown` does.
- **The holder note** is written and deleted through two new public helpers in `gpu_lease.py`:
  `write_holder_note` and `delete_holder_note`.

## Part 1's open question: how a `LeaseError` reaches the job
- **Decision:** a new non-fatal `WorkerError` code, `lease`. It comes from opening the worker's
  OFD at spawn (part 1's start-up checks) and from acquire.
  - The scheduler fails the job and pauses the queue with "The GPU lease shared with VoxPop
    can't be used: … Queue paused.", as it does for a load failure: a retry wouldn't help.
  - A teardown that can't get the lease is logged, and the stop goes on without it.

## §11.1 item 5: ending waits, and the phase
- **Ending a wait:**
  - A generation's wait ends on `cancel(req_id)`.
  - `cancel_lease_waits()` (client and pool) ends the waits of `load` and `unload` too. The
    scheduler calls it on a job's cancel (Stop now goes through it) and at shutdown. It also
    covers a command made before the call that hadn't begun waiting yet (an epoch counter), so a
    cancel during the spawn can't leave a load waiting.
  - `stop()` ends every wait through the stopped worker.
- **What the caller sees:** a `load` or `unload` whose wait was called off raises the new
  `LeaseWaitCancelled`. The scheduler treats it as interrupted: cancelled, or queued again at
  shutdown. Idle unload catches it.
- **The phase:**
  - `set_lease_listener()` gets the waiting text, then None. The scheduler shows the text as the
    running job's phase and then restores the previous phase. The status is unchanged.
  - Teardown waits are reported too: a backend switch during a job.
  - When VoxPop releases, its note goes before `LOCK_UN`. Part 1's `acquire` then reports a
    holder of None for about 25 ms before it gets the lease, so the phase may read "Waiting for
    the GPU: another app is using it" for that moment. This is kept: it is part 1's documented
    "on every change". The tests accept it.

## Threads
- Each wait runs on its own daemon thread, `lb-lease-<pid>`, not on an executor, so a stuck wait
  never blocks the interpreter's exit.
- The exit hold's settle runs on `lb-lease-settle-<pid>`. It goes settle → release → close to the
  end even if the task awaiting it is cancelled, so the lease is never released early.
- A cancelled acquire that got the lease after all releases it.

## `stop()`, `kill()` and spawning wait for the hold
- `stop()` and `kill()` return once the exit hold has ended and the lease has been released.
- `_ensure_started` waits for pending holds before spawning, so a new worker never overlaps the
  old one's settle. The pool's backend switch settles before the next load.
- So the scheduler's "Unloaded … after being idle" notice now comes after the settle.
  `test_idle_unload_in_polite_mode_…` waits for it instead of racing it; it was edited.

## LyreBird's kill paths
- They are untouched: every `SIGKILL`, its timeout and PDEATHSIG are as before.
- What is new: after any exit, a killed one included, a worker that used the GPU gets the
  settle hold, and `kill()` waits for it. The cancel watchdog therefore returns after the settle.

## Risk for the owner: LyreBird's launcher timeouts
- `LyreBird.cs` gives the engine:
  - `ShutdownGrace` 20 s, plus `StdinGrace` 10 s, to exit;
  - `Unload` 30 s for an unload.
- With the lease, a quit or unload can wait for VoxPop's current section, then the settle:
  typically about 2-3 s, at most 120 s when memory doesn't come back.
- If that is longer, the launcher's last-resort kill (untouched, §11.1) ends the engine. Its exit
  then releases the lease and cuts the settle hold short.
- §11.1 keeps the launcher out of scope. Left for the owner.

## Test files beyond §11.2's table
- **`test_scheduler.py`:** a new phase-and-cancel test, and the idle-unload test above.
- **`test_worker_fake.py`'s own `paths` fixture** now has `gpu_lease_dir=<scratch>/lease`, as
  §11.1 item 7 says for `paths`. The default, `<app home>/tmp/fake-gpu-lease`, lies inside
  `tmp_dir`, which `test_cancel_mid_generation_keeps_the_worker` checks is empty.
- **`test_main.py`** is unchanged. Its engines share the tool's `$run/lease`; they run one after
  another, and the suite passes.

## §11.2 sizes
Against §11.2's estimates:

| File | Lines added | Estimate |
|---|---|---|
| `worker_client.py` | about 580 (−78) | ~120 |
| `gpu_worker.py` | about 230 | ~40 |
| `scheduler.py` | about 33 | ~15 |
| `test_worker_fake.py` | about 510 | ~80 |

The extra comes from the cancellation-safe acquire, the exit hold, the settle inputs, the
`LeaseFd` class, and C7-C9 with their helpers.

## Names
- Holder notes name the host `gpu-worker-<backend>`.
- The purposes are `load`, `generate`, `unload`, `teardown` and `settle`.
