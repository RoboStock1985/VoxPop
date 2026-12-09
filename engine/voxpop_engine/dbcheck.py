"""Database consistency checks and segment search (SPEC §12.10.1).

The checks run on a read-only connection (``Database.open_readonly()``) and never write. Each
returns a list of :class:`Problem`; an empty list means the database is clean. Search turns free
text into a safe FTS5 query and reads ``segments_fts``.
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final

from .db import Database
from .ids import canonical_json, check_date, check_instant, derived_id_from_json, is_valid_id
from .library import parse_stored, check_rel
from .states import segment_state

_FTS_TOKEN_RE: Final = re.compile(r"[^\W_]+")
# Text columns named ``*_id`` that hold something other than a record id.
_NOT_RECORD_IDS: Final = frozenset({"req_id", "provider_voice_id", "provider_model_id"})
_PATH_COLUMNS: Final = frozenset({"path", "mirror_path", "words_path", "report_path"})


@dataclass(frozen=True)
class Problem:
    check: str      # the check's name (a key of CHECKS)
    table: str
    record: str     # the row's id, or a short description when it has none
    detail: str

    def __str__(self) -> str:
        return f"[{self.check}] {self.table} {self.record}: {self.detail}"


# -- search -----------------------------------------------------------------------------------

def fts_query(text: str) -> str | None:
    """Free text -> a safe FTS5 query: each word becomes ``"word"*``, ANDed.

    Only letter/digit runs survive, so quotes, asterisks, hyphens, parentheses and FTS keywords
    in user input can never change the query's meaning or raise a syntax error. None when the
    text holds no searchable word.
    """
    tokens = _FTS_TOKEN_RE.findall(text or "")
    if not tokens:
        return None
    return " AND ".join(f'"{t}"*' for t in tokens)


def search_segments(cx: sqlite3.Connection, text: str, *, chapter_id: str | None = None,
                    project_id: str | None = None, include_removed: bool = False,
                    limit: int = 50) -> list[sqlite3.Row]:
    """Segments whose manuscript or spoken text holds every word of ``text`` (prefix match,
    accents folded by the index's tokenizer), best match first. No searchable word: no rows."""
    match = fts_query(text)
    if match is None:
        return []
    sql = ("SELECT s.id, s.chapter_id, s.position, s.state, s.manuscript_text, s.spoken_text"
           " FROM segments_fts f JOIN segments s ON s.rowid = f.rowid"
           " JOIN chapters c ON c.id = s.chapter_id WHERE segments_fts MATCH ?")
    args: list[Any] = [match]
    if chapter_id is not None:
        sql += " AND s.chapter_id = ?"
        args.append(chapter_id)
    if project_id is not None:
        sql += " AND c.project_id = ?"
        args.append(project_id)
    if not include_removed:
        sql += " AND s.state <> 'removed'"
    sql += " ORDER BY bm25(segments_fts), c.position, s.position LIMIT ?"
    args.append(int(limit))
    return cx.execute(sql, args).fetchall()


# -- the checks -------------------------------------------------------------------------------

def check_segment_text(cx: sqlite3.Connection) -> list[Problem]:
    """Each segment's current text equals its newest ``segment_texts`` revision."""
    out = []
    for r in cx.execute(
            "SELECT s.id, s.text_rev, s.manuscript_text, s.spoken_text, s.spoken_sha256,"
            " (SELECT MAX(text_rev) FROM segment_texts t WHERE t.segment_id = s.id) AS newest"
            " FROM segments s"):
        if r["newest"] is None:
            if r["text_rev"] != 0:
                out.append(Problem("segment_text", "segments", r["id"],
                                   f"text_rev {r['text_rev']} but no revision rows"))
            continue
        t = cx.execute("SELECT manuscript_text, spoken_text, spoken_sha256 FROM segment_texts"
                       " WHERE segment_id = ? AND text_rev = ?", (r["id"], r["newest"])).fetchone()
        bad = [c for c in ("manuscript_text", "spoken_text", "spoken_sha256") if r[c] != t[c]]
        if r["text_rev"] != r["newest"]:
            bad.insert(0, f"text_rev {r['text_rev']} != newest {r['newest']}")
        if bad:
            out.append(Problem("segment_text", "segments", r["id"],
                               "differs from its newest revision: " + ", ".join(bad)))
    return out


def check_block_text(cx: sqlite3.Connection) -> list[Problem]:
    """Each block's current text equals its newest ``block_texts`` revision (by manuscript n)."""
    out = []
    for b in cx.execute("SELECT id, text, text_sha256, manuscript_rev_id FROM blocks"):
        t = cx.execute(
            "SELECT bt.text, bt.text_sha256, bt.manuscript_rev_id FROM block_texts bt"
            " JOIN manuscript_revisions r ON r.id = bt.manuscript_rev_id"
            " WHERE bt.block_id = ? ORDER BY r.n DESC LIMIT 1", (b["id"],)).fetchone()
        if t is None:
            if b["manuscript_rev_id"] is not None or b["text"] != "":
                out.append(Problem("block_text", "blocks", b["id"],
                                   "has text or a revision but no block_texts rows"))
            continue
        bad = [c for c, k in (("text", "text"), ("text_sha256", "text_sha256"),
                              ("manuscript_rev_id", "manuscript_rev_id")) if b[c] != t[k]]
        if bad:
            out.append(Problem("block_text", "blocks", b["id"],
                               "differs from its newest revision: " + ", ".join(bad)))
    return out


def check_segment_state(cx: sqlite3.Connection) -> list[Problem]:
    """Each segment's state equals its recomputation (§12.6.1)."""
    out = []
    for r in cx.execute("SELECT id, state FROM segments").fetchall():
        want = segment_state(cx, r["id"])
        if want != r["state"]:
            out.append(Problem("segment_state", "segments", r["id"],
                               f"stored {r['state']!r}, recomputed {want!r}"))
    return out


def check_take_nq(cx: sqlite3.Connection) -> list[Problem]:
    """Each take's ``nq_state`` and ``nq_score`` equal its deciding check's state and score."""
    out = []
    for t in cx.execute("SELECT id, nq_state, nq_score, nq_check_id FROM takes"):
        if t["nq_check_id"] is None:
            if t["nq_state"] != "not_run" or t["nq_score"] is not None:
                out.append(Problem("take_nq", "takes", t["id"],
                                   "no deciding check but NQ columns are set"))
            continue
        c = cx.execute("SELECT kind, take_id, state, score FROM nq_checks WHERE id = ?",
                       (t["nq_check_id"],)).fetchone()
        if c is None:
            out.append(Problem("take_nq", "takes", t["id"],
                               f"deciding check {t['nq_check_id']} does not exist"))
        elif c["kind"] != "take" or c["take_id"] != t["id"]:
            out.append(Problem("take_nq", "takes", t["id"],
                               f"deciding check {t['nq_check_id']} belongs to another record"))
        elif c["state"] != t["nq_state"] or c["score"] != t["nq_score"]:
            out.append(Problem("take_nq", "takes", t["id"],
                               f"nq {t['nq_state']}/{t['nq_score']} but check says "
                               f"{c['state']}/{c['score']}"))
    return out


def check_voice_rights(cx: sqlite3.Connection) -> list[Problem]:
    """Every voice has a rights row."""
    return [Problem("voice_rights", "voices", r["id"], "no voice_rights row")
            for r in cx.execute("SELECT v.id FROM voices v LEFT JOIN voice_rights r"
                                " ON r.voice_id = v.id WHERE r.voice_id IS NULL")]


_RECIPE_COLUMNS: Final = ("engine_key", "model_key", "model_rev", "env_lock_sha256", "device",
                          "precision", "voice_id")


def _derived(cx: sqlite3.Connection, table: str, prefix: str, column: str,
             check: str) -> list[Problem]:
    """Rows of ``table`` whose JSON column is canonical and whose id is derived from it."""
    out = []
    for r in cx.execute(f"SELECT * FROM {table}").fetchall():
        text = r[column]
        try:
            canonical = canonical_json(json.loads(text))
        except (ValueError, TypeError):
            out.append(Problem(check, table, r["id"], f"{column} is not valid JSON"))
            continue
        if canonical != text:
            out.append(Problem(check, table, r["id"], f"{column} is not in canonical form"))
        if r["id"] != derived_id_from_json(prefix, text):
            out.append(Problem(check, table, r["id"], f"id is not derived from {column}"))
        if table == "recipes":
            doc = json.loads(text)
            for c in _RECIPE_COLUMNS:
                if r[c] != doc.get(c):
                    out.append(Problem(check, table, r["id"],
                                       f"column {c} {r[c]!r} != JSON {doc.get(c)!r}"))
            if r["fake"] != int(bool(doc.get("fake"))):
                out.append(Problem(check, table, r["id"],
                                   f"column fake {r['fake']!r} != JSON {doc.get('fake')!r}"))
        elif table == "lab_systems":
            doc = json.loads(text)
            for c in ("engine_key", "model_key"):
                if isinstance(doc, dict) and r[c] != doc.get(c):
                    out.append(Problem(check, table, r["id"],
                                       f"column {c} {r[c]!r} != JSON {doc.get(c)!r}"))
    return out


def check_recipes(cx: sqlite3.Connection) -> list[Problem]:
    """Each recipe's columns equal its JSON and its id equals its derivation (also judges and
    Lab systems, whose ids are derived the same way)."""
    return (_derived(cx, "recipes", "q", "recipe_json", "recipe")
            + _derived(cx, "judges", "j", "config_json", "recipe")
            + _derived(cx, "lab_systems", "y", "system_json", "recipe"))


def _tables(cx: sqlite3.Connection) -> list[str]:
    return [r[0] for r in cx.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        " AND name NOT LIKE 'segments_fts%' ORDER BY name")]


