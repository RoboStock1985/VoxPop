# run-engine errata
- SPEC 4.2 step 4 / 14: "lock stamp" and "lock's SHA-256" are not defined in 4.2. Decision: stamp = `envs/control/voxpop-env.json` field `env_lock_sha256`; lock = `<repo>/setup/envs/control/env.lock.json` (as env_tools.py and envcheck.py do). Parsed with sed, no python needed. A missing stamp or lock is `env_mismatch`.
- SPEC 2.6 "every environment built so far": defined as each directory under `<app home>/envs` (read-only listing, real or VOXPOP_HOME) plus `control`, excluding `tools`; each must have `setup/envs/<key>/env.lock.json`.
- 14.3 scan: comment lines skipped; `uv pip install` allowed only with `--no-deps`; any pip/uv install line naming chatterbox is rejected.
- The error message's repo path is `$REPO` (derived from the script location), equal to /mnt/c/repos/VoxPop in the standard checkout.
