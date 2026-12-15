# launcher-selftest (done)

Built: the SelfTest in launcher/VoxPop.cs (the skeleton already had checks 1-10, 13, 15) now has all 15 checks of SPEC 4.12:
engine-start roots must all lie under the throwaway root (check 4), power suspend/resume (11), no-secrets-in-logs scan of the
launcher and engine logs for secret, nonce and health token (12), no-leftovers via ui/e2e/wsl-procs.sh in list mode (14).
Added `EngineApi.Secret`; report column widened. Fixed launcher's shutdown body (see errata).

Files: launcher/VoxPop.cs (edited), launcher/VoxPop.exe (built), docs/build/spec-errata/launcher-selftest.md.

Tests: build.ps1 OK (0 warnings); `VoxPop.exe --selftest` exit 0, 15/15 PASS in 6.2 s (fake worker, port 8694, /tmp/vp-selftest-<hex>).

Decisions: see errata (shutdown body `mode`; log scan timing).

Follow-ups: engine/SPEC owner: reword SPEC 4.10 step 3 to the `mode` body. Dependency follow-ups: none were meant for this unit.
