# backend-chatterbox: done

## What it builds
`engine/voxpop_engine/backends/chatterbox.py` is the real backend of the `chatterbox` host (SPEC §15.2–§15.6, §15.9, §15.12; §8.7).

**What it may import, and when.** It is a worker-side module (§8.15): only the standard library, numpy and soundfile at module level.
- torch is imported by `create_adapter`, at start-up step 8.
- chatterbox and perth are imported by the first `load`.
- A subprocess import loads no torch, chatterbox, perth, transformers or librosa.

Every parity change comes from `chatterbox_patches` (`chatterbox-parity-1`); this module only drives the library with them.

### `create_adapter(host, *, app_home, models_root, log, environ=None)`
- It returns a `ChatterboxAdapter`, which is a `backends.TtsAdapter`. Any host other than `chatterbox` raises `AdapterMissing`.
- Before importing torch it sets four variables, without overwriting existing values: `PYTORCH_NVML_BASED_CUDA_CHECK`, `HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE` and `HF_HUB_DISABLE_TELEMETRY`.
- `gpu_worker.build_host` finds it through `backends/`.

### `ChatterboxAdapter`
- **`ready_fields()`.** It reports torch's version, the NVML-based `cuda_available` (which creates no context) and `cuda_initialized`. It also reports `patch_set` and `adapter_version`.
- **`installed()`.** True only when every file `from_local` reads is in the pinned snapshot. The files are only stat'ed.
- **`load`:**
  1. The snapshot is checked first. A missing folder or file, or no `VOXPOP_MODELS`, fails with `load` ("not installed") and names the download command.
  2. P1 and P3–P5 are applied.
  3. The model is built with `from_local(<snapshot>, "cuda")`, as `ChatterboxTTS` or `ChatterboxMultilingualTTS`. `from_pretrained` is never called, and no voice-conversion model is built.
  4. The model must render at the registry's 24 kHz.
  5. P2, the built-in conditionals and the S3 warm-up follow. The warm-up can be cancelled.
  6. It returns `Loaded`, where `vram_model_mb` is the memory reserved after the load minus before it.
- **When a load fails:**
  - A `PatchError` is reported as `load`.
  - A failed or cancelled load keeps nothing: the model reference is dropped, the finished frames of the traceback are cleared, then `gc.collect()` and `empty_cache()` run.
  - After a CUDA error nothing is touched, because that error is fatal.
- **`unload(keys, req_id=None)`.** It drops the models and their P7 entries.
- **`prepare`:**
  - It needs exactly one reference file that soundfile can decode; otherwise `voice_invalid`.
  - The file is passed to the library unchanged.
  - P7 is keyed on (model, SHA-256), and `voice_key` owns the entry.
  - It returns `(PreparedConds, size in MiB)`.
- **`forget_voice(model_key, voice_key)`.** It drops only that model's entries that no other voice holds.
- **`generate`:**
  1. It calls `parity_generate`. That checks the text (1 to 1,000 characters), the seed and the parameters, refusing and never clamping. It then runs P7, P6 and S1, and S2: `no_grad`, `manual_seed`, then `generate`.
  2. At each token it calls `ctx.step()` and `ctx.progress()`.
  3. On a cancel it synchronises, then raises `GenerationCancelled`, which reports `cancelled` at `section`.
  4. Otherwise it calls `torch.cuda.synchronize()`.
  5. It reads `vram_peak_mb` from `max_memory_reserved()`, which was reset when the call began.
  6. It converts the samples with `wav.squeeze(0).cpu().numpy().astype(float32)`, at `model.sr`, with no gain change.
  7. It returns `ChatterboxGenerated`:
     - `engine` holds §15.4's block plus `patch_version`;
     - `notes` holds `call_notes`;
     - the block is also logged, one line per take.
- **Extra checks in `generate`.** Each fails before anything runs:
  - conditionals that aren't this model's are `voice_unknown`;
  - a `params.seed` must equal the call's seed;
  - V2's `language_id` must match the command's language.
- **Fixed properties.** `precision` is `fp32_tf32`, `device` is `cuda:0`, `vram_method` is `torch_reserved`, and `oom_markers` is `("CUDA out of memory",)`.
- **No CUDA context before the first load.** `reserved_mb`, `synchronize`, `free_memory` and `has_cuda_context` never create one.

### T1
- **`selfcheck(host)`**, for `gpu_worker --selfcheck` in real mode. It installs nothing. It checks:
  - the imports, with their versions;
  - chatterbox 0.1.7;
  - the Perth watermarker;
  - the signatures: P3–P5's targets, plus every library call the adapter makes (`LIBRARY_CALLS`);
  - `sm_120`;
  - that torch has no CUDA context.
