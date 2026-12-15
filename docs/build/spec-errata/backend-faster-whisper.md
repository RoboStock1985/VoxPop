# Spec errata: backend-faster-whisper

Unit: the faster-whisper adapter, the NQ judge (`engine/voxpop_engine/backends/faster_whisper.py`,
`engine/tests/test_backend_faster_whisper.py`). Claude made these decisions while the owner was
away ("make sensible decisions without asking"). The owner should review them.

The real faster-whisper 1.2.1 source was read, without importing it, from a Windows Python
install outside VoxPop: `WhisperModel.__init__` and `transcribe` (their signatures and defaults),
`VadOptions`, `collect_chunks`, and the `Word`, `Segment` and `TranscriptionInfo` classes.
Nothing was imported or run from it.

## 1. §16.2: the `transcribe` table leaves out four arguments
- **Problem:** §16.2 says every argument is passed explicitly "so a library default can't change
  the judge silently". But faster-whisper 1.2.1's `transcribe` has four arguments the table
  doesn't list:
  - `log_progress` (default `False`);
  - `max_new_tokens` (default `None`), which can change the output;
  - `language_detection_threshold` (default `0.5`);
  - `language_detection_segments` (default `1`).
- **Decision:** all four are passed explicitly, at 1.2.1's defaults, so the call carries all 34
  arguments besides `audio`.
  - The judge's `settings` is exactly the keyword arguments passed (in JSON form, see 2), plus
    `random_seed: 0`.
  - A test checks that the keywords are exactly 1.2.1's parameters. It also checks they differ
    from the defaults only in `language` and the four §16.2 sets in bold.
  - §16.2 writes `patience`, `length_penalty` and `repetition_penalty` as `1.0`; the library's
    defaults are the int `1`. They are the same value, and the judge records `1.0`.

## 2. §16.2 / §16.3: `vad_parameters` in the call and in the judge
- **Problem:** the judge stores `max_speech_duration_s: null` ("no limit"), but the library needs
  `float("inf")`. Passing `None` would fail inside `get_speech_timestamps`.
- **Decision:**
  - `judge_settings()` keeps the JSON form, with `null`.
  - `transcribe_kwargs()` turns that `null` into `inf`.
  - `neg_threshold: null` stays `None`, which is the library's own meaning ("threshold − 0.15").
  - The values equal 1.2.1's `VadOptions` defaults. Each call gets fresh copies of every list
    and dict.

## 3. §16.2 vs §8.7.1: the warm-up
- **Problem:** the registry marks both NQ models `warmup: true`, and §8.7.1 says `load` then ends
  with one short warm-up call on the device, so that a library that initialises lazily fails in
  `load`. CTranslate2 loads cuBLAS and cuDNN lazily. §16.2's list of calls has no warm-up.
- **Decision:** `load` ends with the warm-up when the model's `warmup` is true, in both
  placements. The warm-up is:
  1. `set_random_seed(0)`;
  2. `transcribe(<1 s of float32 zeros at 16 kHz>, <the judge's keywords with vad_filter=False>)`;
  3. the generator consumed, and the output discarded.
- **Why the VAD is off:** with it on, silence leaves nothing to encode (1.2.1's `collect_chunks`
  returns empty audio), so the device would never run.
- **The seed** is set before the warm-up as before every `transcribe`. The next real call sets it
  again, so a warm-up can't change seeded output (§8.7.1).
- **Result:** the tests' "exactly §16.2's calls in order" includes this one warm-up per `load`.
  A failure in the warm-up fails the `load`, and the model is dropped.

## 4. §16.3: where the judge's versions come from
- **Problem:** §16.3 takes `onnxruntime_version` and `av_version` "from the nq lock", but there
  is no `nq` environment or lock yet. Also, the versions must be known at `ready`, before
  anything is imported.
