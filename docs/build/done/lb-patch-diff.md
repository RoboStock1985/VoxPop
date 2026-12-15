# lb-patch-diff: done

**Built.** Part 3 of the LyreBird GPU-lease patch:
- LyreBird's SPEC text (SPEC §11.1 item 8, §11.2's `docs/SPEC.md` row);
- the cross-implementation conformance script (§11.3);
- the owner's combined diff, with its cover text and the commands around it (§11.4).

Everything was built and tested only in throwaway clones. LyreBird itself
(`c:\repos\MusicPrompter`) was never written to and is still clean at b9f631f.

**The patch's third part: `docs/build/lyrebird-patch/part-3.diff`.** It changes LyreBird's
`docs/SPEC.md`, +118 −4 lines.
- **A new §7.1, "GPU lease v1 (shared with VoxPop)".** It names VoxPop's SPEC §10.2–§10.3 as the
  shared contract; a change to it is lease v2. It covers:
  - the files and start-up checks;
  - isolation;
  - sections (one OFD per worker, `LB_LEASE_FD`, `load`, `generate` and `unload` under the lease,
    timeouts from acquisition);
  - waits (polling, turn-taking, the "Waiting for the GPU: VoxPop is using it" phase,
    `LeaseWaitCancelled`);
  - teardown and crash holds;
  - settle (the fake timings 10× shorter);
  - worker rules (the `LB_LEASE_FD` checks, synchronise before answers including `cancelled`, a
    drain's `LOCK_EX` only with a context and never `LOCK_UN`);
  - the `lease` error;
  - what is unchanged: the kill paths and the launcher-timeout risk.
- **Notes elsewhere:** ground rule 2 (the lease directory and what LyreBird writes there), ground
  rule 7, §2, §4 (the `LYREBIRD_GPU_LEASE_DIR` refusal), §7, §8 (a `gpu_lease.py` entry and the
  new `WorkerClient` members), §12 (the `lease` failure, the waiting phase) and §19 (the lease
  tests).

**`tools/lease_conformance.py` (new): C3, C5 and C7 across both implementations.**
- Each implementation runs in its own agent process. The LyreBird agent loads only the clone's
  `gpu_lease.py`, by path, under the clone's throwaway environment's Python, and imports nothing
  of VoxPop's. The VoxPop agent uses `voxpop_engine.lease` and `incidents.VramSettle`.
- **C3** runs in one process (both implementations loaded) and across processes. Each side's raw
  `LOCK_EX|LOCK_NB` and its own `acquire` are refused while the other holds the lease. Each reads
  the other's holder note, and gets the lease after the other's release.
- **C5:** 5 sections of 0.3 s per app. They must alternate strictly, never overlap, and hand over
  within 2.0 s.
- **C7, in both directions.** A stand-in worker holds the holder's OFD through `pass_fds` and
  drains as both apps' workers do. The holder runs its own teardown: `acquire("teardown")`, then
  `shutdown`, the reap, `set_purpose("settle")`, its own settle at the SPEC's timings, and
  `release`. The checks:
  - the lease was held when `shutdown` arrived;
  - `/proc/locks`, read every 2 ms, never shows it free during the hold;
  - the settle ran between the reap and the release;
  - the waiter got the lease only after the release, having read the `teardown` and `settle`
    notes.
- **C10:** an audit hook in every agent, VoxPop's guard in the script, and a fingerprint of the
  real lease directory.
- A full pass records the tested `gpu_lease.py`'s SHA-256 in the clone's `.git/vp-conformance`,
  for the cover text.

**`tools/lyrebird_patch.sh` (edited): four new commands.**
- **`make-diff`** writes `patches/lyrebird-gpu-lease-v1.diff`:
  - It contains the cover text, then `git diff b9f631f` of b9f631f plus every saved part, built in
    a scratch index. The same parts always give the same file.
  - It refuses a clone with unsaved changes, or one that doesn't hold exactly the saved parts.
  - It checks that the file applies to b9f631f and gives that tree.
- **`check-diff [--no-test] [--keep]`** checks the file as the owner gets it:
  - no CRs, and a cover text of comment lines only;
  - in a fresh clone at b9f631f: `git apply --check`, the apply, the exact parts' tree,
    `apply -R --check`, and LyreBird's whole fake suite;
  - then a read-only look at LyreBird itself: its HEAD, `status --no-optional-locks` and
    `apply --check`.
- **`apply-real`** (for lb-apply):
  - It exits 3 (BLOCKED), with nothing changed, unless HEAD is b9f631f, LyreBird isn't running
    (a WSL process scan and Windows `tasklist.exe`, both read-only), the tree is clean, and
    `apply --check` passes.
  - It applies an LF copy, uncommitted, and checks that `git status` lists exactly the patch's
    files.
  - A re-run finds the applied patch with `apply -R --check` and changes nothing.
- **`test-real`** (for lb-apply) runs the fake suite on the patched tree, as `test` runs it. It
  then fails if the run wrote into the tree, or if `git status` lists other files than the
  patch's.
- **`VP_LB_TARGET`** points `apply-real` and `test-real` at a throwaway clone, for testing them.
- **`test` now also:**
  - fails if the run wrote into the clone's tree (a stamp, then `find -newer`);
  - records `tested=<tree> <summary>` for a whole-suite pass, which make-diff quotes.
- **Paths:** `SRC` falls back to `/mnt/c/repos/LyreBird` once the owner renames the folder.

**The owner's diff: `patches/lyrebird-gpu-lease-v1.diff`** (new; 4,170 lines; 11 files, +3,196
−94).
- **Base:** b9f631f1e09da7482ec680e6af02f2380ef49aaa.
- **Files:** `docs/SPEC.md`, `__main__.py`, `config.py`, the new `gpu_lease.py`, `gpu_worker.py`,
  `scheduler.py`, `worker_client.py`, `tests/conftest.py`, the new `tests/test_gpu_lease.py`,
  `tests/test_scheduler.py` and `tests/test_worker_fake.py`.
