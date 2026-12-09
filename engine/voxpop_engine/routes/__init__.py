"""Route modules (SPEC §6.4). Each module defines ``register(app, engine)``.

``app.create_app`` calls ``register_all``, which imports the modules named in ``MODULES`` that exist,
in order. Later units add their module name here (admin, state, booth, gpu, events) and nothing
else in ``app.py`` changes. The static-UI catch-all is registered last, after these.
"""
from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from fastapi import FastAPI

    from ..app import Engine

MODULES: Final[tuple[str, ...]] = ("admin", "state", "booth", "gpu", "events")


def register_all(app: FastAPI, engine: Engine, extra: Any = ()) -> None:
    """Register every present route module, then any ``extra`` callables ``(app, engine)``."""
    for name in MODULES:
        try:
            module = importlib.import_module(f"{__name__}.{name}")
        except ModuleNotFoundError as exc:
            if exc.name != f"{__name__}.{name}":
                raise  # the module exists but one of its imports is missing: a real error
            continue
        module.register(app, engine)
    for register in extra:
        register(app, engine)
