# env-resolved: done
Built: `resolved` env support in setup/setup-engine.sh (`<env> lock`, `<env>`, `--check`, `--force`; build steps 1-7 with move-aside and rollback), env_tools.py (`lock-write`, `stamp`, `check`). setup/tools.in and tools.lock.txt moved to setup/envs/tools/requirements.in and requirements.lock.txt; env.lock.json written (sorted keys, LF). download-models.sh now builds `tools` through setup-engine.sh (builds only if `--check` fails).
Tests (all rc 0): `setup-engine.sh tools lock`; `setup-engine.sh tools` (rebuilt on exact CPython 3.12.13, stamp pass, old env deleted; second run "up to date"); `download-models.sh --check` shows all nine models present.
Decisions/errata: docs/build/spec-errata/env-resolved.md.
Follow-ups: the engine unit should replace the interim check with voxpop_engine.envcheck; uv_project/clone kinds and sources not built; `--full-check`/`--rebuild-check` not implemented; env.lock.json indexes are not yet passed from the file to uv.
