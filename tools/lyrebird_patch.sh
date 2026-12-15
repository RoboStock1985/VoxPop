#!/usr/bin/env bash
# tools/lyrebird_patch.sh: build and test the LyreBird GPU-lease patch in a throwaway clone
# (SPEC 11.4). Dev-only; runs inside WSL. From Git Bash on Windows:
#   MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/tools/lyrebird_patch.sh prepare
#
# Commands
#   prepare        A fresh `git clone --no-hardlinks` of LyreBird at b9f631f in
#                  /var/tmp/vp-lyrebird-patch-<random>/, with every saved part
#                  (docs/build/lyrebird-patch/part-<n>.diff, n = 1, 2, ...) applied in order, and a
#                  throwaway uv environment built from the clone's engine/lock.txt without the packages
#                  the fake suite never imports (torch, CUDA, audiocraft and its model libraries).
#                  /var/tmp/vp-lyrebird-patch-current points at the newest clone, and so does
#                  /tmp/vp-lyrebird-patch-current, which every command re-makes when missing.
#                  (Not /tmp itself: it is a tmpfs, emptied whenever the distro stops, which it
#                  does between wsl.exe calls once nothing runs in it.)
#   test [args]    LyreBird's fake suite in the current clone: a temporary app home, HOME, lease
#                  directory and pytest base temp, PYTHONDONTWRITEBYTECODE=1, -p no:cacheprovider.
#                  Extra arguments go to pytest (default -q). Fails if the real lease directory
#                  changed, or if the run wrote into the clone's tree.
#   save-part <n>  Saves the clone's changes on top of parts 1..n-1 as part-<n>.diff.
#   make-diff      Writes the owner's patch, patches/lyrebird-gpu-lease-v1.diff: a cover text (what
#                  it does, its scope, how to apply, test and revert it, the residual risks), then
#                  `git diff b9f631f` of every saved part applied. The current clone must hold
#                  exactly the saved parts.
#   check-diff [--no-test] [--keep]
#                  Checks that diff as the owner gets it: in a fresh clone at b9f631f it passes
#                  `git apply --check`, applies, gives exactly the parts' tree, reverts with
#                  `apply -R --check`, and LyreBird's fake suite passes on it (unless --no-test).
#                  Then reports, read-only, whether it would apply to LyreBird itself.
#   apply-real     (The lb-apply unit only.) Applies that diff, uncommitted, to LyreBird itself:
#                  only when LyreBird isn't running and its tree is clean at b9f631f, after
#                  `apply --check`; otherwise exits 3 (blocked) with nothing changed. A re-run finds
#                  an applied patch with `apply --check -R` and changes nothing.
#   test-real [args]
#                  (The lb-apply unit only.) LyreBird's fake suite on its own patched tree, run as
#                  `test` runs it, with the throwaway environment; then checks that the run wrote
#                  nothing into the tree and that `git status` lists only the patch's files.
#   path           Prints the current clone's directory.
#   clean          Removes every clone but the current one, and leftover test directories.
#
# Only apply-real writes to LyreBird's repository, and only the patch's files. Nothing writes to its
# environments, app home or processes: `git clone` only reads the source, a clone has no remote,
# and tests run with temporary homes and lease. VP_LB_TARGET points apply-real and test-real at a
# throwaway clone instead, to test those two commands.
set -euo pipefail

if [ -n "${VP_LB_SOURCE:-}" ]; then SRC=$VP_LB_SOURCE
elif [ -d /mnt/c/repos/MusicPrompter/.git ] || [ ! -d /mnt/c/repos/LyreBird/.git ]; then
    SRC=/mnt/c/repos/MusicPrompter
else SRC=/mnt/c/repos/LyreBird                 # once the owner has renamed the folder
fi
BASE=b9f631f
VOXPOP=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
PARTS_DIR=$VOXPOP/docs/build/lyrebird-patch
DIFF_FILE=$VOXPOP/patches/lyrebird-gpu-lease-v1.diff
CURRENT=/var/tmp/vp-lyrebird-patch-current
TMP_ALIAS=/tmp/vp-lyrebird-patch-current
CLONE_PREFIX=/var/tmp/vp-lyrebird-patch-
RUN_PREFIX=/tmp/vp-lyrebird-test-
ENV_ROOT=${VP_LB_ENV_ROOT:-$HOME/.cache/vp-lyrebird-patch}
PY_VERSION=3.12
STATE=.git/vp-patch-state
CONFORMANCE=.git/vp-conformance
BLOCKED=3
# Distributions left out of the throwaway env (normalised names): the torch and CUDA stack, and the
# model libraries only real mode imports (audiocraft and what only it needs). Leaving them out also
# proves the fake suite never imports them.
DENY_RE='^(torch|torchaudio|torchmetrics|lightning-utilities|triton|xformers|nvidia-.*|cuda-.*|audiocraft|demucs|encodec|julius|openunmix|flashy|dora-search|submitit|treetable|transformers|tokenizers|safetensors|huggingface-hub|hf-xet|sentencepiece|spacy|spacy-legacy|spacy-loggers|thinc|blis|cymem|murmurhash|preshed|srsly|wasabi|weasel|confection|catalogue|cloudpathlib|smart-open|hydra-core|hydra-colorlog|omegaconf|antlr4-python3-runtime|num2words|docopt|av|einops)$'

