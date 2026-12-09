"""Download and verify VoxPop's model weights. Runs inside WSL and never touches the GPU.

setup/models.lock.json lists every model as a Hugging Face repo pinned to an exact commit, with
optional include/exclude patterns and optional local caches to copy from first.

For each model:
1. Ask Hugging Face which files the pinned commit has: sizes, and SHA-256 for large files.
2. Copy any of those files that another local cache already holds, rather than downloading them.
3. Download whatever is still missing into VoxPop's own cache. Partial downloads resume.
4. Verify every file: its size, then SHA-256 (large files) or the git blob hash (small files).
5. Point refs/main at the pinned commit, so offline loads resolve to it.

Results go to <VOXPOP_HOME>/models/MANIFEST.json and a log in <VOXPOP_HOME>/logs/.
Safe to re-run at any time: verified files are skipped and only problems are redone.
Run it through setup/download-models.sh, which builds the small tools environment first.
"""
from __future__ import annotations

import argparse
import fcntl
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HOME = Path(os.environ.get("VOXPOP_HOME") or Path.home() / ".local/share/voxpop")
MODELS = HOME / "models"
HUB = MODELS / "hf" / "hub"
LOGS = HOME / "logs"
TREE_API = "https://huggingface.co/api/models/{repo}/tree/{rev}?recursive=true"
USER_AGENT = "voxpop-setup/0.1"
CHUNK = 8 * 1024 * 1024
RETRIES = 5
DISK_MARGIN = 10 * 1024**3
PART_SUFFIX = ".voxpop-part"

# VoxPop keeps its own cache; never write into another app's. Downloads need to be online.
os.environ["HF_HUB_CACHE"] = str(HUB)
os.environ["HF_XET_CACHE"] = str(MODELS / "hf" / "xet")
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ.pop("HF_HUB_OFFLINE", None)
os.environ.pop("TRANSFORMERS_OFFLINE", None)

LOG_FILE = LOGS / f"model-download-{datetime.now():%Y%m%d-%H%M%S}.log"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(message: str) -> None:
    line = f"{datetime.now():%H:%M:%S}  {message}"
    print(line, flush=True)
    with LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def gb(n: int) -> str:
    return f"{n / 1e9:.2f} GB"


def http_json_pages(url: str) -> list:
    """GET a JSON list from the Hugging Face API, following Link-header pagination."""
    items: list = []
    while url:
        for attempt in range(1, RETRIES + 1):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=60) as resp:
                    page = json.load(resp)
                    link = resp.headers.get("Link", "") or ""
                break
            except urllib.error.HTTPError as exc:
                if exc.code != 429 and exc.code < 500:
                    raise RuntimeError(f"Hugging Face refused {url}: HTTP {exc.code}") from exc
                error: Exception = exc
            except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as exc:
                error = exc
            if attempt == RETRIES:
                raise RuntimeError(f"could not read {url}: {error}")
            wait = 15 * 2 ** (attempt - 1)
            log(f"  metadata request failed ({error}); retrying in {wait}s")
            time.sleep(wait)
        items.extend(page if isinstance(page, list) else [page])
        match = re.search(r'<([^>]+)>;\s*rel="next"', link)
        url = match.group(1) if match else ""
    return items


def repo_dir(repo: str) -> Path:
    return HUB / ("models--" + repo.replace("/", "--"))


def pointer(model: dict, f: dict) -> Path:
    return repo_dir(model["repo"]) / "snapshots" / model["revision"] / f["path"]


def expected_files(model: dict) -> list[dict]:
    """The files of the pinned commit that this model needs, with sizes and hashes."""
    tree = http_json_pages(TREE_API.format(repo=model["repo"], rev=model["revision"]))
    include = model.get("include") or []
    exclude = model.get("exclude") or []
    files = []
    for item in tree:
        if item.get("type") != "file":
            continue
        path = item["path"]
        if include and not any(fnmatch.fnmatchcase(path, pat) for pat in include):
            continue
        if any(fnmatch.fnmatchcase(path, pat) for pat in exclude):
            continue
        lfs = item.get("lfs") or {}
        files.append({
            "path": path,
            "size": int(lfs.get("size") or item.get("size") or 0),
            "sha256": lfs.get("oid"),
            "oid": item.get("oid"),
        })
    for pat in include:
        if not any(fnmatch.fnmatchcase(f["path"], pat) for f in files):
            raise RuntimeError(f"include pattern {pat!r} matches no file at {model['revision'][:12]}")
    if not files:
        raise RuntimeError("no files selected; check include/exclude")
    return files


def windows_profile() -> Path | None:
    try:
        out = subprocess.run(["cmd.exe", "/c", "echo %USERPROFILE%"], capture_output=True,
                             text=True, timeout=30, cwd="/mnt/c")
        win = out.stdout.strip()
        if not win or "%" in win:
            return None
        res = subprocess.run(["wslpath", "-u", win], capture_output=True, text=True, timeout=30)
        return Path(res.stdout.strip()) if res.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def resolve_source(spec: str) -> Path | None:
    if spec.startswith("%USERPROFILE%"):
        profile = windows_profile()
        return None if profile is None else profile / spec[len("%USERPROFILE%"):].lstrip("/\\")
    return Path(os.path.expanduser(spec))


