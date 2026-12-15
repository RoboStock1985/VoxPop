#!/usr/bin/env bash
# VoxPop setup (SPEC 14.5). Run in WSL:  setup/setup-engine.sh python 3.12.13
# Commands: python <version>; <env> [lock|--check|--force|--full-check] for resolved and uv_project
# environments; <env> [--check|--force|--full-check] for clones.
# Never runs pip install, uv add or uv lock.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_HOME="${VOXPOP_HOME:-$HOME/.local/share/voxpop}"
MODELS="${VOXPOP_MODELS:-$APP_HOME/models}"
UV="$HOME/.local/bin/uv"
UV_PIN="0.11.21"
LOCK="$REPO_DIR/setup/python.lock.json"
TOOLS="$REPO_DIR/setup/env_tools.py"

say() { printf '[setup] %s\n' "$*"; }
die() { printf '[setup] ERROR: %s\n' "$*" >&2; exit 1; }

# SPEC 1.8.3 + 14.3 variables; $1 is the environment name (cache subdirectory).
export_vars() {
    local env="$1"
    export HF_HOME="$MODELS/hf" HF_HUB_CACHE="$MODELS/hf/hub" HF_XET_CACHE="$MODELS/hf/xet"
    export UV_CACHE_DIR="$APP_HOME/cache/uv" UV_PYTHON_INSTALL_DIR="$APP_HOME/python"
    export TORCH_HOME="$APP_HOME/cache/$env/torch" TRITON_CACHE_DIR="$APP_HOME/cache/$env/triton"
    export TORCHINDUCTOR_CACHE_DIR="$APP_HOME/cache/$env/inductor" NUMBA_CACHE_DIR="$APP_HOME/cache/$env/numba"
    export XDG_CACHE_HOME="$APP_HOME/cache/$env/xdg" CUDA_CACHE_PATH="$APP_HOME/cache/$env/nv"
    export UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=manual UV_PYTHON_PREFERENCE=only-managed
    export UV_NO_CONFIG=1 PYTHONNOUSERSITE=1
}

start_log() {
    mkdir -p "$APP_HOME/logs"
    local log="$APP_HOME/logs/setup-$1-$(date -u +%Y%m%d-%H%M%SZ).log"
    exec > >(tee -a "$log") 2>&1
    say "log: $log"
}

check_uv() {
    [[ -x "$UV" ]] || die "uv not found at $UV"
    local v; v="$("$UV" --version | awk '{print $2}')"
    [[ "$v" == "$UV_PIN" ]] || die "uv is $v but setup pins $UV_PIN. To change the pin, edit UV_PIN in setup/setup-engine.sh and uv_version in setup/python.lock.json, then reinstall the interpreters."
}

cmd_python() {
    local ver="${1:-}"
    [[ "$ver" =~ ^3\.[0-9]+\.[0-9]+$ ]] || die "usage: setup-engine.sh python <x.y.z>, e.g. 3.12.13"
    local dirname="cpython-$ver-linux-x86_64-gnu"
    local pydir="$APP_HOME/python/$dirname"
    local py="$pydir/bin/python${ver%.*}"
    export_vars tools
    start_log "python-$ver"
    check_uv
    mkdir -p "$APP_HOME/python" "$APP_HOME/cache/uv"

    local before after
    before="$(ls -la --time-style=full-iso "$HOME/.local/bin" 2>/dev/null | sed 1d || true)"
    if [[ -x "$py" ]]; then
        say "CPython $ver already installed at $pydir; verifying"
    else
        say "installing CPython $ver into $APP_HOME/python"
        "$UV" python install "$ver" --no-bin
    fi
    after="$(ls -la --time-style=full-iso "$HOME/.local/bin" 2>/dev/null | sed 1d || true)"
    [[ "$before" == "$after" ]] || die "~/.local/bin changed during the install"
    [[ -x "$py" ]] || die "interpreter missing after install: $py"

    local sysv sha
    sysv="$("$py" -I -c 'import sys; print(sys.version)')"
    sha="$("$py" -I "$TOOLS" manifest "$pydir" --sha256)"
    local args=("$LOCK" check --version "$ver" --dir "$dirname" --uv-version "$UV_PIN"
                --sys-version "$sysv" --manifest-sha256 "$sha")
    local r; r="$("$py" -I "$TOOLS" python-lock "${args[@]}")" || die "interpreter does not match setup/python.lock.json"
    if [[ "$r" == "new" ]]; then
        args[1]=write
        "$py" -I "$TOOLS" python-lock "${args[@]}" >/dev/null
        say "recorded $ver in setup/python.lock.json"
    else
        say "matches setup/python.lock.json"
    fi
    say "OK: $sysv"
}

# ---- resolved environments (SPEC 14.4, 14.5) ----
# json_get <file> <key>: read a top-level key of a JSON file with the system python3.
json_get() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$1" "$2"; }

interp_for() {  # exact interpreter for a version, verified against setup/python.lock.json by `python`
    local ver="$1"
    local py="$APP_HOME/python/cpython-$ver-linux-x86_64-gnu/bin/python${ver%.*}"
    [[ -x "$py" ]] || die "interpreter $ver is missing. In WSL run: setup/setup-engine.sh python $ver"
    printf '%s' "$py"
}

env_paths() {  # sets ENVDIR, LOCKJSON, VER, PY
    ENVDIR="$REPO_DIR/setup/envs/$1"
    LOCKJSON="$ENVDIR/env.lock.json"
    # a resolved environment starts from requirements.in; a uv_project from its hand-pinned env.lock.json
    [[ -f "$ENVDIR/requirements.in" || -f "$LOCKJSON" ]] || die "no such environment '$1' (setup/envs/$1/ has no requirements.in or env.lock.json)"
    VER="$(json_get "$LOCKJSON" python 2>/dev/null || echo 3.12.13)"
    PY="$(interp_for "$VER")"
}