die() { echo "lyrebird_patch: $*" >&2; exit 1; }
say() { echo "lyrebird_patch: $*" >&2; }
blocked() { echo "lyrebird_patch: BLOCKED: $*" >&2; echo "lyrebird_patch: nothing in LyreBird was changed" >&2; exit "$BLOCKED"; }

find_uv() {
    if command -v uv >/dev/null 2>&1; then command -v uv
    elif [ -x "$HOME/.local/bin/uv" ]; then echo "$HOME/.local/bin/uv"
    else die "uv not found (looked on PATH and in ~/.local/bin)"
    fi
}

# The clone to work on: VP_LB_CLONE if set, else the one /var/tmp/vp-lyrebird-patch-current
# points at. Re-makes the /tmp alias when the distro's restart emptied /tmp.
clone_dir() {
    local dir=${VP_LB_CLONE:-}
    if [ -z "$dir" ]; then
        [ -L "$CURRENT" ] || die "no current clone: run 'prepare' first"
        dir=$(readlink -f "$CURRENT")
    fi
    case "$dir" in
        "$CLONE_PREFIX"*) ;;
        *) die "refusing $dir: a clone lives in ${CLONE_PREFIX}<random>" ;;
    esac
    [ -f "$dir/$STATE" ] || die "$dir is not a prepared clone (no $STATE)"
    if [ -z "${VP_LB_CLONE:-}" ] && [ "$(readlink "$TMP_ALIAS" 2>/dev/null)" != "$dir" ]; then
        ln -sfn "$dir" "$TMP_ALIAS"
    fi
    echo "$dir"
}

state_get() {  # <clone> <key>
    sed -n "s/^$2=//p" "$1/$STATE" | head -n 1
}

state_set() {  # <clone> <key> <value>: replaces the key's line
    local file=$1/$STATE
    { grep -v "^$2=" "$file" || true; echo "$2=$3"; } > "$file.tmp"
    mv -f "$file.tmp" "$file"
}

# Strip CRs: a Windows checkout of VoxPop may turn the saved parts' LF into CRLF.
lf_copy() {  # <file> <dest>
    sed 's/\r$//' "$1" > "$2"
}