def _text_columns(cx: sqlite3.Connection, table: str) -> list[str]:
    return [r["name"] for r in cx.execute(f"PRAGMA table_info({table})") if r["type"] == "TEXT"]


def check_paths(cx: sqlite3.Connection) -> list[Problem]:
    """Every stored path follows §1.8.8; every ``folder`` is a legal library-relative path."""
    out = []
    for table in _tables(cx):
        for col in _text_columns(cx, table):
            if col not in _PATH_COLUMNS and col != "folder":
                continue
            for r in cx.execute(f"SELECT rowid AS rid, * FROM {table} WHERE {col} IS NOT NULL"):
                try:
                    (check_rel if col == "folder" else parse_stored)(r[col])
                except ValueError as exc:
                    out.append(Problem("paths", table, _label(r), f"{col}: {exc}"))
    return out


def _label(r: sqlite3.Row) -> str:
    return str(r["id"]) if "id" in r.keys() else f"rowid {r['rid']}"


def check_ids_and_times(cx: sqlite3.Connection) -> list[Problem]:
    """Every id follows §1.2.1 and every ``_at`` / ``_date`` value follows §1.3."""
    out = []
    for table in _tables(cx):
        cols = []
        for col in _text_columns(cx, table):
            if col.endswith("_at"):
                cols.append((col, check_instant))
            elif col.endswith("_date"):
                cols.append((col, check_date))
            elif (col == "id" or col.endswith("_id")) and col not in _NOT_RECORD_IDS:
                cols.append((col, _id_checker))
        for col, fn in cols:
            for r in cx.execute(f"SELECT rowid AS rid, * FROM {table} WHERE {col} IS NOT NULL"):
                try:
                    fn(r[col])
                except ValueError as exc:
                    out.append(Problem("ids_times", table, _label(r), f"{col}: {exc}"))
    return out


