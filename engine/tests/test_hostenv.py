from __future__ import annotations

import os
import stat

import pytest

from voxpop_engine import hostenv
from voxpop_engine.config import Paths

DIRTY = {"PATH": "/evil", "LD_PRELOAD": "x.so", "SSH_AUTH_SOCK": "/s", "DISPLAY": ":0",
         "http_proxy": "p", "WSL_INTEROP": "/run/WSL/1", "ANTHROPIC_API_KEY": "k",
         "HF_TOKEN": "t", "USER": "dave", "VOXPOP_FOO": "1"}
HOSTS = ["chatterbox", "nq", "other"]


@pytest.fixture
def paths(tmp_path):
    return Paths(app_home=tmp_path / "home", library_root=tmp_path / "lib", fake=True)


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("cpu", [False, True])
def test_only_allowlisted(paths, host, cpu):
    e = hostenv.build(paths, host, cpu=cpu, engine_environ=DIRTY, engine_pid=42)
    for bad in ("LD_PRELOAD", "SSH_AUTH_SOCK", "DISPLAY", "http_proxy", "WSL_INTEROP",
                "ANTHROPIC_API_KEY", "HF_TOKEN"):
        assert bad not in e
    assert e["VOXPOP_FOO"] == "1" and e["USER"] == "dave" and e["LOGNAME"] == "dave"
    assert e["PATH"].startswith(f"{paths.app_home}/envs/{host}/bin:/usr/local/sbin")
    assert e["TZ"] == "UTC" and e["LANG"] == "C.UTF-8"
    assert e["VOXPOP_OWNER_HOME"] == str(paths.app_home)
    assert e["VOXPOP_PARENT_PID"] == "42"
    assert e["PYTHONDONTWRITEBYTECODE"] == "1" and e["TMPDIR"] == str(paths.tmp_dir)
    assert e["HF_HUB_OFFLINE"] == "1" and e["TORCH_HOME"].endswith(f"cache/{host}/torch")
    assert not any(hostenv.is_credential_name(n) for n in e)


def test_home_private(paths):
    e = hostenv.build(paths, "chatterbox", engine_environ={})
    assert stat.S_IMODE(os.stat(e["HOME"]).st_mode) == 0o700
    assert e["HOME"] == f"{paths.app_home}/cache/chatterbox/home"


def test_per_host_settings(paths):
    cb = hostenv.build(paths, "chatterbox", engine_environ={})
    assert cb["KMP_DUPLICATE_LIB_OK"] == "TRUE" and cb["PYTORCH_NVML_BASED_CUDA_CHECK"] == "1"
    assert "CUDA_VISIBLE_DEVICES" not in cb and "LD_LIBRARY_PATH" not in cb
    gpu = hostenv.build(paths, "nq", engine_environ={})
    assert "cublas/lib" in gpu["LD_LIBRARY_PATH"] and "CUDA_CACHE_PATH" in gpu
    assert "PYTORCH_NVML_BASED_CUDA_CHECK" not in gpu and "KMP_DUPLICATE_LIB_OK" not in gpu
    cpu = hostenv.build(paths, "nq", cpu=True, cpu_threads=6, engine_environ={})
    assert cpu["CUDA_VISIBLE_DEVICES"] == "" and cpu["OMP_NUM_THREADS"] == "6"
    assert "CUDA_CACHE_PATH" not in cpu and "LD_LIBRARY_PATH" not in cpu


def test_credential_name_refused(paths):
    with pytest.raises(hostenv.EnvNotAllowed) as ei:
        hostenv.build(paths, "chatterbox", extra={"MY_API_KEY": "v"}, engine_environ={})
    assert ei.value.code == "env_not_allowed" and "MY_API_KEY" in str(ei.value)
    assert "v" not in ei.value.names
    with pytest.raises(hostenv.EnvNotAllowed):
        hostenv.build(paths, "nq", extra={"OPENAI_BASE": "x"}, engine_environ={})
    # VOXPOP_ names are never credentials
    assert hostenv.build(paths, "nq", extra={"VOXPOP_X_TOKEN": "1"}, engine_environ={})


def test_marks_cannot_be_overridden(paths):
    e = hostenv.build(paths, "nq", extra={"VOXPOP_OWNER_HOME": "/x"}, engine_environ={},
                      engine_pid=7)
    assert e["VOXPOP_OWNER_HOME"] == str(paths.app_home)


def test_tool_env(paths):
    e = hostenv.tool_env(paths, {"PATH": "/bin", "VOXPOP_A": "1"}, engine_pid=9)
    assert e["PATH"] == "/bin" and e["HF_HOME"].endswith("/hf") and "TORCH_HOME" not in e
    assert e["VOXPOP_PARENT_PID"] == "9"
    with pytest.raises(hostenv.EnvNotAllowed):
        hostenv.tool_env(paths, {"AWS_REGION": "x"})
