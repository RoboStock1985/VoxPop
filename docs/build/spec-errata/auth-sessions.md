# Errata: auth-sessions

- §5.3.3 / §5.3.4 vs the code left by auth-requests: auth.py still had LyreBird's `/api/session`,
  `/api/admin/` and 16-char nonce / 16-512 secret rules. Decision: moved to `/api/v1/session`,
  `/api/v1/admin/*`, nonce 22-128, secret `^[A-Za-z0-9_-]{43,128}$`. Edited test_auth_requests.py
  (owned by auth-requests) only to follow: `/api/` paths became `/api/v1/` and its 20-char nonce 22.
- §5.3.4 "Authorization header refused with 401": applied to every `/api/` path in real mode
  (including public ones), before the launcher/cookie check; skipped in dev mode (credential checks
  are skipped there). Non-public paths outside `/api/v1/` (e.g. `/api/x`) count as App class.
- §5.3.1 redactor: AuthManager registers the secret, launch token, pending nonces and sessions;
  nonces are unregistered once spent, expired or dropped, sessions when forgotten.
- §5.6 test 5 "planted key file stays unopened": tested at `credentials.key_file_state` with file
  access trapped; the whole-engine startup path is not tested here.
- `__main__.py` still emits `health_token` (43 chars) in VP_READY and does not use `launch_token`;
  SPEC §5.3.2 wants `launch_token` in /api/health only. Left for the app-assembly/main unit.