env_kind() {  # the kind env.lock.json records; resolved when there is no lock yet
    json_get "$LOCKJSON" kind 2>/dev/null || echo resolved
}

env_kind_resolved() {
    local k; k="$(env_kind)"
    [[ "$k" == resolved ]] || die "environment kind '$k' is not built by this script yet"
}

index_args() {  # sets IDX: --index-strategy and the index flags from env.lock.json (SPEC 14.4); default PyPI, first-index
    IDX=(--index-strategy first-index --index-url https://pypi.org/simple)
    [[ -f "${LOCKJSON:-}" ]] || return 0
    local line
    line="$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); ix=d.get("indexes") or ["https://pypi.org/simple"]; print(d.get("index_strategy") or "first-index", ix[0], *ix[1:])' "$LOCKJSON")" || die "cannot read indexes from $LOCKJSON"
    # shellcheck disable=SC2206
    local f=($line)
    IDX=(--index-strategy "${f[0]}" --index-url "${f[1]}")
    local u; for u in "${f[@]:2}"; do IDX+=(--extra-index-url "$u"); done
}

# ---- sources and pin violations (SPEC 14.4; 14.5 steps 1 and 5) ----
# env.lock.json `sources`: [{name, repo, commit, path, install}]. A source is fetched by its 40-hex
# commit only (a branch, tag or short id is refused), into <env>/src/<name> (`path` must be
# envs/<env>/src/<name>, relative to <app home>). An `install: no_deps` source is installed from its
# checkout with --no-deps --no-build-isolation --no-index: nothing is resolved or fetched, and its
# build requirements come from the lock. An environment with overrides.txt or sources records its
# unmet requirements in pin-violations.json and env.lock.json `pin_violations`; a build that finds a
# different list fails.
sources_list() {  # one line per source: "name repo commit path install"
    python3 - "$LOCKJSON" <<'PYEOF'
import json, sys
for s in json.load(open(sys.argv[1])).get("sources") or []:
    vals = [str(s.get(k) or "") for k in ("name", "repo", "commit", "path", "install")]
    if not all(vals) or any(c.isspace() for v in vals for c in v):
        sys.exit("a source in %s has an empty field or a space: %r" % (sys.argv[1], s))
    print(" ".join(vals))
PYEOF
}

fetch_source() {  # fetch_source <repo> <commit> <dir>: git init, fetch --depth 1 <commit>, detach, verify
    local repo="$1" commit="$2" dir="$3" head
    [[ "$commit" =~ ^[0-9a-f]{40}$ ]] || die "source commit '$commit' is not a full 40-hex commit; a branch, tag or short id is refused"
    [[ "$repo" =~ ^https://[A-Za-z0-9./_-]+$ ]] || die "source repository '$repo' is not an https URL"
    rm -rf "$dir"; mkdir -p "$dir"
    local g=(git -C "$dir" -c core.hooksPath=/dev/null -c advice.detachedHead=false)
    "${g[@]}" init -q && "${g[@]}" remote add origin "$repo" && "${g[@]}" fetch -q --depth 1 origin "$commit" \
        && "${g[@]}" checkout -q --detach FETCH_HEAD || return 1
    head="$("${g[@]}" rev-parse HEAD)" || return 1
    [[ "$head" == "$commit" ]] || { say "fetched $head, not $commit"; return 1; }
}

stage_sources() {  # stage_sources <env> <staging dir>: build step 1, every source fetched and verified
    local env="$1" stage="$2" srcs name repo commit path install n
    srcs="$(sources_list)" || die "cannot read the sources in $LOCKJSON"
    [[ -n "$srcs" ]] || return 0
    n="$(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1])).get("reviewed") or []))' "$LOCKJSON")"
    [[ "$n" != 0 ]] || die "$env has sources but env.lock.json lists nothing in reviewed: read its install scripts and build hooks at the pinned commit first (PLAN §2 rule 8)"
    mkdir -p "$stage"
    while read -r name repo commit path install; do
        [[ "$path" == "envs/$env/src/$name" ]] || die "source $name: path '$path' must be envs/$env/src/$name"
        say "fetching source $name at $commit from $repo"
        fetch_source "$repo" "$commit" "$stage/$name" || die "source $name: cannot fetch $commit from $repo"
    done <<< "$srcs"
}

install_sources() {  # install_sources <env dir> <staging dir>: build step 5, into <env dir>/src/<name>
    local live="$1" stage="$2" srcs name repo commit path install
    srcs="$(sources_list)" || return 1
    [[ -n "$srcs" ]] || return 0
    mkdir -p "$live/src"
    while read -r name repo commit path install; do
        [[ "$install" == no_deps ]] || { say "source $name: install '$install' is not built for resolved environments"; return 1; }
        mv "$stage/$name" "$live/src/$name" || return 1
        say "installing source $name from its checkout (--no-deps --no-build-isolation --no-index)"
        "$UV" pip install --python "$live/bin/python" --no-deps --no-build-isolation --no-index "$live/src/$name" || return 1
        git -C "$live/src/$name" clean -fdxq || return 1   # the build's own files; the checkout stays as fetched
    done <<< "$srcs"
}

has_pins() {  # an environment whose pin violations are locked: overrides.txt or sources
    [[ -f "$ENVDIR/overrides.txt" ]] || [[ -n "$(sources_list)" ]]
}

pin_violations_of() {  # pin_violations_of <env dir>: its unmet requirements, as pin-violations.json holds them
    "$PY" -I - "$TOOLS" "$1/lib/python${VER%.*}/site-packages" "${VER%.*}" "$VER" <<'PYEOF'
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("env_tools", sys.argv[1])
tools = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tools)
_, viol = tools.clone_freeze_and_violations(sys.argv[2], sys.argv[3], sys.argv[4])
sys.stdout.write(json.dumps(viol, indent=2, sort_keys=True) + "\n")
PYEOF
}

locked_violations() {  # env.lock.json's pin_violations, in pin-violations.json's form
    python3 -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1])).get("pin_violations") or [], indent=2, sort_keys=True))' "$LOCKJSON"
}