filter_lock() {  # <lock.txt>: the pinned lines to install, comments and blanks dropped
    local line name
    while IFS= read -r line || [ -n "$line" ]; do
        line=${line%%#*}
        line=$(printf '%s' "$line" | tr -d '\r' | sed 's/[[:space:]]*$//')
        [ -n "$line" ] || continue
        name=$(printf '%s' "${line%%[=<>!~ ;[]*}" | tr 'A-Z' 'a-z' | sed 's/[-_.]\{1,\}/-/g')
        if printf '%s\n' "$name" | grep -Eq "$DENY_RE"; then continue; fi
        printf '%s\n' "$line"
    done < "$1"
}

build_env() {  # <tree with engine/lock.txt>: prints the environment's directory
    local clone=$1 uv req hash env
    uv=$(find_uv)
    req=$(filter_lock "$clone/engine/lock.txt")
    hash=$( { echo "python=$PY_VERSION"; printf '%s\n' "$req"; } | sha256sum | cut -c1-12)
    env=$ENV_ROOT/env-$hash
    if [ -f "$env/.vp-ready" ]; then
        say "reusing the throwaway environment $env"
    else
        say "building the throwaway environment $env ($(printf '%s\n' "$req" | wc -l) packages)"
        mkdir -p "$ENV_ROOT"
        rm -rf "$env"
        "$uv" venv --quiet --python "$PY_VERSION" "$env" >&2
        printf '%s\n' "$req" > "$env/vp-requirements.txt"
        "$uv" pip install --quiet --no-deps --python "$env/bin/python" \
            -r "$env/vp-requirements.txt" >&2
        PYTHONDONTWRITEBYTECODE=1 "$env/bin/python" -c \
            'import fastapi, httpx, numpy, pytest, soundfile, uvicorn' \
            || die "the environment at $env does not import the engine's basics"
        if PYTHONDONTWRITEBYTECODE=1 "$env/bin/python" -c 'import torch' 2>/dev/null; then
            die "torch is importable in $env; the filter did not apply"
        fi
        touch "$env/.vp-ready"
    fi
    echo "$env"
}

part_hash() { sed 's/\r$//' "$1" | sha256sum | cut -c1-16; }

saved_parts() {  # the numbers of the saved parts, 1..n with no gap
    local n=1 out=""
    while [ -f "$PARTS_DIR/part-$n.diff" ]; do out="$out $n"; n=$((n + 1)); done
    echo "${out# }"
}

# A fresh clone of LyreBird at b9f631f: no remote, no autocrlf, detached. Prints its directory.
fresh_clone() {
    [ -d "$SRC/.git" ] || die "no LyreBird repository at $SRC"
    local base dir
    base=$(git -C "$SRC" rev-parse --verify --quiet "$BASE^{commit}") \
        || die "$BASE is not a commit in $SRC"
    dir=$(mktemp -d "${CLONE_PREFIX}XXXXXXXX")
    say "cloning $SRC at $BASE into $dir"
    git clone --quiet --no-hardlinks --no-checkout "$SRC" "$dir"
    git -C "$dir" remote remove origin  # nothing can be pushed back to LyreBird
    git -C "$dir" config core.autocrlf false
    git -C "$dir" checkout --quiet --detach "$base"
    echo "$dir"
}

# Trees, built in scratch indexes so that a clone never gets a commit.
parts_tree() {  # <repo> <scratch dir> [upto]: b9f631f with parts 1..upto (default all) applied
    local repo=$1 idx=$2/parts upto=${3:-} base k tmp=$2/part.diff
    base=$(git -C "$repo" rev-parse --verify "$BASE^{commit}")
    rm -f "$idx"
    GIT_INDEX_FILE=$idx git -C "$repo" read-tree "$base"
    for k in $(saved_parts); do
        [ -z "$upto" ] || [ "$k" -le "$upto" ] || break
        lf_copy "$PARTS_DIR/part-$k.diff" "$tmp"
        GIT_INDEX_FILE=$idx git -C "$repo" apply --cached --whitespace=nowarn "$tmp" \
            || die "part-$k.diff does not apply to $BASE + the parts before it"
    done
    GIT_INDEX_FILE=$idx git -C "$repo" write-tree
}

worktree_tree() {  # <repo> <scratch dir>: the working tree as git would track it (.gitignore applies)
    local repo=$1 idx=$2/wt base
    base=$(git -C "$repo" rev-parse --verify "$BASE^{commit}")
    rm -f "$idx"
    GIT_INDEX_FILE=$idx git -C "$repo" read-tree "$base"
    GIT_INDEX_FILE=$idx git -C "$repo" add -A
    GIT_INDEX_FILE=$idx git -C "$repo" write-tree
}

cmd_prepare() {
    local dir base n applied="" hashes="" env tmp
    dir=$(fresh_clone)
    base=$(git -C "$dir" rev-parse HEAD)
    tmp=$(mktemp)
    for n in $(saved_parts); do
        lf_copy "$PARTS_DIR/part-$n.diff" "$tmp"
        git -C "$dir" apply --whitespace=nowarn "$tmp" || {
            rm -f "$tmp"
            die "part-$n.diff does not apply to $BASE + parts 1..$((n - 1))"
        }
        say "applied part-$n.diff"
        applied="$applied $n"
        hashes="$hashes $n:$(part_hash "$PARTS_DIR/part-$n.diff")"
    done
    rm -f "$tmp"
    applied=${applied# }
    hashes=${hashes# }
    env=$(build_env "$dir")
    {
        echo "base=$base"
        echo "parts=$applied"
        echo "part_hashes=$hashes"
        echo "env=$env"
        echo "created=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    } > "$dir/$STATE"
    ln -sfn "$dir" "$CURRENT"
    ln -sfn "$dir" "$TMP_ALIAS"
    say "ready: $dir (parts applied: ${applied:-none}); $CURRENT and $TMP_ALIAS point at it"
    echo "$dir"
}

real_lease_dir() {
    python3 -c 'import os, pwd; print(os.path.join(pwd.getpwuid(os.getuid()).pw_dir, ".local/state/gpu-lease"))'
}

fingerprint() {  # <path>: identity and times, or "absent"
    if [ -e "$1" ] || [ -L "$1" ]; then stat -c '%d:%i %Y %Z' "$1"; else echo absent; fi
}

# Files under <tree> changed since <stamp>, .git and node_modules left out.
written_since() {  # <tree> <stamp>
    find "$1" \( -path "$1/.git" -o -name node_modules \) -prune -o -newer "$2" -print
}

# LyreBird's fake suite in <tree>/engine with <venv>: temporary HOME, app home, lease directory and
# pytest base temp; no bytecode, no cache. Fails if the real lease directory changed (C10's backstop
# for child processes) or the run wrote into <tree>. The pytest summary goes to <summary file>.
run_suite() {  # <tree> <venv> <summary file> [pytest args]
    local tree=$1 venv=$2 summary=$3 run rc=0 real before after written
    shift 3
    [ -x "$venv/bin/python" ] || die "the environment $venv is gone: run 'prepare' again"
    real=$(real_lease_dir) || die "can't find the real lease directory's path"
    before="$(fingerprint "$real") $(fingerprint "$real/nvidia0.lock")"
    run=$(mktemp -d "${RUN_PREFIX}XXXXXXXX") || die "can't make a run directory"
    mkdir -p "$run/home" "$run/lease" || die "can't make $run/home and $run/lease"
    touch "$run/stamp"
    sleep 1                                   # so that every write of the run is newer than the stamp
    say "testing $tree with lease $run/lease and home $run/home"
    # pipefail is on: the pipeline fails with pytest's status, not tee's.
    (
        cd "$tree/engine"
        env PYTHONDONTWRITEBYTECODE=1 \
            HOME="$run/home" \
            LYREBIRD_HOME="$run/home/lyrebird" \
            LYREBIRD_GPU_LEASE_DIR="$run/lease" \
            "$venv/bin/python" -m pytest -p no:cacheprovider --basetemp="$run/pytest" "${@:--q}"
    ) 2>&1 | tee "$run/pytest.out" || rc=$?
    grep -E '^(=+ )?[0-9]+ (passed|failed|error)' "$run/pytest.out" | tail -n 1 \
        | sed -E 's/^=+ //; s/ =+$//; s/ in [0-9.]+s.*$//' > "$summary" || true
    after="$(fingerprint "$real") $(fingerprint "$real/nvidia0.lock")"
    if [ "$before" != "$after" ]; then
        say "C10 FAILED: the real lease directory $real changed during the run ($before -> $after)"
        [ "$rc" -ne 0 ] || rc=1
    fi
    written=$(written_since "$tree" "$run/stamp")
    if [ -n "$written" ]; then
        say "the run wrote into $tree:"
        printf '  %s\n' $written >&2
        [ "$rc" -ne 0 ] || rc=1
    fi
    rm -rf "$run"
    return "$rc"
}

cmd_test() {
    local dir venv rc=0 summary
    dir=$(clone_dir)
    venv=$(state_get "$dir" env)
    summary=$(mktemp)
    say "parts: $(state_get "$dir" parts)"
    run_suite "$dir" "$venv" "$summary" "$@" || rc=$?
    if [ "$rc" -eq 0 ] && [ $# -eq 0 ]; then
        # Record which tree the whole suite passed on, for make-diff's cover text.
        local idx tree
        idx=$(mktemp -d)
        tree=$(worktree_tree "$dir" "$idx")
        rm -rf "$idx"
        state_set "$dir" tested "$tree $(cat "$summary")"
    fi
    rm -f "$summary"
    return "$rc"
}

cmd_save_part() {
    local n=${1:-}
    [[ $n =~ ^[1-9][0-9]*$ ]] || die "usage: save-part <n>, n = 1, 2, ..."
    local dir k applied hashes idxdir base_tree wt_tree out tmp
    dir=$(clone_dir)
    applied=" $(state_get "$dir" parts) "
    hashes=" $(state_get "$dir" part_hashes) "
    [ ! -e "$PARTS_DIR/part-$((n + 1)).diff" ] \
        || die "part-$((n + 1)).diff exists, so part $n can't be re-saved from this clone"
    for ((k = 1; k < n; k++)); do
        [ -f "$PARTS_DIR/part-$k.diff" ] || die "part-$k.diff is missing"
        [[ $applied == *" $k "* ]] || die "the clone was prepared without part $k: run 'prepare' again"
        [[ $hashes == *" $k:$(part_hash "$PARTS_DIR/part-$k.diff") "* ]] \
            || die "part-$k.diff changed since the clone was prepared: run 'prepare' again"
    done
    idxdir=$(mktemp -d)
    # shellcheck disable=SC2064
    trap "rm -rf '$idxdir'" EXIT
    tmp=$idxdir/new-part.diff
    # The base of part n: b9f631f with parts 1..n-1, built in a scratch index (no commits).
    base_tree=$(parts_tree "$dir" "$idxdir" $((n - 1)))
    # The working tree as git would track it (.gitignore applies), in a second scratch index.
    wt_tree=$(worktree_tree "$dir" "$idxdir")
    [ "$wt_tree" != "$base_tree" ] || die "the clone has no changes on top of parts 1..$((n - 1))"
    GIT_INDEX_FILE=$idxdir/wt git -C "$dir" diff --cached --binary --no-color --no-ext-diff \
        --src-prefix=a/ --dst-prefix=b/ "$base_tree" > "$tmp"
    # Check the round trip: base + the new part gives exactly the working tree.
    GIT_INDEX_FILE=$idxdir/check git -C "$dir" read-tree "$base_tree"
    GIT_INDEX_FILE=$idxdir/check git -C "$dir" apply --cached "$tmp"
    [ "$(GIT_INDEX_FILE=$idxdir/check git -C "$dir" write-tree)" = "$wt_tree" ] \
        || die "part $n does not reproduce the clone's tree"
    mkdir -p "$PARTS_DIR"
    out=$PARTS_DIR/part-$n.diff
    cp "$tmp" "$out.tmp"
    mv -f "$out.tmp" "$out"
    git -C "$dir" apply --stat "$tmp" >&2
    say "saved $out"
}

# The owner's diff ---------------------------------------------------------------------------------

file_table() {  # <repo> <base> <tree>: one "#   new|changed  +a -d  path" line per file
    git -C "$1" diff --no-renames --numstat "$2" "$3" | while IFS=$'\t' read -r add del path; do
        if git -C "$1" cat-file -e "$2:$path" 2>/dev/null; then kind=changed; else kind=new; fi
        printf '#   %-8s %-12s %s\n' "$kind" "+$add -$del" "$path"
    done
}

cover_text() {  # <repo> <base> <tree> <tested line or ""> <conformance line or "">
    local repo=$1 base=$2 tree=$3 tested=$4 conformance=$5 files adds dels
    files=$(git -C "$repo" diff --no-renames --numstat "$base" "$tree" | wc -l)
    adds=$(git -C "$repo" diff --no-renames --numstat "$base" "$tree" | awk '{s += $1} END {print s + 0}')
    dels=$(git -C "$repo" diff --no-renames --numstat "$base" "$tree" | awk '{s += $2} END {print s + 0}')
    cat <<EOF
# LyreBird GPU lease v1 patch, made by VoxPop's build (VoxPop docs/SPEC.md §11).
#
# Everything above the first "diff --git" line is this cover text, which git apply skips.
#
# WHAT IT DOES
#   It makes LyreBird a participant in GPU lease v1, as app "lyrebird", so that LyreBird and
#   VoxPop take turns on the one GPU instead of running into each other on it. The lease is an
#   exclusive flock on ~/.local/state/gpu-lease/nvidia0.lock in WSL (the home comes from the
#   password database). The contract both apps follow is VoxPop's docs/SPEC.md §10.2-§10.3;
#   LyreBird's own docs/SPEC.md gains a §7.1 that says how it applies to LyreBird. LyreBird
#   works as before when VoxPop isn't installed: it then never waits.
#
#   Base: LyreBird commit $base.
#   Files ($files; +$adds -$dels):
$(file_table "$repo" "$base" "$tree")
#
# SCOPE (VoxPop SPEC §11.1). Each item is something lease v1 requires of an app sharing the GPU:
#   1. Files and formats: the lease directory, lock file, holder and waiter notes and atomic
#      writes, in a new engine/lyrebird_engine/gpu_lease.py (standard library only).
#   2. Engine-held locking: one lease descriptor per worker process (pass_fds, LB_LEASE_FD). The
#      engine takes the lease before load, generate and unload and releases it after the
#      answer. ping and cancel take no lease.
#   3. Teardown and crash cover: stop() takes the lease before shutdown. After any exit of a
#      worker that used the GPU, the lease is held until the worker has been reaped and the
#      card's memory has settled (at most 120 s; LyreBird then logs a warning and releases).
#   4. Worker rules: the inherited fd is made non-inheritable and closed in forked children,
#      multiprocessing uses spawn, torch.cuda.synchronize() runs before each answer, and a
#      draining worker takes LOCK_EX on its fd (never LOCK_UN).
#   5. Waits: polling, a waiter note and turn-taking. A wait ends on the job's cancel, Stop now
#      and shutdown. The job's phase reads "Waiting for the GPU: VoxPop is using it".
#   6. Command timeouts start once the lease is acquired. Their values don't change.
#   7. Isolation: tests and --fake never use the real lease directory. LYREBIRD_GPU_LEASE_DIR
#      is for --fake and tests only, and a real engine refuses it.
#   8. LyreBird's docs/SPEC.md: ground rules 2 and 7, §2, §4, §7, the new §7.1, §8, §12 and §19.
#   Not in the patch (each would need your separate approval): any change to LyreBird's kill
#   paths, idle unload, GPU modes or performance mode; a GPU guard, incident handling or
#   breakers in LyreBird; any API, UI or launcher change beyond the job phase text; and any
#   import of, or call into, VoxPop.
#
# HOW TO APPLY (from Git Bash; in WSL the same paths are under /mnt/c/)
#   1. Read this file.
#   2. Quit LyreBird, so that no LyreBird engine or GPU worker is running.
#   3. git -C c:/repos/MusicPrompter apply --check c:/repos/VoxPop/patches/lyrebird-gpu-lease-v1.diff
#   4. git -C c:/repos/MusicPrompter apply c:/repos/VoxPop/patches/lyrebird-gpu-lease-v1.diff
#   5. Run LyreBird's tests with the commands its docs/SPEC.md §19 gives, for example:
#        MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/MusicPrompter/engine/py.sh -m pytest -q
#      (§19 writes c:/repos/LyreBird: use the folder LyreBird is in.)
#   6. Commit it in LyreBird. The commit is yours: this is a plain diff, not a format-patch.
#   7. Start LyreBird again. Once a LyreBird worker runs, VoxPop reports lyrebird_sharing: yes.
#   If step 3 fails because LyreBird has moved on from ${base:0:7}, don't edit LyreBird to fit:
#   VoxPop's build remakes the patch from a fresh clone of the new HEAD. If it fails while
#   LyreBird is still at ${base:0:7}, a Windows checkout may have given this file CRLF line
#   endings: apply an LF copy (sed 's/\r\$//' <this file> > lf.diff).
#
# HOW TO REVERT
#   Before committing: git -C c:/repos/MusicPrompter apply -R c:/repos/VoxPop/patches/lyrebird-gpu-lease-v1.diff
#   After committing: git -C c:/repos/MusicPrompter revert <the commit>
#   Until the patch is applied, VoxPop treats LyreBird as an app outside the lease (no_patch),
#   and VoxPop's foreign-GPU guard covers it.
#
# HOW IT WAS TESTED (fake workers only: no model was loaded, the real GPU lease directory was
# never opened, and LyreBird itself was never written to)
#   - LyreBird's fake suite, in a throwaway clone at ${base:0:7} with this diff applied. It
#     includes the new engine/tests/test_gpu_lease.py (C1-C6, C10) and the lease tests in
#     test_worker_fake.py (C7-C9) of VoxPop's SPEC §11.3.
#     ${tested:-Not yet run on exactly this tree: run tools/lyrebird_patch.sh test.}
#   - VoxPop's tools/lease_conformance.py: C3, C5 and C7 across this gpu_lease.py and VoxPop's
#     own lease client, in separate processes on a temporary lease directory.
#     ${conformance:-Not yet run on exactly this gpu_lease.py: run tools/lease_conformance.py.}
#
# RESIDUAL RISKS
#   - LyreBird still hard-kills where it did before: the command-timeout kill, stop then kill,
#     the retiring-worker kill, the cancel watchdog, PR_SET_PDEATHSIG, the sweep's SIGKILL and
#     the launcher's last-resort kill. A kill inside a GPU section can still wedge the card.
#   - When LyreBird's engine dies, PDEATHSIG kills its worker at once, so the lease is released
#     without waiting for the card's memory to settle. VoxPop's guard runs after any foreign
#     holder and sees memory that hasn't come back.
#   - A quit or unload can now also wait for VoxPop's current GPU section and the settle
#     (typically 2-3 s, at most 120 s). The launcher's ShutdownGrace (20 s, plus StdinGrace
#     10 s) and Unload (30 s) timeouts can cut that short; its last-resort kill then ends the
#     hold early.
#   - A follow-up patch (a SIGTERM drain, and no kill inside a GPU section) is your call.
#   - Any later change to the lease protocol is lease v2: a new patch to both apps, with your
#     approval.
EOF
}

cmd_make_diff() {
    local dir base parts hashes k idxdir tree wt_tree tested="" conformance="" line sha out
    dir=$(clone_dir)
    base=$(state_get "$dir" base)
    parts=$(saved_parts)
    [ -n "$parts" ] || die "no saved parts in $PARTS_DIR"
    [ "$(state_get "$dir" parts)" = "$parts" ] \
        || die "the clone holds parts '$(state_get "$dir" parts)', not '$parts': run 'prepare' again"
    hashes=" $(state_get "$dir" part_hashes) "
    for k in $parts; do
        [[ $hashes == *" $k:$(part_hash "$PARTS_DIR/part-$k.diff") "* ]] \
            || die "part-$k.diff changed since the clone was prepared: run 'prepare' again"
    done
    idxdir=$(mktemp -d)
    # shellcheck disable=SC2064
    trap "rm -rf '$idxdir'" EXIT
    tree=$(parts_tree "$dir" "$idxdir")
    wt_tree=$(worktree_tree "$dir" "$idxdir")
    [ "$wt_tree" = "$tree" ] \
        || die "the clone has changes that no part holds: save them with 'save-part' first"
    line=$(state_get "$dir" tested)
    if [ -n "$line" ] && [ "${line%% *}" = "$tree" ]; then
        tested="Result on exactly this tree: ${line#* }."
    fi
    if [ -f "$dir/$CONFORMANCE" ]; then
        sha=$(sha256sum "$dir/engine/lyrebird_engine/gpu_lease.py" | cut -d' ' -f1)
        line=$(cat "$dir/$CONFORMANCE")
        if [ "${line%% *}" = "$sha" ]; then
            conformance="Result on exactly this gpu_lease.py: ${line#* }."
        fi
    fi
    {
        cover_text "$dir" "$base" "$tree" "$tested" "$conformance"
        echo
        git -C "$dir" diff --binary --no-color --no-ext-diff --no-renames \
            --src-prefix=a/ --dst-prefix=b/ "$base" "$tree"
    } > "$idxdir/out.diff"
    # The cover text must not look like a patch to git apply, and the file must give the tree.
    if sed -n '/^diff --git /q;p' "$idxdir/out.diff" | grep -Eq '^(@@ |--- |\+\+\+ |GIT binary patch)'; then
        die "the cover text has a line that git apply could take for a patch"
    fi
    GIT_INDEX_FILE=$idxdir/check git -C "$dir" read-tree "$base"
    GIT_INDEX_FILE=$idxdir/check git -C "$dir" apply --cached "$idxdir/out.diff" \
        || die "the diff does not apply to $BASE"
    [ "$(GIT_INDEX_FILE=$idxdir/check git -C "$dir" write-tree)" = "$tree" ] \
        || die "the diff does not give the parts' tree"
    out=$DIFF_FILE
    mkdir -p "$(dirname "$out")"
    cp "$idxdir/out.diff" "$out.tmp"
    mv -f "$out.tmp" "$out"
    say "wrote $out ($(wc -l < "$out") lines; parts $parts; tree $tree)"
    [ -n "$tested" ] || say "warning: the fake suite has not passed on this tree yet (run 'test')"
    [ -n "$conformance" ] || say "warning: lease_conformance.py has not passed on this gpu_lease.py yet"
}

cmd_check_diff() {
    local run_tests=1 keep=0 arg dir idxdir tree wt_tree env rc=0 head status
    for arg in "$@"; do
        case "$arg" in
            --no-test) run_tests=0 ;;
            --keep) keep=1 ;;
            *) die "usage: check-diff [--no-test] [--keep]" ;;
        esac
    done
    [ -f "$DIFF_FILE" ] || die "no $DIFF_FILE: run 'make-diff' first"
    if grep -q $'\r' "$DIFF_FILE"; then
        die "$DIFF_FILE has CR line endings (a Windows checkout?): git apply would refuse it"
    fi
    [ "$(sed -n '1p' "$DIFF_FILE" | cut -c1-2)" = "# " ] || die "the diff does not start with its cover text"
    if sed -n '/^diff --git /q;p' "$DIFF_FILE" | grep -Evq '^(# .*|#|)$'; then
        die "the cover text has lines that aren't comment lines"
    fi
    dir=$(fresh_clone)
    idxdir=$(mktemp -d)
    git -C "$dir" apply --check "$DIFF_FILE" || die "the diff does not pass git apply --check on $BASE"
    say "git apply --check: passes on a fresh clone at $BASE"
    git -C "$dir" apply "$DIFF_FILE"
    tree=$(parts_tree "$dir" "$idxdir")
    wt_tree=$(worktree_tree "$dir" "$idxdir")
    [ "$wt_tree" = "$tree" ] || die "the diff applied gives tree $wt_tree, not the parts' $tree"
    say "applied: the tree is exactly b9f631f + parts $(saved_parts) ($tree)"
    git -C "$dir" apply -R --check "$DIFF_FILE" || die "the applied diff does not pass apply -R --check"
    say "git apply -R --check: passes (the revert works)"
    rm -rf "$idxdir"
    if [ "$run_tests" -eq 1 ]; then
        env=$(build_env "$dir")
        {
            echo "base=$(git -C "$dir" rev-parse HEAD)"
            echo "parts=$(saved_parts)"
            echo "env=$env"
            echo "from=$DIFF_FILE"
        } > "$dir/$STATE"
        ( VP_LB_CLONE=$dir; export VP_LB_CLONE; cmd_test ) || rc=$?
        [ "$rc" -eq 0 ] && say "LyreBird's fake suite passes on the diff: $(state_get "$dir" tested | cut -d' ' -f2-)"
    fi
    # LyreBird itself, read-only: would lb-apply's checks pass now?
    head=$(git -C "$SRC" rev-parse HEAD 2>/dev/null || echo unknown)
    status=$(git -C "$SRC" --no-optional-locks status --porcelain --untracked-files=all 2>/dev/null | head -n 5 || true)
    if [ "$head" != "$(git -C "$SRC" rev-parse --verify --quiet "$BASE^{commit}")" ]; then
        say "LyreBird itself (read-only): HEAD is $head, not $BASE: the patch must be remade"
    elif [ -n "$status" ]; then
        say "LyreBird itself (read-only): HEAD $BASE, but its tree has changes:"; printf '  %s\n' "$status" >&2
    elif git -C "$SRC" apply --check "$DIFF_FILE" 2>/dev/null; then
        say "LyreBird itself (read-only): HEAD $BASE, tree clean, git apply --check passes"
    elif git -C "$SRC" apply -R --check "$DIFF_FILE" 2>/dev/null; then
        say "LyreBird itself (read-only): the patch is already applied"
    else
        say "LyreBird itself (read-only): git apply --check FAILS there"
    fi
    if [ "$keep" -eq 1 ]; then say "kept $dir"; else rm -rf "$dir"; fi
    [ "$rc" -eq 0 ] || die "LyreBird's fake suite failed on the diff"
    say "check-diff: OK"
}

# LyreBird itself (lb-apply) -----------------------------------------------------------------------

real_target() {  # LyreBird's repository, or VP_LB_TARGET: a throwaway clone, to test the commands
    local target=${VP_LB_TARGET:-$SRC}
    case "$target" in
        "$SRC"|"$CLONE_PREFIX"*) ;;
        *) die "refusing $target: apply-real and test-real work on $SRC or a ${CLONE_PREFIX}* clone" ;;
    esac
    [ -d "$target/.git" ] || die "no git repository at $target"
    echo "$target"
}

