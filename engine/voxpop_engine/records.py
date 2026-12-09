"""Records with structure: the Booth, recipes, judges and the fixture voice (SPEC §12.5.1-§12.5.3, §12.1).

Every function takes a :class:`~voxpop_engine.db.Database` and runs in one transaction (joining
an open one). Derived rows (recipes, judges) are idempotent: the same definition finds its row,
a different definition under the same id raises :class:`~voxpop_engine.ids.IdCollisionError`.
"""
from __future__ import annotations

import secrets
import sqlite3
from typing import Any, Final

from .db import Database
from .ids import IdCollisionError, canonical_json, derived_id_from_json, new_id, now_iso
from .library import folder_name, short_id

BOOTH_TITLE: Final = "Booth"
FIXTURE_VOICE_NAME: Final = "Fixture voice"
FIXTURE_ENGINE_KEY: Final = "fake"
FIXTURE_PROVIDER_VOICE: Final = "default"
SEED_MAX: Final = 4_294_967_295

_RECIPE_FIELDS: Final = (
    "schema", "engine_key", "model_key", "model_rev", "weights_sha256", "provider_model_id",
    "host_key", "host_version", "patch_set", "env_key", "env_lock_sha256", "runtime", "device",
    "precision", "voice_id", "voice_ref_sha256", "provider_voice_id", "params", "sample_rate",
    "fake")
_JUDGE_REQUIRED: Final = ("model_key", "model_rev", "compute_type", "device")


def mint_base_seed() -> int:
    """A project's base seed: 0-4,294,967,295 (§12.5.1, §9)."""
    return secrets.randbelow(SEED_MAX + 1)


# -- the Booth --------------------------------------------------------------------------------

def ensure_booth(db: Database) -> tuple[str, str]:
    """The Booth project and its chapter, created once. Returns ``(project_id, chapter_id)``."""
    with db.write() as cx:
        row = cx.execute("SELECT id FROM projects WHERE kind = 'booth'").fetchone()
        if row is None:
            now = now_iso()
            pid = new_id("p")
            cx.execute(
                "INSERT INTO projects (id, kind, title, folder, settings_json, created_at, updated_at)"
                " VALUES (?, 'booth', ?, ?, ?, ?, ?)",
                (pid, BOOTH_TITLE, "Projects/booth_" + short_id(pid),
                 canonical_json({"base_seed": mint_base_seed()}), now, now))
        else:
            pid = row["id"]
        ch = cx.execute("SELECT id FROM chapters WHERE project_id = ? AND kind = 'booth'",
                        (pid,)).fetchone()
        if ch is None:
            now = now_iso()
            cid = new_id("c")
            cx.execute(
                "INSERT INTO chapters (id, project_id, position, kind, title, created_at, updated_at)"
                " VALUES (?, ?, 1, 'booth', ?, ?, ?)", (cid, pid, BOOTH_TITLE, now, now))
        else:
            cid = ch["id"]
    return pid, cid


def project_base_seed(db: Database, project_id: str) -> int:
    rows = db.read("SELECT json_extract(settings_json, '$.base_seed') AS s FROM projects WHERE id = ?",
                   (project_id,))
    if not rows or rows[0]["s"] is None:
        raise KeyError(f"project {project_id} has no base_seed")
    return int(rows[0]["s"])


# -- derived records --------------------------------------------------------------------------

def _ensure_derived(cx: sqlite3.Connection, table: str, column: str, rid: str, canonical: str,
                    insert_sql: str, insert_args: tuple[Any, ...]) -> None:
    row = cx.execute(f"SELECT {column} AS j FROM {table} WHERE id = ?", (rid,)).fetchone()
    if row is None:
        cx.execute(insert_sql, insert_args)
    elif row["j"] != canonical:
        raise IdCollisionError(f"id_collision: {rid} already names a different {table[:-1]} definition")


def recipe_id(recipe: dict[str, Any]) -> str:
    return derived_id_from_json("q", canonical_json(recipe))


