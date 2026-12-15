# lb-patch-lease: done

**Built.** Part 1 of the LyreBird GPU-lease patch (SPEC §11.1 items 1, 5 and 7; §11.2 rows
`gpu_lease.py`, `config.py`, `__main__.py`, `conftest.py` and `test_gpu_lease.py`). It was built
and tested only in a throwaway clone; LyreBird itself (`c:\repos\MusicPrompter`) was never
written to and is still clean at b9f631f.

**The tool: `tools/lyrebird_patch.sh` (SPEC §11.4).** Dev-only; it runs inside WSL.
- `prepare`:
  - makes a fresh `git clone --no-hardlinks` of LyreBird at b9f631f in
    `/var/tmp/vp-lyrebird-patch-<random>/`, with no remote;
  - applies every saved part in order;
  - builds a throwaway uv environment from the clone's `engine/lock.txt`, without torch, CUDA or
    audiocraft and its model libraries, and checks that torch doesn't import;
  - points `/var/tmp/vp-lyrebird-patch-current` and `/tmp/vp-lyrebird-patch-current` at the clone.
- `test [pytest args]`:
  - runs LyreBird's fake suite in the clone, with a temporary `HOME`, `LYREBIRD_HOME`,
    `LYREBIRD_GPU_LEASE_DIR` and `--basetemp`;
  - sets `PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider`;
  - fails if the real lease directory or its lock file changed during the run (C10's backstop
    for child processes).
- `save-part <n>` saves the clone's changes on top of b9f631f and parts 1..n−1 as
  `docs/build/lyrebird-patch/part-<n>.diff`. It works in scratch indexes, makes no commits, and
  checks the round trip.
- `path` prints the current clone. `clean` removes older clones and leftover test directories.

**The patch: `docs/build/lyrebird-patch/part-1.diff`.** 5 files, +1,735 −15.
- **`engine/lyrebird_engine/gpu_lease.py` (new, 766 lines, standard library only).** The lease v1
  client.
  - Paths: `real_dir()` comes from the password database; `fake_dir()`; `is_real_dir()` compares
    by realpath or inode.
  - `GpuLease(directory, fake=, app="lyrebird")`. Fake mode refuses the real directory, and real
    mode accepts only it.
  - `check()` runs the §10.2.2 start-up checks:
    - not under `/mnt/`, on ext4, xfs, btrfs or tmpfs (read from mountinfo);
    - the directory is created 0700, is the user's own and is not a symlink;
    - the lock file is created 0600 with `O_CREAT|O_CLOEXEC|O_NOFOLLOW`, and fixes the lease
      identity;
    - stale `.part` files and this app's stale waiter note are removed.
  - `open()` gives one OFD per worker and checks it against the identity; a replaced lock file is
    refused. `close()` refuses the fd that holds the lease.
  - Notes: holder and waiter notes are written atomically. Readers validate them (4 KiB limit,
    `v` 1, field types, unknown fields ignored, no symlinks or FIFOs) and check that they are
    live through `/proc/locks` and fdinfo.
  - `acquire(fd, host=, purpose=, cancel=, on_wait=)` (§10.3.4, §10.3.7):
    - turn-taking first: it yields to another app's live waiter for up to 2.0 s, unless the live
      holder note names that app;
    - then it tries with poll gaps from 0.1 s, ×1.5 each time, up to 1.0 s;
    - the first failure writes the waiter note;
    - the holder is re-read every 1.0 s, and `on_wait` is called on every change;
    - a cancel wakes the wait at once;
    - it has no timeout, refuses to run on the event loop, and logs its waits.
  - `release()` deletes the holder note before `LOCK_UN`. `set_purpose()` keeps `since`.
  - `waiting_phase(holder)` returns "Waiting for the GPU: VoxPop is using it".
  - `settle(query, before_mb=, worker_mb=)` applies §10.9.5's flat and released rules. At the
    120 s deadline it warns and returns, because LyreBird has no wedged state.
- **`config.py`:**
  - `GPU_LEASE_ENV`;
  - `Paths.gpu_lease_dir` (None), with a `Paths.lease_dir` property: a hand-built `Paths` gets
    the app home's fake directory;
  - `default_paths(..., fake=False)` resolves the override, else the fake directory, else the
    real one. It refuses an override that is relative or names the real directory.
- **`__main__.py`:**
  - `resolve_paths(args)`: a real engine refuses `LYREBIRD_GPU_LEASE_DIR` with `LB_ERROR`
    `startup`, before any folder, sweep or pidfile;
  - `--fake` uses the override or `<app home>/tmp/fake-gpu-lease`;
  - the start-up log line names the lease directory.
- **`tests/conftest.py`:**
  - `paths` uses `<tmp>/lease`;
  - an audit hook, with the autouse fixture `real_gpu_lease_guard`, refuses and reports any open
    or change under the real lease directory (C10).
- **`tests/test_gpu_lease.py` (new, 48 tests):**
  - C1: the password database, fake and test refusals including a symlink, and the real-mode
    refusal end to end through `main()`;
  - C2: VoxPop's own fixture bytes are read; our writer gives exactly the bytes VoxPop's tests
    carry for LyreBird, which a one-off check confirmed against VoxPop's fixture files; live,
    dead, reused, misnamed, symlinked and FIFO notes;
  - C3: in one process, across processes and through `pass_fds`;
  - C4: the write and delete order checked against the lock, plus a cross-process watcher during
    C5;
  - C5: two processes, 4 sections of 0.3 s each, strict alternation with handovers under 2.0 s;
  - C6: cancels at 0, 0.6 and 2.6 s and while yielding, all ending in milliseconds with the note
    deleted;
  - C10: the guard refuses the real directory, also through a symlink;
  - also: the start-up checks, the exact poll gaps on a fake clock, the holder reports and logs,
    turn-taking's limits, and settle.