patch_files() {  # <diff>: the paths it touches, sorted
    git apply --numstat "$1" | cut -f3 | sort
}

changed_files() {  # <repo>: the paths git status lists (no index refresh is written), sorted
    git -C "$1" --no-optional-locks status --porcelain --untracked-files=all | cut -c4- | sort
}

lyrebird_processes() {  # read-only: running LyreBird engines and workers (WSL), and LyreBird.exe
    local p cmd cwd out
    for p in /proc/[0-9]*; do
        cmd=$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null) || continue
        case "$cmd" in *lyrebird_engine*) ;; *) continue ;; esac
        cwd=$(readlink "$p/cwd" 2>/dev/null || true)
        case "$cwd" in "$CLONE_PREFIX"*|/tmp/vp-lyrebird-*) continue ;; esac   # our clones' tests
        echo "WSL pid ${p#/proc/}: ${cmd% }"
    done
    if [ -x /mnt/c/Windows/System32/tasklist.exe ]; then
        out=$(cd /mnt/c && /mnt/c/Windows/System32/tasklist.exe /FI "IMAGENAME eq LyreBird.exe" /FO CSV /NH 2>/dev/null \
            | tr -d '\r' | grep -i '^"LyreBird\.exe"' || true)
        [ -z "$out" ] || echo "Windows: $out"
    else
        say "warning: tasklist.exe isn't reachable (no WSL interop): only WSL processes were checked"
    fi
}

