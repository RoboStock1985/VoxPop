# Done: skel-ui-e2e-mock
Built ui/e2e/{harness.ts,auth.e2e.ts,wsl-procs.sh}, ui/mock/{audio.ts,shoot.ts} as renamed copies of LyreBird's (see spec-errata/skel-ui-e2e-mock.md).
Tests: `npm run typecheck` passes. test_hygiene.py: 2 pass, 1 fails only on ui/src/lib/storage.ts and ui/tests/storage.test.ts (other units); none of my files hit.
Follow-ups: §9.9.1 harness features (auth modes, device, ledger, env passing), wsl-procs VOXPOP_OWNER_HOME, shoot.ts needs mock/server.ts.