- **`python -m voxpop_engine.backends.chatterbox --selftest`** (§15.12).
  - It checks the imports, chatterbox 0.1.7 and the signatures. It installs P1 and P3–P5 at class level twice; the second install changes nothing. It then checks there is no CUDA context.
  - It prints one JSON line and exits 0 or 5 (2 for a bad command line).

## Files
- `engine/voxpop_engine/backends/chatterbox.py` (new)
- `engine/tests/test_backend_chatterbox.py` (new): 47 tests.
  - **The stubs.** Stub `torch`, `perth` and `chatterbox.*` modules go into `sys.modules` through monkeypatch, one test at a time.
    - The stub classes are fresh for each test and copy 0.1.7's signatures. They were checked read-only against the installed sources in ChapterStream's environment; nothing was run there.
    - The stub `torch.cuda` fails any call that would create a CUDA context before a model is built.
  - **Two tests drive the adapter through the real host.** They use the real-mode parser, `HostLoop` and `TtsHost`, in this process and with no lease.
- `docs/build/spec-errata/backend-chatterbox.md`

## Acceptance: met
| Item | Tests |
|---|---|
| `manual_seed` is the call immediately before `generate` | **`test_manual_seed_is_the_call_immediately_before_generate`:** for a prepared voice and for the built-in voice, the entry before `generate` is `("manual_seed", seed)`, and the one before that is `no_grad`. There is one seed per call, and that voice's conditionals are active. `cuda.synchronize` follows as soon as `no_grad` exits. **`test_the_host_loop_drives_the_adapter_end_to_end`:** the same order for every seeded `tts.generate` sent through the real parser and loop. |
| The host refuses text over 1,000 characters | **`test_the_host_refuses_text_over_1000_characters`:** 1,001 and 5,000 characters are `bad_request` with `details.field` `text` and `limit_chars` 1000. Empty and blank texts are refused too. Nothing reaches `manual_seed`, `generate` or `inference`. **`test_the_host_takes_exactly_1000_characters`:** 1,000 characters run, and the real host parser accepts 1,000 and refuses 1,001. |
| Every §15.4 telemetry field is reported | **`test_every_engine_telemetry_field_is_reported`:** `engine` has exactly the ten fields plus `patch_version`, with the expected values: P4's 1000 → 200, 18 speech tokens, a run of 12, P6's 0 → 1e-4, `conds_cache_hit` false then true, TF32 and the CUDA watermark. Also checked: the matching notes, the log line equal to the block, and a runaway that hits the cap. **`test_multilingual_v2_*`:** V2 has no hook, so its hook fields are null. |

Also covered:
- the module rules: worker-side imports and no model library;
- step 8 through `gpu_worker.build_host`;
- `installed()`;
- the order P1 → `from_local` → P2 → S3;
- a failed load: no Perth watermarker, another sample rate, out of memory, a cancel, a CUDA error. The model is gone after `gc`, checked with weak references;
- P7: a copy of the reference is a hit, an edited one is a miss, and the file is never changed;
- unusable references;
- `forget_voice` per model;
- float32 samples, unchanged, that reproduce for the same seed;
- 9 bad parameters or seeds, refused;
- `not_loaded` and `voice_unknown`;
- a cancel at the next token, which synchronises first (directly and through the loop);
- V2's `language_id` rule;
- the self-check: a pass, each of 7 failures, and a failed import;
- the self-test, in process with the stubs, and as a subprocess with no torch (exit 5, one JSON line).

**Mutation check.** Removing the adapter's two `synchronize()` calls made 3 tests fail; the file was then restored byte for byte.

## Tests (2026-12-09, about 23:55)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_backend_chatterbox.py`: **47 passed** in 9.9 s.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`: **2060 passed, 1 failed** in 594 s.
  - The one failure is `tests/test_hygiene.py::test_no_sister_app_names_outside_docs`. It flags the two comments already reported by `chatterbox-patches` and `nq-worker-fake`: `setup/make_icon.py:311` and `ui/src/kit/fields.tsx:130`.
  - Both files belong to other units, and this unit may not edit them. This unit's two files pass the scan.
- Fakes only. No model, GPU, real lease or paid API was touched. ChapterStream's environment was only read, to compare signatures.

*Decided by Claude:* the unit counts as done. Its acceptance criterion is met, and the one full-suite failure belongs to other units. `chatterbox-patches` was decided the same way.

## Decisions
All are in `docs/build/spec-errata/backend-chatterbox.md`. The main ones:
- **The §15.4 engine block** travels as `ChatterboxGenerated.engine`, plus a log line, because `done` has no field for it yet.
- **`patch_set` and `adapter_version`** are added to `ready_fields()`.
- **The T1 self-test** lives in `backends/`. "The expected signatures" means the parameters VoxPop relies on.
- **Exactly one reference file**, which soundfile must be able to decode.
- **`forget_voice` works per model**, not through `release(voice_key)`.
- **V2's `language_id`** must equal the command's language. A `params.seed` must equal the seed.
- **The adapter synchronises** before converting the samples, and before letting a cancel through.
- **A failed load clears its traceback's frames**, so its memory can be freed. A CUDA error is left untouched.