cmd_apply_real() {
    local target base head tmp running dirty expected changed
    target=$(real_target)
    [ -f "$DIFF_FILE" ] || die "no $DIFF_FILE: run 'make-diff' first"
    tmp=$(mktemp)
    # shellcheck disable=SC2064
    trap "rm -f '$tmp'" EXIT
    lf_copy "$DIFF_FILE" "$tmp"
    expected=$(patch_files "$tmp")
    base=$(git -C "$target" rev-parse --verify --quiet "$BASE^{commit}") \
        || blocked "$BASE is not a commit in $target"
    head=$(git -C "$target" rev-parse HEAD)
    [ "$head" = "$base" ] || blocked "LyreBird's HEAD is $head, not $BASE: the patch must be remade from a fresh clone of the new HEAD (never by editing LyreBird)"
    if git -C "$target" apply -R --check "$tmp" 2>/dev/null; then
        changed=$(changed_files "$target")
        [ "$changed" = "$expected" ] \
            || blocked "the patch looks applied in $target, but git status lists other files too:"$'\n'"$changed"
        say "the patch is already applied in $target (uncommitted, $(printf '%s\n' "$expected" | wc -l) files); nothing to do"
        return 0
    fi
    running=$(lyrebird_processes)
    [ -z "$running" ] || blocked "LyreBird is running; quit it first:"$'\n'"$running"
    dirty=$(changed_files "$target")
    [ -z "$dirty" ] || blocked "LyreBird's working tree is not clean:"$'\n'"$dirty"
    git -C "$target" apply --check "$tmp" || blocked "the patch does not pass git apply --check in $target"
    git -C "$target" apply "$tmp"
    git -C "$target" apply -R --check "$tmp" || die "applied, but git apply -R --check fails in $target"
    changed=$(changed_files "$target")
    [ "$changed" = "$expected" ] \
        || die "applied, but git status lists other files than the patch's:"$'\n'"$changed"
    say "applied to $target, uncommitted: $(printf '%s\n' "$expected" | wc -l) files"
    say "revert with: git -C $target apply -R $DIFF_FILE"
}