lock_pin_violations() {  # record pin-violations.json in env.lock.json (pin_violations, files); prints its SHA-256
    "$PY" -I - "$LOCKJSON" "$ENVDIR/pin-violations.json" <<'PYEOF'
import hashlib, json, sys
lock, pins = sys.argv[1], sys.argv[2]
doc = json.load(open(lock, encoding="utf-8"))
doc["pin_violations"] = json.load(open(pins, encoding="utf-8"))
doc.setdefault("files", {})["pin-violations.json"] = hashlib.sha256(open(pins, "rb").read()).hexdigest()
with open(lock, "w", encoding="utf-8", newline="\n") as f:
    json.dump(doc, f, indent=2, sort_keys=True)
    f.write("\n")
print(hashlib.sha256(open(lock, "rb").read()).hexdigest())
PYEOF
}

probe_pin_violations() {  # probe_pin_violations <env>: install the new lock and sources in a scratch env; write pin-violations.json
    local env="$1" probe
    probe="$APP_HOME/tmp/lock-$env-$(od -An -N4 -tx1 /dev/urandom | tr -d ' \n')"
    say "installing the new lock in $probe to find its pin violations"
    mkdir -p "$APP_HOME/tmp"
    ( stage_sources "$env" "$probe.src"
      index_args
      "$UV" venv -q --python "$PY" "$probe" || exit 1
      "$UV" pip sync -q --python "$probe/bin/python" --require-hashes "${IDX[@]}" "$ENVDIR/requirements.lock.txt" || exit 1
      install_sources "$probe" "$probe.src" || exit 1
      pin_violations_of "$probe" > "$ENVDIR/pin-violations.json.part" || exit 1
    ) || { rm -rf "$probe" "$probe.src" "$ENVDIR/pin-violations.json.part"; die "the probe install failed; env.lock.json was not rewritten"; }
    mv "$ENVDIR/pin-violations.json.part" "$ENVDIR/pin-violations.json"
    rm -rf "$probe" "$probe.src"
    say "pin violations: $(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))))' "$ENVDIR/pin-violations.json") (setup/envs/$env/pin-violations.json)"
}

cmd_lock() {
    local env="$1"
    export_vars "$env"; start_log "$env-lock"; check_uv
    env_paths "$env"
    "$PY" -I "$TOOLS" python-lock "$LOCK" check --version "$VER" --dir "cpython-$VER-linux-x86_64-gnu"         --uv-version "$UV_PIN" --sys-version "$("$PY" -I -c 'import sys; print(sys.version)')"         --manifest-sha256 "$("$PY" -I "$TOOLS" manifest "$APP_HOME/python/cpython-$VER-linux-x86_64-gnu" --sha256)" >/dev/null         || die "interpreter does not match setup/python.lock.json"
    index_args
    local args=(pip compile "$ENVDIR/requirements.in" --python "$PY" --generate-hashes --no-header "${IDX[@]}")
    [[ -f "$ENVDIR/overrides.txt" ]] && args+=(--override "$ENVDIR/overrides.txt")
    say "compiling $env lock"
    "$UV" "${args[@]}" -o "$ENVDIR/requirements.lock.txt"
    if has_pins; then probe_pin_violations "$env"; fi
    local sha; sha="$("$PY" -I "$TOOLS" lock-write "$env" --repo "$REPO_DIR" --python "$VER" --uv-version "$UV_PIN")"
    if has_pins; then sha="$(lock_pin_violations)"; fi
    say "wrote setup/envs/$env/env.lock.json (env_lock_sha256 $sha)"
}

setup_rev() {
    git -c safe.directory='*' -C "$REPO_DIR" rev-parse HEAD 2>/dev/null || echo unknown
}
setup_dirty() {
    if [[ -n "$(git -c safe.directory='*' -C "$REPO_DIR" status --porcelain 2>/dev/null)" ]]; then echo 1; else echo 0; fi
}

run_check() {  # run_check <env> <mode> [--update-stamp]
    local env="$1" mode="$2"; shift 2
    local py="$APP_HOME/envs/$env/bin/python"
    if [[ "$mode" == quick || ! -x "$py" ]]; then
        "$PY" -I "$TOOLS" check "$env" --repo "$REPO_DIR" --app-home "$APP_HOME" --mode quick "$@"
        return
    fi
    # standard/full: the environment's own interpreter, voxpop_engine.envcheck, CWD engine (SPEC 14.7)
    (cd "$REPO_DIR/engine" && PYTHONNOUSERSITE=1 VOXPOP_HOME="$APP_HOME" "$py" -s -m voxpop_engine.envcheck \
        --env "$env" --mode "$mode" "$@")
}

