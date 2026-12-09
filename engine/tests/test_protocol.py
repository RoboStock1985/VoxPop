"""Protocol v1 (SPEC §8.4-§8.9, §8.11.3, §8.12; §9.7.1's test_protocol.py inventory).

Framing, the 1 MiB limit, parsing and refusals, ParamSpec validation through `tts.generate`, a
real-mode parser refusing `fault`, event shapes and exit codes. Pure: no host process, no model,
no GPU (one tiny subprocess proves `exit_now` skips finalisation).
"""
from __future__ import annotations

import gc
import io
import itertools
import json
import os
import subprocess
import sys
import threading
import weakref
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import config, registry
from voxpop_engine import protocol as P

ENGINE_DIR = Path(__file__).resolve().parent.parent
MAX = P.MAX_LINE_BYTES
HEX = "a" * 64
DROP = object()
_n = itertools.count(1)


def line(obj: Any) -> bytes:
    return json.dumps(obj).encode("utf-8") + b"\n"


def rid() -> str:
    return f"c:{next(_n)}"


def read_all(data: bytes, **kwargs: Any) -> list[bytes | None]:
    """Everything read_lines yields for ``data`` written into a pipe by another thread."""
    read_fd, write_fd = os.pipe()

    def feed() -> None:
        try:
            view = memoryview(data)
            while view:
                view = view[os.write(write_fd, view):]
        finally:
            os.close(write_fd)

    writer = threading.Thread(target=feed)
    writer.start()
    try:
        return list(P.read_lines(read_fd, **kwargs))
    finally:
        writer.join()
        os.close(read_fd)


def gen(tmp: Path, **over: Any) -> dict[str, Any]:
    """§8.7.4's example; ``DROP`` removes a field."""
    n = next(_n)
    cmd = {"cmd": "tts.generate", "req_id": f"w_3f9a0c2b7d14e865:{n}",
           "model_key": "chatterbox-en", "voice_key": "v_3f9a0c2b7d14e865:9c1e44aa07b3d2f1",
           "text": "It was a bright cold day in April.", "language": "en-GB", "seed": 1234567,
           "params": {"exaggeration": 0.5, "cfg_weight": 0.5},
           "out_wav": str(tmp / f"w_3f9a0c2b7d14e865-{n}.wav"),
           "progress": False, "lease_wait_s": None, "fault": None}
    cmd.update(over)
    return {k: v for k, v in cmd.items() if v is not DROP}


def refused(parser: P.CommandParser, raw: Any, *, req_id: Any = ..., field: Any = ...) -> P.HostError:
    data = raw if raw is None or isinstance(raw, bytes) else line(raw)
    with pytest.raises(P.HostError) as info:
        parser.parse(data)
    err = info.value
    assert err.code == "bad_request" and err.fatal is False
    if req_id is not ...:
        assert err.req_id == req_id
    if field is not ...:
        assert (err.details or {}).get("field") == field
    assert P.event_problems(err.event()) == []
    return err


@pytest.fixture
def tmp_out(paths: Any) -> Path:
    return Path(paths.tmp_dir)


@pytest.fixture
def real(tmp_out: Path) -> P.CommandParser:
    return P.CommandParser.for_host("chatterbox", fake=False, tmp_dir=tmp_out)


@pytest.fixture
def fake(tmp_out: Path) -> P.CommandParser:
    return P.CommandParser.for_host("chatterbox", fake=True, tmp_dir=tmp_out)


@pytest.fixture
def every_model(tmp_out: Path) -> P.CommandParser:
    return P.CommandParser(fake=False, models=registry.MODELS, tmp_dir=tmp_out)


# ---------------------------------------------------------------------------
# Framing and the 1 MiB limit (§8.4)
# ---------------------------------------------------------------------------

def test_read_lines_frames_lines_split_across_reads() -> None:
    data = (b'{"cmd":"ping"}\n{"cmd":' + b'"unload"}\n' + b"x" * 250 + b"\n"
            + b'{"cmd":"shutdown"}\n' + b'{"tail":1}')
    assert read_all(data, chunk_size=7, max_bytes=100) == [
        b'{"cmd":"ping"}\n', b'{"cmd":"unload"}\n', None, b'{"cmd":"shutdown"}\n', b'{"tail":1}']


@pytest.mark.parametrize("chunk_size", [1, 7, 64, 101, 4096])
def test_read_lines_limit_is_exact_however_reads_split(chunk_size: int) -> None:
    data = b"a" * 100 + b"\n" + b"b" * 101 + b"\n" + b"c" * 500 + b"\nok\n"
    assert read_all(data, chunk_size=chunk_size, max_bytes=100) == [
        b"a" * 100 + b"\n", None, None, b"ok\n"]


def test_read_lines_eof_cases() -> None:
    assert read_all(b"") == []
    assert read_all(b"one\ntwo") == [b"one\n", b"two"]
    assert read_all(b"one\n" + b"z" * 50, max_bytes=10) == [b"one\n", None]


def test_read_lines_one_mib_through_a_pipe() -> None:
    data = b"x" * MAX + b"\n" + b"y" * (MAX + 1) + b"\n" + b'{"cmd":"ping"}\n'
    assert read_all(data) == [b"x" * MAX + b"\n", None, b'{"cmd":"ping"}\n']


def test_an_oversized_command_is_bad_request_with_no_req_id(real: P.CommandParser) -> None:
    err = refused(real, None, req_id=None)
    assert err.details == {"limit_bytes": MAX} and "longer than" in err.message
    padded = b'{"cmd":"ping","req_id":"c:big","pad":"' + b"p" * MAX + b'"}\n'
    assert "longer than" in refused(real, padded, req_id=None).message
    assert not real.seen("c:big")


def test_encode_line_is_compact_utf8_and_bounded() -> None:
    data = P.encode_line({"ev": "x", "text": "café", "n": [1, 2.5]})
    assert data == '{"ev":"x","text":"café","n":[1,2.5]}\n'.encode("utf-8")
    assert P.decode_event(data) == {"ev": "x", "text": "café", "n": [1, 2.5]}
    base = len(P.encode_line({"ev": "x", "p": ""})) - 1
    assert len(P.encode_line({"ev": "x", "p": "p" * (MAX - base)})) == MAX + 1
    for bad in ({"ev": "x", "p": "p" * (MAX - base + 1)}, {"ev": "x", "v": float("nan")},
                {"ev": "x", "v": float("inf")}, {"ev": "x", "v": "\ud800"}, {"ev": "x", "v": {1j}}):
        with pytest.raises(P.EventError):
            P.encode_line(bad)


