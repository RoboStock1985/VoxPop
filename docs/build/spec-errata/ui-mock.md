# ui-mock spec errata

- SPEC §9.13 lists `npm run mock` (8696) but does not describe the mock's routes. Decision: it serves every M0 route that `ui/src/api/client.ts` calls (plus health, session, the SSE stream and its topics route), with the M0 events of §7.3; contracts follow §6.7-6.11 and `ui/src/api/types.ts`.
- §18.11.3 step 5 names "the mock's expiry route" without a path. Decision: `POST /api/__mock/expire` (the path `mock/shoot.ts` already calls): ends every session and closes the live streams; with `--auth` only (a no-op reply otherwise).
- `--auth` sign-in: any non-empty nonce is accepted (the shooter uses `#k=demo-nonce`); the cookie is `vp_mock_session`.
- `--selfcheck` is only "start, call each route once, stop": decided to run in-process on a free port (port 0) so it never collides with a mock on 8696; it also exercises `--auth` and expiry on a second instance. It prints `mock selfcheck ok (N checks)`.
- `shoot.ts` (another unit) still starts the auth mock on port + 1 (8697), contrary to §18.11.3 step 5 (one mock at a time on 8696). Left for the shoot unit.
- A line whose text contains `#fail` makes the fake generate fail; a cancelled item sets the line to state `failed` with `last_error.code = "cancelled"` (no segment state for cancelled is specified in M0).
- Take audio is served as `audio/wav` (not FLAC): the mock has no encoder; browsers play it the same.
