"""Child-process environments (SPEC §5.4.5, §3.4, §1.8.3, §14.8).

``build()`` makes a host's environment from nothing (never ``{**os.environ, ...}``), so no
credential, proxy, SSH agent, display or WSL interop variable can reach model code.
``tool_env()`` is the engine's own environment plus the cache variables, for tools and helpers.
"""
from __future__ import annotations

import getpass
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from .config import Paths
from .credentials import is_credential_name

BASE_PATH: Final = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
PY_SITE: Final = "lib/python3.12/site-packages"

# Host keys that are not torch hosts (no PYTORCH_* settings).
NON_TORCH_HOSTS: Final = frozenset({"nq"})


class EnvNotAllowed(Exception):
    """A credential name was found in a host's environment (host start failure ``env_not_allowed``)."""
    code = "env_not_allowed"

    def __init__(self, names: list[str]):
        self.names = sorted(names)
        super().__init__("env_not_allowed: credential-named variable(s) " + ", ".join(self.names))


def cache_vars(paths: Paths, env: str | None) -> dict[str, str]:
    """§1.8.3 tool caches. ``env`` None (the engine itself, tools) omits the per-env ones."""
    home, models = paths.app_home, paths.models_dir
    out = {
        "HF_HOME": f"{models}/hf",
        "HF_HUB_CACHE": f"{models}/hf/hub",
        "HF_XET_CACHE": f"{models}/hf/xet",
        "UV_CACHE_DIR": f"{home}/cache/uv",
        "UV_PYTHON_INSTALL_DIR": f"{home}/python",
    }
    if env:
        c = f"{home}/cache/{env}"
        out.update({
            "TORCH_HOME": f"{c}/torch",
            "TRITON_CACHE_DIR": f"{c}/triton",
            "TORCHINDUCTOR_CACHE_DIR": f"{c}/inductor",
            "NUMBA_CACHE_DIR": f"{c}/numba",
            "XDG_CACHE_HOME": f"{c}/xdg",
        })
    return out


def identity_marks(paths: Paths, engine_pid: int | None = None) -> dict[str, str]:
    """§3.4: which app home and which engine a child belongs to."""
    return {"VOXPOP_OWNER_HOME": str(paths.app_home),
            "VOXPOP_PARENT_PID": str(os.getpid() if engine_pid is None else engine_pid)}


def host_settings(paths: Paths, env: str, host: str, *, cpu: bool = False,
                  cpu_threads: int = 8) -> dict[str, str]:
    """§14.8's table for one host. ``env`` is the environment name, ``host`` the host key."""
    home = paths.app_home
    s = {
        "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1",
        "PYTHONNOUSERSITE": "1", "PYTHONUNBUFFERED": "1",
        "PYTHONPYCACHEPREFIX": f"{home}/cache/{env}/pycache",
        "TOKENIZERS_PARALLELISM": "false",
        "TMPDIR": str(paths.tmp_dir),
    }
    nq = host == "nq"
    if not (nq and cpu):
        s["CUDA_CACHE_PATH"] = f"{home}/cache/{env}/nv"
    if host not in NON_TORCH_HOSTS:
        s["PYTORCH_NVML_BASED_CUDA_CHECK"] = "1"
        s["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
    if host == "chatterbox":
        s["KMP_DUPLICATE_LIB_OK"] = "TRUE"
    if nq and cpu:
        s["CUDA_VISIBLE_DEVICES"] = ""
        s["OMP_NUM_THREADS"] = str(cpu_threads)
    if nq and not cpu:
        base = f"{paths.installs}/envs/nq/{PY_SITE}/nvidia"
        s["LD_LIBRARY_PATH"] = f"{base}/cublas/lib:{base}/cudnn/lib"
    return s


def build(paths: Paths, env: str, host: str | None = None, *, cpu: bool = False,
          cpu_threads: int = 8, extra: Mapping[str, str] | None = None,
          engine_environ: Mapping[str, str] | None = None,
          engine_pid: int | None = None) -> dict[str, str]:
    """Build a host's environment from nothing; raise ``EnvNotAllowed`` on a credential name.

    ``host`` defaults to ``env`` (``nq`` is both). ``extra`` carries the settings §8-§10 and
    §14-§16 add for this host; the identity marks always win over it.
    """
    host = host or env
    src = os.environ if engine_environ is None else engine_environ
    home = paths.app_home
    hhome = home / "cache" / env / "home"
    hhome.mkdir(parents=True, exist_ok=True)
    os.chmod(hhome, 0o700)
    user = src.get("USER") or src.get("LOGNAME") or _user()
    out: dict[str, str] = {
        "PATH": f"{paths.installs}/envs/{env}/bin:{BASE_PATH}",
        "HOME": str(hhome),
        "USER": user, "LOGNAME": src.get("LOGNAME") or user,
        "LANG": "C.UTF-8", "TZ": "UTC",
        "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1",
    }
    out.update(cache_vars(paths, env))
    out.update({k: v for k, v in src.items() if k.startswith("VOXPOP_")})
    out.update(host_settings(paths, env, host, cpu=cpu, cpu_threads=cpu_threads))
    out.update(extra or {})
    out.update(identity_marks(paths, engine_pid))
    bad = [n for n in out if is_credential_name(n)]
    if bad:
        raise EnvNotAllowed(bad)
    return out


def tool_env(paths: Paths, engine_environ: Mapping[str, str] | None = None,
             engine_pid: int | None = None) -> dict[str, str]:
    """CPU helpers and interop tools: the engine's environment (already scrubbed, §5.4.2) plus
    the cache variables and identity marks. Still refuses credential names."""
    env = dict(os.environ if engine_environ is None else engine_environ)
    env.update(cache_vars(paths, None))
    env.update(identity_marks(paths, engine_pid))
    bad = [n for n in env if is_credential_name(n)]
    if bad:
        raise EnvNotAllowed(bad)
    return env


def _user() -> str:
    try:
        return getpass.getuser()
    except Exception:  # noqa: BLE001 - no passwd entry
        return "voxpop"
