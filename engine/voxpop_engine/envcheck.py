"""Environment self-check (SPEC 14.7). Standard library only.

    <env>/bin/python -m voxpop_engine.envcheck --env <key> [--mode standard|full] [--update-stamp]

Run with CWD <repo>/engine. Prints one JSON document (schema 1) on stdout. Exit 0 = pass,
1 = fail, 2 = usage error or not_run. Never calls torch.cuda.is_available/device_count or
anything else that initialises CUDA.
"""
import argparse
import base64
import contextlib
import datetime
import hashlib
import importlib
import importlib.util
import json
import os
import re
import sys
import time
import urllib.parse

REPO =os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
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
                continue
            # a URL requirement (`torch @ https://.../torch-2.12.1%2Bcu130-cp312-...whl`): the wheel's version
            whl_url = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*) @ \S*/[A-Za-z0-9_.]+?-([^-/]+)-[^/]*\.whl", line)
            if whl_url:
                out[norm(whl_url.group(1))] = whl_url.group(2).replace("%2B", "+").replace("%2b", "+")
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
    if lockdoc.get("kind") == "clone":
        want = locked_set(os.path.join(d, "pip-freeze.txt"))
    elif lockdoc.get("kind") == "uv_project":
        # what `uv sync --locked` installs here, recorded by `setup-engine.sh <env> lock` (w2-env-zonos3)
        want = {norm(k): str(v) for k, v in (lockdoc.get("sync_set") or {}).items()}
    else:
        want = locked_set(os.path.join(d, "requirements.lock.txt"))
    diff = []
    if lockdoc.get("kind") == "uv_project":
        diff += uv_project_problems(root, lockdoc)
        if not want:
            diff.append("env.lock.json has no sync_set. In WSL run: setup/setup-engine.sh <env> lock")
    if lockdoc.get("kind") == "resolved":
        for src in lockdoc.get("sources") or []:
            if src.get("install") == "no_deps":  # SPEC 14.5 step 5: the one install outside the lock
                found, problem = source_distribution(root, src)
                if problem:
                    diff.append(problem)
                else:
                    want[norm(found[0])] = found[1]
    diff += ["%s: have %s, locked %s" % (k, have.get(k), want.get(k))
             for k in sorted(set(have) | set(want)) if have.get(k) != want.get(k)]
    bad = [f for f in lockdoc.get("forbid", []) if norm(f) in have]
    r.ok("distributions", not diff and not bad,
         "installed set equals the lock (%d distributions); nothing forbidden" % len(want),
         "; ".join(diff + ["forbidden installed: " + b for b in bad]))


def source_distribution(root, src):
    """A ``no_deps`` source of a resolved environment (decided in w2-env-chatterbox-v3): its
    checkout ``<root>/src/<name>`` must be at the locked commit, and exactly the distribution
    installed from it (its ``direct_url.json``) joins the lock's set. Returns ``((name, version),
    None)`` or ``(None, problem)``."""
    import importlib.metadata as md
    checkout = os.path.join(root, "src", src.get("name") or "")
    try:
        with open(os.path.join(checkout, ".git", "HEAD"), encoding="utf-8") as f:
            head = f.read().strip()
    except OSError:
        return None, "source %s: no checkout at %s" % (src.get("name"), checkout)
    if head != src.get("commit"):
        return None, "source %s: the checkout is at %s, locked %s" % (src.get("name"), head, src.get("commit"))
    url = "file://" + os.path.realpath(checkout)
    for dist in md.distributions():
        try:
            info = json.loads(dist.read_text("direct_url.json") or "null")
        except ValueError:
            continue
        if isinstance(info, dict) and str(info.get("url") or "").rstrip("/") == url:
            return (dist.metadata["Name"], dist.version), None
    return None, "source %s is not installed from %s" % (src.get("name"), checkout)


