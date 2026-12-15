#!/usr/bin/env python3
"""VoxPop setup helpers (SPEC 14.4). Standard library only, so it runs under any
VoxPop interpreter, including the one setup has just installed.

  env_tools.py manifest <dir> [--sha256]
      Print the file manifest of <dir> (one "<sha256>  <path>" line per file,
      "symlink:<target>  <path>" for symlinks, sorted by UTF-8 bytes, LF line
      ends, __pycache__ left out). --sha256 prints only the SHA-256 of that text.
  env_tools.py python-lock <lockfile> <check|write> --version V --dir D
      --uv-version U --sys-version S --manifest-sha256 H
      check: exit 0 if the entry is absent (prints "new") or identical
             ("match"); exit 1 with a message if it differs.
      write: add the entry (never replaces a differing one; exit 1).
  env_tools.py lock-write <env> --repo R --python V --uv-version U
      Write setup/envs/<env>/env.lock.json for a `resolved` environment (SPEC 14.4):
      file hashes refreshed, other fields kept from an existing file or taken from DEFAULTS.
  env_tools.py stamp <env> --repo R --app-home H --setup-rev X --dirty 0|1
      Write <app home>/envs/<env>/voxpop-env.json (SPEC 14.5 step 6).
  env_tools.py check <env> --repo R --app-home H [--mode quick|standard] [--update-stamp]
      The standard check (SPEC 14.7), the subset that exists before voxpop_engine:
      stamp (env_stale), python, distributions/forbid, sys_path, imports. Prints JSON.
      Exit 0 pass, 1 fail. standard must run in the environment's own interpreter.
  env_tools.py clone-source <source> --python V
      Re-read the clone source (SPEC 14.6 step 1): pyvenv.cfg version_info, the chatterbox_tts and torch
      dist-info directories. Prints JSON {source_python, source_uv}; exit 1 with the owner message if changed.
  env_tools.py clone-verify <site-packages>
      SPEC 14.6 step 4: exit 1 if any regular file has a link count above 1 or any symlink points outside.
  env_tools.py clone-artifacts <site-packages> --out D [--compare C] [--python 3.12] [--python-full V]
      SPEC 14.6 step 5: write site-packages.sha256, pip-freeze.txt, pin-violations.json into D.
      With --compare C, exit 3 unless the three files equal C's byte for byte (step 6).
  env_tools.py clone-pathscan <site-packages> --source PATH...
      SPEC 14.6 step 7: exit 1 if a .py/.pth/.json/.txt/.cfg file contains a source path.
  env_tools.py clone-lock <env> --repo R --python V --source S --source-python V --source-uv U
      --cloned-at T [--torch T] [--cuda-arch A]  (reads the three files in setup/envs/<env>)
      Write env.lock.json for a clone (SPEC 14.6). Prints the file's SHA-256.
"""
import datetime
import re
import urllib.parse
import subprocess
import argparse
import hashlib
import json
import os
import sys


def manifest_lines(root):
    root = os.path.abspath(root)
    entries = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        # symlinked directories appear in dirnames but are not descended into
        names = list(filenames) + [d for d in dirnames if os.path.islink(os.path.join(dirpath, d))]
        dirnames[:] = [d for d in dirnames if not os.path.islink(os.path.join(dirpath, d))]
        for name in names:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            if os.path.islink(full):
                entries.append((rel, "symlink:" + os.readlink(full)))
            else:
                h = hashlib.sha256()
                with open(full, "rb") as f:
                    for chunk in iter(lambda: f.read(1 << 20), b""):
                        h.update(chunk)
                entries.append((rel, h.hexdigest()))
    entries.sort(key=lambda e: e[0].encode("utf-8"))
    return ["%s  %s" % (digest, rel) for rel, digest in entries]


def manifest_text(root):
    lines = manifest_lines(root)
    return "".join(l + "\n" for l in lines)


