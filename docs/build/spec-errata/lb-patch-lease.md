# Spec errata: lb-patch-lease (LyreBird patch, part 1)

Decided by Claude while the owner was away ("make sensible decisions without asking"). Each entry
gives the SPEC section, the problem and the decision.

## §11.4: where the throwaway clone lives
- **Problem:** §11.4 puts the clone in `/tmp/vp-lyrebird-patch-<random>/`. In this distro `/tmp` is
  a tmpfs, emptied whenever the distro stops, which can happen between two `wsl.exe` calls once
  nothing runs in it. A clone (and the part being built in it) could vanish between `prepare`,
  `test` and `save-part`.
- **Decision:** clones live in `/var/tmp/vp-lyrebird-patch-<random>/` (ext4, persistent).
  `/var/tmp/vp-lyrebird-patch-current` points at the newest one, and so does
  `/tmp/vp-lyrebird-patch-current`, which every command that finds the clone re-makes when it is
  missing. `tools/lyrebird_patch.sh path` prints the clone's directory. `clean` removes all but
  the current clone.

## §11.4: the throwaway environment
- **Problem:** §11.4 says "uv, from the clone's `engine/lock.txt`, leaving out what the fake suite
  doesn't import, such as torch", but not how the rest is chosen or where it goes.
- **Decision:** the pinned lines of `lock.txt` minus a deny list are installed with
  `uv pip install --no-deps` into a Python 3.12 venv. The deny list is the torch and CUDA stack and
  the model libraries only real mode imports (audiocraft and what only it needs). The env is
  checked: the engine's basics import, and torch does not.
- It is cached in `~/.cache/vp-lyrebird-patch/env-<hash of the filtered pins>` and reused by later
  clones with the same lock. It is still throwaway in §11.4's sense: it is never LyreBird's own,
  and deleting it only costs a rebuild.

## §11.4: `test`
- `test` runs the fake suite in the clone's `engine/` with:
  - `HOME`, `LYREBIRD_HOME` and `LYREBIRD_GPU_LEASE_DIR` pointing into a temporary run directory;
  - `--basetemp` in that directory;
  - `PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider`.
- Extra arguments go to pytest.
- *Added:* a C10 backstop for child processes, which the in-process audit guard can't see. The
  real lease directory and its lock file are fingerprinted (identity, mtime and ctime) before and
  after the run, and the command fails if either changed.
- The real directory is only `stat`ed, never opened. It doesn't exist on this machine yet.

## §11.4: `save-part <n>` and the parts
- **Problem:** the unit plan splits the patch into parts 1–3 (`docs/build/lyrebird-patch/part-<n>.diff`),
  but §11.4 only defines the final diff.
- **Decision:** part `n` is the clone's working tree against b9f631f plus parts 1..n−1. Both
  sides are built in scratch git indexes, so the clone gets no commits. `.gitignore` applies, the
  diff is binary-safe, and it is checked by a round trip before it is saved.
- `prepare` applies every saved part in order, with CRLF stripped, so a Windows checkout can't
  break a part.
- `save-part n` refuses when:
  - part n+1 exists;
  - the clone was prepared without parts 1..n−1;
  - any of those parts changed since `prepare`.
- The concatenation of the parts is the patch. `lb-patch-diff` turns it into
  `patches/lyrebird-gpu-lease-v1.diff` with its cover text.

## §11.2 `config.py`: `Paths.gpu_lease_dir`
- **Problem:** `Paths` is built by hand in many tests (`Paths(app_home=…, library_root=…)`). A
  default of "the real directory" would hand every such test the real lease directory once part 2
  wires the worker to the lease.
- **Decision:** `gpu_lease_dir: Path | None = None` plus a `lease_dir` property. This is
  LyreBird's own `install_home`/`installs` pattern.
  - `None` means `<app home>/tmp/fake-gpu-lease`, so a hand-built `Paths` never names the real
    directory.
  - Only `default_paths()` for a real engine does. `default_paths()` gains a keyword `fake=False`.

## §11.1 item 7: where `LYREBIRD_GPU_LEASE_DIR` is refused
- **Problem:** "accepted only with `--fake` or in tests". `default_paths()` can't tell a test from
  a real engine, and the suite runs with the override set (§11.4).
