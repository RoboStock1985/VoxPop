# lb-patch-worker: done

**Built.** Part 2 of the LyreBird GPU-lease patch, covering:
- SPEC §11.1 items 2–4 and 6;
- the §11.2 rows `worker_client.py`, `gpu_worker.py`, `scheduler.py` and `test_worker_fake.py`;
- C7–C9 (§11.3).

It was built and tested only in a throwaway clone. LyreBird itself (`c:\repos\MusicPrompter`) was
never written to and is still clean at b9f631f. LyreBird's kill paths are untouched.

**The patch: `docs/build/lyrebird-patch/part-2.diff`.** It applies on b9f631f plus part 1, and
changes 6 files, +1,346 −78.
- **`engine/lyrebird_engine/worker_client.py`: engine-held locking.**
  - Each worker gets its own OFD on the lease file, from `GpuLease.open()`. It is passed with
    `pass_fds` and `LB_LEASE_FD`, and only the engine calls `flock` on it.
  - `load`, `generate` and `unload` each run in a section:
    - the section lock is taken first;
    - then the lease, through the worker's OFD, on an `lb-lease-<pid>` thread, before the
      command lock, so `ping` is never held up;
    - then the command lock and the command. Its timeout starts when it is sent, after the
      lease was acquired (item 6);
    - the non-fatal answer releases the lease. If the caller gave up, the late answer does.
  - A fatal error or the worker's exit never releases the lease.
  - `stop()` takes the lease (`teardown`) before `shutdown`, or keeps the running command's
    section.
  - After the exit of any worker that used the GPU, the lease is kept, or taken at once without
    turn-taking (`settle`). It is held until the reap and `gpu_lease.settle` have passed; then it
    is released and the OFD closed.
  - `stop()`, `kill()` and the next spawn wait for that hold.
  - Waits end on `cancel(req_id)`, on `cancel_lease_waits()` (the job's cancel, Stop now,
    shutdown) and on `stop()`. A called-off `load` or `unload` raises `LeaseWaitCancelled`.
  - `set_lease_listener()` gets "Waiting for the GPU: VoxPop is using it".
  - A `LeaseError` becomes `WorkerError("lease")`.
  - `WorkerPool` shares one `GpuLease` among its clients.
- **`engine/lyrebird_engine/gpu_worker.py`: worker rules.**
  - `LeaseFd`: at start-up, after argument parsing and before torch, it checks
    `LB_LEASE_FD`: open, a regular file, named `nvidia0.lock`, and the real directory for a real
    worker (a fake one refuses the real file). A real worker refuses to start without it.
  - It then makes the fd non-inheritable, closes it in forked children with
    `os.register_at_fork`, and sets `multiprocessing` to `spawn`.
  - The worker synchronises before `loaded`, `result`, `cancelled`, `unloaded` and a non-fatal
    `error`. A failing synchronise turns the answer into a fatal `cuda` error.
  - It drains on `shutdown` or stdin EOF. With a CUDA context it takes `LOCK_EX` (one try, then
    polling), never `LOCK_UN`; when its engine is gone, it writes and deletes its own holder note.
- **`engine/lyrebird_engine/scheduler.py`:**
  - the running job's phase shows the waiting text, then the phase it had before;
  - a job's cancel and shutdown call `cancel_lease_waits()`, and `LeaseWaitCancelled` counts as
    interrupted;
  - a `lease` error fails the job and pauses the queue.