@pytest.mark.parametrize("raw", [
    b"\xff\xfe{}\n", b"not json\n", b'{"a":NaN}\n', b'{"a":Infinity}\n', b'{"a":-Infinity}\n',
    b'{"a":1e999}\n', b'{"a":1,"a":2}\n', b'{"a":"\\ud800"}\n', b'{"a":1} trailing\n',
    b"[" * 100_000 + b"]" * 100_000 + b"\n", b'{"a":"' + b"q" * MAX + b'"}\n',
])
def test_loads_line_is_strict(raw: bytes) -> None:
    with pytest.raises(P.FramingError):
        P.loads_line(raw)


def test_loads_line_accepts_surrogate_pairs_and_whitespace() -> None:
    assert P.loads_line(b' \t{"a":"\\ud83d\\ude00"}\r\n') == {"a": "\U0001F600"}
    for bad in (b"[1]\n", b'{"ev":5}\n', b"{}\n"):
        with pytest.raises(P.FramingError):
            P.decode_event(bad)


# ---------------------------------------------------------------------------
# Parsing and refusals (§8.4, §8.7)
# ---------------------------------------------------------------------------

def test_the_spec_examples_parse(real: P.CommandParser, every_model: P.CommandParser,
                                 tmp_out: Path) -> None:
    load = real.parse(line({"cmd": "load", "req_id": "c:1", "model_key": "chatterbox-en",
                            "evict": ["chatterbox-mtl-v2"], "progress": False}))
    assert load is not None and load.model is registry.MODELS["chatterbox-en"]
    assert load.args == {"fault": None, "progress": False, "lease_wait_s": None,
                         "model_key": "chatterbox-en", "evict": ["chatterbox-mtl-v2"]}
    unload = real.parse(line({"cmd": "unload", "req_id": "c:2", "model_keys": ["chatterbox-en"]}))
    assert unload is not None and unload["model_keys"] == ["chatterbox-en"]
    all_models = real.parse(line({"cmd": "unload", "req_id": "c:2b"}))
    assert all_models is not None and all_models["model_keys"] is None
    prep = real.parse(line({
        "cmd": "voice.prepare", "req_id": "c:3", "model_key": "chatterbox-en",
        "voice_key": "v_3f9a0c2b7d14e865:9c1e44aa07b3d2f1",
        "ref_audio": ["/home/david/.local/share/voxpop/work/voices/v_3f9a0c2b7d14e865/chatterbox/ref.flac"],
        "ref_text": None, "preset": None}))
    assert prep is not None and prep["ref_text"] is None and prep["embedding"] is None
    tts = real.parse(line(gen(tmp_out)))
    assert tts is not None and tts.cmd == "tts.generate" and tts["seed"] == 1234567
    assert tts.params_resolved == {"exaggeration": 0.5, "cfg_weight": 0.5, "temperature": 0.8,
                                   "repetition_penalty": 1.2, "min_p": 0.08, "top_p": 0.92,
                                   "seed": 1234567}
    asr = every_model.parse(line({
        "cmd": "asr.transcribe", "req_id": "w_7a2e91c04b6d3f58:1",
        "model_key": "faster-whisper-large-v3",
        "audio": "/home/david/.local/share/voxpop/work/takes/t_3f9a0c2b7d14e865.flac",
        "language": "en", "out_json": str(tmp_out / "w_7a2e91c04b6d3f58-1.json"),
        "progress": False, "fault": None}))
    assert asr is not None and asr["language"] == "en" and asr.lease_wait_s is None
    cancel = real.parse(line({"cmd": "cancel", "req_id": "c:9", "target": "w_3f9a0c2b7d14e865:1"}))
    ping = real.parse(line({"cmd": "ping", "req_id": "c:10"}))
    shutdown = real.parse(line({"cmd": "shutdown", "req_id": "c:12"}))
    assert cancel is not None and cancel["target"] == "w_3f9a0c2b7d14e865:1" and cancel.by_reader
    assert ping is not None and ping.by_reader and ping.args == {"fault": None, "progress": False}
    assert shutdown is not None and not shutdown.by_reader


def test_blank_lines_are_skipped(real: P.CommandParser) -> None:
    assert real.parse(b"\n") is None and real.parse(b" \t\r\n") is None and real.parse("") is None


@pytest.mark.parametrize("raw", [
    b"not json\n", b"\xc3\x28\n", b"[1, 2]\n", b'"ping"\n', b"null\n",
    b'{"cmd":"ping","req_id":"c:nan","x":NaN}\n', b'{"cmd":"ping","req_id":"c:d","req_id":"c:e"}\n',
])
def test_framing_refusals_answer_no_command(real: P.CommandParser, raw: bytes) -> None:
    err = refused(real, raw, req_id=None)
    assert err.cmd is None and err.event()["req_id"] is None


def test_refusals_name_the_command_when_its_req_id_is_usable(real: P.CommandParser) -> None:
    err = refused(real, {"cmd": 5, "req_id": "c:a1"}, req_id="c:a1", field="cmd")
    assert err.cmd is None
    err = refused(real, {"req_id": "c:a2"}, req_id="c:a2", field="cmd")
    err = refused(real, {"cmd": "bogus", "req_id": "c:a3"}, req_id="c:a3", field="cmd")
    assert "unknown command 'bogus'" in err.message
    err = refused(real, {"cmd": "ping", "req_id": "c:a4", "extra": 1}, req_id="c:a4", field="extra")
    assert err.cmd == "ping" and err.event()["cmd"] == "ping"
    # The refused line used its req_id up.
    err = refused(real, {"cmd": "ping", "req_id": "c:a4"}, req_id=None, field="req_id")
    assert "already used" in err.message and err.cmd == "ping"


@pytest.mark.parametrize("value", [DROP, None, 5, "", "C:1", "a b", "x" * 65, "c:1\n", "é", ["c:1"]])
def test_bad_req_ids_are_refused(real: P.CommandParser, value: Any) -> None:
    cmd = {"cmd": "ping", "req_id": value}
    if value is DROP:
        del cmd["req_id"]
    err = refused(real, cmd, req_id=None, field="req_id")
    assert err.cmd == "ping"


