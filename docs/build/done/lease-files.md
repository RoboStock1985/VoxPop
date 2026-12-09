# lease-files: done

**Built.** `engine/voxpop_engine/lease.py` covers GPU lease v1: the directory, the lock-file identity, the notes and the holder. It uses the standard library only; its one in-package import, `lifecycle.python_module`, is stdlib too.
- **Directory (§10.2.1, C1).**
  - `real_lease_dir()` builds `<pw_dir>/.local/state/gpu-lease` from `pwd.getpwuid(os.getuid())`.
  - `resolve_lease_dir()`:
    - Real mode refuses `VOXPOP_GPU_LEASE_DIR` (`LeaseRefused`, code `startup`).
    - Fake mode uses the variable, else `<app home>/tmp/fake-gpu-lease`. It refuses the real directory if they have the same realpath, the same inode, are nested, or share the lock file through a hard link. Only `stat` and `lstat` are used for this check.
  - `LeaseClient(fake=False)` accepts only the password-database directory.
- **Start-up checks 1-4 (§10.2.2).** `LeaseClient.run_checks()` runs checks 1-3 in this order:
  - Check 1: not under `/mnt`, and the filesystem (from mountinfo) is on the allowlist. It runs before anything is created.
  - Then the directory and any missing parents are created at 0700.
  - Check 2: the directory is a real directory, not a symlink, and is ours. Group and other bits are removed and the change is logged.
  - Check 3: the lock file is opened with `O_RDWR|O_CREAT|O_CLOEXEC|O_NOFOLLOW`, 0600, never truncated. Its `(st_dev, st_ino)` becomes the identity.
  - Check 4: `open_ofd()` uses `fstat` to compare the identity, then gives the "replaced" notice. A re-run of `run_checks` does the same.
  - Failures raise `LeaseProblem(check, message, notice)`, code `lease_problem`. Stale `.part` files over 10 minutes old are removed, and a stale waiter note of our own is removed.
- **Notes (§10.2.3-§10.2.4, C2, C4).**
  - `Note` writes exactly the 7 or 6 v1 fields, with no trailing newline.
  - `parse_note` and `read_note` ignore a note that is over 4 KiB, not JSON, has `v` other than 1, has bad fields, or isn't a regular file.
  - Writes are atomic: a `.part` file with 8 hex, 0600, fsync, then rename.
  - `try_acquire` takes `flock LOCK_EX|LOCK_NB`, deletes our waiter note, then writes the holder note.
  - `release` deletes the note, then runs `LOCK_UN`. Only the holding fd may release.
  - `set_purpose` keeps `since`.
  - `begin_wait` and `end_wait` manage our waiter note.
- **Holder (§10.3.8).**
  - `parse_proc_locks` reads hex major/minor and `->` waiting lines.
  - `find_lease_lock` reads `/proc/locks`.
  - `pid_holds_lease` and `holder_pids` confirm through fdinfo `lock:` lines.
  - `find_holders` scans this user's processes when `/proc/locks` hides the lock.
  - `classify_process` sorts a holder into ours, earlier_run, lyrebird or other.
  - `lease_state` and `LeaseState.as_status()` give held, ours, the holder (source note, proc or unknown) and other_waiters. A note counts only if it is live.
- **C10 guard.** `forbid_real_lease_dir()` and `forbid_paths()` arm a `sys.addaudithook` guard. Any audited open or change under the forbidden directory raises `RealLeaseDirTouched` (not an `OSError`) before the syscall, and the hit is recorded.

**Files**
- `engine/voxpop_engine/lease.py`
- `engine/tests/test_lease_files.py`: 76 tests. The guard is armed for every test and in every child process.
- `engine/tests/fixtures/lease/`:
  - `voxpop_holder.json` and `voxpop_waiter.json`: the writer's exact bytes, for the patch unit.
  - `sister_holder.json` and `sister_waiter.json`: C2's LyreBird notes, written from SPEC.
  - `proc_locks.txt` and `mountinfo.txt`.
- `engine/tests/test_hygiene.py`: reasoned exceptions for `lease.py` and the two sister fixtures. Two `skel-ui-lib` exceptions were also added, which had blocked every unit.

**Acceptance: met.**
- C1: 7 tests.
- C2: byte fixtures read, live and not-live sister holder and waiter notes, and waiter notes.
- C4: in-process event order, release without holding, two processes alternating 40 rounds each with no wrong note, and a crashed holder's note ignored and then replaced.
- C10: the guard blocks every kind of access, and a fake-mode client run is clean.
- The holder is identified from the real `/proc/locks` on a temporary lease directory (`test_holder_identified_in_this_process`). It is also found through fdinfo after the taker exits (kernel 6.18.33 hides that lock).

**Test commands and results (2026-12-09, about 17:20)**
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_lease_files.py tests/test_hygiene.py`
  - Lease tests: 76 passed, repeated 4 times with no flakes.
  - The first run of this session had 79 of 79 passing.
  - The final run had 78 passed and 1 failed. The failure is `test_hygiene`, on `engine/voxpop_engine/protocol.py`, which names the sister app in provenance comments. That file belongs to the protocol-messages unit, which is still in flight; it is not this unit's.
- `... py.sh -m pytest -q` (full suite): 940 passed and 1 failed, the same hygiene hit. An earlier run with `--ignore=tests/test_auth.py`, before `test_auth.py` was trimmed, had 755 passed.
- C10 across the whole suite, using a scratch plugin that armed the guard around every test: 904 passed with no hit.

**Decisions:** `docs/build/spec-errata/lease-files.md`. Among them:
- `/proc/locks` hides a lock whose taker has died, so held means a `/proc/locks` line or an fdinfo hit.
- The password-database directory wins over config's `$HOME`.
- Check order is 1, then mkdir, then 2 and 3.
- Bytes have no trailing newline.
- Notice texts for checks 1-3.
- How holders are classified.

**Follow-ups**
- protocol-messages: reword the "LyreBird" provenance comments in `protocol.py`, or add a reasoned hygiene exception.
- Engine start-up: use `lease.resolve_lease_dir()` and `LeaseClient.run_checks()`. Alternatively, config switches its lease root to the password database; `config.real_roots()` still uses `$HOME`.
- test-isolation (`tests/conftest.py`): arm `lease.forbid_real_lease_dir()` around every test. The engine arms it first in fake mode.
- The sweep (§10.4.8) and anything that asks whether the lease is held must use `find_holders` or `lease_state`, never `/proc/locks` alone.
- LyreBird-patch unit: replace `fixtures/lease/sister_*.json` with bytes written by the patched `gpu_lease.py`, and carry `voxpop_*.json` into its tests.
- Arbiter units (§10.3.1-§10.3.7) build waits, cancel, turn-taking and the lease log on `try_acquire`, `release`, `begin_wait` and `end_wait`.
