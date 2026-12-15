#!/usr/bin/env bash
# A dev engine on fakes (SPEC 9.13): a fresh /tmp/vp-dev-<8 hex>/ root, --dev-no-auth, port 8690.
#   MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/dev-engine.sh
# Extra arguments are passed to the engine (for example --port 8691). Never touches the real
# lease, home or library: --fake refuses them.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Remove this user's dev roots older than 24 h. The name pattern is the guard: only
# /tmp/vp-dev-<8 lowercase hex> directories, owned by this user, never a symlink.
find /tmp -maxdepth 1 -mindepth 1 -type d -user "$(id -un)" -name 'vp-dev-*' -mmin +1440 \
    -print0 2>/dev/null | while IFS= read -r -d '' d; do
    case "$d" in
        /tmp/vp-dev-[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]) rm -rf -- "$d" ;;
    esac
done

ROOT="$(mktemp -d /tmp/vp-dev-XXXXXXXX)"
# mktemp's suffix is alphanumeric; the root name must be 8 hex, so make it from random bytes.
rmdir "$ROOT"
ROOT="/tmp/vp-dev-$(od -An -N4 -tx1 /dev/urandom | tr -d ' \n')"
mkdir -p "$ROOT/home" "$ROOT/library" "$ROOT/lease" "$ROOT/models"
chmod 700 "$ROOT/lease"

export VOXPOP_GPU_LEASE_DIR="$ROOT/lease"
export VOXPOP_MODELS="$ROOT/models"
echo "dev root: $ROOT"
exec "$HERE/py.sh" -m voxpop_engine --fake --dev-no-auth --port 8690 \
    --home "$ROOT/home" --library "$ROOT/library" "$@"
