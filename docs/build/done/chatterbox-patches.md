# chatterbox-patches: done

## What it builds
`engine/voxpop_engine/backends/chatterbox_patches.py` holds the Chatterbox parity patch set, `PATCH_VERSION = "chatterbox-parity-1"` (SPEC §15.3), ported from ChapterStream's `tools/chatterbox_server/server.py`, which was read but not changed. chatterbox 0.1.7's `t3.py`, `t3_hf_backend.py` and `tts.py` were read in ChapterStream's WSL environment to copy the signatures; nothing was imported or run.

It is a worker-side module (§8.15): the standard library and `voxpop_engine` only at module level. torch, chatterbox and perth are imported inside functions or passed in. It passes `gpu_worker.worker_module_problems()`, and a subprocess import loads no torch, chatterbox, perth or transformers.

- **P1** `enable_tf32(torch)`: sets both TF32 flags and returns them as read back.
- **P2** `watermarker_to_device(model)` and `require_perth()`: the load fails with `PatchError` if `perth.PerthImplicitWatermarker` is None, perth can't be imported, or there is no `perth_net`. Returns `"cuda"`.
- **P3–P5** `install_class_patches()`, at class level:
  - **Idempotent.** Each wrapper is marked `__voxpop_patch__ = "chatterbox-parity-1/<id>"`, so a second install leaves it alone.
  - **The original is kept** in `__voxpop_original__` and `__wrapped__`.
  - **All targets are checked before any change** (`target_problems`, which T1 can reuse): a missing target, a lost keyword or a foreign patch version raises `PatchError` and patches nothing.
  - **Status helpers:** `installed_patches()` and `original_method()`.
  - **P3:** `forward` always gets `output_attentions=False`, by keyword or by position.
  - **P4:** `capped_max_new_tokens(n, requested) = min(requested, max(200, round(n × 8)))`, with ChapterStream's exact condition.
  - **P5:** a `TokenHook` is installed where `alignment_stream_analyzer is None`.
