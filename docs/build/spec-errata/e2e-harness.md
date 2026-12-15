# Errata: e2e-harness

- SPEC §9.9.1 / API: the engine's routes are under `/api/v1/` (only `/api/health` is unversioned), nonces are registered at `POST /api/v1/admin/nonces`, the launcher header is `X-VP-Launcher`, and `GET /api/v1/admin/status` returns `{status: {ui_clients, busy, close_behaviour, work, gpu, drain, alerts}}`. LyreBird's suite used `/api/admin/...`, `x-lb-launcher` and a `queue.counts` shape. Decision: auth.e2e.ts follows the engine as built; `engine.api()` takes the full path.
- The sign-in tab list is named `Rooms` (TopBar.tsx), not `Screens`; there is no "Live link" status element. Decision: the suite waits for `ui_clients === 1` after the reload instead.
- §9.9.1 says `VOXPOP_E2E_PORT` and `VOXPOP_E2E_AUTH_PORT` move only to 8691–8693. Decision: `e2ePort()` accepts 8691–8694 (8694 is the default); anything else throws.
- §9.9.1 lists the lease and models dirs in the root. Decision: the harness makes `/tmp/vp-e2e-<id>/{home,lease,models}` in WSL; `library` is under %TEMP% as §9.8.1 allows.
- §2.6 check: implemented as `untrackedInRepo()` (git ls-files --others --exclude-standard under engine and ui, through WSL); the dev-mode suite compares before and after. Ignored files (pycache, dist) are not counted.
- `engine.device(patch)` merges successive patches and writes `fake/device.json` atomically (copy, then mv, inside WSL).
- wsl-procs.sh scans `/proc` instead of pgrep, skips zombies, and `--kill` only kills matches whose argv holds `--fake`.
