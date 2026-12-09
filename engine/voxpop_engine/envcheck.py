"""Environment self-check (SPEC 14.7). Standard library only.

    <env>/bin/python -m voxpop_engine.envcheck --env <key> [--mode standard|full] [--update-stamp]

Run with CWD <repo>/engine. Prints one JSON document (schema 1) on stdout. Exit 0 = pass,
1 = fail, 2 = usage error or not_run. Never calls torch.cuda.is_available/device_count or
anything else that initialises CUDA.
"""
import argparse
import base64
import datetime
import hashlib
import importlib
import importlib.util
import json
import os
import re
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FORBIDDEN_PATHS = ("~/orpheus-tts-setup", "/mnt/c/repos/ChapterStream", "/mnt/c/repos/MusicPrompter",
                   "~/.local/share/lyrebird")


def now_z():
    t = datetime.datetime.now(datetime.timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (t.microsecond // 1000)


def norm(n):
    return re.sub(r"[-_.]+", "-", n).lower()


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def locked_set(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)", line)
            if m:
                out[norm(m.group(1))] = m.group(2)
    return out


class Report:
    def __init__(self):
        self.checks = []

    def add(self, key, state, message):
        self.checks.append({"key": key, "state": state, "message": message})

    def ok(self, key, cond, message_ok, message_bad):
        self.add(key, "pass" if cond else "fail", message_ok if cond else message_bad)


def pyvenv_home(root):
    try:
        with open(os.path.join(root, "pyvenv.cfg"), encoding="utf-8") as f:
            for line in f:
                if line.split("=", 1)[0].strip() == "home":
                    return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return None


def load_env_tools():
    spec = importlib.util.spec_from_file_location("env_tools", os.path.join(REPO, "setup", "env_tools.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check_stamp(r, root, lockjson):
    path = os.path.join(root, "voxpop-env.json")
    if not os.path.exists(path):
        r.add("stamp", "fail", "The environment has no stamp. In WSL run: setup/setup-engine.sh <env>")
        return None
    with open(path, encoding="utf-8") as f:
        stamp = json.load(f)
    ok = stamp.get("env_lock_sha256") == sha_file(lockjson)
    r.ok("stamp", ok, "stamp matches env.lock.json",
         "env_stale: the environment was built from an older lock. In WSL run: setup/setup-engine.sh <env>")
    return stamp


def check_python(r, root, lockdoc, app_home, mode):
    with open(os.path.join(REPO, "setup", "python.lock.json"), encoding="utf-8") as f:
        plock = json.load(f)
    entry = next((p for p in plock["pythons"] if p["version"] == lockdoc["python"]), None)
    if entry is None:
        r.add("python", "fail", "python %s is not in setup/python.lock.json" % lockdoc["python"])
        return None
    pydir = os.path.join(app_home, "python", entry["dir"])
    home = pyvenv_home(root)
    problems = []
    if home != os.path.join(pydir, "bin"):
        problems.append("pyvenv.cfg home is %r, expected %r" % (home, os.path.join(pydir, "bin")))
    if sys.version != entry["sys_version"]:
        problems.append("sys.version is %r, locked %r" % (sys.version, entry["sys_version"]))
    if mode == "full" and not problems:
        digest = load_env_tools().manifest_text
        sha = hashlib.sha256(digest(pydir).encode("utf-8")).hexdigest()
        if sha != entry["manifest_sha256"]:
            problems.append("interpreter manifest SHA-256 is %s, locked %s" % (sha, entry["manifest_sha256"]))
    r.ok("python", not problems, "interpreter matches setup/python.lock.json" + (" (manifest hashed)" if mode == "full" else ""),
         "; ".join(problems))
    return pydir


def check_distributions(r, root, lockdoc, d):
    import importlib.metadata as md
    have = {}
    for dist in md.distributions():
        name = dist.metadata["Name"]
        if name:
            have[norm(name)] = dist.version
    want = locked_set(os.path.join(d, "requirements.lock.txt"))
    diff = ["%s: have %s, locked %s" % (k, have.get(k), want.get(k))
            for k in sorted(set(have) | set(want)) if have.get(k) != want.get(k)]
    bad = [f for f in lockdoc.get("forbid", []) if norm(f) in have]
    r.ok("distributions", not diff and not bad,
         "installed set equals the lock (%d distributions); nothing forbidden" % len(want),
         "; ".join(diff + ["forbidden installed: " + b for b in bad]))


def check_files(r, root):
    import importlib.metadata as md
    bad = []
    n = 0
    for dist in md.distributions(path=[p for p in sys.path if p.startswith(root)]):
        for f in dist.files or []:
            h = f.hash
            if h is None:
                continue
            full = str(dist.locate_file(f))
            n += 1
            try:
                digest = base64.urlsafe_b64encode(hashlib.new(h.mode, open(full, "rb").read()).digest()).rstrip(b"=").decode()
            except OSError:
                bad.append("missing " + full)
                continue
            if digest != h.value:
                bad.append("hash mismatch " + full)
    r.ok("files", not bad, "all %d RECORD hashes match" % n, "; ".join(bad[:10]) + (" (+%d more)" % (len(bad) - 10) if len(bad) > 10 else ""))


def check_sys_path(r, root, pydir):
    allowed = [os.path.realpath(root), os.path.realpath(os.path.join(REPO, "engine"))]
    if pydir:
        allowed.append(os.path.realpath(pydir))
    allowed.append(os.path.realpath(os.path.dirname(os.path.realpath(sys.executable))))
    forbidden = [os.path.realpath(os.path.expanduser(p)) for p in FORBIDDEN_PATHS]
    bad = []
    for p in sys.path:
        rp = os.path.realpath(p or os.getcwd())
        inside = any(rp == a or rp.startswith(a + os.sep) for a in allowed)
        if not inside or any(rp == f or rp.startswith(f + os.sep) for f in forbidden):
            bad.append(p)
    import site
    if getattr(site, "ENABLE_USER_SITE", False) and site.USER_SITE in sys.path:
        bad.append(site.USER_SITE)
    r.ok("sys_path", not bad, "every sys.path entry is inside the environment, its interpreter or engine/",
         "outside entries: %s" % bad)


def check_imports(r, lockdoc):
    failed = []
    for m in lockdoc.get("imports", []):
        try:
            importlib.import_module(m)
        except Exception as e:  # noqa: BLE001
            failed.append("%s: %s" % (m, e))
    r.ok("imports", not failed, "all %d modules import" % len(lockdoc.get("imports", [])), "; ".join(failed))


def check_no_cuda_context(r):
    problems = []
    torch = sys.modules.get("torch")
    if torch is not None and torch.cuda.is_initialized():
        problems.append("torch.cuda.is_initialized() is true")
    try:
        with open("/proc/self/maps", encoding="utf-8", errors="replace") as f:
            if any("libcuda.so" in line for line in f):
                problems.append("libcuda.so is mapped")
    except OSError as e:
        r.add("no_cuda_context", "not_measurable", "cannot read /proc/self/maps: %s" % e)
        return
    try:
        for fd in os.listdir("/proc/self/fd"):
            try:
                if os.readlink("/proc/self/fd/" + fd) == "/dev/dxg":
                    problems.append("/dev/dxg is open")
                    break
            except OSError:
                pass
    except OSError as e:
        r.add("no_cuda_context", "not_measurable", "cannot read /proc/self/fd: %s" % e)
        return
    r.ok("no_cuda_context", not problems,
         "No CUDA context: torch.cuda.is_initialized() is false, libcuda.so isn't mapped and /dev/dxg isn't open.",
         "; ".join(problems))


def check_no_torch(r):
    try:
        import torch  # noqa: F401
    except ModuleNotFoundError:
        r.add("no_torch", "pass", "import torch raises ModuleNotFoundError")
    except Exception as e:  # noqa: BLE001
        r.add("no_torch", "fail", "import torch raised %s instead of ModuleNotFoundError" % type(e).__name__)
    else:
        r.add("no_torch", "fail", "torch is importable")


def run(env, mode, app_home):
    t0 = time.time()
    r = Report()
    d = os.path.join(REPO, "setup", "envs", env)
    lockjson = os.path.join(d, "env.lock.json")
    root = os.path.join(app_home, "envs", env)
    with open(lockjson, encoding="utf-8") as f:
        lockdoc = json.load(f)
    for k, v in (lockdoc.get("host_env") or {}).items():
        os.environ[k] = v
    stamp = check_stamp(r, root, lockjson)
    pydir = check_python(r, root, lockdoc, app_home, mode)
    check_distributions(r, root, lockdoc, d)
    if mode == "full":
        check_files(r, root)
    check_sys_path(r, root, pydir)
    check_imports(r, lockdoc)
    check_no_cuda_context(r)
    if env == "control":
        check_no_torch(r)
    state = "pass" if all(c["state"] in ("pass", "not_measurable") for c in r.checks) else "fail"
    doc = {"schema": 1, "env": env, "mode": mode, "state": state, "checked_at": now_z(),
           "env_lock_sha256": sha_file(lockjson), "python": sys.version.split()[0],
           "torch": lockdoc.get("torch"), "cuda_archs": [], "checks": r.checks,
           "duration_s": round(time.time() - t0, 3)}
    return doc, stamp, root


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m voxpop_engine.envcheck")
    p.add_argument("--env", required=True)
    p.add_argument("--mode", default="standard", choices=["standard", "full"])
    p.add_argument("--update-stamp", action="store_true", help="record the result in voxpop-env.json")
    a = p.parse_args(argv)
    app_home = os.environ.get("VOXPOP_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share", "voxpop")
    if not os.path.exists(os.path.join(REPO, "setup", "envs", a.env, "env.lock.json")):
        print("no such environment: %s" % a.env, file=sys.stderr)
        return 2
    doc, stamp, root = run(a.env, a.mode, app_home)
    if a.update_stamp and stamp is not None:
        key = "standard_check" if a.mode == "standard" else "full_check"
        stamp[key] = {"state": doc["state"], "at": doc["checked_at"]}
        with open(os.path.join(root, "voxpop-env.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(stamp, f, indent=2, sort_keys=True)
            f.write("\n")
    print(json.dumps(doc, indent=2))
    return 0 if doc["state"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