## Dependency follow-ups (step 0a)
**`chatterbox-patches` → `backend-chatterbox`.** All done, with two changes:
- **`load`:** done. `apply_process_patches` runs before `from_local`. Then `apply_model_patches(..., should_stop=lambda: ctx.cancel_requested, log=...)`. The adapter keeps `builtin`, `watermark_device` and `tf32`, and `warmup_s` becomes `Loaded.warmup_s`. A `PatchError` is `HostError("load")`.
- **`precision()`:** done; it returns `cp.PRECISION`.
- **`prepare`:** done; it calls `cache.prepare(..., owner=voice_key)` on the single reference.
- **`unload`:** done; it calls `cache.drop_model`.
- **`forget_voice`:** done, but changed. It releases the voice for that model only; `release(voice_key)` would also drop another model's entry (see the errata).
- **`generate`:** done. `parity_generate` gets every argument the follow-up listed. It reports `call.telemetry` and `call.notes`.
- **Changed: who calls `ctx.gpu_done()`.** The host already calls it once the adapter returns, so the adapter synchronises itself and doesn't call it.
- **T1 `--selftest`:** done. It checks `target_problems() == []`, then installs the patches, checks that `installed_patches()` are all true, and checks that there is no CUDA context.

**`gpu-worker-host` → `backend-chatterbox`.** All done:
- `create_adapter` returns a `TtsAdapter`;
- `models_root` is set;
- `reserved_mb` never initialises CUDA;
- `oom_markers` is set;
- the samples are numpy float32;
- the method is `unload(keys, req_id=None)`;
- the module has `selfcheck(host)`.

**No others.** `protocol-loop` has no follow-ups addressed to this unit.

## Follow-ups
- **`gpu-worker-host`'s owner** (`gpu_worker.py`, or the next unit allowed to edit it):
  - **`done`:** add the adapter's `engine` to `tts.generate`'s `done`, for example `getattr(out, "engine", None)`. Until then §15.4's block reaches only the host log.
  - **`ready`:** copy `patch_set` and `adapter_version` from `adapter.ready_fields()` into `ready`. §12.5.2 reads `patch_set` and `host_version` from there.
  - **`TtsHost._load`'s failure path:** `raise failure from None` still sets the error's `__context__` to the original exception. That exception's frames hold the failed call's tensors. Clear them, for example with `failure.__context__ = None` or `traceback.clear_frames`, so `free_memory` after an `oom` can free them. This adapter already does it for its own loads.
- **`worker-client` and `pipeline-flow` (take-writer):**
  - once `done.engine` exists, record it with the take;
  - store `patch_version` as the recipe's `patch_set`;
  - consider flagging `hit_token_cap` (a likely runaway).
- **`env-parity`.** Run the real T1 in the cloned `chatterbox` environment, from `engine/`:
  - `python -m voxpop_engine.backends.chatterbox --selftest`;
  - `python -m voxpop_engine.gpu_worker --host chatterbox --home <tmp> --selfcheck`.

  Both should pass with no CUDA context. Two things were not testable here against the real torch 2.12.1+cu130:
  - whether `torch.cuda.get_arch_list()` lists `sm_120` without a context. There is a fallback to `torch._C._cuda_getArchFlags()`;
  - whether importing torch or chatterbox maps `libcuda.so`. This adapter's row only reports it, but `gpu_worker`'s `no_cuda_context` row fails on it.
- **`w1-parity-smoke` (GPU).** The first real `load`, `voice.prepare` on `r01`, and `tts.generate`. Check:
  - `vram_model_mb` and `warmup_s`;
  - that `generate`'s output dtype converts as expected;
  - `model.sr` = 24,000;
  - the telemetry log line.
- **`pipeline-flow`:** the engine's 350-character refusal is still open (from `chatterbox-patches`).
- **`icon-mark` and `kit-buttons-fields` (or the `m0-fake-exit` sweep):** reword `setup/make_icon.py:311` and `ui/src/kit/fields.tsx:130`, so `test_hygiene` passes.
- **Owner and SPEC:**
  - §8.9.3: add `engine` (object or null) to `tts.generate`'s `done`;
  - §8.5: add `patch_set` and the adapter version to `ready`;
  - §15.12: change the T1 module path to `backends/`;
  - §8.7.3: Chatterbox takes exactly one `ref_audio`;
  - §15.9: V2's `language_id` must match `language`.
