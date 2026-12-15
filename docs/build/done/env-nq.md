# env-nq: done
Built the torch-free `nq` environment (48 hashed distributions, built at ~/.local/share/voxpop/envs/nq) and added the `ctranslate2` and `weights` checks to `voxpop_engine.envcheck`.

## Files
- setup/envs/nq/{requirements.in, requirements.lock.txt, env.lock.json}
- engine/voxpop_engine/envcheck.py (added `check_ctranslate2`, `check_weights`, `WEIGHT_MODELS`)
- setup/env_tools.py (DEFAULTS["nq"], host_env passthrough; see errata 3)
- docs/build/spec-errata/env-nq.md

## Tests (all rc 0, run in this order)
- `setup-engine.sh nq lock`: wrote lock, files unchanged on re-run.
- `setup-engine.sh nq`: built, standard check pass; re-run reports up to date.
- `setup-engine.sh nq --full-check`: pass. Direct `envcheck --mode full`: 6336 RECORD hashes, interpreter manifest, 10 weight files re-hashed against MANIFEST.json, all pass (stamp `full_check` pass).
- `engine/selfcheck.sh nq`: fake and real both pass; no libcuda mapped, ctranslate2 4.9.2, int8 on CPU.
No GPU used, no model loaded.

## Follow-ups
- Dependency follow-ups: none were addressed to this unit beyond the weights/ctranslate2 checks noted in env-control's done file (done here); `watermarker`/`cuda_arch` remain for the chatterbox unit.
- For chatterbox unit: add its row to `WEIGHT_MODELS`/`WEIGHT_FILES` in envcheck.py (§14.9 table) so its `weights` check runs.
- A mid-session failed rebuild (a null byte in envcheck.py from my own edit) rolled back correctly to the prior env; fixed.