- **`engine/lyrebird_engine/gpu_lease.py` (part 1's file):**
  - `acquire(..., yield_turn=True)`;
  - `write_holder_note` and `delete_holder_note`.
- **Tests:** 14 new; 2 existing tests adjusted.
  - `test_worker_fake.py`, 13 tests:
    - its own OFD, locked by the engine;
    - C7;
    - C8, three ways: SIGKILL and a fatal error inside a section, and a death between sections;
    - a worker that never used the GPU, whose stop takes no lease;
    - C9: fork, exec and spawn;
    - `LB_LEASE_FD` refusals;
    - a draining worker's `LOCK_EX`: it waits for VoxPop and never unlocks;
    - the waiting text, `ping` during a wait, and the timeout counted from acquisition;
    - cancels ending waits;
    - the order of synchronise and answers;
    - `RealBackend.synchronize`.
  - `test_scheduler.py`, 1 test: the waiting phase, its restore, and a cancel during a wait.
  - Adjusted: the `paths` fixture in `test_worker_fake.py` gets its own lease directory, and the
    idle-unload test waits for its notice.

**VoxPop files**
- `docs/build/lyrebird-patch/part-2.diff` (new).
- `docs/build/spec-errata/lb-patch-worker.md` (new).
- This done file.

**Acceptance: met.** In a fresh clone with part 1 applied (and part 2), LyreBird's whole fake suite
passes with C7–C9, and `part-2.diff` is saved.

**Test commands and results (2026-12-10, about 04:20)**
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh prepare`:
  exit 0. It made the fresh clone `/var/tmp/vp-lyrebird-patch-H04tgBgJ`, applied part 1 and
  part 2, and reused the env `env-5c8dfd835cdd`.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh test`:
  **1056 passed** in 198.3 s, exit 0.
  - That is part 1's 1042 plus the 14 new tests.
  - The tool's fingerprint of the real lease directory was unchanged; it still doesn't exist.
  - No `__pycache__` was left behind.
  - The same result came earlier from the working clone (202.5 s).
- The new tests passed 4 runs in a row (`-k` subset, about 19 s each).
- VoxPop's `tests/test_hygiene.py` still fails only on the two hits that were already there
  (`setup/make_icon.py:311`, `ui/src/kit/fields.tsx:130`; see part 1's follow-ups). The diffs
  live under `docs/`, which the test exempts.
- LyreBird: `git -C /mnt/c/repos/MusicPrompter status --porcelain` is empty, and HEAD is b9f631f.
- Clean-up: `lyrebird_patch.sh clean` removed the older clones. The current fresh clone (parts 1
  and 2) is kept for lb-patch-diff.

**Decisions** (details in `docs/build/spec-errata/lb-patch-worker.md`)
- A section lock and a per-OFD lease lock, because part 1's `acquire` returns True through the
  OFD that already holds the lease.
- A worker that never had a section takes no lease and no settle when it stops or exits.
  Likewise, the worker's drain takes `LOCK_EX` only with a context.
- Settle's inputs:
  - `before_mb`: the client's own readings, after each section and before `shutdown`;
  - `worker_mb`: the worker's last `vram_reserved_mb`;
  - fake mode: a simulated card and 10× shorter timings.
- The exit hold doesn't yield its turn (`yield_turn=False`).
- The worker also synchronises before `cancelled`. A failed synchronise is fatal.
- A bad `LB_LEASE_FD` is LyreBird's existing start-up failure, with no new protocol code. A fake
  worker started without the fd runs unleased.
- `LeaseError` reaches the job as `WorkerError("lease")`: the job fails and the queue pauses.
- `LeaseWaitCancelled` is new, and `cancel_lease_waits()` uses an epoch.
- Waits run on daemon `lb-lease-<pid>` threads. The settle runs to its end on
  `lb-lease-settle-<pid>`.
- `stop()`, `kill()` and spawning wait for the exit hold.

**Follow-ups**
- **From lb-patch-lease, for this unit:**
  - Done: `GpuLease(paths.lease_dir, fake=…)` with one `open()` per worker, passed with
    `pass_fds` and `LB_LEASE_FD`.
  - Done: `acquire` and `release` around `load`, `generate` and `unload`, off the event loop on
    `lb-` threads.
  - Done: the teardown sequence `teardown` → `settle` → release → `close()`.
  - Done: `waiting_phase` shown as the job phase, and cancel events set on a job's cancel, Stop
    now and shutdown.
  - Done: the `LeaseError` decision.
  - Done: C7–C9.
  - Left: "pop `LYREBIRD_GPU_LEASE_DIR` in `test_main.py`'s `EngineProcess`". Those engines run
    one after another and share the tool's `$run/lease` without trouble, and the suite passes.
    Nobody needs to act unless a later unit wants each engine isolated.
- **lb-patch-diff:**
  - LyreBird's SPEC text should cover:
    - `LB_LEASE_FD` and the worker's start-up checks;
    - the `lease` error (job failed, queue paused);
    - `LeaseWaitCancelled` and the "Waiting for the GPU: …" phase;
    - synchronise before answers (including `cancelled`);
    - the drain's `LOCK_EX` (only with a context, never `LOCK_UN`);
    - the exit hold and the fake-mode settle timings;
    - the launcher-timeout risk below.
  - For `tools/lease_conformance.py`'s C7 across both implementations, there are two routes:
    - drive the clone's `gpu_lease.GpuLease` directly: `acquire(purpose="teardown")`, then
      `set_purpose("settle")`, `settle(...)` and `release`;
    - or run a fake `WorkerClient` from the clone: `WorkerClient(Paths(app_home=…,
      library_root=…, gpu_lease_dir=dir), fake=True, log=…, gpu_query=…, settle_timing=…)`,
      then `ensure_model` and `stop`. It accepts an injected `gpu_query` and `settle_timing`.
  - `make-diff`: parts 1 and 2 (and 3) concatenated.
  - Part 2 also changed part 1's `gpu_lease.py`: `yield_turn`, `write_holder_note` and
    `delete_holder_note`.
- **Owner:**
  - Review part 2 with part 1 before lb-apply.
  - Launcher timeouts: `ShutdownGrace` is 20 s plus `StdinGrace` 10 s, and `Unload` 30 s. A quit
    or unload now also waits for VoxPop's current section and the settle (about 2–3 s, at most
    120 s). The launcher's last-resort kill could cut the settle hold short. The launcher is out
    of §11.1's scope.
  - Optional refinement for part 1's `acquire`: try at once before reporting a holder note that
    has gone. This would avoid a moment of "another app is using it" when VoxPop releases.
- **Hygiene, unchanged from part 1, for skel-launcher and kit-buttons-fields (or
  `m0-fake-exit`):** the two pre-existing `test_hygiene.py` hits.
