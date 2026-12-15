"""Clone tooling for the parity environment (SPEC 14.6 steps 1-9, 14.7). Fake source venv only."""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("env_tools", REPO / "setup" / "env_tools.py")
env_tools = importlib.util.module_from_spec(spec)
spec.loader.exec_module(env_tools)


def _dist(sp: Path, name: str, version: str, requires: tuple[str, ...] = ()) -> None:
    di = sp / f"{name}-{version}.dist-info"
    di.mkdir(parents=True)
    meta = [f"Metadata-Version: 2.1", f"Name: {name}", f"Version: {version}"]
    meta += [f"Requires-Dist: {r}" for r in requires]
    (di / "METADATA").write_text("\n".join(meta) + "\n", encoding="utf-8")
    (sp / f"{name.replace('-', '_')}.py").write_text(f"NAME = {name!r}\n", encoding="utf-8")


@pytest.fixture()
def source(tmp_path: Path) -> Path:
    src = tmp_path / "source-env"
    sp = src / "lib" / "python3.12" / "site-packages"
    sp.mkdir(parents=True)
    (src / "pyvenv.cfg").write_text(
        "home = /x/bin\nuv = 0.11.21\nversion_info = 3.12.13\n", encoding="utf-8")
    _dist(sp, "chatterbox_tts", "0.1.7", ("numpy<2.0.0,>=1.24.0", "missing-dist>=1",
                                          'old-only; python_version < "3.0"', 'extra-dist; extra == "dev"'))
    _dist(sp, "torch", "2.12.1+cu130")
    _dist(sp, "numpy", "2.4.4")
    (sp / "mod.json").write_text("{}", encoding="utf-8")
    return src


def _sp(src: Path) -> Path:
    return src / "lib" / "python3.12" / "site-packages"


def _copy(src: Path, dst: Path) -> Path:
    sp = dst / "lib" / "python3.12" / "site-packages"
    sp.mkdir(parents=True)
    subprocess.run(["cp", "-R", "--preserve=mode,timestamps", "--no-dereference",
                    str(_sp(src)) + "/.", str(sp) + "/"], check=True)
    return sp


def test_clone_source_reread(source: Path, capsys) -> None:
    assert env_tools.main(["clone-source", str(source), "--python", "3.12.13"]) == 0
    assert json.loads(capsys.readouterr().out) == {"source_python": "3.12.13", "source_uv": "0.11.21"}
    assert env_tools.main(["clone-source", str(source), "--python", "3.12.14"]) == 1
    assert "needs the owner's decision" in capsys.readouterr().err
    shutil.rmtree(_sp(source) / "torch-2.12.1+cu130.dist-info")
    assert env_tools.main(["clone-source", str(source), "--python", "3.12.13"]) == 1


def test_artifacts_deterministic_and_pin_violations(source: Path, tmp_path: Path) -> None:
    a = _copy(source, tmp_path / "a")
    b = _copy(source, tmp_path / "b")
    for sp, out in ((a, tmp_path / "oa"), (b, tmp_path / "ob")):
        assert env_tools.main(["clone-artifacts", str(sp), "--out", str(out),
                               "--python", "3.12", "--python-full", "3.12.13"]) == 0
    for n in env_tools.CLONE_FILES:
        assert (tmp_path / "oa" / n).read_bytes() == (tmp_path / "ob" / n).read_bytes()
    out = tmp_path / "oa"
    assert (out / "pip-freeze.txt").read_text() == "chatterbox-tts==0.1.7\nnumpy==2.4.4\ntorch==2.12.1+cu130\n"
    viol = json.loads((out / "pin-violations.json").read_text())
    assert viol == [
        {"dist": "chatterbox-tts", "installed": None, "requirement": "missing-dist>=1"},
        {"dist": "chatterbox-tts", "installed": "2.4.4", "requirement": "numpy<2.0.0,>=1.24.0"},
    ]
    manifest = (out / "site-packages.sha256").read_text().splitlines()
    assert manifest == sorted(manifest, key=lambda l: l.split("  ", 1)[1].encode())
    assert all("__pycache__" not in l for l in manifest)
    # step 6: identical re-clone matches, a changed one does not
    assert env_tools.main(["clone-artifacts", str(b), "--out", str(tmp_path / "oc"), "--python", "3.12",
                           "--python-full", "3.12.13", "--compare", str(out)]) == 0
    (b / "mod.json").write_text('{"x": 1}', encoding="utf-8")
    assert env_tools.main(["clone-artifacts", str(b), "--out", str(tmp_path / "od"), "--python", "3.12",
                           "--python-full", "3.12.13", "--compare", str(out)]) == 3


