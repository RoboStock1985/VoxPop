"""Write docs/api/openapi-v1.json from the app (SPEC §6.1).

Run from engine/ with the control environment's python (engine/py.sh ../tools/export_openapi.py).
Builds the app over a throwaway fake engine in a temporary folder: no model, no GPU, no network.
With --check it only compares and exits 1 on a difference.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "docs" / "api" / "openapi-v1.json"
sys.path.insert(0, str(ROOT / "engine"))


def generate() -> dict[str, Any]:
    from voxpop_engine import config
    from voxpop_engine.app import AuthManager, build_engine, create_app
    from voxpop_engine.db import Database

    with tempfile.TemporaryDirectory(prefix="voxpop-openapi-") as tmp:
        root = Path(tmp)
        paths = config.Paths(app_home=root / "home", library_root=root / "library",
                             models_root=root / "models", lease_dir=root / "lease")
        paths.ensure()
        db = Database(paths.db_path)
        try:
            engine = build_engine(paths, db, fake=True,
                                  auth=AuthManager(launcher_secret=None, disabled=True, port=8765))
            return normalise(create_app(engine).openapi())
        finally:
            db.close()


def normalise(doc: dict[str, Any]) -> dict[str, Any]:
    """Make the document independent of set order.

    A route registered for GET and HEAD keeps its methods in a set, so FastAPI names both
    operations after whichever method iterates first (it varies with the hash seed). Rename each
    operation after its own method.
    """
    for item in doc.get("paths", {}).values():
        for method, op in item.items():
            if not isinstance(op, dict) or "operationId" not in op:
                continue
            base = op["operationId"].rsplit("_", 1)[0]
            op["operationId"] = f"{base}_{method}"
            for resp in op.get("responses", {}).values():
                for media in resp.get("content", {}).values():
                    schema = media.get("schema", {})
                    title = schema.get("title", "")
                    if title.startswith("Response "):
                        schema["title"] = title.rsplit(" ", 1)[0] + " " + method.capitalize()
    return doc


def render(doc: dict[str, Any]) -> str:
    return json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    text = render(generate())
    if "--check" in argv:
        current = TARGET.read_text(encoding="utf-8") if TARGET.is_file() else ""
        if current != text:
            print(f"{TARGET} is out of date; run tools/export_openapi.py", file=sys.stderr)
            return 1
        return 0
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    with open(TARGET, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"wrote {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
