#!/usr/bin/env bash
# Download VoxPop's model weights inside WSL, pinned in setup/models.lock.json.
# Builds a small tools environment once (setup/envs/tools/), then runs setup/download_models.py.
# Never touches the GPU. Safe to re-run: verified files are skipped and partial downloads resume.
# Usage: setup/download-models.sh [--check] [--only name1,name2]
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export VOXPOP_HOME="${VOXPOP_HOME:-$HOME/.local/share/voxpop}"
tools="$VOXPOP_HOME/envs/tools"
mkdir -p "$VOXPOP_HOME/models" "$VOXPOP_HOME/logs"

# Build or refresh `tools` from setup/envs/tools/ (SPEC 14.5); a no-op when it is current.
if ! "$here/setup-engine.sh" tools --check >/dev/null 2>&1; then
  "$here/setup-engine.sh" tools
fi

exec "$tools/bin/python" -I "$here/download_models.py" --lock "$here/models.lock.json" "$@"