def cmd_manifest(a):
    text = manifest_text(a.dir)
    if a.sha256:
        print(hashlib.sha256(text.encode("utf-8")).hexdigest())
    else:
        sys.stdout.write(text)
    return 0


def _load(path):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {"schema": 1, "uv_version": None, "pythons": []}


def cmd_python_lock(a):
    doc = _load(a.lockfile)
    if doc.get("uv_version") not in (None, a.uv_version):
        print("python.lock.json pins uv %s, found %s" % (doc["uv_version"], a.uv_version), file=sys.stderr)
        return 1
    new = {"version": a.version, "dir": a.dir, "sys_version": a.sys_version,
           "manifest_sha256": a.manifest_sha256}
    old = next((p for p in doc["pythons"] if p["version"] == a.version), None)
    if old is not None:
        if old == new:
            print("match")
            return 0
        for k in new:
            if old.get(k) != new[k]:
                print("python.lock.json %s differs for %s: locked %r, found %r"
                      % (k, a.version, old.get(k), new[k]), file=sys.stderr)
        return 1
    if a.action == "check":
        print("new")
        return 0
    doc["uv_version"] = a.uv_version
    doc["pythons"].append(new)
    doc["pythons"].sort(key=lambda p: p["version"])
    with open(a.lockfile, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, indent=2, sort_keys=True)
        f.write("\n")
    print("written")
    return 0


DEFAULTS = {
    "tools": {"imports": ["huggingface_hub", "hf_xet"], "forbid": ["torch"]},
    "control": {"imports": ["fastapi", "uvicorn", "pydantic", "httpx", "multipart", "numpy", "soundfile",
                            "jiwer", "regex", "more_itertools", "pytest"], "forbid": ["torch"]},
    "nq": {"imports": ["faster_whisper", "ctranslate2", "numpy", "soundfile", "librosa"], "forbid": ["torch"],
           "host_env": {"CUDA_VISIBLE_DEVICES": ""}},
    "qwen3tts": {"imports": ["qwen_tts", "transformers", "accelerate", "torch", "torchaudio", "numpy", "soundfile"],
                 "forbid": ["ctranslate2", "faster-whisper"]},
    "voxcpm2": {"imports": ["voxcpm", "torch", "numpy", "soundfile"], "forbid": ["ctranslate2", "faster-whisper"],
                "host_env": {"PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
                             "PYTORCH_NVML_BASED_CUDA_CHECK": "1"}},
}
INDEX_DEFAULT = ["https://pypi.org/simple"]


