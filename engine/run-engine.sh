#!/usr/bin/env bash
# Start the VoxPop engine inside WSL (SPEC 4.2). The Windows launcher runs this hidden:
#   wsl.exe -d Ubuntu --exec /bin/bash /mnt/c/repos/VoxPop/engine/run-engine.sh --port ...
# `exec` keeps one pid, so signals and stdin EOF reach Python directly.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(dirname "$HERE")"
HOME_DIR="${VOXPOP_HOME:-$HOME/.local/share/voxpop}"
PY="$HOME_DIR/envs/control/bin/python"
CMD="bash $REPO/setup/setup-engine.sh control"

fail() {  # fail <code>
    printf 'VP_ERROR {"code":"%s","message":"VoxPop'"'"'s control environment is %s. In WSL run: %s"}\n' "$1" "$2" "$CMD"
    exit 3
}

if [[ ! -x "$PY" ]]; then
    fail no_env "missing"
fi

# Stamp check: voxpop-env.json's env_lock_sha256 must equal the SHA-256 of env.lock.json.
LOCK="$REPO/setup/envs/control/env.lock.json"
STAMP="$HOME_DIR/envs/control/voxpop-env.json"
want=""
if [[ -f "$LOCK" ]]; then want="$(sha256sum "$LOCK" | cut -d' ' -f1)"; fi
have=""
if [[ -f "$STAMP" ]]; then
    have="$(sed -n 's/.*"env_lock_sha256"[[:space:]]*:[[:space:]]*"\([0-9a-f]*\)".*/\1/p' "$STAMP" | head -n1)"
fi
if [[ -z "$want" || "$have" != "$want" ]]; then
    fail env_mismatch "out of date"
fi

cd "$HERE"

ENVV=(
    "PATH=$HOME_DIR/bin:/usr/local/bin:/usr/bin:/bin"
    "LANG=C.UTF-8"
    "PYTHONUNBUFFERED=1"
    "PYTHONDONTWRITEBYTECODE=1"
)
for v in HOME USER LOGNAME WSL_DISTRO_NAME WSL_INTEROP; do
    if [[ -n "${!v+x}" ]]; then ENVV+=("$v=${!v}"); fi
done
while IFS= read -r -d "" kv; do   # every VOXPOP_* variable
    case "$kv" in VOXPOP_*=*) ENVV+=("$kv") ;; esac
done < <(env -0)

exec env -i "${ENVV[@]}" "$PY" -s -m voxpop_engine "$@"