def uv_project_problems(root, lockdoc):
    """A ``uv_project`` (decided in w2-env-zonos3): every source's checkout, under
    ``<root>/src/``, is at its locked commit, and every distribution installed from a local
    path (the editable workspace members and path dependencies) comes from inside ``<root>/src/``."""
    import importlib.metadata as md
    problems = []
    env_prefix = "envs/%s/" % os.path.basename(os.path.normpath(root))
    for src in lockdoc.get("sources") or []:
        path = str(src.get("path") or "")
        if not path.startswith(env_prefix + "src/"):
            problems.append("source %s: path %r is not under %ssrc/" % (src.get("name"), path, env_prefix))
            continue
        checkout = os.path.join(root, path[len(env_prefix):])
        try:
            with open(os.path.join(checkout, ".git", "HEAD"), encoding="utf-8") as f:
                head = f.read().strip()
        except OSError:
            problems.append("source %s: no checkout at %s" % (src.get("name"), checkout))
            continue
        if head != src.get("commit"):
            problems.append("source %s: the checkout is at %s, locked %s" % (src.get("name"), head, src.get("commit")))
    inside = os.path.realpath(os.path.join(root, "src")) + os.sep
    for dist in md.distributions():
        try:
            info = json.loads(dist.read_text("direct_url.json") or "null")
        except ValueError:
            continue
        url = str(info.get("url") or "") if isinstance(info, dict) else ""
        local = urllib.parse.unquote(urllib.parse.urlparse(url).path) if url.startswith("file://") else ""
        if local and not (os.path.realpath(local) + os.sep).startswith(inside):
            problems.append("%s is installed from %s, outside %s" % (dist.metadata["Name"], url, inside))
    return problems


def check_files(r, root, lockdoc=None, d=None):
    if lockdoc and lockdoc.get("kind") == "clone":
        tools = load_env_tools()
        sp = os.path.join(root, "lib", "python" + lockdoc["python"].rsplit(".", 1)[0], "site-packages")
        want = os.path.join(d, "site-packages.sha256")
        try:
            with open(want, encoding="utf-8", newline="") as f:
                ok = f.read() == tools.manifest_text(sp)
        except OSError as e:
            r.add("files", "fail", "cannot read %s: %s" % (want, e))
            return
        r.ok("files", ok, "site-packages.sha256 matches", "site-packages differs from site-packages.sha256")
        return
    import importlib.metadata as md
    # A path two wheels both ship (flashinfer-python and torch-c-dlpack-ext each install a stray
    # top-level build_backend.py) holds whichever was installed last: it passes when it matches
    # one of the RECORDs that claim it, and the pass message counts such paths.
    claims = {}
    for dist in md.distributions(path=[p for p in sys.path if p.startswith(root)]):
        for f in dist.files or []:
            h = f.hash
            if h is None:
                continue
            claims.setdefault(str(dist.locate_file(f)), []).append((h.mode, h.value))
    bad = []
    shared = 0
    for full, wanted in claims.items():
        try:
            with open(full, "rb") as fh:
                data = fh.read()
        except OSError:
            bad.append("missing " + full)
            continue
        digests = {mode: base64.urlsafe_b64encode(hashlib.new(mode, data).digest()).rstrip(b"=").decode()
                   for mode in {m for m, _ in wanted}}
        if not any(digests[mode] == value for mode, value in wanted):
            bad.append("hash mismatch " + full)
        elif len(wanted) > 1:
            shared += 1
    n = sum(len(w) for w in claims.values())
    note = "" if not shared else "; %d path(s) shipped by more than one distribution match one of their RECORDs" % shared
    r.ok("files", not bad, "all %d RECORD hashes match%s" % (n, note), "; ".join(bad[:10]) + (" (+%d more)" % (len(bad) - 10) if len(bad) > 10 else ""))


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
    if problems and torch is not None and not torch.cuda.is_initialized():
        # Decided in env-parity: importing torch (cu13) maps libcuda.so and transformers' flash-attention
        # probe opens /dev/dxg, but no CUDA context exists (is_initialized() is false; no VRAM taken).
        r.ok("no_cuda_context", True, "No CUDA context: torch.cuda.is_initialized() is false (note: %s)" % "; ".join(problems), "")
        return
    r.ok("no_cuda_context", not problems,
         "No CUDA context: torch.cuda.is_initialized() is false, libcuda.so isn't mapped and /dev/dxg isn't open.",
         "; ".join(problems))