**VoxPop files**
- `tools/lyrebird_patch.sh` (finished from the earlier cut-off run's partial work).
- `docs/build/lyrebird-patch/part-1.diff` (new).
- `engine/tests/test_hygiene.py`: an exception for `tools/lyrebird_patch.sh`, keyed through the
  file's own name fragments so that it passes its own scan.
- `docs/build/spec-errata/lb-patch-lease.md`.

**Acceptance: met.** In a fresh throwaway clone with part 1 applied, LyreBird's whole fake suite
passes, with the new `gpu_lease.py` and C1–C6 and C10. `part-1.diff` is saved.

**Test commands and results (2026-12-10, about 03:30)**
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh prepare`:
  exit 0. It made a fresh clone `/var/tmp/vp-lyrebird-patch-TpZN1VwS`, applied part 1, and
  reused the env `~/.cache/vp-lyrebird-patch/env-5c8dfd835cdd`.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh test`:
  **1042 passed** in 167.7 s, exit 0.
  - That is the 994 existing tests plus 48 new ones. The baseline before the patch was 994
    passed.
  - The real lease directory was untouched: absent before and after.
  - No `__pycache__` was left behind.
  - The same result came from an earlier fresh clone before a cosmetic edit to the script's
    message, and from the working clone.
- `tests/test_gpu_lease.py` alone passed 48 of 48 in 5 runs, about 12 s each.
- `py.sh -m pytest -q tests/test_hygiene.py` (VoxPop): the new tool passes. The test still fails
  on two hits that were already there, in committed files of other units (see Follow-ups).
- LyreBird: `git -C /mnt/c/repos/MusicPrompter status --porcelain` is empty, and HEAD is b9f631f.

**Decisions** (details in `docs/build/spec-errata/lb-patch-lease.md`)
- Clones live in `/var/tmp` (`/tmp` is a tmpfs emptied when the distro stops), and the `/tmp`
  alias is kept.
- The env is a deny-listed `--no-deps` install, cached by hash.
- Parts are applied in order and built in scratch indexes.
- `Paths.gpu_lease_dir` defaults to the fake directory, never the real one.
- The real-mode override refusal lives in `__main__`. `default_paths` accepts the override for
  tests, but never the real directory.
- C10 is enforced by an audit hook in conftest, plus the tool's fingerprint.
- LyreBird writes compact JSON notes, the bytes VoxPop's fixtures expect.
- `acquire` and turn-taking follow VoxPop's lease-locking decisions.
- `settle` sits in `gpu_lease.py`.
- Start-up check failures raise `LeaseError`.

**Follow-ups**
- **From dependencies:**
  - lease-locking: "LyreBird's `gpu_lease.py` follows the same §10.3.4 and §10.3.7 rules" is
    **done**. "C5 sections of at least 0.3 s" is **done** in LyreBird's own C5. For
    `tools/lease_conformance.py`, it is **left to lb-patch-diff**.
  - skel-repo: "later units add exceptions with reasons" is **done** for
    `tools/lyrebird_patch.sh`.
- **lb-patch-worker (part 2):**
  - In `worker_client.py`, use `GpuLease(paths.lease_dir, fake=self.fake)`, with one `open()`
    per worker passed with `pass_fds` and `LB_LEASE_FD`.
  - Put `acquire(..., cancel=, on_wait=)` and `release()` around load, generate and unload. Run
    the wait off the event loop (it raises on the loop), on an `lb-` named thread.
  - Teardown: `set_purpose("teardown")`, then `"settle"`, with
    `settle(gpu.query_gpu, before_mb=, worker_mb=)`. Release after it, then `close()` the fd.
  - Show `waiting_phase(holder)` from `on_wait` as the job phase. Set the cancel event on job
    cancel, Stop now and shutdown.
  - Decide how a `LeaseError` reaches the job.
  - Add C7–C9.
  - Note: `test_main.py`'s engines inherit `LYREBIRD_GPU_LEASE_DIR` from the tool, so every fake
    engine in a run shares `$run/lease`. Pop it in `EngineProcess`, as `LYREBIRD_HOME` is popped,
    if each should use its own `<home>/tmp/fake-gpu-lease`.
- **lb-patch-diff:**
  - `tools/lease_conformance.py` can load the clone's `engine/lyrebird_engine/gpu_lease.py`
    directly (standard library only): `GpuLease(dir, fake=True, app=...)`, `open()`,
    `acquire(fd, host=, purpose=, cancel=)` and `release(fd)`. The clone is
    `lyrebird_patch.sh path`, or `/tmp/vp-lyrebird-patch-current`, which every tool command
    re-makes.
  - `make-diff`: the parts concatenated equal `git diff b9f631f` of a prepared clone.
  - Consider `*.diff text eol=lf` (or `-text`) in `.gitattributes`, so a Windows checkout of
    `patches/lyrebird-gpu-lease-v1.diff` stays applyable. `prepare` already strips CRs from the
    parts.
- **Hygiene, for skel-launcher and kit-buttons-fields (or `m0-fake-exit`):**
  `engine/tests/test_hygiene.py` fails on `setup/make_icon.py:311` ("# Encoders (LyreBird …)")
  and `ui/src/kit/fields.tsx:130` ("… (LyreBird controls.tsx behaviour)"). Both are committed in
  4bbbbcc and are not this unit's files. Reword them, or add exceptions.
- **Owner:**
  - Review part 1 before lb-apply (the full diff comes from lb-patch-diff).
  - The short-section turn-taking refinement proposed in lease-locking's errata is not adopted
    here either: it changes the shared protocol.