def now_z():
    t = datetime.datetime.now(datetime.timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (t.microsecond // 1000)


def file_sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def write_json(path, doc):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, indent=2, sort_keys=True)
        f.write("\n")


def env_dir(a):
    return os.path.join(a.repo, "setup", "envs", a.env)


def cmd_lock_write(a):
    d = env_dir(a)
    path = os.path.join(d, "env.lock.json")
    doc = {}
    if os.path.exists(path):
        doc = json.load(open(path, encoding="utf-8"))
    dflt = DEFAULTS.get(a.env) or {"imports": doc.get("imports", []), "forbid": doc.get("forbid", [])}
    files = {}
    for n in ("requirements.in", "requirements.lock.txt", "overrides.txt"):
        if os.path.exists(os.path.join(d, n)):
            files[n] = file_sha(os.path.join(d, n))
    base = {"schema": 1, "env": a.env, "kind": "resolved", "indexes": INDEX_DEFAULT,
            "index_strategy": "first-index", "sources": [], "reviewed": [], "clone": None,
            "torch": None, "cuda_arch": None, "imports": dflt["imports"], "forbid": dflt["forbid"],
            "host_env": dflt.get("host_env", {}), "pin_violations": []}
    for k, v in base.items():
        doc.setdefault(k, v)
    doc.update({"python": a.python, "uv_version": a.uv_version, "files": files})
    write_json(path, doc)
    print(file_sha(path))
    return 0


def dir_stats(root):
    size = count = 0
    for dp, dn, fn in os.walk(root):
        for n in fn:
            p = os.path.join(dp, n)
            count += 1
            if not os.path.islink(p):
                size += os.path.getsize(p)
    return size, count


def cmd_stamp(a):
    lockdoc = json.load(open(os.path.join(env_dir(a), "env.lock.json"), encoding="utf-8"))
    root = os.path.join(a.app_home, "envs", a.env)
    size, count = dir_stats(root)
    stamp = {"schema": 1, "env": a.env, "kind": lockdoc["kind"],
             "env_lock_sha256": file_sha(os.path.join(env_dir(a), "env.lock.json")),
             "python": lockdoc["python"], "built_at": now_z(), "setup_rev": a.setup_rev,
             "setup_dirty": a.dirty == "1", "size_bytes": size, "file_count": count,
             "standard_check": {"state": "not_run", "at": now_z()}}
    write_json(os.path.join(root, "voxpop-env.json"), stamp)
    return 0


def norm(n):
    return re.sub(r"[-_.]+", "-", n).lower()


def locked_set(path):
    out = {}
    for line in open(path, encoding="utf-8"):
        m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)", line)
        if m:
            out[norm(m.group(1))] = m.group(2)
            continue
        # a URL requirement (`torch @ https://.../torch-2.12.1%2Bcu130-cp312-...whl`): the version is the wheel's
        whl_url = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*) @ \S*/[A-Za-z0-9_.]+?-([^-/]+)-[^/]*\.whl", line)
        if whl_url:
            out[norm(whl_url.group(1))] = urllib.parse.unquote(whl_url.group(2))
    return out


def cmd_check(a):
    d = env_dir(a)
    root = os.path.join(a.app_home, "envs", a.env)
    lockjson = os.path.join(d, "env.lock.json")
    lockdoc = json.load(open(lockjson, encoding="utf-8"))
    checks = []

    def add(key, ok, msg):
        checks.append({"key": key, "state": "pass" if ok else "fail", "message": msg})

    stamp_path = os.path.join(root, "voxpop-env.json")
    stamp = None
    if not os.path.exists(stamp_path):
        add("stamp", False, "The %s environment has no stamp. In WSL run: setup/setup-engine.sh %s" % (a.env, a.env))
    else:
        stamp = json.load(open(stamp_path, encoding="utf-8"))
        ok = stamp.get("env_lock_sha256") == file_sha(lockjson)
        add("stamp", ok, "stamp matches env.lock.json" if ok else
            "env_stale: The %s environment was built from an older lock. In WSL run: setup/setup-engine.sh %s"
            % (a.env, a.env))
    # python: pyvenv.cfg home + version (quick reads files only)
    plock = json.load(open(os.path.join(a.repo, "setup", "python.lock.json"), encoding="utf-8"))
    entry = next((p for p in plock["pythons"] if p["version"] == lockdoc["python"]), None)
    home = None
    cfg = os.path.join(root, "pyvenv.cfg")
    if os.path.exists(cfg):
        for line in open(cfg, encoding="utf-8"):
            if line.startswith("home"):
                home = line.split("=", 1)[1].strip()
    want_home = os.path.join(a.app_home, "python", entry["dir"], "bin") if entry else None
    ok = entry is not None and home == want_home
    if ok and a.mode != "quick":
        ok = sys.version == entry["sys_version"]
    add("python", ok, "interpreter matches setup/python.lock.json" if ok else
        "interpreter mismatch: pyvenv.cfg home %r, expected %r" % (home, want_home))
    # distributions
    if a.mode != "quick":
        import importlib.metadata as md
        have = {}
        for dist in md.distributions():
            have[norm(dist.metadata["Name"])] = dist.version
        want = locked_set(os.path.join(d, "requirements.lock.txt"))
        diff = ["%s: have %s, locked %s" % (k, have.get(k), want.get(k))
                for k in sorted(set(have) | set(want)) if have.get(k) != want.get(k)]
        bad = [f for f in lockdoc["forbid"] if norm(f) in have]
        add("distributions", not diff and not bad,
            "installed set equals the lock (%d distributions)" % len(want) if not (diff or bad)
            else "; ".join(diff + ["forbidden installed: " + b for b in bad]))
        ins = [os.path.realpath(root), os.path.realpath(os.path.dirname(os.path.realpath(sys.executable))),
               os.path.join(a.repo, "engine")]
        base = os.path.realpath(os.path.join(a.app_home, "python"))
        offenders = [p for p in sys.path if p and not any(os.path.realpath(p).startswith(i) for i in ins)
                     and not os.path.realpath(p).startswith(base)]
        add("sys_path", not offenders, "sys.path is inside the environment" if not offenders
            else "outside entries: %s" % offenders)
        import importlib
        for m in lockdoc["imports"]:
            try:
                importlib.import_module(m)
                add("imports", True, "imported " + m)
            except Exception as e:
                add("imports", False, "import %s failed: %s" % (m, e))
    state = "pass" if all(c["state"] == "pass" for c in checks) else "fail"
    doc = {"schema": 1, "env": a.env, "mode": a.mode, "state": state, "checked_at": now_z(),
           "env_lock_sha256": file_sha(lockjson), "python": lockdoc["python"], "checks": checks}
    if a.update_stamp and stamp is not None:
        stamp["standard_check"] = {"state": state, "at": doc["checked_at"]}
        write_json(stamp_path, stamp)
    print(json.dumps(doc, indent=2, sort_keys=True))
    return 0 if state == "pass" else 1