def test_verify_accepts_clean_copy_and_refuses_hard_links(source: Path, tmp_path: Path, capsys) -> None:
    sp = _copy(source, tmp_path / "c")
    assert env_tools.main(["clone-verify", str(sp)]) == 0
    os.link(sp / "mod.json", sp / "mod-link.json")
    assert env_tools.main(["clone-verify", str(sp)]) == 1
    assert "hard link" in capsys.readouterr().err


def test_verify_refuses_escaping_symlinks(source: Path, tmp_path: Path, capsys) -> None:
    sp = _copy(source, tmp_path / "c")
    os.symlink("mod.json", sp / "inside-link")
    assert env_tools.main(["clone-verify", str(sp)]) == 0
    os.symlink(str(source / "pyvenv.cfg"), sp / "outside-link")
    os.symlink("../../../..", sp / "outside-dir-link")
    assert env_tools.main(["clone-verify", str(sp)]) == 1
    err = capsys.readouterr().err
    assert "outside-link" in err and "outside-dir-link" in err


def test_copy_of_hard_linked_source_has_no_links(source: Path, tmp_path: Path) -> None:
    os.link(_sp(source) / "mod.json", _sp(source) / "mod2.json")
    sp = _copy(source, tmp_path / "c")
    assert env_tools.main(["clone-verify", str(sp)]) == 0
    assert (sp / "mod.json").stat().st_ino != (sp / "mod2.json").stat().st_ino


def test_pathscan(source: Path, tmp_path: Path, capsys) -> None:
    sp = _copy(source, tmp_path / "c")
    assert env_tools.main(["clone-pathscan", str(sp), "--source", str(source)]) == 0
    (sp / "evil.pth").write_text(str(source) + "/lib\n", encoding="utf-8")
    (sp / "data.bin").write_text(str(source), encoding="utf-8")  # not a scanned suffix
    assert env_tools.main(["clone-pathscan", str(sp), "--source", str(source)]) == 1
    err = capsys.readouterr().err
    assert "evil.pth" in err and "data.bin" not in err


def test_manifest_same_for_equal_trees(source: Path, tmp_path: Path) -> None:
    a, b = _copy(source, tmp_path / "a"), _copy(source, tmp_path / "b")
    assert env_tools.manifest_text(a) == env_tools.manifest_text(b)


def test_clone_lock_is_written_from_the_three_files(source: Path, tmp_path: Path, capsys) -> None:
    repo = tmp_path / "repo"
    d = repo / "setup" / "envs" / "chatterbox"
    d.mkdir(parents=True)
    sp = _copy(source, tmp_path / "home" / "envs" / "chatterbox")
    assert env_tools.main(["clone-artifacts", str(sp), "--out", str(d), "--python", "3.12",
                           "--python-full", "3.12.13"]) == 0
    args = ["clone-lock", "chatterbox", "--repo", str(repo), "--app-home", str(tmp_path / "home"),
            "--python", "3.12.13", "--source", "~/orpheus-tts-setup/chatterbox-env",
            "--source-python", "3.12.13", "--source-uv", "0.11.21", "--cloned-at", "2026-12-09T10:00:00.000Z",
            "--torch", "2.12.1+cu130", "--cuda-arch", "sm_120"]
    assert env_tools.main(args) == 0
    sha = capsys.readouterr().out.strip()
    doc = json.loads((d / "env.lock.json").read_text())
    assert doc["kind"] == "clone" and doc["torch"] == "2.12.1+cu130" and doc["cuda_arch"] == "sm_120"
    assert set(doc["files"]) == set(env_tools.CLONE_FILES)
    assert doc["clone"]["file_count"] > 0
    assert doc["host_env"]["PYTORCH_NVML_BASED_CUDA_CHECK"] == "1"
    assert sha == env_tools.file_sha(str(d / "env.lock.json"))
    # deterministic: writing again gives identical bytes
    assert env_tools.main(args) == 0
    assert capsys.readouterr().out.strip() == sha


def test_setup_script_refuses_lock_for_clones() -> None:
    text = (REPO / "setup" / "setup-engine.sh").read_text(encoding="utf-8")
    assert "'lock' is refused for $env" in text
    assert "--without-pip" in text and "cp -R --preserve=mode,timestamps --no-dereference" in text
    assert "cp -a" not in text
    r = subprocess.run(["bash", "-n", str(REPO / "setup" / "setup-engine.sh")], capture_output=True)
    assert r.returncode == 0


def test_envcheck_clone_distributions_use_freeze() -> None:
    src = (REPO / "engine" / "voxpop_engine" / "envcheck.py").read_text(encoding="utf-8")
    assert "pip-freeze.txt" in src and "site-packages.sha256" in src and "check_watermarker" in src
    assert sys.version_info >= (3, 12)
