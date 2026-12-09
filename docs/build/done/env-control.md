# env-control: done
Built: torch-free `control` environment (30 hashed distributions) and `voxpop_engine.envcheck` (stdlib only: stamp, python, distributions, files [full], sys_path, imports, no_cuda_context, no_torch).
Files: setup/envs/control/{requirements.in,requirements.lock.txt,env.lock.json}, engine/voxpop_engine/{__init__.py (docstring only),envcheck.py}; edited setup/setup-engine.sh (standard/full checks now run envcheck in the env's interpreter with CWD engine; `--full-check` option; quick stays in env_tools.py) and setup/env_tools.py (DEFAULTS for control).
Tests (all rc 0): `setup-engine.sh control lock`; `control` (built, standard check pass); `control --full-check` (2101 RECORD hashes + interpreter manifest pass); `tools --check` (standard check via envcheck, pass). Also `control --check` pass.
Decisions: docs/build/spec-errata/env-control.md.
Follow-ups: tools env is not rebuilt (no change needed); `--full-check` on an up-to-date env runs full silently (output discarded, failure dies); weights/cuda_arch/ctranslate2/watermarker checks belong to later units.