- **The cover text** (94 `#` lines and a blank line, before the first `diff --git` at line 96)
  gives:
  - what the patch does, and its scope (§11.1 items 1–8, and what is not in it);
  - how to apply, test and revert it (`c:/repos/MusicPrompter` paths, and the LF-copy fallback);
  - how it was tested, with the recorded results for exactly this tree and this `gpu_lease.py`;
  - the residual risks: the kill paths, PDEATHSIG skipping the settle, the launcher timeouts, a
    follow-up SIGTERM-drain patch, and lease v2.

**Other VoxPop files**
- `engine/tests/test_hygiene.py`: exceptions for `tools/lease_conformance.py` and
  `patches/lyrebird-gpu-lease-v1.diff` (keyed through name fragments).
- `docs/build/spec-errata/lb-patch-diff.md`.

**Acceptance: met.**
- The combined diff passes `git apply --check` on a fresh clone at b9f631f, applies to exactly
  b9f631f + parts 1–3 (tree ab01b037), and reverts with `apply -R --check`.
- LyreBird's fake suite passes on it: 1056 passed.
- C3, C5 and C7 pass across the two implementations.

**Test commands and results (2026-12-10, about 05:05; the final run, in order)**
1. `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh prepare`:
   exit 0. It made the fresh clone `/var/tmp/vp-lyrebird-patch-iIwONbzr`, applied parts 1, 2 and 3,
   and reused the env `env-5c8dfd835cdd`.