def check_recipe(recipe: dict[str, Any]) -> None:
    if not isinstance(recipe, dict):
        raise ValueError("a recipe is a JSON object")
    missing = [f for f in _RECIPE_FIELDS if f not in recipe]
    extra = [k for k in recipe if k not in _RECIPE_FIELDS]
    if missing or extra:
        raise ValueError(f"recipe fields wrong: missing {missing}, unknown {extra}")
    if recipe["schema"] != 1:
        raise ValueError("recipe schema must be 1")
    for f in ("engine_key", "host_key", "host_version", "env_key", "precision"):
        if not isinstance(recipe[f], str) or not recipe[f]:
            raise ValueError(f"recipe {f} must be a non-empty string")
    if recipe["device"] not in ("cuda", "cpu", "cloud"):
        raise ValueError("recipe device must be cuda, cpu or cloud")
    if not isinstance(recipe["params"], dict):
        raise ValueError("recipe params must be an object")
    if not isinstance(recipe["sample_rate"], int) or isinstance(recipe["sample_rate"], bool) \
            or recipe["sample_rate"] <= 0:
        raise ValueError("recipe sample_rate must be a positive int")
    if not isinstance(recipe["fake"], bool):
        raise ValueError("recipe fake must be a bool")


def ensure_recipe(db: Database, recipe: dict[str, Any]) -> str:
    """Store the recipe (once) and return its id ``q_<16 hex>``; a different definition under the
    same id raises ``IdCollisionError``."""
    check_recipe(recipe)
    canonical = canonical_json(recipe)
    rid = derived_id_from_json("q", canonical)
    with db.write() as cx:
        _ensure_derived(
            cx, "recipes", "recipe_json", rid, canonical,
            "INSERT INTO recipes (id, recipe_json, engine_key, model_key, model_rev, env_lock_sha256,"
            " device, precision, voice_id, fake, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (rid, canonical, recipe["engine_key"], recipe["model_key"], recipe["model_rev"],
             recipe["env_lock_sha256"], recipe["device"], recipe["precision"], recipe["voice_id"],
             int(recipe["fake"]), now_iso()))
    return rid


def check_judge(config: dict[str, Any]) -> None:
    if not isinstance(config, dict):
        raise ValueError("a judge config is a JSON object")
    missing = [f for f in _JUDGE_REQUIRED if f not in config]
    if missing:
        raise ValueError(f"judge config lacks {missing}")


def ensure_judge(db: Database, config: dict[str, Any]) -> str:
    """Store the judge configuration (once) and return its id ``j_<16 hex>``."""
    check_judge(config)
    canonical = canonical_json(config)
    jid = derived_id_from_json("j", canonical)
    with db.write() as cx:
        _ensure_derived(cx, "judges", "config_json", jid, canonical,
                        "INSERT INTO judges (id, config_json, created_at) VALUES (?,?,?)",
                        (jid, canonical, now_iso()))
    return jid


# -- the fixture voice ------------------------------------------------------------------------

def ensure_fixture_voice(db: Database) -> str:
    """The one fixture voice (a preset bound to the fake engine), with its rights and engine
    records. Idempotent; returns the voice id."""
    with db.write() as cx:
        row = cx.execute("SELECT id FROM voices WHERE source = 'preset' AND bound_engine_key = ?"
                         " AND name = ?", (FIXTURE_ENGINE_KEY, FIXTURE_VOICE_NAME)).fetchone()
        if row is not None:
            return row["id"]
        now = now_iso()
        vid = new_id("v")
        cx.execute(
            "INSERT INTO voices (id, name, source, bound_engine_key, description, folder, created_at,"
            " updated_at) VALUES (?, ?, 'preset', ?, 'Built-in voice of the fake engine (tests)', ?, ?, ?)",
            (vid, FIXTURE_VOICE_NAME, FIXTURE_ENGINE_KEY,
             "Voices/" + folder_name(FIXTURE_VOICE_NAME, vid), now, now))
        cx.execute("INSERT INTO voice_rights (voice_id, basis, label, commercial_use, updated_at)"
                   " VALUES (?, 'engine_preset', 'ai_voice', 'unknown', ?)", (vid, now))
        cx.execute("INSERT INTO voice_engines (voice_id, engine_key, state, provider_voice_id,"
                   " prepared_at, updated_at) VALUES (?, ?, 'ready', ?, ?, ?)",
                   (vid, FIXTURE_ENGINE_KEY, FIXTURE_PROVIDER_VOICE, now, now))
    return vid