- **Decision:**
  - `default_paths()` accepts the override in any mode. It raises `ValueError` when the override
    is relative or names the real directory: same `realpath`, inside it, or the same
    `(st_dev, st_ino)`.
  - The real-mode refusal is in `__main__.resolve_paths()`. It runs right after argument parsing,
    before any folder, sweep or pidfile, and gives `LB_ERROR` code `startup`.
  - `--fake` with no override uses `<app home>/tmp/fake-gpu-lease`.
  - `GpuLease(directory, fake=True)` refuses the real directory again. `GpuLease(..., fake=False)`
    accepts only the real one.

## §11.2 `conftest.py`: "a check that the real one is never opened"
- **Decision:** an audit hook (`sys.addaudithook`) that conftest installs for the session, and an
  autouse fixture `real_gpu_lease_guard`.
- The hook refuses, before the call happens, any audited open or change under the real
  directory: `open`, `os.listdir`, `os.scandir`, `os.mkdir`, `os.chmod`, `os.chown`, `os.remove`,
  `os.rmdir`, `os.rename`, `os.link`, `os.symlink` (its new name only), `os.truncate`, `os.utime`
  and `shutil.rmtree`.
- The path is checked three ways: lexically; through symlinked parents; and through a final
  symlink, for the events that follow one. Removing a symlink that points there is allowed.
- The fixture fails a test that touched the directory, even one that swallowed the refusal.
- `stat` is not audited, so `is_real_dir()` can still compare inodes.
- Child processes aren't covered by the hook. For them, the protection is by construction (fake
  mode can't resolve the real directory) and the tool's before/after fingerprint.
- About 50 lines, against §11.2's estimate of about 15.

## §10.2.3 and §11.3 C2: note bytes
- **Finding:** VoxPop writes notes with `json.dumps` default separators (`{"v": 1, "app": …}`).
  The LyreBird byte fixtures VoxPop's tests carry (`engine/tests/fixtures/lease/sister_*.json`)
  are compact JSON (`{"v":1,"app":"lyrebird",…}`).
- **Decision:** LyreBird writes compact JSON, exactly those fixtures' bytes. Its tests assert the
  match and carry VoxPop's own fixture bytes as constants. Both readers parse JSON, so interop
  doesn't depend on the spacing.

## §10.3.4 and §10.3.7 in `gpu_lease.py`: same rules as VoxPop's `lease.py`
Following lease-locking's decisions, so the two apps behave alike:
- the holder note counts for turn-taking only when it is live (§10.2.3);
- a lease seen free when the holder is re-identified is tried at once;
- a cancel before the first try means no try;
- `acquire` has no timeout and returns False when cancelled.
- A wait on the event loop raises `LeaseError`. The caller runs waits on its own thread. Naming
  that thread `lb-lease` is left to part 2.
- The lease held through another of this engine's own OFDs (VoxPop's `arbiter_overlap`) is
  logged as a warning, and then waited for like any other wait.
- The short-section turn-taking limit VoxPop recorded applies here too. C5 uses 0.3 s sections.
  The proposed refinement for both apps is still the owner's call.

## §11.1 item 3 and §10.9.5: `settle()` lives in `gpu_lease.py`
- **Decision:** it is standard library only. It takes LyreBird's `gpu.query_gpu`, `before_mb`
  and `worker_mb`, and returns `Settle(outcome, before_mb, after_mb, released_mb, duration_s)`.
- LyreBird has no guard, so "flat but not released" keeps waiting until the 120 s deadline and
  then logs a warning and returns `not_released`. Three failed readings in a row give
  `not_measurable` at the deadline. The caller (part 2) releases afterwards.

## §10.2.2 in LyreBird: start-up checks
- `GpuLease.check()` runs the checks on the first `open()`, in fake mode too, against the fake
  directory. It also removes stale `.part` files and this app's stale waiter note.
- A failure raises `LeaseError` with a message for the log and the job, because LyreBird has no
  paused-lane state. How part 2 surfaces it (failing the job or the worker start) is left to
  part 2.
- The replaced-lock notice mirrors §10.2.2's, with LyreBird named first.

## §11.2 sizes
`test_gpu_lease.py` is about 860 lines, against the estimate of about 250 for C1–C10. Besides
C1–C6 and C10 it covers:
- the start-up checks and a fixture mountinfo;
- note validity;
- the exact poll gaps, on a fake clock;
- the holder reports and logs of a wait;
- turn-taking's limits;
- settle.

Part 2 adds C7–C9.