2. `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh test`:
   exit 0, **1056 passed**, 4 warnings, in 201.5 s.
   - That is part 2's 1056; part 3 changes only the SPEC.
   - The real lease directory was unchanged (it doesn't exist).
   - Nothing was written into the tree, and no `__pycache__` was left.
3. `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/lease_conformance.py --clone /tmp/vp-lyrebird-patch-current`:
   exit 0, **6 of 6 passed**.
   - C3 in one process, and C3 across processes.
   - C5: 10 sections alternated strictly (V L V L …), with handovers of 0.01–0.22 s.
   - C7, VoxPop tearing down: shutdown came 0.020 s after the acquire, the reap at +0.24 s, the
     settle took 2.00 s, and the release came at +2.24 s. There was no gap in 936 `/proc/locks`
     samples. LyreBird read the `teardown` and `settle` notes and got the lease 0.76 s after the
     release.
   - C7, LyreBird tearing down: the same, with 942 samples and VoxPop getting the lease after
     0.74 s.
   - C10.
   - It ran 5 times during the unit, against three different clones, all passing.
4. `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh make-diff`:
   exit 0. It wrote the diff (4,170 lines; parts 1 2 3; tree ab01b037), with both results quoted
   in its cover text.
5. `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh check-diff`:
   exit 0.
   - `apply --check`, the exact tree and `apply -R --check` all pass on a fresh clone.
   - The fake suite there: **1056 passed** in 199.5 s.
   - LyreBird itself, read-only: HEAD b9f631f, the tree clean, and `git apply --check` passes.
   - The `--no-test` re-run printed every step.

**Also run**
- **`apply-real` and `test-real`** ran on a throwaway target (`VP_LB_TARGET=/var/tmp/vp-lyrebird-patch-…`):
  - Blocked (exit 3, nothing changed): HEAD at b9f631f~1, a dirty tree, and a stand-in
    `python -m lyrebird_engine` process.
  - The apply: 11 files, and `git status` showed exactly them.
  - The re-run said "already applied".
  - `test-real` passed `tests/test_gpu_lease.py` (48).
  - A stray file written during a run was caught (exit 1).
  - `apply -R` reverted the tree to clean.
  - A target outside the allowed places was refused.
- **Windows git 2.54** (`autocrlf=true`): in a Windows-side throwaway clone, the diff passes
  `apply --check`, applies, and passes `apply -R --check`.
  - A CRLF copy of the diff fails there (see Follow-ups).
- **`py.sh -m pytest -q tests/test_hygiene.py`:** the two new files pass. The test still fails
  only on the two hits that were already there (`setup/make_icon.py:311`,
  `ui/src/kit/fields.tsx:130`), which belong to other units.
- **LyreBird:** `git -C /mnt/c/repos/MusicPrompter --no-optional-locks status --porcelain` is
  empty, and HEAD is b9f631f.
- **`lyrebird_patch.sh clean`** removed the older clones. The current clone (parts 1–3) is kept
  for lb-apply.

**Decisions** (details in `docs/build/spec-errata/lb-patch-diff.md`)
- LyreBird's SPEC gets a full §7.1 (+118 lines, against the estimate of ~40). Ground rule 1 and
  the `c:\repos\LyreBird` name are left alone.
- The conformance runs in one agent process per implementation, with C3 also in one process. C7
  runs at the lease level, with a stand-in worker and each implementation's own teardown sequence
  and settle. The full engines are covered by each app's own suite.
- The diff is built from the saved parts in a scratch index: it is reproducible and has no date.
- The cover text is all `#` lines, and quotes test results only for the exact tree or file.
- `check-diff` includes the fake suite, and a read-only look at LyreBird itself.
- `apply-real`: exit 3 means blocked; it applies an LF copy, and finds a re-run with
  `apply -R --check`. `VP_LB_TARGET` is for testing these commands only.
- `test` also fails a run that wrote into the tree.

**Follow-ups**
- **From lb-patch-lease, for this unit:**
  - Done: `tools/lease_conformance.py` loads the clone's `gpu_lease.py` directly.
  - Done: `make-diff` is `git diff b9f631f` of every part applied.
  - Done: the C5 sections of at least 0.3 s from lease-locking (the script refuses shorter ones).
  - Investigated, then **left for skel-repo or the owner**: `*.diff` in `.gitattributes`. It's
    needed: a CRLF copy doesn't apply. `.gitattributes` isn't this unit's file. Mitigated by
    `check-diff`'s CR refusal, `apply-real`'s LF copy, and the cover text's fallback.
- **From lb-patch-worker, for this unit:**
  - Done: the SPEC text covers every item it listed: `LB_LEASE_FD` and the worker checks, the
    `lease` error, `LeaseWaitCancelled` and the phase, synchronise including `cancelled`, the
    drain's `LOCK_EX`, the exit hold and the fake settle timings, and the launcher-timeout risk.
  - Done: C7 takes its route 1 (`GpuLease` directly).
  - Done: `make-diff` covers parts 1–3, including part 2's changes to part 1's `gpu_lease.py`.
- **From skel-repo:** the exceptions with reasons are added for this unit's two files.
- **For lb-apply:**
  - Run `lyrebird_patch.sh apply-real`, then `test-real` (the full suite is about 3.5 min, plus a
    `find` over the real tree).
  - Exit 3 means blocked, with nothing changed. The reason is printed, and so are the processes
    found.
  - `apply-real` reads `patches/lyrebird-gpu-lease-v1.diff`. Remake it with `make-diff` (after
    `prepare`, `test` and the conformance run) only if a part changes.
  - The unit's last test, `git -C /c/repos/MusicPrompter status --porcelain`, uses Windows git,
    which may refresh LyreBird's index. That is harmless.
- **For skel-repo, or the owner:** add `*.diff text eol=lf` (or `-text`) to `.gitattributes`, so
  that a Windows checkout of VoxPop keeps the diff applyable.
- **Hygiene, unchanged, for skel-launcher and kit-buttons-fields (or `m0-fake-exit`):** reword
  the two hits that were already there.
- **Owner:**
  - Review `patches/lyrebird-gpu-lease-v1.diff`, with its cover text, before or after lb-apply
    applies it (uncommitted).
  - Still open from the parts:
    - the short-section turn-taking refinement (lease-locking's errata);
    - the optional "try at once before reporting a holder note that has gone" in `acquire`;
    - a SIGTERM-drain follow-up patch.