- **`TokenHook`** returns `logits` itself and counts steps. It logs same-token runs of 10 or more (log only) and tracks `max_token_run`. It raises `GenerationCancelled` (a `protocol.CommandCancelled` with `at="section"`) at the first step after `should_stop()`, and also when an `on_step` callback raises `CommandCancelled`.
- **`CallWatch` and `watching()`** form the per-call context, held in a ContextVar, that P4 and P5 report into: requested and applied `max_new_tokens`, `speech_tokens`, `hit_token_cap`, `max_token_run` and `progress`.
- **P6** `cfg_weight_applied()`: on `chatterbox-en`, 0 or less becomes `1e-4`; other models are unchanged.
- **P7** `ConditionalsCache`, keyed by (model key, SHA-256 of the file's bytes):
  - `prepare` returns the entry and whether it was a hit; `release(owner)`, `forget`, `drop_model` and `clear` remove entries;
  - `builtin_conds()` captures the conditionals the model loaded with (`conds.pt`);
  - `activate_conds()` sets `model.conds` before `generate` and returns `conds_cache_hit`;
  - `reference_sha256()` hashes a reference file.
- **S1** `SAMPLER_DEFAULTS`, which equal the registry's ParamSpec defaults:
  - `generate_kwargs()` re-validates through `ModelInfo.validate_params` and refuses with `bad_request`, never clamping;
  - all six sampler values are always passed, and P6 is applied;
  - `generate_args()` adds `language_id` for `chatterbox-mtl-v2`.
- **S2** `seeded_generate()`: `no_grad`, then `manual_seed(seed)`, then at once `generate`. `check_seed()` refuses a null or out-of-range seed.
- **S3** `warm_up()`: `generate("Warming up.", exaggeration=0.5, cfg_weight=0.5)` with the built-in conditionals, under `no_grad`, unseeded and cancellable.
- **Composites:**
  - `apply_process_patches()`: P1, then P3–P5.
  - `apply_model_patches()`: P2, then the built-in conditionals, then S3.
  - `parity_generate()`:
    1. checks the text (1 to 1,000 characters), the seed and the parameters;
    2. applies P7, then P6 and S1, then S2 under a `CallWatch`;
    3. returns `ParityCall(wav, seed, args, kwargs, params_resolved, telemetry, notes)`.
  - `engine_telemetry()` gives §15.4's block plus `patch_version`.
  - `call_notes()` gives the §8.9.3 notes, for example `"max_new_tokens capped 1000 → 200"`.
- **Constants:** `ENGINE_TELEMETRY_FIELDS`, `PRECISION = "fp32_tf32"`, `HOST_MAX_CHARS` 1000 and `ENGINE_SAFE_CHARS` 350.

## Files
- `engine/voxpop_engine/backends/chatterbox_patches.py` (new)
- `engine/tests/test_chatterbox_patches.py` (new): 60 tests.
  - Stub `torch`, `perth` and `chatterbox.*` modules go into `sys.modules` through monkeypatch, one test at a time.
  - The stub classes are fresh for each test and copy 0.1.7's signatures and its decode loop. That loop builds the backend per `inference`, calls `step(logits, next_token=<last token>)` once per token and calls `forward(..., output_attentions=True)`. The stub English `generate` reproduces the `cfg_weight=0` CFG batch bug.
- `docs/build/spec-errata/chatterbox-patches.md`

## Acceptance: met
§15.12's T0 row passes against the stub modules:

| T0 item | Tests |
|---|---|
| `manual_seed` is the call immediately before `generate` | `test_s2_manual_seed_is_the_call_immediately_before_generate`. The record order is P7's `model.conds`, then `no_grad`, then `manual_seed`, then `generate`, with exactly one seed. |
| P4's formula, the floor of 200 and `min` with the request | `test_p4_formula` (10 cases); `test_p4_caps_t3_inference_by_the_text_tokens_as_passed` (the batch axis is ignored; pass-through when the inputs are absent, None or 0) |
| P6 maps 0 to `1e-4` for English only | `test_p6_*`: the stub's CFG crash happens without P6 and not with it; `chatterbox-mtl-v2` is untouched |
| P7 keys on SHA-256 | `test_p7_keys_on_the_reference_files_sha256`: a copy at another path is a hit; an edited file at the same path, or another model, is a miss |
| Out-of-range values are refused, never clamped | 17 bad parameters, 6 bad seeds, and the range ends passed through exactly. Nothing reaches torch or the model. |
| A text over 350 is refused by the engine | `test_text_limits_the_host_holds_1000_and_the_engine_350`: this unit's layer, the host's 1,000, the declared 350 and the real parser. The engine's own refusal is a follow-up for `pipeline-flow` (see errata). |
| `TokenHook` returns `logits` unchanged and raises on cancel | `test_p5_*`, plus the whole-call tests: a cancel at token 5 stops before a sixth token is sampled |

Applying the patches twice wraps once (`test_patches_applied_twice_wrap_once`):
- the second and third installs return `already` and leave the same function objects;
- `__wrapped__` is the original, one layer deep;
- the signature is unchanged;
- one P4 log line and one hook per call.

Also covered: the patches are class level (instances made before the install are patched), changed targets are refused atomically, the runaway reaches the token cap (`hit_token_cap`, `max_token_run` 199), and on `chatterbox-mtl-v2` the analyser is kept, P5 is skipped and P4 still applies.

## Tests (2026-12-09, about 22:40)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_chatterbox_patches.py`: **60 passed** in 4.6 s.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`: **1884 passed, 2 failed** in 386 s. Neither failure is in this unit's files.
  - **`tests/test_hygiene.py::test_no_sister_app_names_outside_docs`.** Two comments name the sister app:
    - `setup/make_icon.py:311` (unit `icon-mark`, file written 19:19);
    - `ui/src/kit/fields.tsx:130` (unit `kit-buttons-fields`, file written 22:05).

    Both were written before this unit started, and this unit may not edit either file.
  - **`tests/test_fake_device.py::test_concurrent_processes_append_whole_lines`.** It asserts that four uncoordinated processes overlap, so it depends on timing under load. It **passed when rerun** on its own, alongside this unit's tests and the worker-module scan (64 passed, with only the hygiene test failing).
- Fakes only. No model, GPU, real lease or paid API was touched.

*Decided by Claude:* the unit counts as done. Its acceptance criterion is met, and the two full-suite failures belong to other units. Holding it back would block `backend-chatterbox`, `env-parity` and the GPU windows. `skel-engine-media` was decided the same way.

## Decisions
All are in `docs/build/spec-errata/chatterbox-patches.md`. The main ones:
- **Location.** `backends/`, not `hosts/` (E2, D4).
- **`GenerationCancelled` subclasses `protocol.CommandCancelled`** (`at="section"`), so the host loop synchronises the GPU and reports `cancelled` even if the adapter doesn't catch it.
- **The cancel flag.** The hook finds the call through a ContextVar `CallWatch`: `should_stop`, for example `lambda: ctx.cancel_requested`. 0.1.7 rebuilds the backend in every `inference`, so each call gets a fresh hook.
- **`conds_cache_hit`.** It is false only for the first generate to use conditionals that the latest prepare computed.
- **P7's cache** is keyed by the file's bytes, and voice keys own its entries, so `forget_voice` can `release` them.
- **S3.** A failed warm-up fails the load; ChapterStream swallowed it. The multilingual model warms up with `language_id="en"`.
- **Seeds.** A null seed is refused at the host too.
- **The engine's 350-character refusal** is left to `pipeline-flow`.

## Dependency follow-ups (step 0a)
- **Done: `registry`'s** "the host adapters … must call `ModelInfo.validate_params`". For the parity host, `generate_kwargs` (used by `parity_generate`) does it.
- **Left: `protocol-loop` and `gpu-worker-host`** have no follow-ups addressed to this unit. Their `backend-chatterbox` items stay with `backend-chatterbox`: `create_adapter`, `reserved_mb` without CUDA, `oom_markers`, numpy samples, `unload(keys, req_id=None)` and `selfcheck(host)`. Their other items are for `gpu-worker-faults`, `worker-client`, `arbiter`, `dev-scripts`, the registry owner, and the owner and SPEC.

## Follow-ups
- **backend-chatterbox** (wire the set in `backends/chatterbox.py`):
  - **`load`:**
    1. `cp.apply_process_patches()` before `ChatterboxTTS.from_local(...)`. P1 must come before the first model is built; the call is idempotent, so it is safe on every load.
    2. After the build: `cp.apply_model_patches(model, model_info, should_stop=lambda: ctx.cancel_requested, log=...)`.
    3. Keep `.builtin`, `.watermark_device` and `.tf32`; `.warmup_s` becomes `Loaded.warmup_s`.
    4. Map `PatchError` to `HostError("load", ...)`.
  - **`precision()`** returns `cp.PRECISION`.
  - **`prepare`:** `cache.prepare(model, model_key, inputs["ref_audio"][0], owner=voice_key)`.
  - **`forget_voice`:** `cache.release(voice_key)`.
  - **`unload`:** `cache.drop_model(key)`.
  - **`generate`:**
    1. Call `cp.parity_generate(model, model_info, text=job.text, seed=job.seed, params=job.params, conds=job.conditioning or <builtin>, should_stop=lambda: ctx.cancel_requested, on_step=lambda w: ctx.progress(w.progress or 0.0), tf32=..., watermark_device=...)`.
    2. Then `ctx.gpu_done()`, then `wav.squeeze(0).cpu().numpy().astype(numpy.float32)`.
    3. Report `call.telemetry`, the §15.4 block, and set `Generated.notes = call.notes`.

    `job.params` may carry `seed`; `generate_kwargs` accepts it.
  - **T1 `--selftest`:** `cp.target_problems() == []`, then `cp.install_class_patches()` and `cp.installed_patches()` all true, then no CUDA context.
- **pipeline-flow:** the engine's 350-character refusal (`bad_request`, details `{"field": "text", "limit_chars": 350}`) and its test. This closes the last T0 item at the engine layer.
- **icon-mark and kit-buttons-fields (or the `m0-fake-exit` sweep):** reword the comments at `setup/make_icon.py:311` and `ui/src/kit/fields.tsx:130` so they don't name the sister app. Until then `tests/test_hygiene.py` fails the full suite.
- **fake-device owner:** `test_concurrent_processes_append_whole_lines` assumes four processes overlap. Under load they may not, so make it deterministic, for example with a start barrier.
- **Owner and SPEC:**
  - change §15.3 and §15.12 to `backends/`;
  - define `conds_cache_hit` in §15.4;
  - state that `GenerationCancelled` is a `CommandCancelled`;
  - state that a failed S3 warm-up fails the load;
  - state the multilingual warm-up's `language_id`.