# ---- clone tooling (SPEC 14.6) ----
CLONE_FILES = ("site-packages.sha256", "pip-freeze.txt", "pin-violations.json")
SCAN_SUFFIXES = (".py", ".pth", ".json", ".txt", ".cfg")
CHANGED = "ChapterStream's Chatterbox environment has changed; VoxPop's clone needs the owner's decision."


def cmd_clone_source(a):
    src = os.path.abspath(os.path.expanduser(a.source))
    cfg = {}
    try:
        with open(os.path.join(src, "pyvenv.cfg"), encoding="utf-8") as f:
            for line in f:
                if "=" in line:
                    k, v = line.split("=", 1)
                    cfg[k.strip()] = v.strip()
    except OSError:
        print(CHANGED + " (pyvenv.cfg unreadable)", file=sys.stderr)
        return 1
    sp = os.path.join(src, "lib", "python" + a.python.rsplit(".", 1)[0], "site-packages")
    have = os.listdir(sp) if os.path.isdir(sp) else []
    missing = [w for w, ok in (("chatterbox_tts-0.1.7.dist-info", "chatterbox_tts-0.1.7.dist-info" in have),
                               ("torch-2.12.1+cu130.dist-info", "torch-2.12.1+cu130.dist-info" in have)) if not ok]
    if cfg.get("version_info") != a.python or missing:
        print(CHANGED + " (version_info %r, missing %s)" % (cfg.get("version_info"), missing), file=sys.stderr)
        return 1
    print(json.dumps({"source_python": cfg["version_info"], "source_uv": cfg.get("uv")}, sort_keys=True))
    return 0


def clone_problems(sp):
    sp = os.path.realpath(sp)
    bad = []
    for dp, dn, fn in os.walk(sp, followlinks=False):
        for n in dn + fn:
            full = os.path.join(dp, n)
            rel = os.path.relpath(full, sp).replace(os.sep, "/")
            if os.path.islink(full):
                tgt = os.path.realpath(full)
                if tgt != sp and not tgt.startswith(sp + os.sep):
                    bad.append("symlink points outside: %s -> %s" % (rel, os.readlink(full)))
            elif os.path.isfile(full) and os.lstat(full).st_nlink > 1:
                bad.append("hard link (count %d): %s" % (os.lstat(full).st_nlink, rel))
    return sorted(bad)


