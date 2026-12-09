"""The fake TTS's generate, load and prepare faults, VRAM registration and ledger (SPEC §9.5.3, §9.6.2, §9.6.4)."""
import json
import os
import signal
import subprocess
import sys
import textwrap
import time

import pytest

from voxpop_engine import fake_tts as T
from voxpop_engine.fake_device import FakeDeviceMemory, parse_ledger, replay_ledger, ledger_path
from voxpop_engine.protocol import HostError

MODEL = "chatterbox-en"
TEXT = "The quick brown fox jumps over the lazy dog."
FAST = {"VOXPOP_FAKE_SEC_PER_SEC": "0"}


def fault(name, at="generate", value=None):
    return {"name": name, "at": at, "value": value}


@pytest.fixture
def tts(vp_root):
    sleeps = []
    t = T.FakeTts(vp_root / "home", env=FAST, sleep=sleeps.append)
    t.sleeps = sleeps
    t.load(MODEL)
    return t


def ledger(tts):
    p = ledger_path(tts.app_home)
    return parse_ledger(p.read_text()) if p.exists() else []


def vram_files(tts):
    return sorted((T.fake_dir(tts.app_home) / "vram").glob("*.json"))


def test_load_and_unload_register_vram(vp_root):
    t = T.FakeTts(vp_root / "home", env=FAST, sleep=lambda s: None)
    t.load(MODEL)
    f, = vram_files(t)
    rec = json.loads(f.read_text())
    assert rec["pid"] == os.getpid() and rec["reserved_mb"] == t.reserved_mb() > 0
    assert FakeDeviceMemory(t.app_home).used_mb() >= rec["reserved_mb"]
    t.unload([MODEL])
    assert json.loads(f.read_text())["reserved_mb"] == 0


def test_failed_load_registers_nothing(vp_root):
    t = T.FakeTts(vp_root / "home", env=FAST, sleep=lambda s: None)
    with pytest.raises(HostError) as e:
        t.load(MODEL, [fault("load_fail", "load")])
    assert e.value.code == "load" and not t.loaded and not vram_files(t)


def test_oom_at_load_and_generate_not_fatal(tts, vp_root):
    t2 = T.FakeTts(vp_root / "home2", env=FAST, sleep=lambda s: None)
    with pytest.raises(HostError) as e:
        t2.load(MODEL, [fault("oom", "load")], req_id="r1")
    assert e.value.code == "oom" and not e.value.fatal
    assert [x.kind for x in ledger(t2)] == ["enter", "exit"]
    with pytest.raises(HostError) as e:
        tts.generate(MODEL, TEXT, faults=[fault("oom")], req_id="r2")
    assert e.value.code == "oom" and not e.value.fatal
    assert [x.kind for x in ledger(tts)] == ["enter", "exit"]


def test_oom_placed_at_load_does_not_fire_in_generate(tts):
    assert tts.generate(MODEL, TEXT, faults=[fault("oom", "load")]).frames > 0


@pytest.mark.parametrize("at", ["load", "prepare", "generate"])
def test_cuda_is_fatal_inside_the_section_and_leaves_it_open(vp_root, at):
    t = T.FakeTts(vp_root / "home", env=FAST, sleep=lambda s: None)
    if at != "load":
        t.load(MODEL)
    flt = [fault("cuda", at, 0.5)]
    with pytest.raises(HostError) as e:
        if at == "load":
            t.load(MODEL, flt, req_id="r1")
        elif at == "prepare":
            t.prepare("anna", faults=flt, req_id="r1")
        else:
            t.generate(MODEL, TEXT, faults=flt, req_id="r1")
    assert e.value.code == "cuda" and e.value.fatal
    entries = ledger(t)
    assert [x.kind for x in entries] == ["enter"]          # a dying process never exits the section
    assert replay_ledger(entries, crashed={os.getpid(): entries[0].ns + 1}) == []


def test_cuda_fires_at_the_given_fraction_of_steps(vp_root):
    spent = []
    t = T.FakeTts(vp_root / "home", env={"VOXPOP_FAKE_SEC_PER_SEC": "1"}, sleep=spent.append)
    t.load(MODEL)
    spent.clear()
    with pytest.raises(HostError):
        t.generate(MODEL, TEXT, faults=[fault("cuda", value=0.5)])
    full = T.render(MODEL, None, None, TEXT, {}).duration
    assert 0.4 * full <= sum(spent) <= 0.6 * full


def test_crash_kills_inside_the_section(tts):
    """The hook stands in for SIGKILL (which cannot return); the real one is tested below."""
    killed = []
    tts.kill = lambda: killed.append(time.monotonic_ns()) or (_ for _ in ()).throw(SystemExit)
    with pytest.raises(SystemExit):
        tts.generate(MODEL, TEXT, faults=[fault("crash", value=0.25)], req_id="r1")
    assert len(killed) == 1 and ledger(tts)[0].kind == "enter" and ledger(tts)[0].ns <= killed[0]


def test_crash_really_sigkills(vp_root):
    code = textwrap.dedent(f"""
        from voxpop_engine import fake_tts as T
        t = T.FakeTts({str(vp_root / 'home')!r}, env={{"VOXPOP_FAKE_SEC_PER_SEC": "0.2"}})
        t.load("chatterbox-en")
        t.generate("chatterbox-en", "hello there my friend", req_id="r1",
                   faults=[{{"name": "crash", "at": "generate", "value": 0.25}}])
    """)
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=60)
    assert p.returncode == -signal.SIGKILL
    entries = parse_ledger(ledger_path(vp_root / "home").read_text())
    assert [x.kind for x in entries] == ["enter"] and entries[0].pid != os.getpid()


