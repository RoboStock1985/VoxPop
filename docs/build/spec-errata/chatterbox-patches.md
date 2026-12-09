# chatterbox-patches: SPEC errata and decisions

These were decided while the owner was away ("make sensible decisions without asking"); the owner should review them.

- **§15.3, §15.12: where the module lives.** The SPEC says `voxpop_engine/hosts/chatterbox_patches.py`. It is `voxpop_engine/backends/chatterbox_patches.py`, as §8.15 and plan D4 and E2 say. It is a worker-side module: only the standard library and `voxpop_engine` at module level. torch, chatterbox and perth are imported inside functions, or passed in.
- **§15.12 T0, "a text over 350 is refused by the engine".** The engine's 350 check lives in the scheduler (M0-PLAN #65, `pipeline-flow`), which this unit doesn't own. This unit covers the worker side:
  - the host's 1,000-character backstop (`check_text`, run inside `parity_generate`);
  - the declared 350 (`registry.capability_facts(...)["safe_chars"]`);
  - the real host parser accepting 351 characters and refusing 1,001.

  The engine-side refusal and its test are a follow-up for `pipeline-flow`.
- **§15.12 T0, "manual_seed is the call immediately before generate".** This is split with `backend-chatterbox`:
  - this unit provides `seeded_generate` and `parity_generate` and tests them against stubs;
  - the adapter must call `parity_generate`, which keeps the order: P7's `model.conds`, then `no_grad`, then `manual_seed`, then `generate`.
- **§15.3 P5, `GenerationCancelled`.** The SPEC doesn't define it elsewhere. It is a subclass of `protocol.CommandCancelled` with `at="section"`. If the adapter lets it through, the host loop's existing `except CommandCancelled` still synchronises the GPU and sends `cancelled`, as §15.4 asks.
- **§15.3 P5, "the host's cancel flag".**
  - **How the hook finds the flag.** The hook reads the current call from a `CallWatch` held in a ContextVar. `should_stop` is the flag, for example `lambda: ctx.cancel_requested`. An optional `on_step` turns a `CommandCancelled` from `ctx.step()` into `GenerationCancelled`.
  - **A fresh hook per call.** 0.1.7 builds a new `T3HuggingfaceBackend` in every `T3.inference`, because it sets `self.compiled = False` first. So every call gets a fresh hook bound to its own watch.
  - **Counting.** The cancel check runs before a step is counted, so `speech_tokens` counts only tokens actually sampled.
- **§15.3 P5, runs.**
  - **What the hook sees.** 0.1.7 passes `next_token` = the previously sampled token (`generated_ids[0, -1].item()`), which is the start token at step 0. So the final token sampled is never seen, and a runaway to a cap of N shows `max_token_run` N−1.
  - **Differences from ChapterStream's watcher.** That watcher kept only the last 50 tokens and reset its maximum after each run. VoxPop counts runs incrementally with no 50-token cap and keeps the call's overall `max_token_run` (§15.4).
  - **Logging.** Log only: once when a run reaches 10, and once when it ends or is still going when the call ends.