def test_req_ids_are_unique_for_the_life_of_the_host(real: P.CommandParser) -> None:
    longest = "x" * 64
    assert real.parse(line({"cmd": "ping", "req_id": longest})) is not None
    refused(real, {"cmd": "shutdown", "req_id": longest}, req_id=None)
    assert real.parse(line({"cmd": "cancel", "req_id": "c:5", "target": longest})) is not None
    refused(real, {"cmd": "ping", "req_id": "c:5"}, req_id=None)
    assert real.seen(longest) and real.seen("c:5") and not real.seen("c:6")


@pytest.mark.parametrize("cmd,extra", [
    ("ping", {"lease_wait_s": 5}), ("cancel", {"lease_wait_s": None, "target": "c:1"}),
    ("shutdown", {"lease_wait_s": 1}), ("ping", {"schema": 1}), ("ping", {"model_key": "chatterbox-en"}),
    ("unload", {"model_key": "chatterbox-en"}), ("load", {"model_key": "chatterbox-en", "exclusive": True}),
])
def test_unknown_fields_are_refused(real: P.CommandParser, cmd: str, extra: dict[str, Any]) -> None:
    unknown = next(k for k in extra if k not in P.COMMAND_FIELDS[cmd])
    refused(real, {"cmd": cmd, "req_id": rid(), **extra}, field=unknown)


def test_common_fields_and_their_types(real: P.CommandParser) -> None:
    for value, expected in ((None, None), (0, 0.0), (2, 2.0), (2.5, 2.5)):
        cmd = real.parse(line({"cmd": "load", "req_id": rid(), "model_key": "chatterbox-en",
                               "lease_wait_s": value, "progress": None}))
        assert cmd is not None and cmd.lease_wait_s == expected and cmd.progress is False
    for bad in (-1, True, "5", [], {}):
        refused(real, {"cmd": "load", "req_id": rid(), "model_key": "chatterbox-en",
                       "lease_wait_s": bad}, field="lease_wait_s")
    for bad in ("yes", 1, 0, []):
        refused(real, {"cmd": "ping", "req_id": rid(), "progress": bad}, field="progress")
    assert real.parse(line({"cmd": "ping", "req_id": rid(), "progress": True})).progress is True


@pytest.mark.parametrize("cmd", [
    {"cmd": "ping"}, {"cmd": "shutdown"}, {"cmd": "cancel", "target": "c:1"},
    {"cmd": "load", "model_key": "chatterbox-en"}, {"cmd": "unload"},
])
@pytest.mark.parametrize("fault", [[], [{"name": "cuda", "at": "generate", "value": 0.25}]])
def test_a_real_host_refuses_fault(real: P.CommandParser, cmd: dict[str, Any], fault: Any) -> None:
    err = refused(real, {**cmd, "req_id": rid(), "fault": fault}, field="fault")
    assert "--fake" in err.message
    assert real.parse(line({**cmd, "req_id": rid(), "fault": None})) is not None


def test_a_real_host_refuses_fault_on_tts_generate(real: P.CommandParser, tmp_out: Path) -> None:
    refused(real, gen(tmp_out, fault=[{"name": "oom"}]), field="fault")


def test_a_fake_host_takes_fault_objects(fake: P.CommandParser, tmp_out: Path) -> None:
    cmd = fake.parse(line(gen(tmp_out, fault=[{"name": "cuda", "at": "generate", "value": 0.25},
                                              {"name": "oom"}])))
    assert cmd is not None and cmd.fault == [{"name": "cuda", "at": "generate", "value": 0.25},
                                             {"name": "oom", "at": None, "value": None}]
    assert fake.parse(line({"cmd": "ping", "req_id": rid(), "fault": []})).fault == []
    for bad in ({"name": "cuda"}, ["cuda"], [{"name": "cuda", "when": "now"}], [{"name": "Cuda"}],
                [{"name": "1x"}], [{}], [{"name": "cuda", "at": "Load"}], [{"name": "cuda", "at": 1}],
                [{"name": "gap", "value": "2"}], [{"name": "gap", "value": True}]):
        refused(fake, {"cmd": "ping", "req_id": rid(), "fault": bad}, field="fault")


def test_load_refusals(real: P.CommandParser) -> None:
    for cmd, field in (({}, "model_key"), ({"model_key": 5}, "model_key"),
                       ({"model_key": "nope"}, "model_key"),
                       ({"model_key": "faster-whisper-large-v3"}, "model_key"),
                       ({"model_key": "chatterbox-en", "evict": ["nope"]}, "evict"),
                       ({"model_key": "chatterbox-en", "evict": "chatterbox-mtl-v2"}, "evict"),
                       ({"model_key": "chatterbox-en", "evict": ["chatterbox-en"]}, "evict"),
                       ({"model_key": "chatterbox-en", "evict": ["chatterbox-mtl-v2"] * 2}, "evict")):
        refused(real, {"cmd": "load", "req_id": rid(), **cmd}, field=field)
    ok = real.parse(line({"cmd": "load", "req_id": rid(), "model_key": "chatterbox-en", "evict": None}))
    assert ok is not None and ok["evict"] == []


def test_unload_refusals(real: P.CommandParser) -> None:
    for keys in ("chatterbox-en", ["nope"], [5], ["chatterbox-en", "chatterbox-en"]):
        refused(real, {"cmd": "unload", "req_id": rid(), "model_keys": keys}, field="model_keys")
    assert real.parse(line({"cmd": "unload", "req_id": rid(), "model_keys": []}))["model_keys"] == []


def test_voice_prepare_refusals(real: P.CommandParser, every_model: P.CommandParser) -> None:
    base = {"cmd": "voice.prepare", "model_key": "chatterbox-en", "voice_key": "v_1:2",
            "ref_audio": ["/abs/ref.flac"]}
    for over, field in (({"ref_text": "Hello."}, "ref_text"),       # not in chatterbox's inputs
                        ({"preset": "warm"}, "preset"),
                        ({"embedding": [0.1, 0.2]}, "embedding"),
                        ({"ref_audio": None}, "ref_audio"),          # no input at all
                        ({"ref_audio": []}, "ref_audio"), ({"ref_audio": "/abs/ref.flac"}, "ref_audio"),
                        ({"ref_audio": ["rel/ref.flac"]}, "ref_audio"),
                        ({"ref_audio": ["/abs/../ref.flac"]}, "ref_audio"),
                        ({"voice_key": None}, "voice_key"), ({"voice_key": "V_1"}, "voice_key")):
        refused(real, {**base, "req_id": rid(), **over}, field=field)
    refused(every_model, {**base, "req_id": rid(), "model_key": "faster-whisper-large-v3"},
            field="model_key")


