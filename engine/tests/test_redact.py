from __future__ import annotations

import io
import logging

import pytest

from voxpop_engine import redact
from voxpop_engine.redact import R, redact_text


@pytest.fixture(autouse=True)
def _clean():
    redact.clear_secrets()
    yield
    redact.clear_secrets()


@pytest.mark.parametrize("line,gone", [
    ("Authorization: Bearer abc.def-123", "abc.def-123"),
    ("{'authorization': 'Basic dXNlcjpwYXNz'}", "dXNlcjpwYXNz"),
    ("x-api-key: sk-test-secretvalue", "sk-test-secretvalue"),
    ("X-VP-Launcher=launchersecret", "launchersecret"),
    ('HTTP Request: POST https://texttospeech.googleapis.com/v1/text:synthesize?key=AIzaSyDUMMY'
     ' "HTTP/1.1 200 OK"', "AIzaSyDUMMY"),
    ("GET /x?a=1&b=2 cookie vp_session=cookievalue123; Path=/", "cookievalue123"),
    ("open http://127.0.0.1:8680/#k=nonce_ABC-123", "nonce_ABC-123"),
    ("key sk-ant-api03-abcdefghijkl here", "abcdefghijkl"),
    ("key sk-proj-abcdefghijklmnopqrst here", "abcdefghijklmnopqrst"),
    ("key sk_abcdefghijklmnopqrstuvwx here", "abcdefghijklmnopqrstuvwx"),
    ("key AIza" + "A" * 35 + " here", "A" * 35),
    ("tok hf_" + "a" * 24, "a" * 24),
    ("tok vpc_" + "b" * 24, "b" * 24),
])
def test_sample_lines(line, gone):
    out = redact_text(line)
    assert gone not in out
    assert R in out


def test_url_query_keeps_host_and_path():
    out = redact_text("GET https://h.example/a/b?x=1&y=2 done")
    assert out == f"GET https://h.example/a/b?{R} done"


def test_innocent_text_unchanged():
    s = "Rendered chapter 3 in 12.5 s (key frames: 4)"
    assert redact_text(s) == s


def test_registry_exact_and_short_ignored():
    redact.register_secret("short")
    redact.register_secret("a-long-live-secret")
    out = redact_text("short a-long-live-secret")
    assert out == f"short {R}"
    redact.unregister_secret("a-long-live-secret")
    assert redact_text("a-long-live-secret") == "a-long-live-secret"


def test_formatter_redacts_traceback_and_utc():
    redact.register_secret("topsecretvalue")
    buf = io.StringIO()
    h = logging.StreamHandler(buf)
    lg = logging.getLogger("redact-test")
    lg.propagate = False
    lg.addHandler(h)
    root = logging.getLogger()
    root.addHandler(h)
    try:
        redact.install_log_redaction()
        try:
            raise ValueError("boom topsecretvalue")
        except ValueError:
            lg.exception("failed with topsecretvalue")
    finally:
        root.removeHandler(h)
        lg.removeHandler(h)
    text = buf.getvalue()
    assert "topsecretvalue" not in text and R in text and "Traceback" in text
    assert text[:4].isdigit() and "Z ERROR" in text


def test_noisy_loggers_warning():
    redact.install_log_redaction()
    for n in redact.NOISY_LOGGERS:
        assert logging.getLogger(n).level == logging.WARNING


def test_error_ref():
    ref = redact.new_error_ref()
    assert len(ref) == 8 and int(ref, 16) >= 0
    msg, details = redact.unexpected_error_body(ref)
    assert msg == f"The engine hit an unexpected error (ref {ref}). The engine log has the details."
    assert details == {"ref": ref}