cmd_build() {
    local env="$1" force="$2" full="${3:-0}"
    export_vars "$env"; start_log "$env"; check_uv
    env_paths "$env"; env_kind_resolved
    [[ -f "$ENVDIR/requirements.lock.txt" && -f "$LOCKJSON" ]] || die "no lock. Run: setup/setup-engine.sh $env lock"
    local live="$APP_HOME/envs/$env"
    if [[ $force -eq 0 && -x "$live/bin/python" ]]; then
        if run_check "$env" quick >/dev/null; then say "$env is up to date"; run_check "$env" standard >/dev/null && { [[ $full -eq 1 ]] && { run_check "$env" full --update-stamp >/dev/null || die "full check failed"; }; say "OK"; return 0; }; fi
        say "$env is missing, stale or failing its check; rebuilding"
    fi
    # step 1: interpreter, free space
    "$PY" -I "$TOOLS" python-lock "$LOCK" check --version "$VER" --dir "cpython-$VER-linux-x86_64-gnu"         --uv-version "$UV_PIN" --sys-version "$("$PY" -I -c 'import sys; print(sys.version)')"         --manifest-sha256 "$("$PY" -I "$TOOLS" manifest "$APP_HOME/python/cpython-$VER-linux-x86_64-gnu" --sha256)" >/dev/null         || die "interpreter does not match setup/python.lock.json"
    mkdir -p "$APP_HOME/envs" "$APP_HOME/cache/uv"
    local free_kb; free_kb="$(df -Pk "$APP_HOME" | awk 'NR==2{print $4}')"
    (( free_kb > 5*1024*1024 )) || die "less than 5 GB free on $APP_HOME"
    # step 1 (cont.): every source fetched by commit and verified, staged until the venv exists
    local stage="$APP_HOME/tmp/src-$env-$(od -An -N4 -tx1 /dev/urandom | tr -d ' \n')"
    mkdir -p "$APP_HOME/tmp"
    ( stage_sources "$env" "$stage" ) || { rm -rf "$stage"; die "the sources could not be fetched; nothing was changed"; }
    # step 2: move aside
    local old=""
    if [[ -e "$live" ]]; then
        old="$APP_HOME/envs/$env.old-$(date -u +%Y%m%d-%H%M%SZ)"
        mv "$live" "$old"; say "moved the old environment to $old"
    fi
    rollback() {
        say "build failed: $1"
        rm -rf "$live" "$stage"
        [[ -n "$old" ]] && mv "$old" "$live" && say "restored the old environment"
        exit 1
    }
    # steps 3-4
    index_args
    "$UV" venv --python "$PY" "$live" || rollback "uv venv"
    # uv rewrites the interpreter to its minor-version link (cpython-3.12-...); pin it to the exact directory.
    local pydir; pydir="$(dirname "$PY")"
    sed -i "s|^home = .*|home = $pydir|" "$live/pyvenv.cfg"
    ln -sf "$PY" "$live/bin/python3.12" 2>/dev/null || true
    ln -sf "python${VER%.*}" "$live/bin/python"; ln -sf "python${VER%.*}" "$live/bin/python3"
    "$UV" pip sync --python "$live/bin/python" --require-hashes "${IDX[@]}" "$ENVDIR/requirements.lock.txt" || rollback "uv pip sync"
    # step 5: `no_deps` sources from their checkouts; then the pin violations must be the locked ones
    install_sources "$live" "$stage" || rollback "installing the sources"
    rm -rf "$stage"
    if has_pins; then
        local pins_got pins_want
        pins_got="$(pin_violations_of "$live")" || rollback "reading the pin violations"
        pins_want="$(locked_violations)" || rollback "reading env.lock.json's pin_violations"
        [[ "$pins_got" == "$pins_want" ]] || rollback "the pin violations differ from env.lock.json's pin_violations (run: setup/setup-engine.sh $env lock). Found: $pins_got"
        say "pin violations match env.lock.json"
    fi
    # step 6: stamp
    "$PY" -I "$TOOLS" stamp "$env" --repo "$REPO_DIR" --app-home "$APP_HOME"         --setup-rev "$(setup_rev)" --dirty "$(setup_dirty)" || rollback "stamp"
    # step 7: standard check
    run_check "$env" standard --update-stamp || rollback "standard check failed"
    if [[ $full -eq 1 ]]; then run_check "$env" full --update-stamp >/dev/null || rollback "full check failed"; fi
    [[ -z "$old" ]] || { rm -rf "$old"; say "deleted $old"; }
    say "OK: $env built at $live"
}

# ---- uv projects (SPEC 14.1, 14.4, 14.5 step 4; decided in w2-env-zonos3) ----
# An upstream uv workspace installed from its own uv.lock at a pinned commit: `uv sync --locked`, run in
# the checkout. env.lock.json holds:
#   sources   the project first (path envs/<env>/src/<name>, install: project), then the submodules it
#             needs, each fetched by its own 40-hex commit into the project's checkout (path
#             envs/<env>/src/<project>/<submodule path>). A submodule's commit must equal the gitlink the
#             project's pinned tree records there. install: project = installed by the sync (a workspace
#             path dependency); build_only = fetched for a build, never installed.
#   uv_sync   the sync's selection: upstream's documented extras and groups (e.g. --all-packages).
#   sync_set  {name: version} of every distribution that sync installs on this machine, written by
#             `lock` from uv's own dry run into an empty environment; the standard check compares it.
#   files     the SHA-256 of setup/envs/<env>/uv.lock, the reviewed copy of upstream's lock. A build
#             refuses a checkout whose uv.lock differs from it by a byte.
UVP_FREE_GB=35          # SPEC 14.1 rule 6: zonos3 up to 15 GB with its compile caches, plus 20 GB