def copy_local(model: dict, files: list[dict]) -> int:
    """Copy files another local cache already holds. Returns the bytes copied."""
    copied = 0
    for spec in model.get("copy_from", []):
        source = resolve_source(spec)
        if source is None:
            log(f"  can't resolve {spec}; skipping it")
            continue
        snap = source / ("models--" + model["repo"].replace("/", "--")) / "snapshots" / model["revision"]
        if not snap.is_dir():
            log(f"  {source} has no copy of {model['revision'][:12]}")
            continue
        for f in files:
            dst = pointer(model, f)
            if dst.exists():
                continue
            src = snap / f["path"]
            try:
                size = src.stat().st_size
            except OSError:
                continue
            if size != f["size"]:
                log(f"  not copying {f['path']} from {source}: {size} bytes, expected {f['size']}")
                continue
            log(f"  copying {f['path']} ({gb(size)}) from {source}")
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_name(dst.name + PART_SUFFIX)
            shutil.copyfile(src, tmp)
            os.replace(tmp, dst)
            copied += size
    return copied


def glob_escape(path: str) -> str:
    return re.sub(r"([*?\[])", r"[\1]", path)


def download_missing(model: dict, files: list[dict]) -> int:
    """Download every file not yet present. Returns the bytes requested."""
    missing = [f for f in files if not pointer(model, f).exists()]
    if not missing:
        return 0
    need = sum(f["size"] for f in missing)
    HUB.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(HUB).free
    if free < need + DISK_MARGIN:
        raise RuntimeError(f"not enough disk: need {gb(need)} plus {gb(DISK_MARGIN)} spare, "
                           f"{gb(free)} free")
    from huggingface_hub import snapshot_download  # after the HF_* settings above

    log(f"  downloading {len(missing)} file(s), {gb(need)}")
    patterns = [glob_escape(f["path"]) for f in missing]
    start = time.monotonic()
    for attempt in range(1, RETRIES + 1):
        try:
            snapshot_download(repo_id=model["repo"], revision=model["revision"],
                              cache_dir=str(HUB), allow_patterns=patterns, max_workers=8)
            break
        except KeyboardInterrupt:
            raise
        except Exception as exc:  # noqa: BLE001 - network errors come in many types; retry them all
            if attempt == RETRIES:
                raise
            wait = 30 * 2 ** (attempt - 1)
            log(f"  attempt {attempt} failed: {type(exc).__name__}: {exc}; retrying in {wait}s")
            time.sleep(wait)
    secs = max(time.monotonic() - start, 1.0)
    log(f"  fetched {gb(need)} in {secs / 60:.1f} min ({need / 1e6 / secs:.0f} MB/s)")
    return need


def file_hash(path: Path, algo: str, git_size: int | None = None) -> str:
    h = hashlib.new(algo)
    if git_size is not None:
        h.update(b"blob %d\0" % git_size)
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK):
            h.update(chunk)
    return h.hexdigest()


def verify(model: dict, files: list[dict], manifest: dict) -> list[tuple[dict, str]]:
    """Check every file's size and hash. Returns the failures."""
    bad = []
    for f in files:
        p = pointer(model, f)
        key = f"{model['repo']}@{model['revision']}:{f['path']}"
        try:
            st = p.stat()
        except FileNotFoundError:
            bad.append((f, "missing"))
            continue
        if st.st_size != f["size"]:
            bad.append((f, f"{st.st_size} bytes, expected {f['size']}"))
            continue
        known = manifest["files"].get(key)
        if known and known.get("size") == st.st_size and known.get("mtime_ns") == st.st_mtime_ns:
            continue
        if f["sha256"]:
            got, want = file_hash(p, "sha256"), f["sha256"]
        else:
            got, want = file_hash(p, "sha1", git_size=st.st_size), f["oid"]
        if got != want:
            bad.append((f, f"hash {got[:12]}, expected {want[:12]}"))
            continue
        manifest["files"][key] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns,
                                  "hash": got, "verified": utc_now()}
    return bad


def discard(model: dict, f: dict, manifest: dict) -> None:
    """Remove a bad file (and its blob) so the next pass fetches it again."""
    p = pointer(model, f)
    manifest["files"].pop(f"{model['repo']}@{model['revision']}:{f['path']}", None)
    try:
        if p.is_symlink():
            target = p.resolve()
            p.unlink()
            if target.exists():
                target.unlink()
        elif p.exists():
            p.unlink()
    except OSError as exc:
        log(f"  could not remove {p}: {exc}")


