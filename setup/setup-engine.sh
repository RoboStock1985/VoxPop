#!/usr/bin/env bash
# VoxPop setup (SPEC 14.5). Run in WSL:  setup/setup-engine.sh python 3.12.13
# Commands: python <version>; <env> [lock|--check|--force] for resolved environments.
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
    [[ -f "$ENVDIR/requirements.in" ]] || die "no such environment '$1' (setup/envs/$1/requirements.in is missing)"
    VER="$(json_get "$LOCKJSON" python 2>/dev/null || echo 3.12.13)"
    PY="$(interp_for "$VER")"
}

env_kind_resolved() {
    local k; k="$(json_get "$LOCKJSON" kind 2>/dev/null || echo resolved)"
    [[ "$k" == resolved ]] || die "environment kind '$k' is not built by this script yet"
}

cmd_lock() {
    local env="$1"
    export_vars "$env"; start_log "$env-lock"; check_uv
    env_paths "$env"
    "$PY" -I "$TOOLS" python-lock "$LOCK" check --version "$VER" --dir "cpython-$VER-linux-x86_64-gnu"         --uv-version "$UV_PIN" --sys-version "$("$PY" -I -c 'import sys; print(sys.version)')"         --manifest-sha256 "$("$PY" -I "$TOOLS" manifest "$APP_HOME/python/cpython-$VER-linux-x86_64-gnu" --sha256)" >/dev/null         || die "interpreter does not match setup/python.lock.json"
    local args=(pip compile "$ENVDIR/requirements.in" --python "$PY" --generate-hashes --no-header
                --index-strategy first-index --index-url https://pypi.org/simple)
    [[ -f "$ENVDIR/overrides.txt" ]] && args+=(--override "$ENVDIR/overrides.txt")
    say "compiling $env lock"
    "$UV" "${args[@]}" -o "$ENVDIR/requirements.lock.txt"
    local sha; sha="$("$PY" -I "$TOOLS" lock-write "$env" --repo "$REPO_DIR" --python "$VER" --uv-version "$UV_PIN")"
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
    # step 2: move aside
    local old=""
    if [[ -e "$live" ]]; then
        old="$APP_HOME/envs/$env.old-$(date -u +%Y%m%d-%H%M%SZ)"
        mv "$live" "$old"; say "moved the old environment to $old"
    fi
    rollback() {
        say "build failed: $1"
        rm -rf "$live"
        [[ -n "$old" ]] && mv "$old" "$live" && say "restored the old environment"
        exit 1
    }
    # steps 3-4
    "$UV" venv --python "$PY" "$live" || rollback "uv venv"
    # uv rewrites the interpreter to its minor-version link (cpython-3.12-...); pin it to the exact directory.
    local pydir; pydir="$(dirname "$PY")"
    sed -i "s|^home = .*|home = $pydir|" "$live/pyvenv.cfg"
    ln -sf "$PY" "$live/bin/python3.12" 2>/dev/null || true
    ln -sf "python${VER%.*}" "$live/bin/python"; ln -sf "python${VER%.*}" "$live/bin/python3"
    "$UV" pip sync --python "$live/bin/python" --require-hashes --index-strategy first-index         --index-url https://pypi.org/simple "$ENVDIR/requirements.lock.txt" || rollback "uv pip sync"
    # step 5: sources (none for resolved envs without sources)
    # step 6: stamp
    "$PY" -I "$TOOLS" stamp "$env" --repo "$REPO_DIR" --app-home "$APP_HOME"         --setup-rev "$(setup_rev)" --dirty "$(setup_dirty)" || rollback "stamp"
    # step 7: standard check
    run_check "$env" standard --update-stamp || rollback "standard check failed"
    if [[ $full -eq 1 ]]; then run_check "$env" full --update-stamp >/dev/null || rollback "full check failed"; fi
    [[ -z "$old" ]] || { rm -rf "$old"; say "deleted $old"; }
    say "OK: $env built at $live"
}

cmd_env() {
    local env="$1"; shift
    local force=0 mode=build full=0
    case "${1:-}" in
        lock) cmd_lock "$env"; return ;;
        --check) mode=check ;;
        --force) force=1 ;;
        --full-check) full=1 ;;
        "") ;;
        *) die "unknown option '$1' (implemented: lock, --check, --force, --full-check)" ;;
    esac
    if [[ $mode == check ]]; then
        export_vars "$env"; env_paths "$env"
        run_check "$env" quick && run_check "$env" standard
    else
        cmd_build "$env" "$force" "$full"
    fi
}

case "${1:-}" in
    python) shift; cmd_python "$@" ;;
    "") die "usage: setup-engine.sh python <x.y.z> | <env> [lock|--check|--force]" ;;
    *) cmd_env "$@" ;;
esac
