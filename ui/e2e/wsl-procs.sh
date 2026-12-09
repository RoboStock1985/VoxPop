#!/usr/bin/env bash
# Lists VoxPop processes that belong to ONE test app home, so the E2E harness can prove
# that an engine it started left nothing behind (and clean up if it did):
#   - engines started with `--home HOME`
#   - GPU workers whose TMPDIR is HOME/tmp (the engine gives its worker that TMPDIR)
# With --kill those processes get SIGKILL. Nothing outside that home is ever touched, so a
# developer's engine or the real app keep running (SPEC ground rule 1).
#   usage: wsl-procs.sh HOME [--kill]
set -u
home="${1:?usage: wsl-procs.sh HOME [--kill]}"
mode="${2:-list}"
for pid in $(pgrep -f 'voxpop_engine' || true); do
    [ "$pid" = "$$" ] && continue
    cmd=$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null) || continue
    env=$(tr '\0' '\n' < "/proc/$pid/environ" 2>/dev/null) || env=""
    if [[ " $cmd" == *" --home $home "* ]] || grep -qxF "TMPDIR=$home/tmp" <<<"$env"; then
        echo "$pid $cmd"
        if [ "$mode" = "--kill" ]; then
            kill -KILL "$pid" 2>/dev/null || true
        fi
    fi
done
exit 0
