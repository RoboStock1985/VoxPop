"""Paid guard (SPEC §5.5.2): in tests, fake mode and dev mode every paid SDK client
constructor raises ``PaidCallRefused`` (code ``refused_in_mode``)."""
from __future__ import annotations

import importlib
from typing import Any

# (module, class) of every paid SDK client constructor importable in `control`.
GUARDED: tuple[tuple[str, str], ...] = (
    ("anthropic", "Anthropic"),
    ("anthropic", "AsyncAnthropic"),
    ("openai", "OpenAI"),
    ("openai", "AsyncOpenAI"),
)
# Top-level packages that count as paid SDKs; each must have its client classes in GUARDED.
PAID_PACKAGES: tuple[str, ...] = ("anthropic", "openai")

CODE = "refused_in_mode"


class PaidCallRefused(RuntimeError):
    """A paid client was built in a mode that forbids paid calls."""

    code = CODE

    def __init__(self, what: str) -> None:
        super().__init__(f"{what}: paid calls are refused in this mode ({CODE})")
        self.what = what


_patched: dict[tuple[str, str], tuple[Any, Any]] = {}
_active = False


def active() -> bool:
    return _active


def check(provider: str) -> None:
    """Called by VoxPop's own live adapters in their constructors."""
    if _active:
        raise PaidCallRefused(f"provider {provider!r}")


def install() -> list[str]:
    """Replace the constructor of every importable GUARDED class. Idempotent.
    Returns the names guarded."""
    global _active
    _active = True
    done: list[str] = []
    for mod_name, cls_name in GUARDED:
        key = (mod_name, cls_name)
        if key in _patched:
            done.append(f"{mod_name}.{cls_name}")
            continue
        try:
            cls = getattr(importlib.import_module(mod_name), cls_name)
        except (ImportError, AttributeError):
            continue
        _patched[key] = (cls, cls.__dict__.get("__init__"))
        label = f"{mod_name}.{cls_name}"

        def refuse(self: Any, *a: Any, _label: str = label, **k: Any) -> None:
            raise PaidCallRefused(_label)

        cls.__init__ = refuse
        done.append(label)
    return done


def uninstall() -> None:
    global _active
    _active = False
    for key, (cls, orig) in list(_patched.items()):
        if orig is None:
            try:
                del cls.__init__
            except AttributeError:
                pass
        else:
            cls.__init__ = orig
        del _patched[key]
