# Errata: w2-env-voxcpm2

1. **§14.4/§14.5: the cu130 torch cannot come from a PyPI-only lock.** `setup-engine.sh` compiles and
   syncs with `--index-url https://pypi.org/simple` only, and PyPI's torch is not `+cu130`. Decision:
   `requirements.in` names torch 2.12.1+cu130 and torchaudio 2.11.0+cu130 (parity's torchaudio) by
   wheel URL on download.pytorch.org; uv writes `torch @ <url> --hash=sha256:...` into the hashed lock
   and `uv pip sync --require-hashes` accepts it. No change to setup-engine.sh. Other units with a cu130
   torch can do the same.
2. **Lock checks only understood `name==version`.** `setup/env_tools.py::locked_set` and
   `engine/voxpop_engine/envcheck.py::locked_set` skipped URL requirements, so the distributions check
   failed ("torch: have 2.12.1+cu130, locked None"). Decision: both now read the version from a wheel
   URL (`%2B` decoded to `+`). These are other units' files, edited minimally because the acceptance
   criterion needs it; an idempotent edit in case another env unit made the same one.
3. **env_tools.py `DEFAULTS`** had no `voxcpm2` entry (lock-write indexes it by env). Added one:
   imports voxcpm, torch, numpy, soundfile; forbid ctranslate2 and faster-whisper (§14.1 rule 2);
   `host_env` PYTORCH_CUDA_ALLOC_CONF and PYTORCH_NVML_BASED_CUDA_CHECK (§14.8).
4. **§17.5 "its seed argument":** voxcpm 2.0.3's `generate` has none. The script calls
   `torch.manual_seed` and `torch.cuda.manual_seed_all` with the job's seed before each call.
5. **§17.5 "optimize off if it is on by default":** it is on by default (`optimize=True` in
   `VoxCPM.__init__`, which torch.compiles and runs a warm-up generate in the constructor). So attempt 1
   is the stock settings with optimize on and attempt 2 is a real change. Both are recorded in `notes`.
   Consequence: the JIT compile is inside `load_s`, so `jit_s` is null.
6. **§17.5 "pieces at sentence ends, as its documentation advises":** the documentation gives no
   length. Decision: whole sentences packed up to 300 characters (PIECE_CHARS), joined in order.
7. **sdist-only dependencies** (antlr4-python3-runtime, argbind, crcmod, jieba, oss2) build at sync with
   uv's isolated build (setuptools fetched unhashed). Each setup.py was read and is plain; listed in
   `reviewed`.
