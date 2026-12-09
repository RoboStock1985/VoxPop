# Errata: skel-ui-e2e-mock

- SPEC §9.9.1 / §1.7.1: the harness copy is a rename-only adaptation (LB_* -> VOXPOP_E2E_*/VP_*, lb-e2e- -> vp-e2e-, lb_session -> vp_session). The auth suite default port is 8694, as §9.8.2 says. The rest of §9.9.1 (`auth: "launcher"|"dev"`, `device()`, `ledger()`, `VOXPOP_GPU_LEASE_DIR`/`VOXPOP_MODELS`/`VOXPOP_NETGUARD` passing, 30 s health wait) is NOT implemented here; it needs engine flags that do not exist yet. Decision: follow-up for the units that add slice.e2e.ts.
- harness.ts header said "SPEC §19"; changed to §9.9.
- mock/audio.ts imported QcFlag/QcReport from src/api/types.ts, which VoxPop's types.ts lacks. Decision: declared them locally in audio.ts (types.ts is not mine).
- mock/shoot.ts: default mock port 8696 (§9.8.2); its auth mock is MOCK_PORT+1 = 8697, which §9.8.2 reserves for M4 fake served-engine servers. Left as is (only used by the mock, never at the same time); revisit if clash.
- wsl-procs.sh: only the pgrep pattern renamed; §9.8.3's `VOXPOP_OWNER_HOME` environment match is not added.
- shoot.ts spawns mock/server.ts, which is not copied (§9.9.2); typecheck is unaffected, run fails until server.ts exists.
