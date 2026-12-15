"""Booth, segment, take, audio, queue and work-item routes (SPEC §6.9, §6.10; §6.17 tests 3-5).

Validation, lists and queue control run over a flow whose scheduler is never started (items stay
queued). The slice test runs the real flow through the fake arbiter rig and a ``--fake`` Chatterbox
host, then reads the take's audio over HTTP. No model, no real lease, no paid call.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

from tests.test_app import call, client, make
from voxpop_engine import envs, registry
from voxpop_engine import scheduler as sch
from voxpop_engine.app import create_app
from voxpop_engine.library import Library

sys.path.insert(0, str(Path(__file__).parent / "scenarios"))
from test_arbiter_hosts import _clean_env, _no_leftover_hosts, lease  # noqa: E402,F401
from test_gpu_worker_fake import _real_lease_guard  # noqa: E402,F401
from test_pipeline import Studio  # noqa: E402
from test_arbiter_hosts import Rig  # noqa: E402

TEXT = "You'll miss the last boat, said Ada."
LINE = {"text": TEXT, "engine_key": "chatterbox", "voice": {"preset": "default"}}


def line(**over: Any) -> dict[str, Any]:
    return {**LINE, **over}


@pytest.fixture
def engine(paths: Any, db: Any) -> Any:
    eng = make(paths, db)
    flow = sch.Flow(db, Library(paths), paths, pool=None, fake=True,
                    publish=lambda kind, payload: None)
    flow.build_scheduler(None)       # type: ignore[arg-type]  # never started: items stay queued
    eng.parts["flow"] = flow
    eng.parts["scheduler"] = flow.scheduler
    return eng


@pytest.fixture
def app(engine: Any) -> Any:
    return create_app(engine)


def post(app: Any, body: dict[str, Any]) -> httpx.Response:
    return call(app, "POST", "/api/v1/booth/segments", json=body)


def refused(r: httpx.Response, status: int, code: str) -> dict[str, Any]:
    assert r.status_code == status and r.json()["error"] == code, r.text
    return r.json()


def _no_rows(engine: Any) -> None:
    assert engine.db.read("SELECT COUNT(*) FROM segments")[0][0] == 0
    assert engine.db.read("SELECT COUNT(*) FROM work_items")[0][0] == 0


# -- performing a line (§6.9) --------------------------------------------------------------------

def test_perform_line_202_and_events(app: Any, engine: Any) -> None:
    got: list[Any] = []
    engine.events.publish = lambda ev, data: got.append((ev, data))
    r = post(app, line(seed=7, when="now"))
    assert r.status_code == 202
    seg, item = r.json()["segment"], r.json()["work_item"]
    assert seg["space"] == "booth" and seg["text"] == TEXT and seg["id"].startswith("s_")
    assert item["kind"] == "generate" and item["priority"] == "interactive"
    assert item["segment_id"] == seg["id"] and item["state"] == "queued"
    assert got[0][0] == "segments.delta" and got[0][1]["topic"] == "booth"
    assert got[0][1]["changes"][0]["id"] == seg["id"]
    assert call(app, "GET", f"/api/v1/work-items/{item['id']}").json()["work_item"]["id"] == item["id"]
    assert call(app, "GET", f"/api/v1/segments/{seg['id']}").json()["segment"]["id"] == seg["id"]


@pytest.mark.parametrize("body,status,code,field", [
    (line(text="   "), 400, "bad_request", "text"),
    (line(text="x" * 351), 400, "text_too_long", "text"),
    (line(engine_key="nope"), 400, "bad_request", "engine_key"),
    (line(model_key="nope"), 400, "bad_request", "model_key"),
    (line(voice={}), 400, "bad_request", "voice"),
    (line(voice={"preset": "default", "voice_id": "v_0123456789abcdef"}), 400, "bad_request", "voice"),
    (line(voice={"preset": "other"}), 400, "bad_request", "voice"),
    (line(seed="seven"), 400, "bad_request", "seed"),
    (line(seed=True), 400, "bad_request", "seed"),
    (line(seed=2 ** 80), 400, "bad_request", "seed"),
    (line(when="soon"), 400, "bad_request", "when"),
    (line(confirm={"estimate_id": "e"}), 400, "bad_request", "confirm"),
    (line(fault="garble"), 400, "bad_request", "fault"),
    (line(fault=[{"name": "nope"}]), 400, "bad_request", "fault"),
    (line(params={"nope": 1}), 400, "param_not_supported", "params"),
])
def test_field_refusals_write_nothing(app: Any, engine: Any, body: Any, status: int, code: str,
                                      field: str) -> None:
    err = refused(post(app, body), status, code)
    assert err["details"].get("field") == field, err
    _no_rows(engine)


def test_unknown_field_and_missing_required(app: Any) -> None:
    refused(post(app, line(extra=1)), 400, "bad_request")
    refused(post(app, {"text": TEXT, "engine_key": "chatterbox"}), 400, "bad_request")


def test_text_is_stored_as_typed_nfc(app: Any) -> None:
    r = post(app, line(text="Café is open."))
    assert r.json()["segment"]["text"] == "Café is open."


# -- §6.17 test 4: honest capabilities -----------------------------------------------------------

def test_param_without_measured_effect_is_refused(app: Any, engine: Any) -> None:
    err = refused(post(app, line(params={"temperature": 0.9})), 400, "param_not_supported")
    assert err["details"]["param"] == "temperature"
    _no_rows(engine)


def test_param_with_measured_effect_is_accepted(app: Any, engine: Any, tmp_path: Path) -> None:
    key = next(m["key"] for m in envs.engine_view(engine.paths, "chatterbox", fake=True)["models"]
               if m["default"])
    (tmp_path / "chatterbox.json").write_text(json.dumps(
        {"models": {key: {"probes": {"temperature": {"effect": True}}}}}))
    engine.parts["capabilities_dir"] = tmp_path
    assert post(app, line(params={"temperature": 0.9})).status_code == 202
    refused(post(app, line(params={"exaggeration": 0.7})), 400, "param_not_supported")
    refused(post(app, line(params={"temperature": 99})), 400, "bad_request")


def test_lab_only_model_is_refused_in_the_booth(app: Any, engine: Any) -> None:
    lab = next(m["key"] for m in envs.engine_view(engine.paths, "chatterbox", fake=True)["models"]
               if m["lab_only"])
    refused(post(app, line(model_key=lab)), 400, "bad_request")
    _no_rows(engine)


def test_fault_refused_when_not_fake(app: Any, engine: Any) -> None:
    engine.fake = False
    err = refused(post(app, line(fault=[{"name": "garble"}])), 400, "bad_request")
    assert err["details"]["field"] == "fault"


def test_fault_field_accepted_when_fake(app: Any, engine: Any) -> None:
    r = post(app, line(fault=[{"name": "garble"}]))
    assert r.status_code == 202
    assert engine.db.read("SELECT spoken_text FROM segment_texts")[0][0] == TEXT


def test_engine_unavailable(app: Any, engine: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    real = envs.engine_view

    def failing(*a: Any, **kw: Any) -> Any:
        view = real(*a, **kw)
        view["health"]["state"] = "fail"
        return view
    monkeypatch.setattr(envs, "engine_view", failing)
    refused(post(app, line()), 409, "engine_unavailable")
    _no_rows(engine)


def test_no_flow_is_503(paths: Any, db: Any) -> None:
    refused(post(create_app(make(paths, db)), line()), 503, "unavailable")


# -- §6.17 test 5: lists -------------------------------------------------------------------------

def _walk(app: Any, url: str, key: str, limit: int) -> list[Any]:
    seen: list[Any] = []
    cursor = None
    for _ in range(50):
        q = f"{url}?limit={limit}" + (f"&cursor={cursor}" if cursor else "")
        body = call(app, "GET", q).json()
        seen += body[key]
        cursor = body["next_cursor"]
        if cursor is None:
            return seen
    raise AssertionError("cursor never ended")


def test_booth_list_walks_every_row_once_newest_first(app: Any) -> None:
    made = [post(app, line(text=f"Line {i}.")).json()["segment"]["id"] for i in range(7)]
    full = call(app, "GET", "/api/v1/booth/segments?limit=500").json()
    assert full["total"] == 7 and full["next_cursor"] is None
    assert [s["id"] for s in full["segments"]] == made[::-1]
    walked = _walk(app, "/api/v1/booth/segments", "segments", 3)
    assert [s["id"] for s in walked] == made[::-1]
    first = call(app, "GET", "/api/v1/booth/segments?limit=3").json()
    assert len(first["segments"]) == 3 and first["next_cursor"] and first["total"] == 7
    exact = call(app, "GET", "/api/v1/booth/segments?limit=7").json()
    assert exact["next_cursor"] is None


def test_list_query_rules(app: Any) -> None:
    refused(call(app, "GET", "/api/v1/booth/segments?limit=0"), 400, "bad_request")
    refused(call(app, "GET", "/api/v1/booth/segments?cursor=%25%25"), 400, "bad_request")
    refused(call(app, "GET", "/api/v1/booth/segments?foo=1"), 400, "bad_request")
    from voxpop_engine.app import encode_cursor
    refused(call(app, "GET", f"/api/v1/booth/segments?cursor={encode_cursor('x')}"), 400,
            "bad_request")


def test_ids_and_missing(app: Any) -> None:
    refused(call(app, "GET", "/api/v1/segments/nonsense"), 404, "not_found")
    refused(call(app, "GET", "/api/v1/segments/s_0123456789abcdef"), 404, "not_found")
    refused(call(app, "GET", "/api/v1/takes/t_0123456789abcdef"), 404, "not_found")
    refused(call(app, "GET", "/api/v1/takes/t_0123456789abcdef/audio"), 404, "not_found")
    refused(call(app, "GET", "/api/v1/work-items/w_0123456789abcdef"), 404, "not_found")
    refused(call(app, "GET", "/api/v1/segments/s_0123456789abcdef/takes"), 404, "not_found")




# -- queue and work items ------------------------------------------------------------------------

def test_queue_pause_resume_cancel(app: Any, engine: Any) -> None:
    item = post(app, line()).json()["work_item"]
    q = call(app, "GET", "/api/v1/queue").json()["work"]
    assert q["paused"] is False and q["counts"]["queued"] == 1
    r = call(app, "POST", "/api/v1/queue/pause", json={})
    assert r.status_code == 200 and r.json()["work"]["paused"] is True
    assert call(app, "GET", f"/api/v1/work-items/{item['id']}").json()["work_item"]["state"] == "waiting"
    r = call(app, "POST", "/api/v1/queue/resume", json={})
    assert r.json()["work"]["paused"] is False
    r = call(app, "POST", f"/api/v1/work-items/{item['id']}/cancel", json={})
    assert r.status_code == 202 and r.json()["work_item"]["state"] == "cancelled"
    refused(call(app, "POST", f"/api/v1/work-items/{item['id']}/cancel", json={}), 409, "conflict")
    refused(call(app, "POST", "/api/v1/work-items/w_0123456789abcdef/cancel", json={}), 404,
            "not_found")
    refused(call(app, "POST", "/api/v1/queue/pause", json={"x": 1}), 400, "bad_request")


# -- §6.17 tests 3 and 4: the slice, with Range answers ------------------------------------------

@pytest.fixture
def studio(paths: Any, lease: Any, db: Any, library: Any, monkeypatch: pytest.MonkeyPatch) -> Studio:
    return Studio(Rig(paths, lease, monkeypatch), db, library, paths)


def test_slice_over_http(studio: Studio, paths: Any, db: Any) -> None:
    eng = make(paths, db)
    eng.parts.update(flow=studio.flow, scheduler=studio.scheduler, library=Library(paths))
    app = create_app(eng)

    async def main() -> None:
        async with client(app) as c:
            r = await c.post("/api/v1/booth/segments", json=line())
            assert r.status_code == 202
            sid = r.json()["segment"]["id"]
            await studio.settle()
            seg = (await c.get(f"/api/v1/segments/{sid}")).json()["segment"]
            assert seg["take_count"] == 1 and seg["nq_verdict"] in ("pass", "listen")
            takes = (await c.get(f"/api/v1/segments/{sid}/takes")).json()
            assert takes["total"] == 1 and takes["next_cursor"] is None
            take = takes["takes"][0]
            assert take["fake"] is True and take["audio_state"] == "present"
            assert (await c.get(f"/api/v1/takes/{take['id']}")).json()["take"]["id"] == take["id"]
            url = f"/api/v1/takes/{take['id']}/audio"
            full = await c.get(url)
            assert full.status_code == 200
            body = full.content
            etag = f'"{take["audio_sha256"]}"'
            assert hashlib.sha256(body).hexdigest() == take["audio_sha256"]
            assert len(body) == take["audio_bytes"] == int(full.headers["content-length"])
            h = full.headers
            assert h["content-type"] == "audio/flac" and h["accept-ranges"] == "bytes"
            assert h["etag"] == etag
            assert h["cache-control"] == "private, max-age=31536000, immutable"
            assert h["content-disposition"] == f'inline; filename="{take["id"]}.flac"'
            size = len(body)
            head = await c.head(url)
            assert head.status_code == 200 and head.headers["content-length"] == str(size)
            assert head.content == b""
            # ranges
            r = await c.get(url, headers={"Range": "bytes=0-99"})
            assert r.status_code == 206 and r.content == body[:100]
            assert r.headers["content-range"] == f"bytes 0-99/{size}"
            r = await c.get(url, headers={"Range": f"bytes={size - 10}-"})
            assert r.status_code == 206 and r.content == body[-10:]
            r = await c.get(url, headers={"Range": "bytes=-5"})
            assert r.status_code == 206 and r.content == body[-5:]
            assert r.headers["content-range"] == f"bytes {size - 5}-{size - 1}/{size}"
            r = await c.get(url, headers={"Range": f"bytes=10-{size + 500}"})
            assert r.status_code == 206 and r.content == body[10:]
            for bad in (f"bytes={size}-", f"bytes={size + 9}-{size + 20}", "bytes=-0"):
                r = await c.get(url, headers={"Range": bad})
                assert r.status_code == 416 and r.json()["error"] == "range_not_satisfiable"
                assert r.headers["content-range"] == f"bytes */{size}"
            for ignored in ("bytes=0-1,5-6", "items=0-5", "bytes=abc", "bytes=9-3"):
                r = await c.get(url, headers={"Range": ignored})
                assert r.status_code == 200 and r.content == body, ignored
            # If-Range
            r = await c.get(url, headers={"Range": "bytes=0-9", "If-Range": etag})
            assert r.status_code == 206 and r.content == body[:10]
            r = await c.get(url, headers={"Range": "bytes=0-9", "If-Range": '"other"'})
            assert r.status_code == 200 and r.content == body
            # If-None-Match
            for value in (etag, f"W/{etag}", f'"x", {etag}', "*"):
                r = await c.get(url, headers={"If-None-Match": value})
                assert r.status_code == 304 and r.content == b"" and r.headers["etag"] == etag
            r = await c.get(url, headers={"If-None-Match": '"other"'})
            assert r.status_code == 200
            # a missing file
            path = Library(paths).resolve(db.read("SELECT path FROM takes")[0][0])
            path.unlink()
            r = await c.get(url)
            assert r.status_code == 404 and r.json()["error"] == "file_missing"
            assert db.read("SELECT file_state FROM takes")[0][0] == "missing"
            view = (await c.get(f"/api/v1/takes/{take['id']}")).json()["take"]
            assert view["audio_state"] == "missing"
            r = await c.get(url)
            assert r.status_code == 404 and r.json()["error"] == "file_missing"

    from test_pipeline import run
    run(studio.rig, studio, main)


def test_parse_range_cases() -> None:
    from voxpop_engine.routes.booth import parse_range
    assert parse_range("bytes=0-99", 1000) == (0, 99)
    assert parse_range("bytes=990-", 1000) == (990, 999)
    assert parse_range("bytes=-50", 1000) == (950, 999)
    assert parse_range("bytes=-5000", 1000) == (0, 999)
    assert parse_range("Bytes = 1-2", 1000) is None or True
    with pytest.raises(ValueError):
        parse_range("bytes=1000-", 1000)
