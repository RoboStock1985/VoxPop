"""The NQ placement decision after GPU window 1 (SPEC §16.7–§16.9, §17.4 "After the window").

Run in ``control``, with no GPU and no model::

    engine/py.sh ../tools/nq_probe.py decide --window <window id>|last-w<n>
        [--library DIR] [--home DIR] [--data FILE] [--labels FILE] [--no-setting]

It reads, from ``<library>/Lab/gpu-windows/<window id>/``:

* ``nq-probe-data.json`` (schema 1): the probe data, whose shape ``probe_rules.nq_decision``
  documents: the four judges (large-v3 and large-v3-turbo, ``cpu_int8`` and ``gpu_fp16``), their
  transcripts of H, F and K, the CPU judge's times during ``golden_b`` and the parity RTFs. The
  window's steps write it (``nq_gpu``, ``nq_cpu``, ``golden_b``, ``known_bad``).
* ``nq-owner-labels.json`` (schema 1, optional): ``{"schema": 1, "labels": {"<F key>":
  {"text": "what the owner heard", "at": "<instant>"}}}``, the owner's transcripts for the
  disagreement step (§16.8).

It applies the rule (``probe_rules.nq_decision``) and writes ``nq-probe.json`` (schema 1) beside
them: every measurement, the rule that fired and the placement. When a placement was decided
(R1–R6), it then sets the ``nq_placement`` setting in the app home's database through the engine's
own settings code (M0-PLAN D12): ``cpu_int8`` is stored as ``cpu`` and ``gpu_fp16`` as ``gpu``
(§12's setting values). It holds the app home's engine lock while it writes, so it never writes
while an engine runs.

Exit codes: 0 decided, with the setting stored (or ``--no-setting``); 1 decided and recorded, but
the setting wasn't stored because an engine is running (stop it and run ``decide`` again); 2 bad
usage or probe data, nothing written; 3 waiting for the owner (``nq-probe.json`` lists what is
needed; the setting is unchanged).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import secrets
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final

_TOOLS: Final = Path(__file__).resolve().parent
try:
    import voxpop_engine  # noqa: F401
except ImportError:  # run as a script: tools/ is on sys.path, engine/ isn't
    sys.path.insert(0, str(_TOOLS.parent / "engine"))

from voxpop_engine import config, lifecycle, settings  # noqa: E402
from voxpop_engine.db import Database  # noqa: E402
from voxpop_engine.ids import now_iso  # noqa: E402
from voxpop_engine.library import make_stored  # noqa: E402


def _load_rules() -> Any:
    """``tools/probe_rules.py``, by path, under the name the tests' loader uses (one copy)."""
    name = "vp_tool_probe_rules"
    module = sys.modules.get(name)
    if module is None:
        spec = importlib.util.spec_from_file_location(name, _TOOLS / "probe_rules.py")
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return module


probe_rules = _load_rules()

SCHEMA: Final = 1
DATA_FILE: Final = "nq-probe-data.json"
LABELS_FILE: Final = "nq-owner-labels.json"
OUTPUT_FILE: Final = "nq-probe.json"
WINDOWS_REL: Final = ("Lab", "gpu-windows")
WINDOW_ID_RE: Final = re.compile(r"^(?P<date>\d{8})-w(?P<n>[1-9]\d*)(?P<part>[a-z]?)$")
LAST_RE: Final = re.compile(r"^last-w(?P<n>[1-9]\d*)$")
SETTING: Final = "nq_placement"
SETTING_VALUES: Final = {"cpu_int8": "cpu", "gpu_fp16": "gpu"}
EXIT_OK: Final = 0
EXIT_SETTING: Final = 1
EXIT_USAGE: Final = 2
EXIT_WAITING: Final = 3


class DecideError(Exception):
    """Bad usage or probe data: nothing is written."""


def windows_dir(library_root: Path) -> Path:
    return Path(library_root).joinpath(*WINDOWS_REL)


def resolve_window(library_root: Path, name: str) -> Path:
    """A window's folder from its id (``20261210-w1``, ``20261211-w1b``) or ``last-w<n>``, the
    newest window of plan ``w<n>`` (the latest date, then the latest continuation letter)."""
    base = windows_dir(library_root)
    last = LAST_RE.match(name)
    if last:
        found = []
        if base.is_dir():
            for d in base.iterdir():
                m = WINDOW_ID_RE.match(d.name)
                if d.is_dir() and m and m["n"] == last["n"]:
                    found.append(((m["date"], m["part"]), d))
        if not found:
            raise DecideError(f"no window of plan w{last['n']} under {base}")
        return max(found, key=lambda t: t[0])[1]
    if not WINDOW_ID_RE.match(name):
        raise DecideError(f"--window must be <YYYYMMDD>-w<n>[b..] or last-w<n>, not {name!r}")
    path = base / name
    if not path.is_dir():
        raise DecideError(f"no window folder {path}")
    return path


def _read_json(path: Path, what: str) -> tuple[Any, str]:
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        raise DecideError(f"no {what} at {path}") from None
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise DecideError(f"{what} at {path} isn't JSON: {exc}") from None
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        raise DecideError(f"{what} at {path} must be a schema {SCHEMA} object")
    return doc, hashlib.sha256(raw).hexdigest()


