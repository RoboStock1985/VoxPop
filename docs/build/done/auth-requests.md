# Done: auth-requests

Built: Sec-Fetch-Site check (new), response headers + CSP on every response, header stripping (Access-Control-*, Server), rate-limited refusal logging, dev mode keeps §5.2 checks (only credentials skipped).

Files: engine/voxpop_engine/auth.py, engine/tests/test_auth.py (trimmed), engine/tests/test_auth_requests.py (new).

Tests: `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_auth.py tests/test_auth_requests.py` -> 72 passed; full suite -> 827 passed. §5.6 tests 1 and 6 pass in real and dev mode (also checks ui/dist/index.html has no inline script).

Decisions: see spec-errata/auth-requests.md.

Follow-ups: the app-assembly unit must wrap the app in AuthMiddleware(app, auth, ...) outermost, call set_port with the bound port, use uvicorn server_header=False, and add the HTTP credential/nonce tests (§5.6 tests 2-3) against the real app.
