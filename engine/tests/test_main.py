"""Engine CLI, port binding and the VP_* protocol (SPEC §4.1, §4.7). Fake mode only."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from voxpop_engine import __main__ as m
from voxpop_engine import config

ENGINE_DIR = Path(__file__).resolve().parent.parent
SECRET = "s" * 43


def args_of(*a: str):
    return m.parse_args(list(a))


def refused(*a: str) -> str:
    with pytest.raises(m.StartupError) as e:
        m.parse_args(list(a))
    assert e.value.code == "startup"
    return e.value.message


# --- §4.1 options ---------------------------------------------------------------------------

def test_version_flag_prints_and_exits(capsys) -> None:
    assert m.main(["--version"]) == 0
    assert capsys.readouterr().out == "voxpop 0.0.1\n"


def test_version_via_subprocess() -> None:
    r = subprocess.run([sys.executable, "-m", "voxpop_engine", "--version"], cwd=ENGINE_DIR,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and r.stdout == "voxpop 0.0.1\n"


def test_default_port_candidates() -> None:
    assert args_of("--launcher-stdin").candidates == [8680, 8681, 8682, 8683, 8684, 8685]


def test_port_in_user_range_falls_forward() -> None:
    assert args_of("--launcher-stdin", "--port", "8683").candidates == [8683, 8684, 8685]


@pytest.mark.parametrize("port", [8690, 8694])
def test_port_in_dev_range_is_exact(port: int) -> None:
    assert args_of("--launcher-stdin", "--port", str(port)).candidates == [port]


@pytest.mark.parametrize("port", ["0", "80", "8686", "8689", "8695", "8765", "x"])
def test_other_ports_refused(port: str) -> None:
    refused("--launcher-stdin", "--port", port)


def test_ports_list_exact_order() -> None:
    assert args_of("--launcher-stdin", "--ports", "8681,8684").candidates == [8681, 8684]
    assert args_of("--launcher-stdin", "--ports", "8685").candidates == [8685]


@pytest.mark.parametrize("v", ["8684,8681", "8681,8681", "8679", "8690", "8681,8686", "", "a,b"])
def test_bad_ports_lists_refused(v: str) -> None:
    refused("--launcher-stdin", "--ports", v)


def test_port_with_ports_refused() -> None:
    refused("--launcher-stdin", "--port", "8680", "--ports", "8680")


def test_dev_no_auth_rules() -> None:
    ok = args_of("--dev-no-auth", "--fake", "--port", "8691")
    assert ok.candidates == [8691]
    refused("--dev-no-auth", "--fake")                       # default port 8680
    refused("--dev-no-auth", "--fake", "--port", "8680")
    refused("--dev-no-auth", "--fake", "--ports", "8680")
    refused("--dev-no-auth", "--fake", "--port", "8691", "--launcher-stdin")
    refused("--dev-no-auth", "--fake", "--port", "8691", "--bind-wsl-ip")
    refused("--dev-no-auth", "--port", "8691")               # without --fake


def test_needs_a_way_to_sign_in() -> None:
    refused("--fake")
    refused()


def test_unknown_option_and_bad_value_refused() -> None:
    refused("--launcher-stdin", "--bogus")
    refused("--launcher-stdin", "--port", "abc")


# --- launcher secret ------------------------------------------------------------------------

def test_secret_read_byte_by_byte_leaves_the_rest() -> None:
    r, w = os.pipe()
    os.write(w, (SECRET + "\nrest").encode())
    os.close(w)
    try:
        assert m.read_launcher_secret(r) == SECRET
        assert os.read(r, 100) == b"rest"
    finally:
        os.close(r)


@pytest.mark.parametrize("data", [b"abc", b"x" * 5000 + b"\n", b"short\n"])
def test_bad_secret_is_startup_error(data: bytes) -> None:
    r, w = os.pipe()
    os.write(w, data)
    os.close(w)
    try:
        with pytest.raises(m.StartupError) as e:
            m.read_launcher_secret(r)
        assert e.value.code == "startup"
    finally:
        os.close(r)


# --- sockets --------------------------------------------------------------------------------

def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_bind_skips_busy_port_and_reports_all_busy() -> None:
    a, b = _free_port(), _free_port()
    blocker = socket.socket()
    blocker.bind(("127.0.0.1", a))
    blocker.listen()
    try:
        port, socks, bound = m.bind_sockets([a, b])
        assert port == b and bound == []
        for s in socks:
            s.close()
        with pytest.raises(m.StartupError) as e:
            m.bind_sockets([a])
        assert e.value.code == "port_in_use" and str(a) in e.value.message
    finally:
        blocker.close()


def test_eth0_only_inside_172_16_12() -> None:
    assert m.wsl_bind_host("172.22.1.5") == "172.22.1.5"
    assert m.wsl_bind_host("172.31.255.1") == "172.31.255.1"
    for bad in ("172.32.0.1", "192.168.1.5", "10.0.0.2", "172.15.0.1", None):
        assert m.wsl_bind_host(bad) is None


# --- §4.7 lines -----------------------------------------------------------------------------

def test_line_format_compact_utf8_newline() -> None:
    line = m.format_line("VP_EXIT", {"reason": "shutdown", "wedged": False})
    assert line == b'VP_EXIT {"reason":"shutdown","wedged":false}\n'
    assert m.format_line("VP_ERROR", {"m": "é"}).decode("utf-8").endswith('{"m":"é"}\n')


def test_line_rejects_nan_oversize_and_unknown_tag() -> None:
    with pytest.raises(ValueError):
        m.format_line("VP_EXIT", {"x": float("nan")})
    with pytest.raises(ValueError):
        m.format_line("VP_ERROR", {"m": "x" * 70000})
    with pytest.raises(ValueError):
        m.format_line("VP_BOGUS", {})
    assert len(m.format_line("VP_ERROR", {"m": "x" * 65000})) <= 64 * 1024


def test_starting_line_fields(capsys) -> None:
    m.emit_starting("sweep", "y" * 500)
    tag, _, body = capsys.readouterr().out.partition(" ")
    d = json.loads(body)
    assert tag == "VP_STARTING" and d["step"] == "sweep" and len(d["message"]) == 200
    assert set(d) == {"step", "message", "at"} and d["at"].endswith("Z")
    m.emit_starting("listen")
    assert json.loads(capsys.readouterr().out.partition(" ")[2])["message"] is None
    with pytest.raises(ValueError):
        m.emit_starting("bogus")


def test_failed_write_logged_once(monkeypatch, caplog) -> None:
    class Broken:
        def write(self, _s): raise BrokenPipeError("gone")
        def flush(self): pass
    monkeypatch.setattr(sys, "stdout", Broken())
    monkeypatch.setattr(m, "_emit_failed", False)
    with caplog.at_level("ERROR", logger="voxpop_engine"):
        assert m.emit("VP_EXIT", {"reason": "error", "wedged": False}) is False
        assert m.emit("VP_EXIT", {"reason": "error", "wedged": False}) is False
    assert len([r for r in caplog.records if "stdout failed" in r.getMessage()]) == 1


# --- end to end, fake mode ------------------------------------------------------------------

def _run(tmp_path: Path, *extra: str, stdin: bytes | None = None, port: int = 8691):
    cmd = [sys.executable, "-m", "voxpop_engine", "--fake", "--home", str(tmp_path / "home"),
           "--library", str(tmp_path / "lib"), *extra]
    env = {**os.environ, "HOME": str(tmp_path), "VOXPOP_HOME": str(tmp_path / "install")}
    for k in [k for k in env if k.startswith("VOXPOP_") and k != "VOXPOP_HOME"]:
        del env[k]
    return subprocess.Popen(cmd, cwd=ENGINE_DIR, env=env, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=False)


def _lines(raw: bytes) -> list[tuple[str, dict]]:
    out = []
    for ln in raw.decode().splitlines():
        if ln.startswith("VP_"):
            t, _, b = ln.partition(" ")
            out.append((t, json.loads(b)))
    return out


def test_launcher_run_ready_then_exit_on_stdin_eof(tmp_path: Path) -> None:
    p = _run(tmp_path, "--launcher-stdin", "--ports", "8685")
    out, _err = p.communicate(SECRET.encode() + bytes([10]), timeout=60)
    assert p.returncode == 0
    lines = _lines(out)
    tags = [t for t, _ in lines]
    assert tags[0] == "VP_STARTING" and "VP_READY" in tags and "VP_ERROR" not in tags
    assert tags[-1] == "VP_EXIT" and lines[-1][1] == {"reason": "stdin_eof", "wedged": False}
    ready = dict(lines)["VP_READY"]
    assert ready["port"] == 8685 and ready["version"] == "0.0.1" and ready["fake"] is True
    assert ready["dev_no_auth"] is False and ready["ips"] == [] and len(ready["health_token"]) == 43
    assert ready["library_source"] == "cli"


def test_dev_run_stops_on_sigterm(tmp_path: Path) -> None:
    import signal
    p = _run(tmp_path, "--dev-no-auth", "--port", "8692")
    first = p.stdout.readline()
    while first and not first.startswith(b"VP_READY"):
        first = p.stdout.readline()
    assert first.startswith(b"VP_READY")
    p.send_signal(signal.SIGTERM)
    rest, _ = p.communicate(timeout=60)
    assert p.returncode == 0
    assert _lines(rest)[-1] == ("VP_EXIT", {"reason": "signal", "wedged": False})


def test_refused_start_prints_vp_error_exit_1(tmp_path: Path) -> None:
    p = _run(tmp_path, "--dev-no-auth", "--port", "8680")
    out, _ = p.communicate(timeout=60)
    assert p.returncode == 1
    (tag, body), = _lines(out)
    assert tag == "VP_ERROR" and body["code"] == "startup"


def test_all_ports_busy_is_port_in_use(tmp_path: Path) -> None:
    s = socket.socket()
    s.bind(("127.0.0.1", 8694))
    s.listen()
    try:
        p = _run(tmp_path, "--dev-no-auth", "--port", "8694")
        out, _ = p.communicate(timeout=60)
    finally:
        s.close()
    assert p.returncode == 1
    assert _lines(out)[-1][1]["code"] == "port_in_use"