rand8() { od -An -N4 -tx1 /dev/urandom | tr -d ' \n'; }

check_interp() {  # build step 1: the exact interpreter matches setup/python.lock.json
    "$PY" -I "$TOOLS" python-lock "$LOCK" check --version "$VER" --dir "cpython-$VER-linux-x86_64-gnu" \
        --uv-version "$UV_PIN" --sys-version "$("$PY" -I -c 'import sys; print(sys.version)')" \
        --manifest-sha256 "$("$PY" -I "$TOOLS" manifest "$APP_HOME/python/cpython-$VER-linux-x86_64-gnu" --sha256)" \
        >/dev/null || die "interpreter does not match setup/python.lock.json"
}

pin_venv_home() {  # uv writes its minor-version link (cpython-3.12-...) as home; pin the exact interpreter
    local live="$1" pydir; pydir="$(dirname "$PY")"
    sed -i "s|^home = .*|home = $pydir|" "$live/pyvenv.cfg"
    ln -sf "$PY" "$live/bin/python${VER%.*}"
    ln -sf "python${VER%.*}" "$live/bin/python"; ln -sf "python${VER%.*}" "$live/bin/python3"
}

uv_sources() {  # uv_sources <env>: one line per source, the project first: "name repo commit subpath install"
    python3 - "$LOCKJSON" "$1" <<'PYEOF'
import json, re, sys
lock, env = sys.argv[1], sys.argv[2]
srcs = json.load(open(lock, encoding="utf-8")).get("sources") or []
def bad(msg):
    sys.exit("%s: %s" % (lock, msg))
fields = ("name", "repo", "commit", "path", "install")
for s in srcs:
    vals = [str(s.get(k) or "") for k in fields]
    if not all(vals) or any(c.isspace() for v in vals for c in v):
        bad("a source has an empty field or a space: %r" % (s,))
top = [s for s in srcs if s["path"] == "envs/%s/src/%s" % (env, s["name"])]
if len(top) != 1 or top[0]["install"] != "project":
    bad("a uv_project needs exactly one source at envs/%s/src/<name> with install 'project'" % env)
project = top[0]
print(" ".join([project["name"], project["repo"], project["commit"], ".", "project"]))
base = "envs/%s/src/%s/" % (env, project["name"])
for s in srcs:
    if s is project:
        continue
    sub = s["path"][len(base):] if s["path"].startswith(base) else ""
    parts = sub.split("/")
    if not sub or any(p in ("", ".", "..") or not re.fullmatch(r"[A-Za-z0-9._-]+", p) for p in parts):
        bad("source %s: path %r must be inside the project's checkout, %s<submodule path>" % (s["name"], s["path"], base))
    if parts[-1] != s["name"]:
        bad("source %s: its name must be the last part of its path %r" % (s["name"], s["path"]))
    if s["install"] not in ("project", "build_only"):
        bad("source %s: install %r is not 'project' or 'build_only'" % (s["name"], s["install"]))
    print(" ".join([s["name"], s["repo"], s["commit"], sub, s["install"]]))
PYEOF
}

uv_sync_args() {  # sets SYNC_ARGS from env.lock.json `uv_sync`: flags and plain values only
    local line
    SYNC_ARGS=()
    while IFS= read -r line; do
        [[ -n "$line" ]] || continue
        [[ "$line" =~ ^(--[a-z][a-z-]*|[A-Za-z0-9][A-Za-z0-9._-]*)$ ]] || die "uv_sync argument '$line' in $LOCKJSON is not a plain flag or value"
        case "$line" in --frozen|--no-locked|--upgrade|--upgrade-package|--refresh|--active|--inexact|--dry-run|--python|--project|--directory)
            die "uv_sync argument '$line' in $LOCKJSON is refused: the build fixes the lock, the interpreter and the environment" ;;
        esac
        SYNC_ARGS+=("$line")
    done < <(python3 -c 'import json,sys; [print(a) for a in json.load(open(sys.argv[1])).get("uv_sync") or []]' "$LOCKJSON")
}

stage_uv_project() {  # stage_uv_project <env> <staging dir>: build step 1, the project and its submodules fetched and verified
    local env="$1" stage="$2" lines n name repo commit sub install pname="" gl
    lines="$(uv_sources "$env")" || die "cannot read the sources in $LOCKJSON"
    n="$(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1])).get("reviewed") or []))' "$LOCKJSON")"
    [[ "$n" != 0 ]] || die "$env has sources but env.lock.json lists nothing in reviewed: read its install scripts, build hooks and serve scripts at the pinned commit first (PLAN §2 rule 8)"
    mkdir -p "$stage"
    while read -r name repo commit sub install; do
        if [[ "$sub" == . ]]; then
            pname="$name"
            say "fetching $name at $commit from $repo"
            fetch_source "$repo" "$commit" "$stage/$name" || die "source $name: cannot fetch $commit from $repo"
            continue
        fi
        gl="$(git -C "$stage/$pname" ls-tree HEAD -- "$sub" | awk '$2 == "commit" {print $3}')"
        [[ "$gl" == "$commit" ]] || die "source $name: $pname's pinned tree records ${gl:-no submodule} at $sub, not $commit"
        say "fetching submodule $sub ($install) at $commit from $repo"
        fetch_source "$repo" "$commit" "$stage/$pname/$sub" || die "source $name: cannot fetch $commit from $repo"
    done <<< "$lines"
}

uvp_project_name() { uv_sources "$1" | head -n 1 | cut -d' ' -f1; }