@pytest.mark.parametrize("text", [
    "", "   \n\t", "a\x00b", "a\rb", "a\x07b", "a\x7fb", "a\x85b", "e\u0301", "x" * 1001,
    "{{fault:cuda}}Hello.", 5, None,
])
def test_tts_text_refusals(real: P.CommandParser, tmp_out: Path, text: Any) -> None:
    refused(real, gen(tmp_out, text=text), field="text")


def test_tts_text_accepted_as_sent(real: P.CommandParser, tmp_out: Path) -> None:
    for text in ("Line one.\nLine two,\tthen a tab.", "x" * 1000, "Café au lait."):
        cmd = real.parse(line(gen(tmp_out, text=text)))
        assert cmd is not None and cmd["text"] == text
    err = refused(real, gen(tmp_out, text="y" * 1001))
    assert err.details == {"field": "text", "limit_chars": 1000}


def test_tts_language_seed_and_voice(real: P.CommandParser, tmp_out: Path) -> None:
    for language in ("en", "en-GB", "en-US"):
        assert real.parse(line(gen(tmp_out, language=language)))["language"] == language
    for language in ("fr", "fr-FR", "EN", "english", "en_GB", "", None, 7):
        refused(real, gen(tmp_out, language=language), field="language")
    mtl = real.parse(line(gen(tmp_out, model_key="chatterbox-mtl-v2", language="fr-FR")))
    assert mtl is not None and mtl.params_resolved["language_id"] == "en"
    for seed in (0, 2**32 - 1):          # 0 is a value
        assert real.parse(line(gen(tmp_out, seed=seed)))["seed"] == seed
    for seed in (DROP, None, True, 1.0, -1, 2**32, "7"):
        refused(real, gen(tmp_out, seed=seed), field="seed")
    builtin = real.parse(line(gen(tmp_out, voice_key=None)))
    assert builtin is not None and builtin["voice_key"] is None   # default_voice is true
    refused(real, gen(tmp_out, voice_key="Voice 1"), field="voice_key")


def test_tts_out_wav_rules(real: P.CommandParser, tmp_out: Path, vp_root: Path) -> None:
    (tmp_out / "taken.wav").write_bytes(b"")
    (vp_root / "elsewhere").mkdir()
    for path in ("w.wav", str(tmp_out / "sub" / ".." / "w.wav"), str(tmp_out / "taken.wav"),
                 str(tmp_out / "missing" / "w.wav"), str(tmp_out / "w.flac"), str(tmp_out / ".wav"),
                 str(vp_root / "elsewhere" / "w.wav"), str(tmp_out) + "/", 5, None):
        refused(real, gen(tmp_out, out_wav=path), field="out_wav")
    unchecked = P.CommandParser.for_host("chatterbox", fake=False)       # tmp_dir unknown
    assert unchecked.parse(line(gen(tmp_out, out_wav=str(vp_root / "elsewhere" / "w.wav"))))


def test_wrong_task_models_are_refused(every_model: P.CommandParser, tmp_out: Path) -> None:
    refused(every_model, gen(tmp_out, model_key="faster-whisper-large-v3"), field="model_key")
    refused(every_model, {"cmd": "asr.transcribe", "req_id": rid(), "model_key": "chatterbox-en",
                          "audio": "/a.flac", "language": "en",
                          "out_json": str(tmp_out / "a.json")}, field="model_key")


def test_asr_transcribe_refusals(every_model: P.CommandParser, tmp_out: Path) -> None:
    base = {"cmd": "asr.transcribe", "model_key": "faster-whisper-large-v3-turbo",
            "audio": "/abs/take.flac", "language": "en", "out_json": str(tmp_out / "r.json")}
    assert every_model.parse(line({**base, "req_id": rid()})) is not None
    for over, field in (({"language": "en-GB"}, "language"), ({"language": None}, "language"),
                        ({"language": "fr"}, "language"), ({"audio": "take.flac"}, "audio"),
                        ({"audio": None}, "audio"), ({"out_json": str(tmp_out / "r.txt")}, "out_json"),
                        ({"initial_prompt": "It was"}, "initial_prompt")):
        refused(every_model, {**base, "req_id": rid(), **over}, field=field)


def test_cancel_refusals(real: P.CommandParser) -> None:
    for target in (DROP, None, "BAD", 5):
        cmd = {"cmd": "cancel", "req_id": rid(), "target": target}
        if target is DROP:
            del cmd["target"]
        refused(real, cmd, field="target")


# ---------------------------------------------------------------------------
# ParamSpec validation through tts.generate (§8.6)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("params,param", [
    ({"speed": 1.0}, "speed"),                 # rule 1: unknown keys are refused
    ({"exaggeration": True}, "exaggeration"),   # never a boolean for a number
    ({"exaggeration": "0.5"}, "exaggeration"),
    ({"exaggeration": 1.5}, "exaggeration"),    # out of range: refused, never clamped
    ({"temperature": 0.0}, "temperature"),
    ({"top_p": [0.9]}, "top_p"),
    ({"seed": 7}, "seed"),                      # the seed is the command's own field
])
def test_params_are_refused_never_clamped(real: P.CommandParser, tmp_out: Path,
                                          params: dict[str, Any], param: str) -> None:
    err = refused(real, gen(tmp_out, params=params), field="params")
    assert err.details["param"] == param


def test_params_resolve_with_defaults_and_keep_zero(real: P.CommandParser, tmp_out: Path) -> None:
    cmd = real.parse(line(gen(tmp_out, params={"min_p": 0, "exaggeration": 1, "cfg_weight": None})))
    assert cmd is not None
    resolved = cmd.params_resolved
    assert resolved["min_p"] == 0.0 and resolved["exaggeration"] == 1.0
    assert isinstance(resolved["exaggeration"], float) and resolved["cfg_weight"] == 0.35
    assert set(resolved) == {p.key for p in registry.MODELS["chatterbox-en"].params}
    defaults = real.parse(line(gen(tmp_out, params=None)))
    assert defaults is not None and defaults.params_resolved["temperature"] == 0.8
    err = refused(real, gen(tmp_out, params={"exaggeration": 1.5}))
    assert err.details == {"field": "params", "param": "exaggeration", "min": 0.0, "max": 1.0}
    refused(real, gen(tmp_out, params=[1]), field="params")
    mtl = real.parse(line(gen(tmp_out, model_key="chatterbox-mtl-v2", params={"language_id": "fr"})))
    assert mtl is not None and mtl.params_resolved["language_id"] == "fr"
    for value in ("xx", 1):
        refused(real, gen(tmp_out, model_key="chatterbox-mtl-v2", params={"language_id": value}),
                field="params")


