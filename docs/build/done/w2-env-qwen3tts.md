# w2-env-qwen3tts: done
Built the `qwen3tts` resolved environment (python 3.12.13, torch 2.12.1+cu130, torchaudio 2.11.0+cu130, qwen-tts 0.1.1, transformers 4.57.3, accelerate 1.12.0; 1,800+ lines of hashes) and `tools/spike/spike_qwen3tts.py`.

Files: setup/envs/qwen3tts/{requirements.in,requirements.lock.txt,env.lock.json}, tools/spike/spike_qwen3tts.py. Edited (see errata 1): setup/setup-engine.sh (`index_args`), setup/env_tools.py (DEFAULTS row, lock-write fallback).

Tests (all rc 0): `qwen3tts lock`; `qwen3tts` (built from the hashed lock, standard check pass, incl. `no_cuda_context` and `cuda_arch sm_120`); `qwen3tts --check` (quick + standard all pass); spike `--help`. Also checked `cut_reference` on synthetic audio. No GPU touched. Note: running `lock` again re-resolves floating deps and made the env stale; the second build (warm cache) fixed it. Do not re-lock after building without rebuilding.

Decisions: docs/build/spec-errata/w2-env-qwen3tts.md.

Follow-ups taken: from window2-steps, the spike contract (`--job`/`--result`, result also on failure, SIGTERM exit, `cuda_fatal`, rest_s before VmRSS) and cutting r01 at the end of sentence two (estimate, recorded in notes). Left: none for this unit.
Follow-ups: w2-env-chatterbox-v3 and w2-env-voxcpm2 may reuse `indexes`/`index_strategy` in their env.lock.json. The spike script has not run against a real model (GPU window's job); the `generate_voice_clone` call and `dtype=` kwarg follow qwen-tts 0.1.1's docstrings. `envcheck --mode full` for qwen3tts not exercised here.