cmd_test_real() {
    local target tmp env summary rc=0 expected changed
    target=$(real_target)
    [ -f "$DIFF_FILE" ] || die "no $DIFF_FILE: run 'make-diff' first"
    tmp=$(mktemp)
    lf_copy "$DIFF_FILE" "$tmp"
    git -C "$target" apply -R --check "$tmp" 2>/dev/null \
        || { rm -f "$tmp"; die "the patch is not applied in $target: run 'apply-real' first"; }
    expected=$(patch_files "$tmp")
    rm -f "$tmp"
    env=$(build_env "$target")
    summary=$(mktemp)
    run_suite "$target" "$env" "$summary" "$@" || rc=$?
    say "LyreBird's fake suite in $target: $(cat "$summary")"
    rm -f "$summary"
    changed=$(changed_files "$target")
    if [ "$changed" != "$expected" ]; then
        say "git status in $target lists other files than the patch's:"
        printf '  %s\n' $changed >&2
        [ "$rc" -ne 0 ] || rc=1
    fi
    return "$rc"
}

cmd_path() { clone_dir; }

cmd_clean() {
    local keep="" d
    [ -L "$CURRENT" ] && keep=$(readlink -f "$CURRENT")
    for d in "$CLONE_PREFIX"* "$RUN_PREFIX"*; do
        [ -d "$d" ] && [ ! -L "$d" ] || continue
        [ "$d" != "$keep" ] || continue
        rm -rf "$d"
        say "removed $d"
    done
}

main() {
    local cmd=${1:-}
    [ $# -eq 0 ] || shift
    case "$cmd" in
        prepare) cmd_prepare "$@" ;;
        test) cmd_test "$@" ;;
        save-part) cmd_save_part "$@" ;;
        make-diff) cmd_make_diff "$@" ;;
        check-diff) cmd_check_diff "$@" ;;
        apply-real) cmd_apply_real "$@" ;;
        test-real) cmd_test_real "$@" ;;
        path) cmd_path ;;
        clean) cmd_clean ;;
        *) awk 'NR > 1 && /^set -euo/ {exit} NR > 1 {print}' "${BASH_SOURCE[0]}" >&2; exit 2 ;;
    esac
}

main "$@"
