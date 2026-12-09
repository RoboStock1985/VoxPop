#!/usr/bin/env bash
# Developer helper: run the `control` environment's python with engine/ as CWD.
#   From Git Bash on Windows:
#     MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
export PYTHONDONTWRITEBYTECODE=1
exec "${VOXPOP_HOME:-$HOME/.local/share/voxpop}/envs/control/bin/python" "$@"
