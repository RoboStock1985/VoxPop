# Done: e2e-harness

Built (edits to the skeleton copies): `ui/e2e/harness.ts` (e2ePort, `VOXPOP_GPU_LEASE_DIR`/`VOXPOP_MODELS`/`VOXPOP_NETGUARD`/`VOXPOP_FAKE_*` through WSLENV `/u`, root with home/lease/models, `device()`, `ledger()`, `timeScale`, `crashAt`, `X-VP-Launcher`, guarded removal of both temp roots, `untrackedInRepo()`), `ui/e2e/wsl-procs.sh` (argv `--home` and `VOXPOP_OWNER_HOME` match, `--kill` only for `--fake`), `ui/e2e/auth.e2e.ts` (updated to the v1 API; new dev-mode suite keeps Host/Origin checks and the §2.6 repo check).

Tests: `cd ui && npm run typecheck` passes; `node --test --test-concurrency=1 e2e/auth.e2e.ts`: 5 pass, 0 fail, on 8694 with a fake engine. No leftovers; no GPU, model or paid call.

Decisions: see `docs/build/spec-errata/e2e-harness.md`.

Follow-ups taken: wsl-procs `VOXPOP_OWNER_HOME` (skel-ui-e2e-mock), harness §9.9.1 features (same), worker-client's time-scale pass-through (dev-scripts). Left: `mock/server.ts` for shoot.ts (mock unit).
Follow-ups: scenario units can use `engine.device`, `ledger`, `timeScale`, `crashAt`; `ledger()` is untested against a real section (no scenario yet). `launcher` mode `api()` sends the secret as `X-VP-Launcher`; dev mode sends none.