uvp_lock_write() {  # uvp_lock_write <plan.json> <uv.lock>: sync_set, files, python and uv_version into env.lock.json; prints its SHA-256
    "$PY" -I - "$LOCKJSON" "$1" "$2" "$VER" "$UV_PIN" <<'PYEOF'
import hashlib, json, re, sys, tomllib
lock, plan_path, uvlock, ver, uv_pin = sys.argv[1:6]
plan = json.load(open(plan_path, encoding="utf-8"))
if plan.get("dry_run") is not True or (plan.get("lock") or {}).get("action") != "check":
    sys.exit("the dry run did not check the lock unchanged: %r" % ({k: plan.get(k) for k in ("dry_run", "lock")},))
norm = lambda n: re.sub(r"[-_.]+", "-", n).lower()
locked = {}
for p in tomllib.load(open(uvlock, "rb"))["package"]:
    locked.setdefault(norm(p["name"]), []).append(str(p.get("version") or ""))
sync_set = {}
for c in (plan.get("sync") or {}).get("changes") or []:
    if c.get("action") != "installed":
        sys.exit("the dry run into an empty environment planned %r for %s" % (c.get("action"), c.get("name")))
    name = norm(c["name"])
    version = c.get("version")
    if not version:  # a workspace member or path dependency: uv.lock holds its version
        versions = [v for v in locked.get(name, []) if v]
        if len(versions) != 1:
            sys.exit("no single locked version for %s in uv.lock: %r" % (name, versions))
        version = versions[0]
    sync_set[name] = version
if not sync_set:
    sys.exit("the dry run installs nothing")
doc = json.load(open(lock, encoding="utf-8"))
doc["sync_set"] = dict(sorted(sync_set.items()))
doc["files"] = {"uv.lock": hashlib.sha256(open(uvlock, "rb").read()).hexdigest()}
doc["python"], doc["uv_version"] = ver, uv_pin
with open(lock, "w", encoding="utf-8", newline="\n") as f:
    json.dump(doc, f, indent=2, sort_keys=True)
    f.write("\n")
print(hashlib.sha256(open(lock, "rb").read()).hexdigest())
PYEOF
}

cmd_lock_uv() {  # uv_project `lock`: upstream's uv.lock at the pinned commit, copied for review, and what it installs here
    local env="$1" stage pname sha n
    export_vars "$env"; start_log "$env-lock"; check_uv
    env_paths "$env"; check_interp; uv_sync_args
    stage="$APP_HOME/tmp/lock-$env-$(rand8)"
    mkdir -p "$APP_HOME/tmp"
    ( stage_uv_project "$env" "$stage" ) || { rm -rf "$stage"; die "the sources could not be fetched; nothing was changed"; }
    pname="$(uvp_project_name "$env")"
    [[ -f "$stage/$pname/uv.lock" ]] || { rm -rf "$stage"; die "$pname has no uv.lock at its pinned commit"; }
    say "dry run of the locked sync (${SYNC_ARGS[*]}) into an empty environment, to record what it installs here"
    ( "$UV" venv -q --python "$PY" "$stage/venv" || exit 1
      cd "$stage/$pname" || exit 1
      UV_PROJECT_ENVIRONMENT="$stage/venv" "$UV" sync --locked --dry-run --output-format json --python "$PY" \
          "${SYNC_ARGS[@]}" > "$stage/plan.json" ) || { rm -rf "$stage"; die "the dry run of the locked sync failed; nothing was changed"; }
    cp "$stage/$pname/uv.lock" "$ENVDIR/uv.lock.part" && mv "$ENVDIR/uv.lock.part" "$ENVDIR/uv.lock"
    sha="$(uvp_lock_write "$stage/plan.json" "$ENVDIR/uv.lock")" || { rm -rf "$stage"; die "env.lock.json could not be written"; }
    n="$(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["sync_set"]))' "$LOCKJSON")"
    rm -rf "$stage"
    say "wrote setup/envs/$env/uv.lock ($pname's, at its pinned commit) and env.lock.json: $n distributions (env_lock_sha256 $sha)"
}