- **Decision:** every version field is read at start-up from the installed distributions'
  metadata (`importlib.metadata`), which imports nothing:
  - `faster-whisper`, `ctranslate2` and `av`;
  - `onnxruntime`, or `onnxruntime-gpu` if that is what's installed;
  - on CUDA only, `nvidia-cublas-cu12` and `nvidia-cudnn-cu12`. A CPU judge has them null even
    when they are installed.

  What is installed is what runs, and the environment's `env_lock` self-check ties the installed
  versions to the lock.
- **Enforcement:** `load` imports the libraries and refuses (`load`, naming
  `setup/setup-engine.sh nq`) when either:
  - `faster_whisper.__version__` isn't `1.2.1`, or `ctranslate2.__version__` isn't `4.9.2`; or
  - either differs from what `ready` reported (for example, missing metadata).

  The judge is then always what ran.

## 5. §16.3: `gpu_name` "as the driver reports it"
- **Decision:** read once when the GPU adapter is built (before `ready`) from WSL's
  `nvidia-smi --query-gpu=name --format=csv,noheader -i 0`. This is NVML in a child process, so
  the worker gets no CUDA context and opens no device.
  - If it can't be read, the GPU worker doesn't start (`StartupError`, reason `backend`). A judge
    without the name would silently be a different judge.
  - The CPU placement never runs `nvidia-smi`.

## 6. §8.9.3: the telemetry names
- **Decision:**
  - `device` is `cpu` or `cuda:0`.
  - `precision` is `int8` or `fp16`, the open enum's names. The judge keeps CTranslate2's
    `compute_type`, `float16`.
  - `vram_method` is `none` or `device_delta`.

## 7. §8.7.1 / §8.9.3: GPU memory figures
- **`vram_model_mb`** (GPU): the card's used memory after the `load` (warm-up included) minus
  before it. Both readings come from `nvidia-smi`, inside the section. If a reading fails, the
  figure is null and a warning is logged; the load still succeeds.
- **`reserved_mb()`** (the process total): the sum of the loaded models' deltas. It is an
  estimate, because WSL's `nvidia-smi` can't report memory per process. It is null if any delta is
  null, and always null on CPU.
- **`vram_peak_mb` for `asr.transcribe` is null in both placements.** Measuring it needs two
  `nvidia-smi` runs (about 0.1–0.5 s each in WSL) inside the timed call. That would inflate
  `transcribe_s` and the RTF, the very figures the probe uses to choose a placement. See the
  follow-ups.

## 8. §8.9.2: `vad` and `segments`
- **`vad`:** faster-whisper 1.2.1 returns only `info.duration_after_vad`. It logs the speech
  intervals at DEBUG level but never returns them.
  - **Decision:** `vad` is `{"speech_s": info.duration_after_vad (6 decimals), "intervals": null}`.
    §8.9.2 lets M0 leave the VAD's detail out, and gate v0 reads only `speech_s`.
  - Getting the intervals would mean an extra VAD pass, or patching the library, and the judge
    makes no calls beyond §16.2's.
- **`segments`:** the seven statistics of §8.9.2's example: `start_s`, `end_s`, `text`,
  `avg_logprob`, `no_speech_prob`, `compression_ratio` and `temperature`. Numbers become Python
  floats.
  - The segment `text` is trimmed of surrounding whitespace, as in the example.
  - `id`, `seek`, `tokens` and `words` aren't repeated.
- **Words:** exactly as returned, with the leading space and the values untouched (numpy scalars
  included). The host trims, drops and validates them (§8.9.2).

## 9. §16.2 `language`
- **Decision:** the judge always passes its fixed `"en"`. Any other `job.language` is refused
  with `bad_request` (`details.field: language`) before any call, so a judge never runs under
  other settings. The parser already limits these models to `en`, so this is a second guard.

## 10. Cancel and progress (`cancel: "step"`)
- **`ctx.step()`** runs at five points:
  - before the imports;
  - before the construction;
  - before the warm-up;
  - before each judging call (never between the seed and `transcribe`);
  - after each segment.
- A cancelled call's generator is closed. A `load` cancelled or failing after the construction
  drops the model.
- **Progress:** after each segment, its `end` divided by `info.duration`, then 1.0. `load`
  reports no progress, because the models declare only `transcribe`.

