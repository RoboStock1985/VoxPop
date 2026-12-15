"""Environment health and the engine catalogue (SPEC §6.8, §14.7 quick and health checks).

Reads files only: no subprocess, no import of the environment's packages, no GPU. The quick check
looks at the stamp (``voxpop-env.json``), the interpreter and the installed distributions' names; the
health check adds the last standard check the stamp recorded for the same lock. A fake engine
reports every environment installed and passing (§9.3.1).
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from . import config, registry
from .ids import now_iso

STAMP_NAME: Final = "voxpop-env.json"
FAKE_REASON: Final = "A fake host stands in; there's no environment to check."


@dataclass(frozen=True)
class Check:
    key: str
    state: str          # pass | fail | not_run
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"key": self.key, "state": self.state, "message": self.message}


@dataclass(frozen=True)
class Health:
    state: str          # pass | fail | not_run
    reason: str
    checked_at: str
    installed: bool
    size_bytes: int | None = None
    checks: tuple[Check, ...] = ()

    def view(self, running: bool = False) -> dict[str, Any]:
        return {"state": self.state, "reason": self.reason, "checked_at": self.checked_at,
                "running": running}


def env_root(paths: config.Paths, env_key: str) -> Path:
    return paths.installs / "envs" / env_key


def lock_path(env_key: str, repo: Path | None = None) -> Path:
    return (repo or config.REPO_DIR) / "setup" / "envs" / env_key / "env.lock.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _locked_set(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)", line)
        if m:
            out[_norm(m.group(1))] = m.group(2)
    return out


def _installed_set(root: Path) -> dict[str, str]:
    have: dict[str, str] = {}
    for site in (root / "lib").glob("python*/site-packages"):
        for info in site.glob("*.dist-info"):
            stem = info.name[:-len(".dist-info")]
            name, _, version = stem.rpartition("-")
            if name:
                have[_norm(name)] = version
    return have


def _read_stamp(root: Path) -> dict[str, Any] | None:
    try:
        doc = json.loads((root / STAMP_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def _now() -> str:
    return now_iso()


def quick_check(paths: config.Paths, env_key: str, *, repo: Path | None = None) -> Health:
    """§14.7's quick check, reading files only: stamp, interpreter, distributions."""
    at = _now()
    if env_key not in registry.ENVIRONMENTS:
        return Health("fail", f"There's no environment called {env_key}.", at, False)
    root = env_root(paths, env_key)
    stamp = _read_stamp(root)
    setup_hint = f"In WSL run: setup/setup-engine.sh {env_key}"
    if stamp is None:
        reason = (f"The {env_key} environment isn't installed. {setup_hint}"
                  if not root.exists() else
                  f"The {env_key} environment has no readable stamp. {setup_hint}")
        return Health("not_run", reason, at, False, None,
                      (Check("stamp", "fail", reason),))
    size = stamp.get("size_bytes")
    size = size if isinstance(size, int) and not isinstance(size, bool) else None
    lock = lock_path(env_key, repo)
    checks: list[Check] = []
    try:
        lock_sha = _sha256(lock)
    except OSError:
        reason = f"setup/envs/{env_key}/env.lock.json is missing from the repository."
        return Health("fail", reason, at, True, size, (Check("stamp", "fail", reason),))
    if stamp.get("env_lock_sha256") != lock_sha:
        reason = (f"env_stale: The {env_key} environment was built from an older lock. "
                  f"{setup_hint}")
        return Health("fail", reason, at, True, size, (Check("stamp", "fail", reason),))
    checks.append(Check("stamp", "pass", "stamp matches env.lock.json"))
    interpreter = root / "bin" / "python"
    if not (root / "pyvenv.cfg").is_file() or not interpreter.exists():
        reason = f"The {env_key} environment's interpreter is missing. {setup_hint}"
        checks.append(Check("python", "fail", reason))
        return Health("fail", reason, at, True, size, tuple(checks))
    checks.append(Check("python", "pass", "interpreter present"))
    try:
        lockdoc = json.loads(lock.read_text(encoding="utf-8"))
        locked_file = "pip-freeze.txt" if lockdoc.get("kind") == "clone" else "requirements.lock.txt"
        want = _locked_set(lock.parent / locked_file)
        forbid = [_norm(f) for f in lockdoc.get("forbid", [])]
    except (OSError, ValueError):
        want, forbid = None, []
    if want is not None:
        have = _installed_set(root)
        diff = [f"{k}: have {have.get(k)}, locked {want.get(k)}"
                for k in sorted(set(have) | set(want)) if have.get(k) != want.get(k)]
        diff += [f"forbidden installed: {f}" for f in forbid if f in have]
        if diff:
            reason = "The installed packages differ from the lock: " + "; ".join(diff[:5])
            checks.append(Check("distributions", "fail", reason))
            return Health("fail", reason, at, True, size, tuple(checks))
        checks.append(Check("distributions", "pass", f"{len(want)} distributions match the lock"))
    return Health("pass", "The quick check passed.", at, True, size, tuple(checks))