def test_load_fail_and_voice_invalid(vp_root):
    t = T.FakeTts(vp_root / "home", env=FAST, sleep=lambda s: None)
    with pytest.raises(HostError) as e:
        t.prepare("anna", faults=[fault("voice_invalid", "prepare")], req_id="r1")
    assert e.value.code == "voice_invalid"
    assert [x.kind for x in ledger(t)] == ["enter", "exit"]
    assert "anna" not in t.voices


def test_voice_unknown_once_then_prepare_and_retry(tts):
    with pytest.raises(HostError) as e:
        tts.generate(MODEL, TEXT, voice_key="anna", faults=[fault("voice_unknown")])
    assert e.value.code == "voice_unknown" and not e.value.fatal
    tts.prepare("anna")
    assert tts.generate(MODEL, TEXT, voice_key="anna").frames > 0


def test_successful_generate_brackets_one_section(tts):
    tts.generate(MODEL, TEXT, req_id="r7")
    a, b = ledger(tts)
    assert (a.kind, b.kind, a.req_id, a.host, a.pid) == ("enter", "exit", "r7", "chatterbox", os.getpid())
    assert a.ns <= b.ns and replay_ledger([a, b]) == []


def test_no_req_id_writes_no_ledger(tts):
    tts.generate(MODEL, TEXT)
    assert ledger(tts) == []


def test_cancel_exits_the_section(tts):
    def cancel():
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        tts.generate(MODEL, TEXT, cancel=cancel, req_id="r1")
    assert [x.kind for x in ledger(tts)] == ["enter", "exit"]


def test_slow_multiplies_the_wall_time(vp_root):
    spent = []
    t = T.FakeTts(vp_root / "home", env={"VOXPOP_FAKE_SEC_PER_SEC": "0.1"}, sleep=spent.append)
    t.load(MODEL)
    spent.clear()
    t.generate(MODEL, TEXT)
    base = sum(spent)
    spent.clear()
    t.generate(MODEL, TEXT, faults=[fault("slow", value=20)])
    assert sum(spent) == pytest.approx(20 * base, rel=0.05)


def test_nan_is_bad_output(tts):
    with pytest.raises(HostError) as e:
        tts.generate(MODEL, TEXT, faults=[fault("nan")], req_id="r1")
    assert e.value.code == "bad_output"
    assert [x.kind for x in ledger(tts)] == ["enter", "exit"]


def test_fork_child_sleeps_then_fails_as_cuda(tts):
    forked = []
    tts.fork = forked.append
    with pytest.raises(HostError) as e:
        tts.generate(MODEL, TEXT, faults=[fault("fork", value=7)], req_id="r1")
    assert forked == [7.0] and e.value.code == "cuda" and e.value.fatal
    assert [x.kind for x in ledger(tts)] == ["enter"]


def test_fork_default_really_forks_a_child_exiting_2(vp_root):
    t = T.FakeTts(vp_root / "home", env=FAST)
    t.load(MODEL)
    before = set(os.listdir("/proc"))
    pids = []
    real = os.fork

    def spy():
        pid = real()
        if pid:
            pids.append(pid)
        return pid
    os.fork = spy
    try:
        with pytest.raises(HostError):
            t.generate(MODEL, TEXT, faults=[fault("fork", value=0.05)])
    finally:
        os.fork = real
    _, status = os.waitpid(pids[0], 0)
    assert os.WEXITSTATUS(status) == 2 and str(pids[0]) not in before


def test_hang_ignores_term_and_cancel_but_sigusr1_dumps_stacks(vp_root):
    home = vp_root / "home"
    code = textwrap.dedent(f"""
        import sys
        from voxpop_engine import fake_tts as T
        t = T.FakeTts({str(home)!r}, env={{"VOXPOP_FAKE_SEC_PER_SEC": "0"}})
        t.load("chatterbox-en")
        t.generate("chatterbox-en", "hi there", req_id="r1",
                   faults=[{{"name": "hang", "at": "generate", "value": 4}}])
        print("woke", flush=True)
    """)
    p = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        ledger_file = ledger_path(home)
        deadline = time.time() + 30
        while time.time() < deadline and not (ledger_file.exists() and ledger_file.read_text()):
            time.sleep(0.05)
        time.sleep(0.3)                                    # past the handler set-up
        p.send_signal(signal.SIGTERM)
        p.stdin.write(b"{\"cmd\": \"shutdown\"}\n")
        p.stdin.flush()
        time.sleep(0.5)
        assert p.poll() is None                            # still hung, SIGTERM ignored
        p.send_signal(signal.SIGUSR1)
        time.sleep(0.5)
        assert p.poll() is None                            # SIGUSR1 dumps and carries on
        out, err = p.communicate(timeout=30)
    finally:
        if p.poll() is None:
            p.kill()
    assert b"most recent call first" in err and b"_hang" in err
    assert p.returncode == 0 and b"woke" in out
    assert [x.kind for x in parse_ledger(ledger_file.read_text())] == ["enter", "exit"]