def set_main_ref(model: dict) -> None:
    ref = repo_dir(model["repo"]) / "refs" / "main"
    ref.parent.mkdir(parents=True, exist_ok=True)
    if not ref.exists() or ref.read_text().strip() != model["revision"]:
        ref.write_text(model["revision"])


def load_manifest() -> dict:
    path = MODELS / "MANIFEST.json"
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            data.setdefault("models", {})
            data.setdefault("files", {})
            return data
        except (OSError, json.JSONDecodeError):
            log("  MANIFEST.json unreadable; every file will be re-verified")
    return {"models": {}, "files": {}}


def save_manifest(manifest: dict) -> None:
    manifest["updated"] = utc_now()
    tmp = MODELS / ("MANIFEST.json" + PART_SUFFIX)
    tmp.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, MODELS / "MANIFEST.json")


def check_only(models: list[dict]) -> int:
    """Report what a real run would copy and download, without changing anything."""
    total_copy = total_dl = 0
    for model in models:
        files = expected_files(model)
        present = [f for f in files if pointer(model, f).exists()]
        sources = [s for s in (resolve_source(x) for x in model.get("copy_from", [])) if s]
        copyable = []
        for f in files:
            if f in present:
                continue
            for src in sources:
                cand = (src / ("models--" + model["repo"].replace("/", "--")) / "snapshots"
                        / model["revision"] / f["path"])
                try:
                    if cand.stat().st_size == f["size"]:
                        copyable.append(f)
                        break
                except OSError:
                    pass
        fetch = [f for f in files if f not in present and f not in copyable]
        c_bytes = sum(f["size"] for f in copyable)
        d_bytes = sum(f["size"] for f in fetch)
        total_copy += c_bytes
        total_dl += d_bytes
        log(f"{model['name']:<30} {len(files):>3} files {gb(sum(f['size'] for f in files)):>9}  "
            f"present {len(present):>3}  copy {gb(c_bytes):>9}  download {gb(d_bytes):>9}")
    free = shutil.disk_usage(HOME).free
    log(f"Total: copy {gb(total_copy)}, download {gb(total_dl)}; {gb(free)} free in {HOME}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lock", type=Path, required=True, help="setup/models.lock.json")
    ap.add_argument("--only", help="comma-separated model names to process")
    ap.add_argument("--check", action="store_true",
                    help="report what would be copied and downloaded, then stop")
    args = ap.parse_args()

    for d in (MODELS, HUB, LOGS):
        d.mkdir(parents=True, exist_ok=True)
    lock = json.loads(args.lock.read_text(encoding="utf-8"))
    models = lock["models"]
    if args.only:
        wanted = {n.strip() for n in args.only.split(",") if n.strip()}
        unknown = wanted - {m["name"] for m in models}
        if unknown:
            print(f"Unknown model name(s): {', '.join(sorted(unknown))}", file=sys.stderr)
            return 2
        models = [m for m in models if m["name"] in wanted]

    log(f"VoxPop model download. Cache: {HUB}")
    log(f"Log: {LOG_FILE}")
    if args.check:
        return check_only(models)

    lock_fh = (MODELS / ".download.lock").open("w")
    try:
        fcntl.flock(lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log("Another VoxPop model download is already running; leaving it to finish.")
        return 3
    for leftover in HUB.rglob("*" + PART_SUFFIX):
        leftover.unlink(missing_ok=True)

    import huggingface_hub
    log(f"huggingface_hub {huggingface_hub.__version__}")
    manifest = load_manifest()
    results = []
    for model in models:
        name = model["name"]
        log(f"== {name}: {model['repo']} @ {model['revision'][:12]}")
        record = {"repo": model["repo"], "revision": model["revision"], "status": "failed"}
        try:
            files = expected_files(model)
            total = sum(f["size"] for f in files)
            log(f"  {len(files)} file(s), {gb(total)}")
            copy_local(model, files)
            for _ in range(2):
                download_missing(model, files)
                bad = verify(model, files, manifest)
                if not bad:
                    break
                for f, why in bad:
                    log(f"  FAILED CHECK {f['path']}: {why}; fetching it again")
                    discard(model, f, manifest)
            if bad:
                raise RuntimeError(f"{len(bad)} file(s) still fail verification")
            set_main_ref(model)
            record.update(status="verified", files=len(files), bytes=total, verified=utc_now())
            log(f"  verified {len(files)} file(s), {gb(total)}")
        except KeyboardInterrupt:
            save_manifest(manifest)
            log("Interrupted. Run the script again to resume.")
            return 130
        except Exception as exc:  # noqa: BLE001 - report and carry on with the other models
            record["error"] = f"{type(exc).__name__}: {exc}"
            log(f"  ERROR: {record['error']}")
        manifest["models"][name] = record
        save_manifest(manifest)
        results.append((name, record))

    log("Summary:")
    for name, record in results:
        detail = gb(record["bytes"]) if record["status"] == "verified" else record.get("error", "")
        log(f"  {name:<30} {record['status']:<9} {detail}")
    return 0 if all(r["status"] == "verified" for _, r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
