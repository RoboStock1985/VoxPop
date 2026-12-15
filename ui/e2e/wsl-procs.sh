#!/usr/bin/env bash
# Lists the VoxPop processes of ONE test home (SPEC 9.8.3), so the E2E harness can prove that an
# engine it started left nothing behind (and clean up if it did):
#   - engines and hosts whose argv holds `--home HOME`
#   - servers whose environment holds `VOXPOP_OWNER_HOME=HOME`
# With --kill, only matches whose argv holds `--fake` get SIGKILL. Nothing outside that home is
# touched, so a developer's engine or the real app keep running. Reads /proc only.
#   usage: wsl-procs.sh HOME [--kill]
set -u
home="${1:?usage: wsl-procs.sh HOME [--kill]}"
home="${home%/}"
mode="${2:-list}"
for dir in /proc/[0-9]*; do
    pid="${dir#/proc/}"
    [ "$pid" = "$$" ] && continue
    [ -r "$dir/cmdline" ] || continue
    state=$(sed -n 's/^State:[[:space:]]*\(.\).*/\1/p' "$dir/status" 2>/dev/null)
    [ "$state" = "Z" ] && continue          # a zombie holds nothing
    # argv as lines (NUL -> newline); a match is `--home` followed by HOME, or `--home=HOME`
    argv=$(tr '\0' '\n' < "$dir/cmdline" 2>/dev/null) || continue
    [ -n "$argv" ] || continue
    why=""
    if grep -A1 -xF -e '--home' <<<"$argv" | grep -qxF -e "$home"; then why=argv
    elif grep -qxF -e "--home=$home" <<<"$argv"; then why=argv
    elif { tr '\0' '\n' < "$dir/environ"; } 2>/dev/null | grep -qxF "VOXPOP_OWNER_HOME=$home"; then why=env
    fi
    [ -n "$why" ] || continue
    echo "$pid [$state] ($why) $(tr '\n' ' ' <<<"$argv" | cut -c1-200)"
    if [ "$mode" = "--kill" ] && grep -qxF -e '--fake' <<<"$argv"; then
        kill -KILL "$pid" 2>/dev/null || true
    fi
done
exit 0
