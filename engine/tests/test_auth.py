"""Auth tests (SPEC §5): AuthManager rules. The HTTP rules (request checks, headers) are in
test_auth_requests.py."""
from __future__ import annotations

import secrets

import pytest

from voxpop_engine.auth import (
    MAX_PENDING_NONCES,
    NONCE_TTL_S,
    AuthManager,
    check_launcher_secret,
    session_cookie_header,
)

SECRET = "launcher-secret-" + "a1b2c3d4" * 4  # 48 characters


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def nonce() -> str:
    return secrets.token_urlsafe(24)


# -- AuthManager ------------------------------------------------------------------------------

def test_nonce_is_single_use_and_gives_a_session() -> None:
    auth = AuthManager(launcher_secret=SECRET)
    n = nonce()
    auth.register_nonce(n)
    token = auth.redeem_nonce(n)
    assert token and auth.is_session(token)
    assert auth.redeem_nonce(n) is None          # used up
    assert not auth.is_session("forged") and not auth.is_session(None)
    assert auth.redeem_nonce(nonce()) is None    # never registered


def test_nonce_expires_after_its_ttl() -> None:
    clock = Clock()
    auth = AuthManager(launcher_secret=SECRET, clock=clock)
    early, late = nonce(), nonce()
    auth.register_nonce(early)
    auth.register_nonce(late)
    clock.now += NONCE_TTL_S - 1
    assert auth.redeem_nonce(early) is not None
    clock.now += 2  # past 120 s
    assert auth.redeem_nonce(late) is None


def test_malformed_nonces_are_refused_and_pending_ones_are_bounded() -> None:
    auth = AuthManager(launcher_secret=SECRET)
    for bad in ("short", "x" * 21, "x" * 129, "has spaces in it!!", "semi;colon;semi;colon"):
        with pytest.raises(ValueError):
            auth.register_nonce(bad)
    nonces = [nonce() for _ in range(MAX_PENDING_NONCES + 3)]
    for n in nonces:
        auth.register_nonce(n)
    assert auth.redeem_nonce(nonces[0]) is None      # the oldest were dropped
    assert auth.redeem_nonce(nonces[-1]) is not None


def test_launcher_secret_and_host_origin_rules() -> None:
    auth = AuthManager(launcher_secret=SECRET, port=8642)
    assert auth.is_launcher(SECRET) and not auth.is_launcher(SECRET[:-1] + "x")
    assert not auth.is_launcher(None) and not AuthManager(launcher_secret=None).is_launcher(SECRET)
    assert auth.host_allowed("127.0.0.1:8642") and auth.host_allowed("LOCALHOST:8642")
    for host in ("127.0.0.1", "127.0.0.1:8643", "evil.example:8642", "0.0.0.0:8642", None):
        assert not auth.host_allowed(host)
    assert auth.origin_allowed("http://127.0.0.1:8642") and auth.origin_allowed(
        "http://localhost:8642")
    for origin in ("https://127.0.0.1:8642", "http://evil.example", "null",
                   "http://127.0.0.1:8643"):
        assert not auth.origin_allowed(origin)
    with pytest.raises(ValueError):
        auth.set_port(0)
    for bad in ("short", "has a space in the middle!", "x" * 129, "x" * 42, "tab\tinside-the-secret"):
        with pytest.raises(ValueError):
            check_launcher_secret(bad)
    assert AuthManager.fetch_site_allowed(None) and AuthManager.fetch_site_allowed("Same-Origin")
    assert AuthManager.fetch_site_allowed("none")
    for site in ("cross-site", "same-site", "", "bogus"):
        assert not AuthManager.fetch_site_allowed(site)
    assert session_cookie_header("tok") == "vp_session=tok; HttpOnly; SameSite=Strict; Path=/"
