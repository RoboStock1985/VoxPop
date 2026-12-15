#!/usr/bin/env bash
# T1 (SPEC 9.7.2): every environment's self-check, or the ones named.
#   MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/selfcheck.sh [control chatterbox nq]
# Per environment: the fake loop on that interpreter, then (not for control) the real imports,
# or for control that `import torch` fails. Each check prints the worker's one JSON line; then
# one summary line per environment. Exit 0 when all pass, 1 when any fails, 2 on a bad name.
# Fakes and imports only: no model, no lease, no GPU work.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOME_DIR="${VOXPOP_HOME:-$HOME/.local/share/voxpop}"
export PYTHONDONTWRITEBYTECODE=1
cd "$HERE" || exit 1

ENVS=("$@")
[[ ${#ENVS[@]} -eq 0 ]] && ENVS=(control chatterbox nq)
for e in "${ENVS[@]}"; do
    case "$e" in control|chatterbox|nq) ;; *) echo "selfcheck.sh: unknown environment '$e' (control, chatterbox, nq)" >&2; exit 2 ;; esac
done

TMP="$(mktemp -d /tmp/vp-selfcheck-XXXXXXXX)"
trap 'rm -rf -- "$TMP"' EXIT
FAILED=0

line() {  # line <host> <env> <mode> <state> <name> <detail>
    printf '{"schema": 1, "kind": "selfcheck", "host": "%s", "env": "%s", "mode": "%s", "checks": [{"name": "%s", "state": "%s", "detail": "%s"}], "result": "%s"}\n' \
        "$1" "$2" "$3" "$5" "$4" "$6" "$([[ $4 == pass ]] && echo pass || echo fail)"
}

for env in "${ENVS[@]}"; do
    PY="$HOME_DIR/envs/$env/bin/python"
    steps=()
    ok=1
    if [[ ! -x "$PY" ]]; then
        line "$env" "$env" fake fail environment "no interpreter at $PY; run setup/setup-engine.sh $env"
        steps+=('{"name": "fake", "result": "fail"}')
        ok=0
    else
        if [[ "$env" == nq ]]; then module=nq_worker; args=(--device cpu); host=nq
        else module=gpu_worker; host=chatterbox; args=(--host chatterbox); fi
        home="$TMP/$env-fake"; mkdir -p "$home"
        # 1. fake loop (no lease: the lease directory is a throwaway)
        out="$(CUDA_VISIBLE_DEVICES="" VOXPOP_GPU_LEASE_DIR="$TMP/lease" \
            "$PY" -m "voxpop_engine.$module" "${args[@]}" --home "$home" --fake --selfcheck 2>"$TMP/err")"
        code=$?
        if [[ -n "$out" ]]; then echo "$out"; else line "$host" "$env" fake fail fake_loop "no report line: $(head -c 300 "$TMP/err" | tr -d '"\n\')"; fi
        if [[ $code -eq 0 ]] && grep -Eq '"result": ?"pass"' <<<"$out"; then steps+=('{"name": "fake", "result": "pass"}')
        else steps+=('{"name": "fake", "result": "fail"}'); ok=0; fi
        if [[ "$env" == control ]]; then
            # 3. control has no torch
            if "$PY" -c "import torch" >/dev/null 2>&1; then
                line control control fake fail torch_absent "import torch succeeded in control"
                steps+=('{"name": "no_torch", "result": "fail"}'); ok=0
            else
                line control control fake pass torch_absent "import torch fails"
                steps+=('{"name": "no_torch", "result": "pass"}')
            fi
        else
            # 2. real imports
            home="$TMP/$env-real"; mkdir -p "$home"
            out="$(PYTORCH_NVML_BASED_CUDA_CHECK=1 CUDA_VISIBLE_DEVICES="" VOXPOP_GPU_LEASE_DIR="$TMP/lease" \
                "$PY" -m "voxpop_engine.$module" "${args[@]}" --home "$home" --selfcheck 2>"$TMP/err")"
            code=$?
            if [[ -n "$out" ]]; then echo "$out"; else line "$host" "$env" real fail real_imports "no report line: $(head -c 300 "$TMP/err" | tr -d '"\n\')"; fi
            if [[ $code -eq 0 ]] && grep -Eq '"result": ?"pass"' <<<"$out"; then steps+=('{"name": "real", "result": "pass"}')
            else steps+=('{"name": "real", "result": "fail"}'); ok=0; fi
        fi
    fi
    joined="$(IFS=,; echo "${steps[*]}")"
    printf '{"schema": 1, "kind": "selfcheck_summary", "env": "%s", "steps": [%s], "result": "%s"}\n' \
        "$env" "$joined" "$([[ $ok -eq 1 ]] && echo pass || echo fail)"
    [[ $ok -eq 1 ]] || FAILED=1
done
exit $FAILED