def _write_json(path: Path, doc: Any) -> None:
    """Write atomically: a ``.part`` file, synced, then renamed over the target."""
    data = (json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
    part = path.with_name(f"{path.name}.{secrets.token_hex(4)}.part")
    try:
        with open(part, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(part, path)
    finally:
        if part.exists():
            part.unlink()


def _stored(library_root: Path, path: Path) -> str:
    """``library:<rel>`` when the file lies in the library, else its absolute path."""
    try:
        rel = path.resolve().relative_to(Path(library_root).resolve())
    except ValueError:
        return str(path)
    return make_stored("library", "/".join(rel.parts))


def store_placement(app_home: Path, library_root: Path, placement: str) -> dict[str, Any]:
    """Set ``nq_placement`` in the app home's database, holding the engine lock (no engine runs
    while it's held). Returns what happened; never raises for a running engine."""
    value = SETTING_VALUES[placement]
    paths = config.Paths(app_home=Path(app_home), library_root=Path(library_root))
    lock = lifecycle.EngineLock(lifecycle.lock_path(paths))
    try:
        lock.acquire()
    except lifecycle.EngineLockHeld:
        return {"written": False, "setting": SETTING, "value": value,
                "reason": f"an engine is running (it holds {lifecycle.lock_path(paths)}): stop it "
                          f"and run decide again"}
    try:
        db = Database(paths.db_path)
        try:
            before = settings.get_settings(db)[SETTING]
            after = settings.update_settings(db, {SETTING: value})[SETTING]
        finally:
            db.close()
    finally:
        lock.release()
    return {"written": True, "setting": SETTING, "value": after, "previous": before,
            "db": str(paths.db_path)}


def decide(window: str, *, library_root: Path, app_home: Path, data_path: Path | None = None,
           labels_path: Path | None = None, set_setting: bool = True) -> tuple[int, dict[str, Any]]:
    """Run the decision for one window: returns (exit code, the nq-probe.json document)."""
    if str(app_home).startswith("/mnt/"):
        raise DecideError("the app home must not lie under /mnt/ (SQLite WAL needs ext4)")
    folder = resolve_window(library_root, window)
    data_path = data_path or folder / DATA_FILE
    data, data_sha = _read_json(data_path, "probe data")
    if data.get("window_id") not in (None, folder.name):
        raise DecideError(f"probe data is for window {data.get('window_id')!r}, not {folder.name!r}")
    labels_doc, labels_sha = None, None
    labels_path = labels_path or folder / LABELS_FILE
    if labels_path.exists():
        labels_doc, labels_sha = _read_json(labels_path, "owner labels")
    try:
        doc = probe_rules.nq_decision({**data, "window_id": folder.name},
                                      (labels_doc or {}).get("labels"))
    except probe_rules.ProbeError as exc:
        raise DecideError(f"probe data at {data_path}: {exc}") from None
    doc["decided_at"] = now_iso()
    doc["tool"] = "tools/nq_probe.py decide"
    doc["inputs"] = {
        "data": {"path": _stored(library_root, data_path), "sha256": data_sha},
        "labels": (None if labels_doc is None
                   else {"path": _stored(library_root, labels_path), "sha256": labels_sha}),
    }
    code = EXIT_OK
    if doc["state"] == "waiting_for_owner":
        doc["setting"] = {"written": False, "setting": SETTING,
                          "reason": "no placement was decided: waiting for the owner"}
        code = EXIT_WAITING
    elif not set_setting:
        doc["setting"] = {"written": False, "setting": SETTING,
                          "value": SETTING_VALUES[doc["placement"]], "reason": "--no-setting"}
    else:
        doc["setting"] = store_placement(app_home, library_root, doc["placement"])
        if not doc["setting"]["written"]:
            code = EXIT_SETTING
    _write_json(folder / OUTPUT_FILE, doc)
    doc["output"] = str(folder / OUTPUT_FILE)
    return code, doc


def _summary(doc: dict[str, Any]) -> str:
    if doc["state"] == "waiting_for_owner":
        head = "waiting for the owner"
    else:
        judge = doc["judge"] or {}
        head = (f"{doc['rule']}: {doc['placement']}"
                + (" (provisional)" if doc["provisional"] else "")
                + (f", judge {judge.get('model_key')} {judge.get('judge_id') or ''}".rstrip()))
    setting = doc.get("setting") or {}
    stored = (f"{SETTING} = {setting.get('value')!r} stored" if setting.get("written")
              else f"{SETTING} not stored ({setting.get('reason')})")
    return f"{head}. {doc['reason']}. {stored}. Wrote {doc['output']}"


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="nq_probe.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    d = sub.add_parser("decide", help="apply §16.8's rule to a window's probe data")
    d.add_argument("--window", required=True, help="<YYYYMMDD>-w<n>[b..] or last-w<n>")
    d.add_argument("--library", help="the library root (default: $VOXPOP_LIBRARY, then the "
                                     "real library)")
    d.add_argument("--home", help="the app home (default: $VOXPOP_HOME, then "
                                  f"{config.DEFAULT_APP_HOME})")
    d.add_argument("--data", help=f"the probe data (default: <window>/{DATA_FILE})")
    d.add_argument("--labels", help=f"the owner's labels (default: <window>/{LABELS_FILE})")
    d.add_argument("--no-setting", action="store_true",
                   help=f"record the decision without setting {SETTING}")
    args = ap.parse_args(argv)
    library = config.win_to_wsl(args.library or os.environ.get("VOXPOP_LIBRARY")
                                or config.REAL_LIBRARY_WSL)
    home = Path(os.path.expanduser(args.home or os.environ.get("VOXPOP_HOME")
                                   or config.DEFAULT_APP_HOME))
    try:
        code, doc = decide(args.window, library_root=library, app_home=home,
                           data_path=Path(args.data) if args.data else None,
                           labels_path=Path(args.labels) if args.labels else None,
                           set_setting=not args.no_setting)
    except DecideError as exc:
        print(f"nq_probe decide: {exc}", file=sys.stderr)
        return EXIT_USAGE
    print(_summary(doc))
    return code


if __name__ == "__main__":
    sys.exit(main())
