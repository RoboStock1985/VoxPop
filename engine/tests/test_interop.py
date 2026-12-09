"""interop.py tests: Explorer / clipboard command lines, path checks, timeouts and errors.

Explorer windows and the clipboard are never touched for real (that would disturb the user's
desktop): the helper runner is replaced by a recorder. One harmless real PowerShell round trip
checks that -EncodedCommand survives the WSL -> Windows hop.
"""
from __future__ import annotations

import base64
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from voxpop_engine import helpers, interop


class Recorder:
    def __init__(self, returncode: int = 0, stdout: bytes = b"", stderr: bytes = b"") -> None:
        self.calls: list[tuple[list[str], dict[str, Any]]] = []
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr

    def __call__(self, args: list[str], **kwargs: Any) -> helpers.HelperResult:
        self.calls.append((list(args), kwargs))
        return helpers.HelperResult(tuple(args), self.returncode, self.stdout, self.stderr)


def patch_run(monkeypatch: pytest.MonkeyPatch, run: Callable[..., Any]) -> None:
    """Replace the helper runner as interop sees it (no real process is started)."""
    monkeypatch.setattr(interop, "run_helper", run)


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    rec = Recorder()
    patch_run(monkeypatch, rec)
    return rec


def decoded_script(args: list[str]) -> str:
    assert args[1:4] == ["-NoProfile", "-NonInteractive", "-EncodedCommand"]
    return base64.b64decode(args[4]).decode("utf-16-le")


def test_windows_path_conversion_and_refusal(tmp_path: Path) -> None:
    assert interop.windows_path(Path("/mnt/c/Users/me/Music/a b.wav")) == r"C:\Users\me\Music\a b.wav"
    with pytest.raises(interop.NotWindowsPathError, match="not on a Windows drive"):
        interop.windows_path(tmp_path / "x.wav")
    assert issubclass(interop.NotWindowsPathError, interop.InteropError)


def test_reveal_selects_the_file_in_explorer(recorder: Recorder, windows_temp_dir: Path) -> None:
    target = windows_temp_dir / "take one.wav"
    target.write_bytes(b"RIFF")
    recorder.returncode = 1  # explorer.exe reports 1 even on success: must not be an error
    interop.reveal_in_explorer(target)
    (args, kwargs), = recorder.calls
    assert Path(args[0]).name.lower() == "explorer.exe"
    assert args[1] == "/select," + interop.windows_path(target)
    assert args[1].startswith("/select,") and "\\take one.wav" in args[1]
    assert kwargs["timeout"] == interop.EXPLORER_TIMEOUT_S
    assert kwargs["cwd"] == "/mnt/c"


def test_open_folder_opens_the_windows_path(recorder: Recorder, windows_temp_dir: Path) -> None:
    interop.open_folder(windows_temp_dir)
    (args, _), = recorder.calls
    assert args[1] == interop.windows_path(windows_temp_dir)


def test_copy_file_uses_an_encoded_literal_path_command(recorder: Recorder,
                                                        windows_temp_dir: Path) -> None:
    target = windows_temp_dir / "it's [1].wav"
    target.write_bytes(b"RIFF")
    interop.copy_file_to_clipboard(target)
    (args, kwargs), = recorder.calls
    assert Path(args[0]).name.lower() == "powershell.exe"
    script = decoded_script(args)
    expected = interop.windows_path(target).replace("'", "''")
    assert f"Set-Clipboard -LiteralPath '{expected}'" in script
    assert "it''s [1].wav" in script
    assert kwargs["timeout"] == interop.POWERSHELL_TIMEOUT_S


def test_missing_and_non_windows_paths_are_refused_before_running_anything(
        recorder: Recorder, tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        interop.reveal_in_explorer(Path("/mnt/c/definitely/not/here.wav"))
    with pytest.raises(FileNotFoundError):
        interop.open_folder(tmp_path / "missing")
    with pytest.raises(FileNotFoundError):
        interop.copy_file_to_clipboard(tmp_path)  # a folder, not a file
    local = tmp_path / "local.wav"
    local.write_bytes(b"RIFF")
    with pytest.raises(interop.NotWindowsPathError):
        interop.reveal_in_explorer(local)
    with pytest.raises(interop.NotWindowsPathError):
        interop.copy_file_to_clipboard(local)
    with pytest.raises(interop.NotWindowsPathError):
        interop.open_folder(tmp_path)
    assert recorder.calls == []


def test_powershell_failure_reports_its_first_error_line(monkeypatch: pytest.MonkeyPatch) -> None:
    patch_run(monkeypatch, Recorder(returncode=1, stderr=b"Access is denied.\r\nmore detail\r\n"))
    with pytest.raises(interop.InteropError, match=r"exit code 1\): Access is denied\.$"):
        interop.run_powershell("Set-Clipboard -Value x")


def test_timeouts_and_launch_failures_become_interop_errors(monkeypatch: pytest.MonkeyPatch,
                                                            windows_temp_dir: Path) -> None:
    def hang(args: list[str], **kwargs: Any) -> helpers.HelperResult:
        raise helpers.HelperTimeout(f"{args[0]} did not finish within {kwargs['timeout']:g} s")

    patch_run(monkeypatch, hang)
    with pytest.raises(interop.InteropError, match="did not finish within 15 s"):
        interop.open_folder(windows_temp_dir)

    def broken(args: list[str], **kwargs: Any) -> helpers.HelperResult:
        raise helpers.HelperError("Cannot run powershell.exe: Permission denied")

    patch_run(monkeypatch, broken)
    with pytest.raises(interop.InteropError, match="Cannot run powershell.exe"):
        interop.run_powershell("exit 0")


def test_tool_env_is_passed_to_helpers(recorder: Recorder, windows_temp_dir: Path) -> None:
    interop.set_tool_env({"VOXPOP_OWNER_HOME": "/x"})
    try:
        interop.open_folder(windows_temp_dir)
    finally:
        interop.set_tool_env(None)
    assert recorder.calls[0][1]["env"] == {"VOXPOP_OWNER_HOME": "/x"}


def test_missing_windows_programs_fall_back_then_fail_clearly(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(interop, "shutil", SimpleNamespace(which=lambda name: None))
    if Path(interop._FALLBACK_EXES["powershell.exe"]).is_file():
        assert interop._executable("powershell.exe") == interop._FALLBACK_EXES["powershell.exe"]
    monkeypatch.setattr(interop, "_FALLBACK_EXES", {})
    with pytest.raises(interop.InteropError, match="interop enabled"):
        interop._executable("explorer.exe")


def test_real_powershell_round_trip(windows_temp_dir: Path) -> None:
    """Harmless real call: output, non-ASCII text and error reporting survive the hop."""
    assert interop.run_powershell("Write-Output 'ok'").strip() == "ok"
    with pytest.raises(interop.InteropError, match="boom"):
        interop.run_powershell("throw 'boom'")
    target = windows_temp_dir / "café ü.txt"
    target.write_text("x", encoding="utf-8")
    literal = interop.windows_path(target).replace("'", "''")
    assert interop.run_powershell(f"Test-Path -LiteralPath '{literal}'").strip() == "True"