# ---------------------------------------------------------------------------
# Events (§8.5, §8.8, §8.9.3, §8.10)
# ---------------------------------------------------------------------------

def ready(**over: Any) -> dict[str, Any]:
    fields = dict(host="chatterbox", env="control", pid=4242, fake=True, code_sha256=HEX,
                  registry_sha256=registry.registry_sha256("chatterbox", fake=True),
                  env_lock_sha256=None, python="3.12.13", torch=None, torch_imported=False,
                  cuda_available=None, cuda_initialized=False, device="cuda",
                  cuda_visible_devices=None, lease=True, oom_score_adj=0, tasks=["tts"],
                  limits=P.default_limits(True),
                  models=registry.registry_entries("chatterbox", fake=True))
    fields.update(over)
    return P.ready_event(**fields)


SPEC_DONE_FIELDS = {
    "load": {"model_key", "already_loaded", "evicted", "load_s", "warmup_s", "vram_model_mb",
             "vram_reserved_mb", "vram_method", "rss_mb", "rss_peak_mb", "model_rev", "device",
             "precision"},
    "unload": {"unloaded", "vram_reserved_mb", "rss_mb"},
    "voice.prepare": {"model_key", "voice_key", "cached", "prepare_s", "cache_mb",
                      "evicted_voices", "voices_cached"},
    "tts.generate": {"out_wav", "sample_rate", "channels", "frames", "duration", "text_chars",
                     "gen_s", "rtf", "vram_peak_mb", "vram_reserved_mb", "vram_method", "rss_mb",
                     "rss_peak_mb", "seed_used", "model_rev", "device", "precision",
                     "params_resolved", "lease_wait_s", "lease_hold_s", "notes"},
    "asr.transcribe": {"out_json", "out_json_sha256", "word_count", "duration", "transcribe_s",
                       "rtf", "vram_peak_mb", "vram_reserved_mb", "vram_method", "rss_mb",
                       "rss_peak_mb", "device", "precision", "judge", "lease_wait_s",
                       "lease_hold_s", "notes"},
    "cancel": {"target", "found"},
    "ping": {"state", "running", "loaded", "vram_reserved_mb", "rss_mb", "lease_held"},
    "shutdown": {"unloaded"},
}


def payload(cmd: str) -> dict[str, Any]:
    body: dict[str, Any] = dict.fromkeys(P.DONE_FIELDS[cmd])
    if cmd == "ping":
        body["state"] = "idle"
    return body


def test_ready_has_every_field_of_section_8_5() -> None:
    ev = ready()
    spec_example = {"ev", "protocol", "host", "env", "pid", "fake", "app_version", "code_sha256",
                    "registry_sha256", "env_lock_sha256", "python", "torch", "torch_imported",
                    "cuda_available", "cuda_initialized", "device", "cuda_visible_devices",
                    "lease", "oom_score_adj", "tasks", "limits", "models"}
    assert set(ev) == spec_example and ev["protocol"] == 1 == P.PROTOCOL_VERSION
    assert ev["app_version"] == config.VERSION and P.event_problems(ev) == []
    assert json.loads(P.encode_line(ev)) == ev
    for over in ({"code_sha256": "abc"}, {"device": "gpu"}, {"env_lock_sha256": "x"},
                 {"pid": "4242"}, {"fake": 1}, {"limits": {"start_s": float("nan")}}):
        with pytest.raises(P.EventError):
            ready(**over)


def test_done_payloads_carry_every_documented_field() -> None:
    assert {k: set(v) for k, v in P.DONE_FIELDS.items()} == SPEC_DONE_FIELDS
    assert set(P.DONE_FIELDS) == set(P.COMMANDS)
    for cmd in P.COMMANDS:
        ev = P.done_event("c:1", cmd, payload(cmd))
        assert ev["ev"] == "done" and ev["cmd"] == cmd and P.event_problems(ev) == []
        for missing in P.DONE_FIELDS[cmd]:
            body = payload(cmd)
            del body[missing]
            with pytest.raises(P.EventError):
                P.done_event("c:1", cmd, body)
    extra = P.done_event("c:1", "cancel", target="c:0", found=True, note="clients ignore me")
    assert extra["note"] == "clients ignore me"
    for bad in ({**payload("load"), "vram_method": "guess"}, {**payload("load"), "cmd": "unload"}):
        with pytest.raises(P.EventError):
            P.done_event("c:1", "load", bad)
    with pytest.raises(P.EventError):
        P.done_event("c:1", "ping", {**payload("ping"), "state": "busy"})
    with pytest.raises(P.EventError):
        P.done_event("c:1", "bogus", {})


def test_event_shapes() -> None:
    assert set(P.progress_event("c:1", "generating", 0.5)) == {"ev", "req_id", "phase", "frac"}
    assert set(P.lease_event("c:1", "waiting", holder=None, waited_s=0.0)) == {
        "ev", "req_id", "state", "holder", "waited_s"}
    assert set(P.lease_event("c:1", "holder", holder={"app": "sister"}, waited_s=12.4)) == {
        "ev", "req_id", "state", "holder", "waited_s"}
    assert set(P.lease_event("c:1", "acquired", waited_s=31.0, max_hold_s=235.0)) == {
        "ev", "req_id", "state", "waited_s", "max_hold_s"}
    assert set(P.lease_event("c:1", "released", held_s=6.2)) == {"ev", "req_id", "state", "held_s"}
    models = P.models_event(None, "load", [{"model_key": "chatterbox-en", "vram_mb": 3100,
                                            "voices_cached": 0}], 3500, 2100)
    assert set(models) == {"ev", "req_id", "reason", "loaded", "vram_reserved_mb", "rss_mb"}
    assert set(P.error_event(None, None, "bad_request", "x")) == {
        "ev", "req_id", "cmd", "code", "message", "fatal", "details"}
    assert P.cancelled_event("c:1", "tts.generate", "lease_wait") == {
        "ev": "cancelled", "req_id": "c:1", "cmd": "tts.generate", "at": "lease_wait"}
    bad_builds = [
        lambda: P.progress_event("c:1", "thinking", 0.5),
        lambda: P.progress_event("c:1", "generating", 1.5),
        lambda: P.progress_event("c:1", "generating", True),
        lambda: P.progress_event("BAD", "generating", 0.5),
        lambda: P.lease_event("c:1", "acquired", waited_s=1.0),          # lacks max_hold_s
        lambda: P.lease_event("c:1", "released", held_s=-1.0),
        lambda: P.lease_event("c:1", "stolen"),
        lambda: P.models_event("c:1", "whim", [], None, None),
        lambda: P.models_event("c:1", "load", [{"model_key": "x", "vram_mb": 1}], None, None),
        lambda: P.cancelled_event("c:1", "tts.generate", "later"),
        lambda: P.cancelled_event("c:1", "bogus", "queued"),
        lambda: P.error_event("c:1", "ping", "teapot", "x"),
        lambda: P.error_event("c:1", "bogus", "internal", "x"),
    ]
    for build in bad_builds:
        with pytest.raises(P.EventError):
            build()