def check_cuda_arch(r, lockdoc):
    want = lockdoc.get("cuda_arch")
    try:
        import torch
        flags = torch._C._cuda_getArchFlags()
        archs = sorted(set(re.findall(r"sm_\d+", flags or "")))
    except Exception as e:  # noqa: BLE001
        r.add("cuda_arch", "fail", "cannot read torch's compiled architectures: %s" % e)
        return
    r.ok("cuda_arch", want in archs, "%s is in torch's compiled list" % want,
         "%s is not in torch's compiled list %s" % (want, archs))


def check_watermarker(r):
    try:
        import perth
        ok = getattr(perth, "PerthImplicitWatermarker", None) is not None
    except Exception as e:  # noqa: BLE001
        r.add("watermarker", "fail", "import perth failed: %s" % e)
        return
    r.ok("watermarker", ok, "perth.PerthImplicitWatermarker is available",
         "perth.PerthImplicitWatermarker is None")


def check_no_torch(r):
    try:
        import torch  # noqa: F401
    except ModuleNotFoundError:
        r.add("no_torch", "pass", "import torch raises ModuleNotFoundError")
    except Exception as e:  # noqa: BLE001
        r.add("no_torch", "fail", "import torch raised %s instead of ModuleNotFoundError" % type(e).__name__)
    else:
        r.add("no_torch", "fail", "torch is importable")


# Models each host environment can load (SPEC 14.9's table); only `nq` is wired in this unit.
WEIGHT_MODELS = {"nq": ("faster-whisper-large-v3", "faster-whisper-large-v3-turbo")}
WEIGHT_FILES = {"faster-whisper-large-v3": ("config.json", "preprocessor_config.json", "model.bin",
                                           "tokenizer.json", "vocabulary.json"),
                "faster-whisper-large-v3-turbo": ("config.json", "preprocessor_config.json", "model.bin",
                                                  "tokenizer.json", "vocabulary.json")}


def _hash_file(path, want, size):
    algo = "sha256" if len(want) == 64 else "sha1"
    h = hashlib.new(algo)
    if algo == "sha1":
        h.update(b"blob %d\x00" % size)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_weights(r, env, mode, app_home):
    """SPEC 14.9 verification: quick = MANIFEST status, refs/main, existence, size and mtime_ns;
    full = also re-hash every needed file offline against MANIFEST's hash."""
    models_root = os.environ.get("VOXPOP_MODELS") or os.path.join(app_home, "models")
    try:
        with open(os.path.join(REPO, "setup", "models.lock.json"), encoding="utf-8") as f:
            pins = {m["name"]: m for m in json.load(f)["models"]}
        with open(os.path.join(models_root, "MANIFEST.json"), encoding="utf-8") as f:
            manifest = json.load(f)
    except (OSError, ValueError, KeyError) as e:
        r.add("weights", "fail", "cannot read models.lock.json or MANIFEST.json under %s: %s. "
              "In WSL run: setup/download-models.sh" % (models_root, e))
        return
    problems, n = [], 0
    for name in WEIGHT_MODELS[env]:
        pin = pins.get(name)
        if pin is None:
            problems.append("%s: not in setup/models.lock.json" % name)
            continue
        rev, repo = pin["revision"], pin["repo"]
        hint = "In WSL run: setup/download-models.sh --only %s" % name
        entry = (manifest.get("models") or {}).get(name) or {}
        if entry.get("status") != "verified" or entry.get("revision") != rev:
            problems.append("%s: MANIFEST.json entry is not verified at %s. %s" % (name, rev[:12], hint))
            continue
        hub = os.path.join(models_root, "hf", "hub", "models--" + repo.replace("/", "--"))
        try:
            with open(os.path.join(hub, "refs", "main"), encoding="utf-8") as f:
                if f.read().strip() != rev:
                    problems.append("%s: refs/main does not hold the pin. %s" % (name, hint))
        except OSError:
            problems.append("%s: refs/main is missing. %s" % (name, hint))
        for fn in WEIGHT_FILES[name]:
            path = os.path.join(hub, "snapshots", rev, fn)
            known = (manifest.get("files") or {}).get("%s@%s:%s" % (repo, rev, fn))
            try:
                st = os.stat(path)
            except OSError:
                problems.append("%s: %s is missing. %s" % (name, fn, hint))
                continue
            n += 1
            if not known:
                problems.append("%s: %s has no MANIFEST.json entry. %s" % (name, fn, hint))
            elif known.get("size") != st.st_size or known.get("mtime_ns") != st.st_mtime_ns:
                problems.append("%s: %s differs from its MANIFEST.json size or mtime. %s" % (name, fn, hint))
            elif mode == "full" and _hash_file(path, known["hash"], st.st_size) != known["hash"]:
                problems.append("%s: %s hash differs from MANIFEST.json. %s" % (name, fn, hint))
    r.ok("weights", not problems,
         "%d weight files of %s present%s" % (n, ", ".join(WEIGHT_MODELS[env]),
                                              " and re-hashed against MANIFEST.json" if mode == "full" else ""),
         "; ".join(problems))