def _id_checker(value: object) -> None:
    if not is_valid_id(value):
        raise ValueError(f"not a valid id: {value!r}")


CHECKS: Final[dict[str, Callable[[sqlite3.Connection], list[Problem]]]] = {
    "segment_text": check_segment_text,
    "block_text": check_block_text,
    "segment_state": check_segment_state,
    "take_nq": check_take_nq,
    "voice_rights": check_voice_rights,
    "recipe": check_recipes,
    "paths": check_paths,
    "ids_times": check_ids_and_times,
}


def run_checks(cx: sqlite3.Connection, only: list[str] | None = None) -> list[Problem]:
    """Run every check (or those named) on ``cx``; an empty list means a clean database."""
    row_factory = cx.row_factory
    cx.row_factory = sqlite3.Row
    try:
        out: list[Problem] = []
        for name, fn in CHECKS.items():
            if only is None or name in only:
                out.extend(fn(cx))
        return out
    finally:
        cx.row_factory = row_factory


def check_database(db: Database, only: list[str] | None = None) -> list[Problem]:
    """Open the database read-only, run the checks and close it."""
    cx = db.open_readonly()
    try:
        cx.execute("BEGIN")          # one consistent snapshot
        try:
            return run_checks(cx, only)
        finally:
            cx.execute("COMMIT")
    finally:
        cx.close()
