# M0's fake exit: the record

Unit `m0-fake-exit`, 2026-12-15, about 21:05–22:00. This is the record of PLAN §15 M0's "Done
when", **fake part**: each check, how it was proved, and what is left to the owner.

The GPU part of "Done when" (the parity smoke test, the golden set, NQ's placement and the window-2
spike verdicts) belongs to the GPU units and is not covered here. The environment self-checks are
recorded by the environment units (`spec-errata/m0-fake-exit.md` #2).

**Verdict: the fake part of M0's exit is met, except the owner's double-click (D17), which is
pending.**

## The checks

| # | PLAN §15 "Done when" (fake part) | How it was proved | Result |
|---|---|---|---|
| 1 | On fakes, the desktop icon starts VoxPop | `setup/install.ps1 -Fake` built the UI, the icon and the launcher, wrote the shortcut to `VoxPop.exe --fake`, and ran `VoxPop.exe --selftest` | **pass**: exit 0; shortcut checked; self-test passed (below) |
| 1a | …the owner's double-click | Left to the owner (D17); see "The owner's pending check" | **pending (owner)** |
| 2 | A line runs end to end: fake TTS, fake NQ, a FLAC take with its provenance, shown and played in the UI | `ui/e2e/slice.e2e.ts`: Chrome against a live fake engine, from the Booth page to a played, checked FLAC take, plus the garble variant and "idle at the end". `engine/tests/scenarios/test_slice.py`: the same line through the API (T0). | **pass** (e2e 3/3 in the slice suite; T0 in the full run) |
| 3 | Another app holds the lease | `tests/scenarios/test_fault_foreign_holder.py`; `ui/e2e/status.e2e.ts` (the chip names the other app and its pid, then clears) | **pass** |
| 4 | A CUDA incident | `tests/scenarios/test_fault_cuda_incident.py`; `ui/e2e/status.e2e.ts` (the alert in the admin status and the toast in the window) | **pass** |
| 5 | VRAM never settles | `tests/scenarios/test_fault_vram_never_settles.py` | **pass** |
| 6 | A line crashes its host twice | `tests/scenarios/test_fault_poison_pill.py` | **pass** |
| 7 | A host hangs and is never killed | `tests/scenarios/test_fault_hung_host.py` | **pass** |
| 8 | The engine is killed mid-write | `tests/scenarios/test_fault_engine_killed.py` | **pass** |
| 9 | CPU NQ never creates a CUDA context | `tests/scenarios/test_fault_cpu_nq_no_cuda.py`, `tests/scenarios/test_fault_forked_child.py` | **pass** |
| 10 | No test can reach the real lease, a real model or a paid API | `tests/scenarios/test_fault_isolation_guards.py`, and the suite-wide guards in `tests/conftest.py` | **pass** |
| 11 | Nothing is left running | `tests/conftest.py`'s leftover check after every test and at the end of the session (worker-orphans); the e2e harness's `wsl-procs.sh` after each engine; the self-test's own "no leftovers" check; a `ps` in WSL and a `tasklist` on Windows after all the runs | **pass**: no leftover reported; no VoxPop process on either side |

## Test runs

All three ran one after another (`spec-errata/m0-fake-exit.md` #4).

1. `powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:/repos/VoxPop/setup/install.ps1 -Fake`
   - **Exit 0** in 21 s. Every prerequisite was `ok` (WSL Ubuntu, uv 0.11.21, control env
     `voxpop 0.0.1`, ffmpeg, ffprobe, `run-engine.sh` with no CR, Chrome, Node v24.17.0, csc.exe).
   - UI built; icon generated; launcher built (280 KB, 0 warnings); shortcut created; self-test
     passed.
   - **The shortcut**, read back through `WScript.Shell`:
     - `C:\Users\david\OneDrive\Desktop\VoxPop.lnk`;
     - target `C:\repos\VoxPop\launcher\VoxPop.exe`, arguments `--fake`;
     - working directory `C:\repos\VoxPop\launcher`, icon `VoxPop.exe,0`, window style 1;
     - description "VoxPop: audiobooks and voice-model testing on your GPU (fake engines)".
     - `LyreBird.lnk` is still on the Desktop, untouched.
   - **The self-test** (`%LOCALAPPDATA%\VoxPop\logs\launcher-20261215.log`, 21:09:11–21:09:18Z),
     every check PASS: paths; wsl.exe; Chrome; engine start (ready in 3.1 s on port 8694, fake
     worker, throwaway `/tmp/vp-selftest-53b393dc`); Windows health; auth required (401 without the
     secret); nonce; admin status; host RAM; the relay; power (suspend, then resume); no secrets
     logged; the quit chain (graceful in 2.7 s, exit 0, `VP_EXIT shutdown`); no leftovers; cleanup.
2. `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`
   (run with `-p no:cacheprovider` added, so it writes no `.pytest_cache`)
   - **2804 passed, 1 failed** in 29:27.
   - The one failure is the known flake
     `tests/test_gpu_window_w2.py::test_a_hung_server_is_never_killed` (window2-steps' file). Its
     last assertion, `lab.lock_free()` after the cleanup, fails while pytest itself still holds a
     descriptor of the lease's open file description (worker-orphans' analysis). Run alone 3 times
     afterwards: **2 passed, 1 failed**. It's a GPU-window tooling test, unrelated to the fake
     slice, and is listed for its owner in `followups-open.md`.
   - Every test this record relies on passed.
   - No leftover test processes were reported.
3. `cd /c/repos/VoxPop/ui && npm run e2e`
   - **10 passed, 0 failed** in 1:34: auth (5), slice (3), the status chip with another app
     holding the lease (1), and the incident alert and toast (1).

*Decided by Claude, owner to review:* the T0 suite counts as passing with that one known flake. It
isn't in the slice or the fault tests, it is in another unit's file, it passes on rerun, and its
cause is in the test's cleanup, not in the code under test. Earlier units judged the same flake
the same way (`slice-t0`, `worker-orphans`).

## The owner's pending check (D17)

The double-click is the one part of M0's fake exit that automation can't do for you. The shortcut
now starts VoxPop on fake engines: no model, no GPU work, and a throwaway home and library under
`/tmp` in WSL. Your real library isn't touched.

1. **Double-click "VoxPop" on the Desktop.** The splash should show, then a Chrome app window
   with the Studio, and a VoxPop icon in the tray. The status chip carries a "Fake workers" tag.
2. **The chip says the queue is paused** (a fresh engine starts paused). Click the chip, then
   **Resume**, then press Esc.
3. **On the Booth page**, with the engine on `chatterbox`, type a short line in **Line** and click
   **Perform**.
4. **A take row appears**, first waiting, then with its check passed, within about a minute.
5. **Click "Play take 1".** You should hear a short speech-like fake sound, not real words.
   That's expected on fakes.
6. **Quit from the tray icon.** VoxPop should close cleanly, with no error dialog.

If any step fails, note which one and what you saw; the launcher log is
`%LOCALAPPDATA%\VoxPop\logs\launcher-<date>.log` and the engine log is next to it.

**Afterwards:** leave the shortcut on `--fake` until M1's first real render is due. Then run
`setup\install.ps1` without `-Fake`, which points it back at the real engine
(`spec-errata/m0-fake-exit.md` #1).

## What's still open

The sweep of every done file's follow-ups is in `docs/build/followups-open.md`: the items for the
pending GPU units, engine and UI code, flaky tests, repo and setup, the SPEC owner, the owner's own
steps, and the work deferred to later milestones.
