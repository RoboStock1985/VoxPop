# launcher-quit: done

Built SPEC §4.10 steps 1-8 in `launcher/VoxPop.cs`, replacing LyreBird's 20/10/5 s escalation and last-resort kill.

- `EngineProcess` parses `VP_STOPPING` (phase, deadline_at, first section label, hung list) and `wedged` from `VP_EXIT`.
- `EngineSession.StopAsync(reason, hooks)`: VRAM before (10 s, abandoned on overrun) -> `POST /admin/shutdown {"reason"}` 5 s
  (on failure close stdin) -> `DrainAsync`: splash "STOPPING VOXPOP" with draining / "Unloading models..." / "Closing...";
  no fixed timeout while a deadline_at is ahead; hung dialog (Keep waiting default; Stop it -> `POST /api/v1/hosts/{h}/decision`);
  backstop (deadline+30 s, or 60 s after step 3: closes stdin, asks; second button closes the Job Object, method `left_running`)
  -> relay stopped -> settled VRAM. Methods: graceful / exited / left_running.
- Receipt: "Released X.X GB VRAM", "(nothing was loaded)" under 51 MiB, "still finishing in WSL", "GPU needs a WSL restart".
- Fake root removed after the balloon, only after a graceful end, only for `^/tmp/vp-(launcher-fake|selftest)-[0-9a-f]{8}$`.
- Removed: KillEngine, EngineCommandLinePattern, KillQuietly, TerminateProcess; nvidia-smi and wsl.exe helpers are abandoned on timeout.
- New `ChoiceForm` (non-modal two-button dialog, dismissed if the engine exits meanwhile) and `StopHooks`.
- `engine/tests/test_launcher_source.py`: comment-stripped T0 scan (no kill path, job closed in exactly two places, chain constants and texts).

Tests: build.ps1 OK (0 warnings); test_launcher_source.py 17 passed; full pytest: 409 passed, with 2 failures from other units'
files: `tests/test_auth.py` cannot import `test_api` (not built yet) and `test_hygiene` flags `ui/` files (not mine).

Follow-ups: confirm the engine's hung-choice route accepts `keep_waiting` (see errata); no live check of the dialogs
(needs the engine's drain with fault injection, SPEC §9 T0 row); selftest passes `null` hooks.
