# Done: auth-sessions

Built: auth.py moved to the v1 contract (`/api/v1/*` routes, HEAD health public, secret 43-128
base64url, nonce 22-128, Authorization header -> 401, `launch_token()` + `AuthManager.launch_token`
(None in dev), redactor registration of secrets/tokens). New tests/test_auth_sessions.py covers
§5.6 tests 2-5 (credentials per class, single-use/120 s fake clock/17th nonce/65th session/restart,
launch-token vector and never on stdout, dev-mode refusals, key file unopened, paid guard).

Files: engine/voxpop_engine/auth.py, engine/tests/test_auth.py, engine/tests/test_auth_requests.py
(path/nonce-length follow-up only), engine/tests/test_auth_sessions.py.

Tests: `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_auth.py tests/test_auth_sessions.py` -> 32 passed; full suite -> 855 passed.

Decisions: see spec-errata/auth-sessions.md.

Follow-ups: the app-assembly unit must serve `launch_token` in /api/health, add the session and
nonce routes (`/api/v1/session`, `/api/v1/admin/nonces`) and set the cookie via
`session_cookie_header`; __main__.py's `health_token` in VP_READY should go.
