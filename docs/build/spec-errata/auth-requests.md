# Errata: auth-requests

- SPEC §5.2 / LyreBird `auth.py:171`: dev mode used to skip everything. Decision: `AuthManager.disabled` now skips only check 4 (credential); Host, Origin, Sec-Fetch-Site and the response headers apply in every mode.
- SPEC §5.2 logging: "never a header value" and the old LyreBird message echoed Host/Origin. Decision: refusal log lines carry method, path, status and check name only; repeats within 10 s are counted and reported in one line when the next window opens (reported on the next refusal for that key, not on a timer).
- Inherited `engine/tests/test_auth.py` imported `test_api` (LiveEngine), which does not exist in VoxPop yet, so it failed to collect. Decision: trimmed it to AuthManager unit tests; HTTP rules are tested in test_auth_requests.py over httpx ASGITransport with a small Starlette app. The credential/nonce HTTP tests (§5.6 tests 2-3) belong to the unit that builds the real app.
- Headers: the middleware replaces a route's own copies of the five headers and strips `Access-Control-*` and `Server` from any response (belt and braces; uvicorn `server_header=False` is still needed at startup).
- `Sec-Fetch-Site` value is trimmed and lower-cased before comparison; an empty value fails.
