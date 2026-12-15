# w2-env-voxcpm2: done

## Built
- `voxcpm2` environment (resolved, Python 3.12.13, torch 2.12.1+cu130, voxcpm 2.0.3, 168 distributions)
  from a hashed lock; built at `~/.local/share/voxpop/envs/voxcpm2`; standard check passes, with
  `No CUDA context: torch.cuda.is_initialized() is false`.
- `tools/spike/spike_voxcpm2.py`: lazy imports (`--help` touches nothing); loads from the job's snapshot
  with `enable_denoiser=False`, `device="cuda:0"`; ultimate cloning (prompt audio + transcript + the same
  audio as reference); seed by `torch.manual_seed`; p01 in sentence pieces of at most 300 chars; writes
  `out_wav` per line and the result JSON also on failure; SIGTERM handled; `cuda_fatal` for CUDA errors;
  `optimize` override honoured.

## Files
- setup/envs/voxcpm2/requirements.in, requirements.lock.txt, env.lock.json (with `reviewed`)
- tools/spike/spike_voxcpm2.py
- Also edited (not this unit's, see errata 2-3): setup/env_tools.py, engine/voxpop_engine/envcheck.py
- docs/build/spec-errata/w2-env-voxcpm2.md

## Tests (all run, no GPU)
- `setup-engine.sh voxcpm2 lock`: wrote env.lock.json.
- `setup-engine.sh voxcpm2`: built, standard check pass (after the locked_set fix).
- `setup-engine.sh voxcpm2 --check`: pass.
- `spike_voxcpm2.py --help` in the env: rc 0. A job with no snapshot writes a result with `error.kind` load.
- engine tests test_envs, test_setup_scripts, test_env_clone: 23 passed.
The spike's GPU path was NOT run (not a gpu unit); it is untested against the real model.

## Decisions
See errata. Key: torch by wheel URL in the lock; optimize is on by default so attempt 2 is a real change.

## Follow-ups
- Done from dependencies: the "voxcpm2: say optimize is on by default in notes" follow-up (script writes it
  to `notes`); spike contract (job/result, SIGTERM, cuda_fatal, rest_s before VmRSS).
- Left for w2-env-qwen3tts / chatterbox-v3 owners: the URL-requirement `locked_set` fix is already in both
  check modules; they can use the same URL form for cu130 torch.
- Left for window-2 runner: `jit_s` is null for voxcpm2; the first real run may need `context_mb` from
  nvidia-smi (best effort, null if unavailable).
- No `.venv` hash check of sdist build requirements (setuptools unhashed): owner may want `--no-build` later.