def health_check(paths: config.Paths, env_key: str, *, repo: Path | None = None) -> Health:
    """The quick check plus the stamp's last standard check (§14.7): missing or failing reads so."""
    quick = quick_check(paths, env_key, repo=repo)
    if quick.state != "pass":
        return quick
    stamp = _read_stamp(env_root(paths, env_key)) or {}
    std = stamp.get("standard_check")
    state = std.get("state") if isinstance(std, dict) else None
    at = std.get("at") if isinstance(std, dict) and isinstance(std.get("at"), str) else quick.checked_at
    if state == "pass":
        return Health("pass", "The quick check and the last standard check passed.", at, True,
                      quick.size_bytes, quick.checks + (Check("standard", "pass", "last standard check passed"),))
    if state == "fail":
        reason = f"The last standard check of {env_key} failed. In WSL run: setup/setup-engine.sh {env_key}"
        return Health("fail", reason, at, True, quick.size_bytes,
                      quick.checks + (Check("standard", "fail", reason),))
    reason = f"The standard check hasn't run for the current {env_key} lock."
    return Health("not_run", reason, quick.checked_at, True, quick.size_bytes,
                  quick.checks + (Check("standard", "not_run", reason),))


def fake_health() -> Health:
    return Health("pass", FAKE_REASON, _now(), True, None, ())


# ---------------------------------------------------------------------------
# The catalogue
# ---------------------------------------------------------------------------

_ENGINE_LABELS: Final = {"chatterbox": "Chatterbox"}
_MODEL_LABELS: Final = {"chatterbox-en": "Chatterbox English",
                        "chatterbox-mtl-v2": "Chatterbox Multilingual v2"}
# The default narrator engine first (PLAN §7), then other local engines, then cloud engines.
_ENGINE_ORDER: Final = ("chatterbox",)
_PILOT: Final = {"chatterbox": "baseline"}


def engine_keys() -> list[str]:
    """Engines with a TTS model, in catalogue order. ASR engines are NQ judges, not engines."""
    found = {m.engine for m in registry.MODELS.values() if m.task == "tts"}
    ordered = [k for k in _ENGINE_ORDER if k in found]
    return ordered + sorted(found - set(ordered))


def _host_env(engine_key: str) -> tuple[str | None, str | None]:
    for host, models in registry.HOSTS.items():
        if any(registry.MODELS[m].engine == engine_key for m in models):
            return host, host if host in registry.ENVIRONMENTS else None
    return None, None


def engine_view(paths: config.Paths, engine_key: str, *, fake: bool, running: bool = False,
                health: Health | None = None, repo: Path | None = None,
                capabilities_dir: Path | str | None = None) -> dict[str, Any]:
    models = sorted((m for m in registry.MODELS.values()
                     if m.engine == engine_key and m.task == "tts"),
                    key=lambda m: (m.lab_only, m.model_key))
    if not models:
        raise KeyError(engine_key)
    default = models[0]
    host_key, env_key = _host_env(engine_key)
    if fake:
        h = health or fake_health()
        installed = True
    else:
        h = health or health_check(paths, env_key or engine_key, repo=repo)
        installed = h.installed
    measured = registry.load_capabilities(engine_key, capabilities_dir).get("models", {})
    caps = (registry.manifest(default.model_key, capabilities_dir, installed=installed,
                              fake=fake)["capabilities"] if default.model_key in measured else None)
    return {
        "key": engine_key, "label": _ENGINE_LABELS.get(engine_key, engine_key),
        "kind": "local", "host_key": host_key, "env_key": env_key,
        "licence_class": default.licence_class, "pilot": _PILOT.get(engine_key, "not_yet_piloted"),
        "fake": fake, "installed": installed, "health": h.view(running),
        "models": [{"key": m.model_key, "label": _MODEL_LABELS.get(m.model_key, m.model_key),
                    "model_rev": registry.FAKE_MODEL_REV if fake else m.model_rev,
                    "default": m is default, "lab_only": m.lab_only, "max_chars": m.max_chars,
                    "sample_rate": m.sample_rate} for m in models],
        "presets": [{"key": "default", "label": "Built-in voice"}] if fake else [], "params": [p.to_dict() for p in default.params],
        "capabilities": caps, "install": None, "paid": None,
    }


def engine_views(paths: config.Paths, *, fake: bool, running: set[str] | frozenset[str] = frozenset(),
                 repo: Path | None = None) -> list[dict[str, Any]]:
    return [engine_view(paths, k, fake=fake, running=k in running, repo=repo) for k in engine_keys()]
