"""The contract test (SPEC §6.17 test 1)."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

from tests.test_app import call, make
from voxpop_engine.app import create_app

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "export_openapi.py"
TARGET = ROOT / "docs" / "api" / "openapi-v1.json"


def _tool() -> Any:
    spec = importlib.util.spec_from_file_location("export_openapi", TOOL)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_regenerated_document_equals_checked_in_file() -> None:
    mod = _tool()
    assert TARGET.read_text(encoding="utf-8") == mod.render(mod.generate()), \
        "docs/api/openapi-v1.json is stale: run tools/export_openapi.py"


def test_document_shape() -> None:
    import json
    doc = json.loads(TARGET.read_text(encoding="utf-8"))
    assert doc["openapi"].startswith("3.1")
    for path in doc["paths"]:
        assert path == "/api/health" or path.startswith("/api/v1/"), path


@pytest.fixture
def app(paths: Any, db: Any) -> Any:
    return create_app(make(paths, db))


@pytest.mark.parametrize("path", ["/api/health", "/api/v1/state", "/api/v1/settings",
                                  "/api/v1/engines", "/api/v1/gpu", "/api/v1/queue",
                                  "/api/v1/admin/status"])
def test_success_bodies_are_objects(app: Any, path: str) -> None:
    r = call(app, "GET", path)
    assert r.status_code == 200, (path, r.text)
    assert isinstance(r.json(), dict)


@pytest.mark.parametrize("method,path,status", [
    ("GET", "/api/v1/nothing-here", 404),
    ("GET", "/api/v1/state?bogus=1", 400),
    ("DELETE", "/api/v1/state", 405),
    ("GET", "/api/v1/takes/not-an-id", 404),
])
def test_errors_have_error_message_and_no_store(app: Any, method: str, path: str,
                                                status: int) -> None:
    r = call(app, method, path)
    assert r.status_code == status, r.text
    body = r.json()
    assert isinstance(body["error"], str) and isinstance(body["message"], str)
    assert r.headers["cache-control"] == "no-store"