def cmd_clone_verify(a):
    bad = clone_problems(a.dir)
    for b in bad:
        print(b, file=sys.stderr)
    return 1 if bad else 0


def load_packaging(sp):
    try:
        import packaging.markers  # noqa: F401
    except ImportError:
        sys.path.append(sp)
        import packaging.markers  # noqa: F401
    import packaging.markers as m
    import packaging.requirements as r
    import packaging.specifiers as s
    import packaging.version as v
    return m, r, s, v


def clone_freeze_and_violations(sp, pyver, pyfull):
    import importlib.metadata as md
    markers, requirements, specifiers, version = load_packaging(sp)
    env = dict(markers.default_environment())
    env.update({"python_version": pyver, "python_full_version": pyfull, "implementation_name": "cpython",
                "platform_system": "Linux", "sys_platform": "linux", "os_name": "posix",
                "platform_machine": "x86_64", "extra": ""})
    have = {}
    dists = []
    for d in md.distributions(path=[sp]):
        name = d.metadata["Name"]
        if name:
            have[norm(name)] = d.version
            dists.append(d)
    freeze = ["%s==%s" % (n, have[n]) for n in sorted(have)]
    viol = []
    for d in sorted(dists, key=lambda x: norm(x.metadata["Name"])):
        for req in d.requires or []:
            r = requirements.Requirement(req)
            if r.marker is not None and not r.marker.evaluate(env):
                continue
            got = have.get(norm(r.name))
            ok = got is not None and (not r.specifier or r.specifier.contains(got, prereleases=True))
            if not ok:
                viol.append({"dist": norm(d.metadata["Name"]), "requirement": str(r).split(";")[0].strip(),
                             "installed": got})
    viol.sort(key=lambda x: (x["dist"], x["requirement"]))
    return freeze, viol


def clone_artifact_texts(sp, pyver, pyfull):
    freeze, viol = clone_freeze_and_violations(sp, pyver, pyfull)
    return {"site-packages.sha256": manifest_text(sp),
            "pip-freeze.txt": "".join(l + "\n" for l in freeze),
            "pin-violations.json": json.dumps(viol, indent=2, sort_keys=True) + "\n"}


def cmd_clone_artifacts(a):
    sp = os.path.abspath(a.dir)
    full = a.python_full or a.python
    texts = clone_artifact_texts(sp, a.python, full)
    os.makedirs(a.out, exist_ok=True)
    for n, t in texts.items():
        with open(os.path.join(a.out, n), "w", encoding="utf-8", newline="\n") as f:
            f.write(t)
    if a.compare:
        diff = []
        for n, t in texts.items():
            try:
                with open(os.path.join(a.compare, n), "rb") as f:
                    same = f.read() == t.encode("utf-8")
            except OSError:
                same = False
            if not same:
                diff.append(n)
        if diff:
            print("differs from the committed files: " + ", ".join(diff), file=sys.stderr)
            return 3
    return 0


def cmd_clone_pathscan(a):
    needles = [p.encode("utf-8") for p in a.source if p]
    hits = []
    for dp, dn, fn in os.walk(a.dir, followlinks=False):
        for n in fn:
            full = os.path.join(dp, n)
            if n.endswith(SCAN_SUFFIXES) and not os.path.islink(full):
                with open(full, "rb") as f:
                    data = f.read()
                if any(x in data for x in needles):
                    hits.append(os.path.relpath(full, a.dir).replace(os.sep, "/"))
    for h in sorted(hits):
        print("names the source path: " + h, file=sys.stderr)
    return 1 if hits else 0