- **§15.3 P3, positional `output_attentions`.** ChapterStream only sets the keyword. VoxPop also replaces it when it is passed positionally; the position comes from the original method's signature. 0.1.7 always passes it by keyword, so parity is unchanged.
- **§15.3 P4.** ChapterStream's condition is copied exactly: the patch applies only when `text_tokens` is not None and `max_new_tokens` is truthy, both passed by keyword (0.1.7's `inference` is keyword-only). `text_tokens.shape[-1]` already counts the start and stop tokens. The CFG copy is on the batch axis, so it doesn't change the count.
- **§15.3 P3–P5, "once per process, idempotent".**
  - **Marked per method.** Each wrapper carries `__voxpop_patch__ = "chatterbox-parity-1/<id>"`, rather than the module keeping a flag. A second install sees the mark and leaves the method alone ("wraps once").
  - **The original is kept.** `__voxpop_original__` holds it, as does `__wrapped__`, so `inspect.signature` still shows 0.1.7's parameters.
  - **Checked before any change.** All three targets are checked first (`target_problems`, which T1's self-test can reuse): each must exist, take its keyword and carry no other patch version. Any problem raises `PatchError` and patches nothing.
- **§15.3 P2.** The load fails when `perth.PerthImplicitWatermarker` is None, as the SPEC says. It also fails when perth can't be imported, or when the model's watermarker has no `perth_net` (a dummy watermarker). `watermark_device` is the device type read back after the move: `"cuda"` for `cuda:0`.
- **§15.3 P7 and §8.7.3: two caches.**
  - **The host's cache.** It is a per-model LRU keyed by `voice_key`, built by `gpu-worker-host`.
  - **P7's cache.** `ConditionalsCache` is keyed by (model key, SHA-256 of the file's bytes as the host reads them), as §15.6 asks. Voice keys own its entries, so the adapter's `forget_voice` can `release(voice_key)` and nothing stays in memory after the host evicts the voice.
  - **Exaggeration.** `voice.prepare` carries none, so the prepare uses 0.5 (0.1.7's default and the ParamSpec default). 0.1.7's `generate` rebuilds `conds.t3` in place whenever a call's exaggeration differs, so every call gets its own value and the output doesn't change.
- **§15.4 `conds_cache_hit`.** The SPEC doesn't define it beyond "whether P7 reused cached conditionals". Decided: it is true unless this generate is the first to use conditionals that the latest `voice.prepare` computed. A prepare miss marks the entry fresh; the first generate, or a prepare hit, clears that. The built-in voice is always a hit.
- **The built-in voice.**
  - It is captured at load (`builtin_conds`) as P7's entry `(model key, "builtin")`. A generate without a voice, and S3's warm-up, activate it, because an earlier voice leaves `model.conds` pointing at itself.
  - A model that loads without built-in conditionals fails the load, because the registry declares `default_voice: true`.
- **S3, the warm-up.**
  - **A failure fails the load.** ChapterStream swallowed a failed warm-up. VoxPop lets it fail the load, so an OOM or a CUDA error is classified at the load and not at the first take.
  - **Unseeded,** as in ChapterStream. Every real call is seeded, so the warm-up can't change a take.
  - **The multilingual model.** `chatterbox-mtl-v2` has `warmup: true` in the registry, but ChapterStream never warmed it up. Its warm-up passes `language_id="en"`.
  - **Cancel.** The warm-up runs under a `CallWatch`, so a cancelled `load` stops it at the next token.
- **§15.5, S2.** A null seed is refused at the host too (`bad_request`, field `seed`), never replaced by a random one. The range is 0 to 2³²−1.
- **§0 rule 3, refused and never clamped.**
  - `generate_kwargs` checks the parameters again with `ModelInfo.validate_params`, as the registry unit's follow-up asked. A refusal is `bad_request` with details `{"field": "params", "param": <key>, ...}`, the same shape the protocol parser uses.
  - All six sampler values are always passed, so chatterbox's own defaults (`min_p` 0.05, `top_p` 1.0) never apply (S1).
  - P6 is the one documented change: `cfg_weight` 0 becomes 1e-4 on `chatterbox-en`. The range is 0–1, so only 0 maps. The requested and applied values are both recorded, with a note.
- **§15.4, the multilingual model.** P4 still applies to `chatterbox-mtl-v2`, at class level as in ChapterStream. P5 doesn't, because it has an analyser. So its `speech_tokens`, `hit_token_cap` and `max_token_run` are null.
- **Extras added.**
  - `ENGINE_TELEMETRY_FIELDS`, §15.4's block, gains `patch_version`.
  - `call_notes` gives the §8.9.3 `notes` strings, for example `"max_new_tokens capped 1000 → 200"`.
  - `PRECISION = "fp32_tf32"` is the adapter's §8.9.3 `precision` under P1.