## 11. §8.12.3: CTranslate2's errors
- **Decision:** `oom_markers` are `MemoryError` (a CPU `std::bad_alloc`), `"out of memory"`,
  `"CUBLAS_STATUS_ALLOC_FAILED"` and `"CUDNN_STATUS_ALLOC_FAILED"`.
  - `classify_exception` checks them before the CUDA markers. So "CUDA failed with error out of
    memory" is `oom`, not the fatal `cuda`.
  - A missing cuBLAS ("Library libcublas.so.12 is not found or cannot be loaded") is `load`, not
    fatal. The warm-up is where it surfaces.
  - Anything else from the library goes up unchanged, for the host to classify.
  - A failed import becomes `load`, naming `setup/setup-engine.sh nq`.

## 12. §14.9 / §8.7.1: the missing-file error
- **Decision:** checked before anything is imported. Files are only stat'ed (symlinks followed),
  never opened. Each case is a `load` error, not fatal:
  - **`VOXPOP_MODELS` unset:** "\<key\> is not installed: VOXPOP_MODELS is not set, so there is no
    model cache to load it from. In WSL run: setup/download-models.sh --only \<name\>".
  - **No lock entry:** "is not installed: setup/models.lock.json has no entry …".
  - **Folder missing:** "\<key\> is not installed: \<folder\> is missing. In WSL run: …".
  - **One of the five files missing** (`config.json`, `preprocessor_config.json`, `model.bin`,
    `tokenizer.json`, `vocabulary.json`): "\<key\> is missing \<file\> (\<path\>). In WSL run: …".
- `details` is `{"missing": <path or name>, "fix": "setup/download-models.sh --only <name>"}`.
- `installed` (`ready.models`) keeps §8.6's meaning: the folder exists.
- The two snapshots on disk (read 2026-12-09) hold exactly the five files that §14.9 lists.

## 13. Construction
- **Decision:** exactly §16.2's keyword arguments per placement. There is no `files`,
  `revision` or `download_root`, and the GPU placement has no `cpu_threads`. The snapshot path is
  passed as a `str`, because CTranslate2 takes no `Path`.

## 14. `python -m voxpop_engine.nq_worker` imports itself twice (fixes a bug in a dependency)
- **Problem:** the worker runs as `__main__`. This adapter needs `nq_worker.AsrAdapter`,
  `TranscribeJob` and `Transcript`, so importing `voxpop_engine.nq_worker` by name loaded a
  second copy of the module.
  - The running worker's `isinstance(adapter, AsrAdapter)` then refused the adapter: "did not
    return an AsrAdapter", reason `backend_missing`.
  - So the real NQ worker could never start.
  - The nq-worker-fake tests built the host in process, so they never saw this.
- **Decision (within this unit's files):** before its import, `faster_whisper.py` registers the
  running `__main__` under `voxpop_engine.nq_worker`.
  - It does this only when `__main__`'s spec is that module and the name isn't already taken.
  - Elsewhere (tests, the engine, a TTS host's self-check) it does nothing.
  - The real-mode worker test fails without it.
- **Owner of `nq_worker.py`:** do this in `nq_worker.py` itself, or move the adapter contract
  into `backends/__init__.py` as `TtsAdapter` is. Then drop the shim here (see the done file).

## 15. Unverified: whether `set_random_seed(0)` really repeats a fallback transcript
- **Problem:** §16.2 says `ctranslate2.set_random_seed(0)` before every `transcribe` makes the
  temperature fallback, which samples, repeatable.
  - CTranslate2 samples on its worker thread, which lives as long as the model.
  - From memory of CTranslate2's source, its random generator may be thread-local and seeded only
    once, when first used. In that case, re-seeding wouldn't reset a thread that already sampled.
  - This could not be checked here: there is no real library, and only CTranslate2's compiled
    binaries are installed anywhere on this machine.
- **Decision:** the call is made exactly as §16.2 says. The probe (T2) should check that, in one
  worker process, two transcriptions of a take that triggers the fallback give the same
  transcript (see follow-ups).