def check_ctranslate2(r):
    try:
        import ctranslate2
        v = ctranslate2.__version__
        types = sorted(str(t) for t in ctranslate2.get_supported_compute_types("cpu"))
    except Exception as e:  # noqa: BLE001
        r.add("ctranslate2", "fail", "ctranslate2 cannot be used: %s" % e)
        return
    cvd = os.environ.get("CUDA_VISIBLE_DEVICES")
    r.ok("ctranslate2", v == "4.9.2" and "int8" in types and cvd == "",
         "ctranslate2 4.9.2; CPU types %s; CUDA_VISIBLE_DEVICES is empty" % ", ".join(types),
         "ctranslate2 %s (need 4.9.2); int8 %s on the CPU; CUDA_VISIBLE_DEVICES is %r (need empty)"
         % (v, "present" if "int8" in types else "absent", cvd))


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
        check_files(r, root, lockdoc, d)
    check_sys_path(r, root, pydir)
    check_imports(r, lockdoc)
    check_no_cuda_context(r)
    if lockdoc.get("cuda_arch"):
        check_cuda_arch(r, lockdoc)
    if env in ("chatterbox", "chatterbox-v3"):  # V3 builds the same Perth watermarker (w2-env-chatterbox-v3)
        check_watermarker(r)
    if env == "control":
        check_no_torch(r)
    if env == "nq":
        check_ctranslate2(r)
    if env in WEIGHT_MODELS:
        check_weights(r, env, mode, app_home)
    state = "pass" if all(c["state"] in ("pass", "not_measurable") for c in r.checks) else "fail"
    doc = {"schema": 1, "env": env, "mode": mode, "state": state, "checked_at": now_z(),
           "env_lock_sha256": sha_file(lockjson), "python": sys.version.split()[0],
           "torch": lockdoc.get("torch"), "cuda_archs": [], "checks": r.checks,
           "duration_s": round(time.time() - t0, 3)}
    return doc, stamp, root


@contextlib.contextmanager
def stdout_to_stderr():
    """While the checks run, send stdout to stderr, both Python's and file descriptor 1, so
    stdout carries only the JSON document. qwen-tts 0.1.1 prints a flash-attn banner on stdout
    when it is imported (w2-spike-qwen3tts)."""
    sys.stdout.flush()
    try:
        saved = os.dup(1)
        os.dup2(2, 1)
    except OSError:
        saved = None
    try:
        with contextlib.redirect_stdout(sys.stderr):
            yield
    finally:
        try:
            sys.stdout.flush()      # anything written to the real stdout object goes to stderr too
        except (OSError, ValueError):
            pass
        if saved is not None:
            os.dup2(saved, 1)
            os.close(saved)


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
    with stdout_to_stderr():  # an import's banner must not break the JSON on stdout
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