def test_event_problems_never_crash_on_odd_input() -> None:
    for odd in (None, [], {"ev": ["x"]}, {"ev": "lease", "req_id": "c:1", "state": ["x"]},
                {"ev": "done", "req_id": "c:1", "cmd": ["ping"]}, {"ev": "nope"},
                {"ev": "ready", "req_id": "c:1"}):
        assert P.event_problems(odd)


def test_error_events_follow_section_8_8_rule_3() -> None:
    assert {c: P.error_event(None, None, c, "x")["fatal"] for c in P.ERROR_CODES} == {
        "bad_request": False, "not_loaded": False, "load": False, "oom": False, "cuda": True,
        "voice_unknown": False, "voice_invalid": False, "bad_output": False,
        "lease_timeout": False, "lease_error": True, "shutting_down": False, "internal": False}
    assert P.error_event(None, None, "internal", "before ready", fatal=True)["fatal"] is True
    ev = P.error_event("c:1", "tts.generate", "internal", "first line\nsecond line\n  third")
    assert ev["message"] == "first line"
    long = P.error_event("c:1", "ping", "internal", "z" * 5000)["message"]
    assert len(long) == P.MESSAGE_MAX_CHARS and long.endswith("…")
    secret = "hf_" + "A1b2C3d4E5f6G7h8I9j0K1"
    assert secret not in P.error_event(None, None, "load", f"download with {secret} failed")["message"]
    assert P.error_event(None, None, "load", "bell\x07 here")["message"] == "bell  here"
    assert P.error_event(None, None, "oom", "")["message"] == "oom"
    assert P.error_event(None, None, "load", ValueError())["message"] == "ValueError"


# ---------------------------------------------------------------------------
# The writer (§8.4, §8.8 rule 1)
# ---------------------------------------------------------------------------

def test_writer_writes_one_compact_line_per_event() -> None:
    for out in (io.BytesIO(), io.StringIO()):
        writer = P.ProtocolWriter(out)
        assert writer.emit(P.progress_event("c:1", "loading", 0.0))
        assert writer.emit(P.done_event("c:1", "cancel", target="c:0", found=False))
        text = out.getvalue()
        text = text.decode("utf-8") if isinstance(text, bytes) else text
        assert text == ('{"ev":"progress","req_id":"c:1","phase":"loading","frac":0.0}\n'
                        '{"ev":"done","req_id":"c:1","cmd":"cancel","target":"c:0","found":false}\n')


def test_writer_sends_nothing_for_a_req_id_after_its_terminal_event() -> None:
    out, logged = io.BytesIO(), []
    writer = P.ProtocolWriter(out, log=logged.append)
    assert writer.emit(P.cancelled_event("c:1", "tts.generate", "section"))
    assert writer.ended("c:1") and not writer.ended("c:2")
    assert not writer.emit(P.done_event("c:1", "cancel", target="c:0", found=True))
    assert not writer.emit(P.progress_event("c:1", "generating", 1.0))
    assert writer.emit(P.error_event(None, None, "bad_request", "framing"))
    assert writer.emit(P.error_event(None, None, "bad_request", "framing again"))
    assert len(out.getvalue().splitlines()) == 3 and logged


def test_writer_replaces_a_malformed_terminal_event_and_drops_others() -> None:
    out = io.BytesIO()
    writer = P.ProtocolWriter(out, log=lambda m: None)
    assert writer.emit({"ev": "done", "req_id": "c:1", "cmd": "ping", "state": "idle"})
    assert writer.emit({**P.done_event("c:2", "cancel", target="c:0", found=True), "x": float("nan")})
    assert writer.emit(P.done_event("c:3", "shutdown", unloaded=["m" * (MAX + 10)]))
    assert not writer.emit({"ev": "progress", "req_id": "c:4", "phase": "generating", "frac": 2})
    assert not writer.emit({"ev": "mystery"})
    events = [json.loads(x) for x in out.getvalue().splitlines()]
    assert [(e["ev"], e["req_id"], e["cmd"], e["code"], e["fatal"]) for e in events] == [
        ("error", "c:1", "ping", "internal", False), ("error", "c:2", "cancel", "internal", False),
        ("error", "c:3", "shutdown", "internal", False)]
    assert all(P.event_problems(e) == [] for e in events)


def test_writer_sends_ready_once_and_never_a_malformed_one() -> None:
    writer = P.ProtocolWriter(io.BytesIO(), log=lambda m: None)
    with pytest.raises(P.EventError):
        writer.emit({**ready(), "device": "gpu"})
    assert writer.emit(ready()) and writer.ready_sent
    with pytest.raises(P.EventError):
        writer.emit(ready())


def test_writer_lines_never_interleave_between_threads() -> None:
    read_fd, write_fd = os.pipe()
    writer = P.ProtocolWriter(write_fd)
    chunks: list[bytes] = []

    def drain() -> None:
        while data := os.read(read_fd, 1 << 16):
            chunks.append(data)

    def send(t: int) -> None:
        for i in range(25):
            assert writer.emit(P.done_event(f"c:{t}.{i}", "shutdown", unloaded=["x" * 40_000]))

    reader = threading.Thread(target=drain)
    reader.start()
    senders = [threading.Thread(target=send, args=(t,)) for t in range(4)]
    for s in senders:
        s.start()
    for s in senders:
        s.join()
    os.close(write_fd)
    reader.join()
    os.close(read_fd)
    lines = b"".join(chunks).split(b"\n")
    assert lines[-1] == b""
    events = [json.loads(x) for x in lines[:-1]]
    assert len(events) == 100 and len({e["req_id"] for e in events}) == 100


