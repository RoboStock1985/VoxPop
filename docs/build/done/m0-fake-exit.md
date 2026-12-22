# m0-fake-exit (done)

M0's fake exit is proved, except the owner's double-click, which is left pending as D17 says.
`install.ps1 -Fake` succeeded: the desktop shortcut now starts `VoxPop.exe --fake`, and the
launcher self-test passed. The T0 and e2e suites pass. The record lists each PLAN §15 check, with
the owner's pending check and its steps.

## What was done
- Ran `setup/install.ps1 -Fake`. It built the UI, the icon and the launcher, created
  `C:\Users\david\OneDrive\Desktop\VoxPop.lnk` → `VoxPop.exe --fake`, and passed the self-test
  (15 checks, from the engine start to the quit chain and "no leftovers"). I read the shortcut back
  through `WScript.Shell`: every §4.13 property matches. `LyreBird.lnk` is untouched.
- Ran the full T0 suite and the e2e suite, one after another.
- Wrote the record, `docs/build/m0-fake-exit.md`. It maps each "Done when" item (fake part) to its
  proof, gives the test results, and lists the owner's double-click steps.
- Swept the Follow-ups of all 136 done files. I checked each against the code (grep) or a later
  unit's done file, and listed the open ones in `docs/build/followups-open.md`, grouped by who should
  take them: GPU units, engine code, UI and launcher, tests, repo and setup, the SPEC owner, the
  owner's steps, and later milestones. I changed no other unit's files.
- No code changed. No real model was loaded and the real lease wasn't touched. The self-test's
  read-only VRAM query was the only contact with the card (errata 3). There were no paid calls and
  no commits.

## Files
- `docs/build/m0-fake-exit.md` (the record)
- `docs/build/followups-open.md` (the sweep)
- `docs/build/spec-errata/m0-fake-exit.md`
- Side effects of `install.ps1 -Fake`, by design: `ui/dist/`, `assets/generated/voxpop.ico` and
  `voxpop-256.png`, `launcher/VoxPop.exe`, and the Desktop shortcut. None of them shows in
  `git status`.

## Tests
- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:/repos/VoxPop/setup/install.ps1 -Fake`:
  **exit 0** (21 s). Shortcut `created`; self-test `passed`.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`
  (with `-p no:cacheprovider`): **2804 passed, 1 failed** (29:27).
  - The failure is the known flake `test_gpu_window_w2.py::test_a_hung_server_is_never_killed`
    (window2-steps' file; worker-orphans and slice-t0 saw it too). Run alone 3 times afterwards: 2
    passed, 1 failed.
  - *Decided by Claude, owner to review:* the suite counts as passing. That test isn't in the slice
    or the fault tests, it isn't this unit's file, and its cause is the test's own cleanup.
  - No leftover test processes were reported.
- `cd /c/repos/VoxPop/ui && npm run e2e`: **10 passed, 0 failed** (1:34).
- Afterwards no VoxPop process was running in WSL (`ps`) or on Windows (`tasklist`).

## Decisions (details in `spec-errata/m0-fake-exit.md`)
1. The Desktop shortcut stays on `--fake` until the owner has double-clicked it and M1's first real
   render is due. Then `install.ps1` without `-Fake` restores the real one.
2. The fake part of "Done when" is: the icon, the line end to end, the fault tests, the isolation
   guarantee, and nothing left running. The environment self-checks are recorded by the env units.
3. The self-test's read-only VRAM query is allowed for a non-GPU unit.
4. The three acceptance commands run one after another, because the self-test and e2e both use
   port 8694.
5. The T0 suite passes with one known flake in another unit's file (above).

## Follow-ups
- **Dependencies' follow-ups:**
  - **Done:**
    - worker-orphans' "the conftest leftover check … m0-fake-exit can rely on it" (check 11);
    - install-ps1's "the `-Fake` shortcut path was not exercised";
    - the "full-suite run once other units are quiet" asked by fault-fork-cpu-isolation,
      fault-engine-killed, fault-foreign-holder, fault-cuda-incident and fault-vram-poison;
    - the "or the m0-fake-exit sweep" hygiene items (suite-green had already fixed them).
  - **Left:** everything else, listed in `docs/build/followups-open.md`. That includes
    worker-orphans' flaky w2 test (window2-steps owner) and its fake ASR hang and SPEC items.
- **Owner:** the double-click check in `docs/build/m0-fake-exit.md` ("The owner's pending check").
- **Before the GPU units, worth doing first** (from the sweep):
  - register `gpu.versions`, `gpu.idle_baseline` and `gpu.wedged_at` in `settings.py`;
  - put the adapter's `engine` block in `gpu_worker`'s `done`;
  - point `spike_zonos3.py`'s ggml `LD_LIBRARY_PATH` at CUDA 13.3.
- **New, minor:**
  - `test_slice.py`'s SSE reader thread raises on close (a warning, not a failure);
  - `test_openapi` warns of duplicate operation ids for the `HEAD` routes.