cmd_build_uv() {  # uv_project build, SPEC 14.5 steps 1-7
    local env="$1" force="$2" full="${3:-0}"
    export_vars "$env"; start_log "$env"; check_uv
    env_paths "$env"
    local n; n="$(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1])).get("sync_set") or {}))' "$LOCKJSON")"
    [[ -f "$ENVDIR/uv.lock" && "$n" != 0 ]] || die "no lock. Run: setup/setup-engine.sh $env lock"
    local live="$APP_HOME/envs/$env"
    if [[ $force -eq 0 && -x "$live/bin/python" ]]; then
        if run_check "$env" quick >/dev/null; then say "$env is up to date"; run_check "$env" standard >/dev/null && { [[ $full -eq 1 ]] && { run_check "$env" full --update-stamp >/dev/null || die "full check failed"; }; say "OK"; return 0; }; fi
        say "$env is missing, stale or failing its check; rebuilding"
    fi
    # step 1: interpreter, free space, every source fetched by commit and verified
    check_interp; uv_sync_args
    mkdir -p "$APP_HOME/envs" "$APP_HOME/cache/uv" "$APP_HOME/tmp"
    local free_kb; free_kb="$(df -Pk "$APP_HOME" | awk 'NR==2{print $4}')"
    (( free_kb > UVP_FREE_GB*1024*1024 )) || die "less than $UVP_FREE_GB GB free on $APP_HOME (SPEC 14.1 rule 6)"
    local stage pname
    stage="$APP_HOME/tmp/src-$env-$(rand8)"
    ( stage_uv_project "$env" "$stage" ) || { rm -rf "$stage"; die "the sources could not be fetched; nothing was changed"; }
    pname="$(uvp_project_name "$env")"
    cmp -s "$stage/$pname/uv.lock" "$ENVDIR/uv.lock" || { rm -rf "$stage"; die "$pname's uv.lock at the pinned commit differs from setup/envs/$env/uv.lock. Run: setup/setup-engine.sh $env lock, and review the change"; }
    # step 2: move aside
    local old=""
    if [[ -e "$live" ]]; then
        old="$APP_HOME/envs/$env.old-$(date -u +%Y%m%d-%H%M%SZ)"
        mv "$live" "$old"; say "moved the old environment to $old"
    fi
    rollback() {
        say "build failed: $1"
        rm -rf "$live" "$stage"
        [[ -n "$old" ]] && mv "$old" "$live" && say "restored the old environment"
        exit 1
    }
    # step 3: the environment at the exact interpreter; the checkout moves to its place first, because
    # the workspace members are installed editable and record where they are
    "$UV" venv --python "$PY" "$live" || rollback "uv venv"
    pin_venv_home "$live"
    mkdir -p "$live/src" && mv "$stage/$pname" "$live/src/$pname" || rollback "moving the checkout into $live/src"
    rm -rf "$stage"
    # step 4: the locked sync in the checkout. No build step may see the GPU; compiles run 4 jobs at most.
    say "uv sync --locked ${SYNC_ARGS[*]} in $live/src/$pname"
    ( cd "$live/src/$pname" && CUDA_VISIBLE_DEVICES="" MAX_JOBS=4 UV_PROJECT_ENVIRONMENT="$live" \
          "$UV" sync --locked --python "$PY" "${SYNC_ARGS[@]}" ) || rollback "uv sync --locked"
    pin_venv_home "$live"
    # step 6: stamp
    "$PY" -I "$TOOLS" stamp "$env" --repo "$REPO_DIR" --app-home "$APP_HOME" \
        --setup-rev "$(setup_rev)" --dirty "$(setup_dirty)" || rollback "stamp"
    # step 7: standard check
    run_check "$env" standard --update-stamp || rollback "standard check failed"
    if [[ $full -eq 1 ]]; then run_check "$env" full --update-stamp >/dev/null || rollback "full check failed"; fi
    [[ -z "$old" ]] || { rm -rf "$old"; say "deleted $old"; }
    say "OK: $env built at $live"
}

# ---- clone environments (SPEC 14.6): `chatterbox` is copied from ChapterStream's environment ----
CLONE_ENVS=" chatterbox "
CLONE_SOURCE="${VOXPOP_CLONE_SOURCE:-$HOME/orpheus-tts-setup/chatterbox-env}"