def test_writer_survives_a_closed_pipe_and_reports_it_once() -> None:
    read_fd, write_fd = os.pipe()
    os.close(read_fd)
    calls: list[OSError] = []
    writer = P.ProtocolWriter(write_fd, on_broken=calls.append, log=lambda m: None)
    try:
        assert writer.emit(P.done_event("c:1", "cancel", target="c:0", found=False)) is False
        assert writer.broken and len(calls) == 1 and isinstance(calls[0], BrokenPipeError)
        assert writer.emit(P.done_event("c:2", "cancel", target="c:0", found=False)) is False
        assert len(calls) == 1
    finally:
        os.close(write_fd)


def test_progress_limiter_follows_section_8_8_rule_2() -> None:
    now = [100.0]
    sent: list[dict[str, Any]] = []
    limiter = P.ProgressLimiter("c:1", "generating", sent.append, clock=lambda: now[0])
    limiter.start()
    assert not limiter.update(0.05)              # within 0.1 s of the start
    now[0] += 0.1                                # 0.1 s later (float error tolerated)
    assert limiter.update(0.2)
    now[0] += 0.0625
    assert not limiter.update(0.3)               # too soon
    now[0] += 0.125
    assert not limiter.update(0.1)               # never decreasing
    assert not limiter.update(7.0)               # 1 waits for finish
    assert limiter.update(0.5, phase="decoding")
    limiter.finish()
    limiter.finish()
    assert not limiter.update(0.9)
    assert [(e["phase"], e["frac"]) for e in sent] == [
        ("generating", 0.0), ("generating", 0.2), ("decoding", 0.5), ("decoding", 1.0)]
    assert all(P.event_problems(e) == [] for e in sent)
    quick: list[dict[str, Any]] = []
    P.ProgressLimiter("c:2", "loading", quick.append).finish()
    assert [e["frac"] for e in quick] == [0.0, 1.0]
    with pytest.raises(ValueError):
        P.ProgressLimiter("c:3", "thinking", quick.append)


# ---------------------------------------------------------------------------
# Errors (§8.12.1, §8.12.3)
# ---------------------------------------------------------------------------

class OutOfMemoryError(RuntimeError):
    """Stands in for torch.cuda.OutOfMemoryError (matched by name, torch never imported)."""


class AcceleratorError(RuntimeError):
    """Stands in for torch.AcceleratorError."""


class LibraryOOM(Exception):
    pass


@pytest.mark.parametrize("exc,kwargs,code", [
    (OutOfMemoryError("CUDA out of memory. Tried to allocate 2.00 GiB"), {}, "oom"),
    (AcceleratorError("CUDA error: an illegal memory access was encountered"), {}, "cuda"),
    (RuntimeError("CUDA error: device-side assert triggered"), {}, "cuda"),
    (RuntimeError("cuBLAS failed with status CUBLAS_STATUS_EXECUTION_FAILED"), {}, "cuda"),
    (RuntimeError("cuDNN failed with status CUDNN_STATUS_INTERNAL_ERROR"), {}, "cuda"),
    (RuntimeError("CUDA failed with error out of memory"),
     {"oom": ("CUDA failed with error out of memory",)}, "oom"),        # an adapter's equivalent
    (LibraryOOM("arena full"), {"oom": (LibraryOOM,)}, "oom"),
    (ValueError("CUDA error in a ValueError"), {}, "internal"),        # markers need RuntimeError
    (RuntimeError("weights missing"), {"default": "load"}, "load"),
    (KeyError("nope"), {}, "internal"),
])
def test_classify_exception(exc: BaseException, kwargs: dict[str, Any], code: str) -> None:
    err = P.classify_exception(exc, **kwargs)
    assert err.code == code and err.fatal is (code == "cuda")
    assert P.event_problems(err.event("c:1", "tts.generate")) == []


def test_classify_exception_messages() -> None:
    err = P.classify_exception(RuntimeError("boom\nTraceback detail"), context="generate")
    assert err.message == "generate: RuntimeError: boom"
    assert P.classify_exception(OutOfMemoryError("CUDA out of memory.\nmore")).message == \
        "CUDA out of memory."
    same = P.HostError("voice_invalid", "too short")
    assert P.classify_exception(same) is same
    with pytest.raises(ValueError):
        P.classify_exception(RuntimeError("x"), default="teapot")
    with pytest.raises(ValueError):
        P.HostError("teapot", "x")


def test_classify_keeps_no_reference_to_the_failed_call() -> None:
    class Tensor:
        pass

    refs: list[weakref.ref[Tensor]] = []

    def generate() -> None:
        tensor = Tensor()
        refs.append(weakref.ref(tensor))
        raise OutOfMemoryError("CUDA out of memory")

    try:
        generate()
    except RuntimeError as exc:
        err = P.classify_exception(exc)
    gc.collect()
    assert refs[0]() is None
    assert err.code == "oom" and err.__traceback__ is None and err.__context__ is None


def test_cuda_markers_include_the_specs() -> None:
    assert set(P.CUDA_ERROR_MARKERS) >= {
        "CUDA error", "CUDA driver error", "CUBLAS_STATUS", "CUDNN_STATUS", "cuDNN error",
        "device-side assert", "illegal memory access", "unspecified launch failure",
        "CUDA failed with error", "cuBLAS failed with status", "cuDNN failed"}


# ---------------------------------------------------------------------------
# ready: limits, code_sha256 and the client's checks (§8.5, §8.11.2, §8.15)
# ---------------------------------------------------------------------------

def test_default_limits() -> None:
    fake, real = P.default_limits(True), P.default_limits(False)
    assert tuple(fake) == tuple(real) == P.LIMIT_KEYS
    assert fake["start_s"] == 15 and fake["generate_s_per_char"] == 0.05 and fake["shutdown_s"] == 10
    assert real["start_s"] == 60 and real["load_s"] == 600 and real["transcribe_s_per_audio_s"] == 2.0
    assert P.default_limits(True, time_scale=2)["load_s"] == 20
    assert P.default_limits(False, time_scale=2) == real
    for bad in (0, -1, float("nan"), True):
        with pytest.raises(ValueError):
            P.default_limits(True, time_scale=bad)


