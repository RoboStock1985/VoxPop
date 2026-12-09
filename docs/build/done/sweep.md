# sweep: done

**Built** (in `engine/voxpop_engine/lifecycle.py`; this replaces LyreBird's SIGKILL-after-5-s path).

**`sweep(paths, *, proc_root, self_pid, progress, times, kill, clock, sleep) -> SweepResult`** (SPEC 10.4.8, 4.5 step 7):
1. **Stale engines of this home.** Each gets SIGTERM, then a wait of up to 90 s, checked every second. `progress(msg)` is called at the start of the wait and every 15 s.
   - One still running and lease-free then gets SIGKILL, which is logged.
   - One still running and holding the lease is never killed: the sweep raises `StaleEngine` (`.code` is `"stale_engine"`, and `.message` is the SPEC text).
2. **Orphaned children** (gpu_host, nq_worker, model_server, helper). Each gets SIGTERM.
   - Lease-involved ones (`holder`, or `waiting`, see errata 3) are left to finish.
   - Lease-free ones get 10 s. Then they get SIGKILL, logged, if they are still lease-free.
3. **State D.** A process in state D 60 s after its SIGTERM is reported wedged.

**Before signalling.** `same_process` (start ticks) is checked before every signal, and `lease_involvement` before every SIGKILL. Every SIGTERM and SIGKILL is logged at WARNING with the pid, role, lease state, reason and command line.

**Other pieces:**
- `lease_involvement(pid, proc_root)` returns `holder`, `waiting` or `free` for the process and its descendants. It only reads `/proc` (fdinfo, plus `lease.find_holders`).
- `Leftovers` covers what the sweep left running:
  - `poll()` returns the processes newly wedged since the last call;
  - `finishing`, `running` and `wedged` list the leftovers;
  - `occupies_tier1` says whether a leftover holds the Tier 1 slot;
  - `status_texts()` gives "a VoxPop host from an earlier run (pid N) is finishing".
- `SweepTimes` holds the timings, and `StaleEngine` is the error.

**Files**
- `engine/voxpop_engine/lifecycle.py`: the sweep, appended, and the module docstring.
- `engine/tests/test_sweep.py`: 13 tests.
- `engine/tests/fixtures/sweep/`:
  - `sister.json`: test 11, sister-app processes that must never match;
  - `leftovers.json`: test 11, leftovers of an earlier run;
  - `descendant.json`: a lease holder below a candidate;
  - `engine.json`: step 1, stale engines;
  - `killed_engine.json`: test 10.
  - Each fixture process states its `expect`: `none`, `term` or `kill`.

**Acceptance: met.**
- **Test 10.** A host whose engine was SIGKILLed mid-section still holds the lease through its OFD. `/proc/locks` hides the lock, but fdinfo shows it. The host gets SIGTERM only and occupies Tier 1 until it has drained and exited by itself. This passes on a fixture and with real processes holding a real `flock`.
- **Test 11.** The sister app's engine and workers (one in a section, holding the lease) never match, and nothing is signalled. A holder gets SIGTERM only. A lease-free leftover gets SIGKILL exactly at its 10 s grace, and the kill is logged at WARNING with the pid, role, command line, "lease free" and the reason. This passes on fixtures and with real processes.
- **Also covered:** a lease-involved stale engine fails the start after 90 s with no kill, with progress lines no more than 30 s apart; a lease-free stale engine is killed at 90 s and then its host at 100 s; a reused pid is not signalled; state D wedges the lane at 60 s.
- **Safety.** World tests replace `os.kill` with a function that fails the test. Real-process tests may signal only pids the test started.

**Tests (2026-12-09)**
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_sweep.py`: 13 passed, 3 runs in a row, about 5 s each.
- `... py.sh -m pytest -q` (full suite): 1171 passed, 1 failed.
  - The failure is `test_hygiene`, on another in-flight unit's files: `voxpop_engine/foreign_apps.py` and `tests/fixtures/guard/{scenarios,tables}.json`.
  - This unit's files are clean.

**Decisions:** `docs/build/spec-errata/sweep.md`. The main ones:
- the host matching follows §4.4, not the `TMPDIR` rule;
- holders are detected by the lock-file name plus fdinfo;
- the `waiting` state protects a draining host;
- helpers are swept like the other children;
- the D rule latches.

**Follow-ups**
- **`__main__` step 7:**
  - call `emit_starting("sweep")`, then `lifecycle.sweep(paths, progress=lambda m: emit_starting("sweep", m))`;
  - map `lifecycle.StaleEngine` to `StartupError(exc.code, exc.message)`;
  - hand `result.leftovers` to the GPU lane.
- **GPU lane, scheduler and status units:**
  - call `leftovers.poll()` about every second until `running` is empty;
  - a newly wedged leftover puts the lane in `wedged` (§10.9.6);
  - `occupies_tier1` blocks Tier 1 (§10.6.1);
  - `status_texts()` goes into the GPU status.
- **The foreign-GPU guard unit:** add `test_hygiene` exceptions for its files, or reword them.
- **M4:** decide how model servers with a CUDA context but no lease fd are protected (errata 5).