cmd_clone() {
    local env="$1" force="$2"
    local ver=3.12.13 short=3.12
    local d="$REPO_DIR/setup/envs/$env" live="$APP_HOME/envs/$env"
    LOCKJSON="$d/env.lock.json"
    [[ -f "$LOCKJSON" ]] && ver="$(json_get "$LOCKJSON" python)"
    short="${ver%.*}"
    export_vars "$env"; start_log "$env"
    PY="$(interp_for "$ver")"
    if [[ $force -eq 0 && -x "$live/bin/python" && -f "$LOCKJSON" ]]; then
        if run_check "$env" quick >/dev/null; then say "$env is up to date"; run_check "$env" standard >/dev/null && { say "OK"; return 0; }; fi
        say "$env is stale or failing its check; re-cloning"
    fi
    # step 1: re-read the source
    local src; src="$(cd "$CLONE_SOURCE" 2>/dev/null && pwd)" || die "clone source $CLONE_SOURCE is missing. $env needs the owner's decision."
    local info; info="$("$PY" -I "$TOOLS" clone-source "$src" --python "$ver")" || die "clone source check failed"
    local src_py src_uv
    src_py="$(printf '%s' "$info" | "$PY" -I -c 'import json,sys; print(json.load(sys.stdin)["source_python"])')"
    src_uv="$(printf '%s' "$info" | "$PY" -I -c 'import json,sys; print(json.load(sys.stdin)["source_uv"] or "")')"
    local sp_src="$src/lib/python$short/site-packages"
    local linked; linked="$(find "$sp_src" -type f -links +1 2>/dev/null | wc -l)"
    mkdir -p "$APP_HOME/envs"
    local old=""
    if [[ -e "$live" ]]; then
        old="$APP_HOME/envs/$env.old-$(date -u +%Y%m%d-%H%M%SZ)"
        mv "$live" "$old"; say "moved the old environment to $old"
    fi
    local scratch; scratch="$(mktemp -d)"
    rollback() {
        say "clone failed: $1"
        rm -rf "$live" "$scratch"
        if [[ -n "$old" ]]; then mv "$old" "$live" && say "restored the old environment"; fi
        exit 1
    }
    # steps 2-3: venv without pip, then site-packages only, no hard links
    "$PY" -m venv --without-pip "$live" || rollback "venv"
    sed -i "s|^home = .*|home = $(dirname "$PY")|" "$live/pyvenv.cfg"
    local sp="$live/lib/python$short/site-packages"
    mkdir -p "$sp"
    cp -R --preserve=mode,timestamps --no-dereference "$sp_src/." "$sp/" || rollback "copy"
    # step 4: no hard links, no escaping symlinks
    "$PY" -I "$TOOLS" clone-verify "$sp" || rollback "the copy has hard links or symlinks pointing outside it"
    # step 5: manifest, freeze, pin violations
    "$PY" -I "$TOOLS" clone-artifacts "$sp" --out "$scratch" --python "$short" --python-full "$ver" || rollback "artifacts"
    # step 6: first clone commits them; later clones must match byte for byte
    if [[ -f "$d/site-packages.sha256" ]]; then
        "$PY" -I "$TOOLS" clone-artifacts "$sp" --out "$scratch" --python "$short" --python-full "$ver" --compare "$d"             || rollback "the new copy does not match the committed manifest; the old copy is kept"
    else
        mkdir -p "$d"; cp "$scratch"/site-packages.sha256 "$scratch"/pip-freeze.txt "$scratch"/pin-violations.json "$d/"
        say "first clone: wrote the manifest, freeze and pin violations to setup/envs/$env"
    fi
    # step 7: no file names the source path
    "$PY" -I "$TOOLS" clone-pathscan "$sp" --source "$src" "$CLONE_SOURCE" || rollback "a file names the source path"
    if [[ ! -f "$LOCKJSON" ]]; then
        local torch_v; torch_v="$(grep -E '^torch==' "$d/pip-freeze.txt" | cut -d= -f3)"
        "$PY" -I "$TOOLS" clone-lock "$env" --repo "$REPO_DIR" --app-home "$APP_HOME" --python "$ver"             --source "${CLONE_SOURCE/#$HOME/~}" --source-python "$src_py" ${src_uv:+--source-uv "$src_uv"}             --source-linked "$linked" --cloned-at "$(date -u +%Y-%m-%dT%H:%M:%S.000Z)"             --torch "$torch_v" --cuda-arch sm_120 >/dev/null || rollback "env.lock.json"
    fi
    # step 8: stamp and standard check
    "$PY" -I "$TOOLS" stamp "$env" --repo "$REPO_DIR" --app-home "$APP_HOME"         --setup-rev "$(setup_rev)" --dirty "$(setup_dirty)" || rollback "stamp"
    run_check "$env" standard --update-stamp || rollback "standard check failed"
    # step 9: archive
    if [[ -n "${VOXPOP_LIBRARY:-}" ]]; then
        local man16; man16="$("$PY" -I "$TOOLS" manifest "$sp" --sha256 | cut -c1-16)"
        local arch_dir="$VOXPOP_LIBRARY/Backups/envs" name="$env-$man16.tar.gz"
        mkdir -p "$arch_dir"
        if [[ ! -e "$arch_dir/$name" ]]; then
            tar -C "$live/lib/python$short" -czf "$arch_dir/$name.part" site-packages
            (cd "$arch_dir" && sha256sum "$name.part" | awk -v n="$name" '{print $1 "  " n}' > "$name.sha256.part")
            mv "$arch_dir/$name.part" "$arch_dir/$name"; mv "$arch_dir/$name.sha256.part" "$arch_dir/$name.sha256"
        fi
        say "archive: $arch_dir/$name"
    else
        say "WARNING: VOXPOP_LIBRARY is not set; the clone was not archived (SPEC 14.6 step 9)"
    fi
    rm -rf "$scratch"
    [[ -z "$old" ]] || { rm -rf "$old"; say "deleted $old"; }
    say "OK: $env cloned at $live"
}

cmd_env() {
    local env="$1"; shift
    local force=0 mode=build full=0
    if [[ "$CLONE_ENVS" == *" $env "* ]]; then
        case "${1:-}" in
            lock) die "'lock' is refused for $env: it is a clone and is never resolved (SPEC 14.6)" ;;
            --check) export_vars "$env"; local v=3.12.13; [[ -f "$REPO_DIR/setup/envs/$env/env.lock.json" ]] && v="$(json_get "$REPO_DIR/setup/envs/$env/env.lock.json" python)"
                     PY="$(interp_for "$v")"; run_check "$env" quick && run_check "$env" standard ;;
            --force) cmd_clone "$env" 1 ;;
            --full-check) export_vars "$env"; local v=3.12.13; [[ -f "$REPO_DIR/setup/envs/$env/env.lock.json" ]] && v="$(json_get "$REPO_DIR/setup/envs/$env/env.lock.json" python)"
                     PY="$(interp_for "$v")"; cmd_clone "$env" 0 && run_check "$env" full --update-stamp ;;
            "") cmd_clone "$env" 0 ;;
            *) die "unknown option '$1' for $env (implemented: --check, --force, --full-check)" ;;
        esac
        return
    fi
    local kind=resolved
    [[ -f "$REPO_DIR/setup/envs/$env/env.lock.json" ]] && kind="$(LOCKJSON="$REPO_DIR/setup/envs/$env/env.lock.json" env_kind)"
    case "${1:-}" in
        lock) if [[ "$kind" == uv_project ]]; then cmd_lock_uv "$env"; else cmd_lock "$env"; fi; return ;;
        --check) mode=check ;;
        --force) force=1 ;;
        --full-check) full=1 ;;
        "") ;;
        *) die "unknown option '$1' (implemented: lock, --check, --force, --full-check)" ;;
    esac
    if [[ $mode == check ]]; then
        export_vars "$env"; env_paths "$env"
        run_check "$env" quick && run_check "$env" standard
    elif [[ "$kind" == uv_project ]]; then
        cmd_build_uv "$env" "$force" "$full"
    else
        cmd_build "$env" "$force" "$full"
    fi
}

case "${1:-}" in
    python) shift; cmd_python "$@" ;;
    "") die "usage: setup-engine.sh python <x.y.z> | <env> [lock|--check|--force|--full-check]" ;;
    *) cmd_env "$@" ;;
esac