def test_code_sha256_covers_the_worker_modules(vp_root: Path) -> None:
    pkg = vp_root / "pkg"
    (pkg / "backends").mkdir(parents=True)
    (pkg / "protocol.py").write_text("A = 1\n")
    (pkg / "registry.py").write_text("B = 2\n")
    (pkg / "config.py").write_text("C = 3\n")              # engine-side: not covered
    (pkg / "backends" / "chatterbox.py").write_text("D = 4\n")
    first = P.code_sha256(pkg)
    assert len(first) == 64 and int(first, 16) >= 0 and P.code_sha256(pkg) == first
    assert [rel for rel, _ in P.worker_module_files(pkg)] == [
        "backends/chatterbox.py", "protocol.py", "registry.py"]
    (pkg / "config.py").write_text("C = 4\n")
    assert P.code_sha256(pkg) == first
    (pkg / "registry.py").write_text("B = 3\n")
    second = P.code_sha256(pkg)
    assert second != first
    (pkg / "protocol.py").write_text("A = 1\nB = 3\n")     # the same bytes, moved between files
    (pkg / "registry.py").write_text("")
    assert P.code_sha256(pkg) not in (first, second)
    (pkg / "backends" / "nq.py").write_text("")
    third = P.code_sha256(pkg)
    (pkg / "backends" / "nq.py").unlink()
    assert third != P.code_sha256(pkg)
    real = P.code_sha256()
    assert real == P.code_sha256() and "protocol.py" in [r for r, _ in P.worker_module_files()]


def test_check_ready_in_table_order() -> None:
    reg = registry.registry_sha256("chatterbox", fake=True)
    base = ready()
    expect = dict(host="chatterbox", fake=True, device="cuda", code_sha256=HEX, registry_sha256=reg)
    assert P.check_ready(base, **expect) is None

    def code(ev: Any, **over: Any) -> str | None:
        result = P.check_ready(ev, **{**expect, **over})
        return None if result is None else result[0]

    assert code({**base, "protocol": 2}) == "protocol_mismatch"
    assert code({**base, "protocol": True}) == "protocol_mismatch"
    assert code({**base, "ev": "done"}) == "protocol_mismatch"
    assert code({k: v for k, v in base.items() if k != "models"}) == "protocol_mismatch"
    assert code(base, fake=False) == "wrong_mode"
    assert code(base, host="nq") == "wrong_mode"
    assert code(base, device="cpu") == "wrong_mode"
    assert code(base, code_sha256="b" * 64) == "code_mismatch"
    assert code(base, registry_sha256="b" * 64) == "code_mismatch"
    assert P.check_ready(base, **{**expect, "code_sha256": "b" * 64})[1] == P.CODE_MISMATCH_MESSAGE
    real = ready(fake=False, env="chatterbox", env_lock_sha256="c" * 64,
                 registry_sha256=registry.registry_sha256("chatterbox"))
    real_expect = {**expect, "fake": False, "registry_sha256": registry.registry_sha256("chatterbox")}
    assert P.check_ready(real, **real_expect, env_lock_sha256="c" * 64) is None
    assert P.check_ready(real, **real_expect, env_lock_sha256="d" * 64)[0] == "env_mismatch"
    assert P.check_ready(real, **real_expect)[0] == "env_mismatch"            # no lock expected
    assert P.check_ready({**real, "env_lock_sha256": None}, **real_expect,
                         env_lock_sha256="c" * 64)[0] == "env_mismatch"
    assert code({**base, "cuda_initialized": True}) == "cuda_at_start"
    nq = ready(host="nq", device="cpu", cuda_visible_devices="", lease=False, tasks=["asr"],
               registry_sha256=registry.registry_sha256("nq", fake=True),
               models=registry.registry_entries("nq", fake=True))
    nq_expect = {**expect, "host": "nq", "device": "cpu",
                 "registry_sha256": registry.registry_sha256("nq", fake=True)}
    assert P.check_ready(nq, **nq_expect, cpu_nq=True) is None
    assert P.check_ready({**nq, "cuda_visible_devices": None}, **nq_expect, cpu_nq=True)[0] == "wrong_mode"
    assert P.check_ready({**nq, "lease": True}, **nq_expect, cpu_nq=True)[0] == "wrong_mode"


# ---------------------------------------------------------------------------
# Exit codes (§8.11.3)
# ---------------------------------------------------------------------------

def test_exit_codes_match_section_8_11_3() -> None:
    assert (P.EXIT_OK, P.EXIT_STARTUP_FAILED, P.EXIT_FATAL_CUDA, P.EXIT_ORPHANED,
            P.EXIT_DRAINED, P.EXIT_SELFCHECK_FAILED) == (0, 1, 2, 3, 4, 5)
    assert P.EXIT_NAMES == {0: "EXIT_OK", 1: "EXIT_STARTUP_FAILED", 2: "EXIT_FATAL_CUDA",
                            3: "EXIT_ORPHANED", 4: "EXIT_DRAINED", 5: "EXIT_SELFCHECK_FAILED"}
    assert P.describe_exit(4) == "exit 4 (EXIT_DRAINED)"
    assert P.describe_exit(-9) == "killed by SIGKILL" and P.describe_exit(-15) == "killed by SIGTERM"
    assert P.describe_exit(99) == "exit 99" and P.describe_exit(None) == "still running"
    assert P.describe_exit(-200) == "killed by signal 200"


def test_exit_now_skips_interpreter_finalisation() -> None:
    code = ("import atexit, sys\n"
            "from voxpop_engine import protocol\n"
            "atexit.register(lambda: print('finalised', flush=True))\n"
            "sys.stderr.write('bye')\n"
            "protocol.exit_now(protocol.EXIT_DRAINED)\n")
    proc = subprocess.run([sys.executable, "-c", code], cwd=ENGINE_DIR, capture_output=True,
                          text=True, timeout=60)
    assert proc.returncode == P.EXIT_DRAINED
    assert "finalised" not in proc.stdout and proc.stderr == "bye"


def test_stderr_lines_are_prefixed_and_redacted() -> None:
    secret = "hf_" + "Z9y8X7w6V5u4T3s2R1q0P"
    assert P.stderr_log_line("chatterbox", 4242, "loading\n") == "[chatterbox 4242] loading"
    assert secret not in P.stderr_log_line("nq", 7, f"token {secret}")
    assert P.STDERR_TAIL_LINES == 20