def cmd_clone_lock(a):
    d = env_dir(a)
    files = {n: file_sha(os.path.join(d, n)) for n in CLONE_FILES}
    sp = os.path.join(a.app_home, "envs", a.env, "lib", "python" + a.python.rsplit(".", 1)[0], "site-packages") \
        if a.app_home else None
    size = count = linked = 0
    if sp and os.path.isdir(sp):
        for dp, dn, fn in os.walk(sp):
            for n in fn:
                count += 1
                size += os.lstat(os.path.join(dp, n)).st_size
    path = os.path.join(d, "env.lock.json")
    doc = {"schema": 1, "env": a.env, "kind": "clone", "python": a.python, "uv_version": None,
           "indexes": [], "index_strategy": None, "sources": [], "reviewed": [], "files": files,
           "clone": {"source": a.source, "source_python": a.source_python, "source_uv": a.source_uv,
                     "file_count": count, "bytes": size, "source_linked_files": a.source_linked,
                     "cloned_at": a.cloned_at},
           "torch": a.torch, "cuda_arch": a.cuda_arch,
           "imports": ["chatterbox.tts", "chatterbox.mtl_tts", "perth", "torch", "librosa", "numpy", "soundfile"],
           "forbid": ["ctranslate2", "faster-whisper"],
           "host_env": {"KMP_DUPLICATE_LIB_OK": "TRUE", "PYTORCH_NVML_BASED_CUDA_CHECK": "1",
                        "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"},
           "pin_violations": json.load(open(os.path.join(d, "pin-violations.json"), encoding="utf-8"))}
    os.makedirs(d, exist_ok=True)
    write_json(path, doc)
    print(file_sha(path))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="env_tools.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("manifest")
    m.add_argument("dir")
    m.add_argument("--sha256", action="store_true")
    m.set_defaults(fn=cmd_manifest)
    l = sub.add_parser("python-lock")
    l.add_argument("lockfile")
    l.add_argument("action", choices=["check", "write"])
    for k in ("version", "dir", "uv-version", "sys-version", "manifest-sha256"):
        l.add_argument("--" + k, required=True)
    l.set_defaults(fn=cmd_python_lock)
    lw = sub.add_parser("lock-write")
    lw.add_argument("env")
    for k in ("repo", "python", "uv-version"):
        lw.add_argument("--" + k, required=True)
    lw.set_defaults(fn=cmd_lock_write)
    st = sub.add_parser("stamp")
    st.add_argument("env")
    for k in ("repo", "app-home", "setup-rev"):
        st.add_argument("--" + k, required=True)
    st.add_argument("--dirty", default="0")
    st.set_defaults(fn=cmd_stamp)
    ck = sub.add_parser("check")
    ck.add_argument("env")
    for k in ("repo", "app-home"):
        ck.add_argument("--" + k, required=True)
    ck.add_argument("--mode", default="standard", choices=["quick", "standard"])
    ck.add_argument("--update-stamp", action="store_true")
    ck.set_defaults(fn=cmd_check)
    cs = sub.add_parser("clone-source")
    cs.add_argument("source")
    cs.add_argument("--python", required=True)
    cs.set_defaults(fn=cmd_clone_source)
    cv = sub.add_parser("clone-verify")
    cv.add_argument("dir")
    cv.set_defaults(fn=cmd_clone_verify)
    ca = sub.add_parser("clone-artifacts")
    ca.add_argument("dir")
    ca.add_argument("--out", required=True)
    ca.add_argument("--compare")
    ca.add_argument("--python", default="3.12")
    ca.add_argument("--python-full")
    ca.set_defaults(fn=cmd_clone_artifacts)
    cp = sub.add_parser("clone-pathscan")
    cp.add_argument("dir")
    cp.add_argument("--source", nargs="+", required=True)
    cp.set_defaults(fn=cmd_clone_pathscan)
    cl = sub.add_parser("clone-lock")
    cl.add_argument("env")
    for k in ("repo", "python", "source", "source-python", "cloned-at"):
        cl.add_argument("--" + k, required=True)
    cl.add_argument("--source-uv")
    cl.add_argument("--source-linked", type=int, default=0)
    cl.add_argument("--app-home")
    cl.add_argument("--torch")
    cl.add_argument("--cuda-arch")
    cl.set_defaults(fn=cmd_clone_lock)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
