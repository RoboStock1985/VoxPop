# Errata folded into SPEC §15 and §16

Files edited: `docs/build/m1-planning/spec-work/15.md`, `docs/build/m1-planning/spec-work/16.md` (only).
Started 2026-12-22. Status values: **applied**; **partly** (only the part in §15–§16, the rest is
cross-section); **cross-section** (nothing of it falls in §15–§16; reported for the owning
section); **no change** (already in spec or superseded, checked); **rejected**; **code follow-up**.

## Progress note (for a resumed run)

- [x] errata read and code checked (22 errata files; backends/chatterbox*.py, backends/faster_whisper.py,
  nq.py, nq_worker.py, textnorm.py, registry.py, scheduler.py, settings.py, worker_client.py,
  tools/probe_rules.py, tools/nq_probe.py, tools/gpu_window.py, capabilities/chatterbox.json,
  fixtures golden/ and nq/20261216-w1/)
- [x] §15 edits (15.md done; rows below)
- [x] §16 edits (16.md done; rows below)
- [x] ledger complete (147 rows, counts and summaries below)

## Ledger

| Errata file and item | Kind | Status | Where | Note |
|---|---|---|---|---|
| backend-chatterbox.md 1a (engine block: carrier, log line, notes) | spec_gap | applied | §15.4 step 6 | Return as `ChatterboxGenerated.engine`, one `chatterbox: <model> telemetry <json>` line per take, `call_notes` strings listed; owner-review marker. The contract (block on `done`) is kept: see 1b. |
| backend-chatterbox.md 1b (engine block doesn't reach `tts.generate`'s `done`) | code_followup | code follow-up | §15.4 step 6, §8.9.3 | gpu_worker.py:615-655 drops `out.engine`; protocol `DONE_FIELDS` has no `engine` (followups-open.md:43, :45). SPEC §15.4 stays the contract. |
| backend-chatterbox.md 3 (T1 self-test module, output, checks) | spec_change | applied | §15.12 | Module `voxpop_engine.backends.chatterbox`; JSON report shape, exit 0/5/2, the five checks; marker. |
| backend-chatterbox.md 4 ("the expected signatures") | spec_gap | applied | §15.12 | Leading positionals in order, keywords by name; P3–P5 targets and `LIBRARY_CALLS`; marker. |
| backend-chatterbox.md 5 (`selfcheck(host)` rows) | spec_gap | partly | §15.12 | Rows, no install, arch-list source and gpu_worker's `env_lock`/`no_cuda_context` stated under §15.12. The §9.7.2 item 2 sentence is cross-section. |
| backend-chatterbox.md 6a (load: `from_local` only, files stat'ed first, `conds.pt` required) | spec_gap | applied | §15.2 | Both models' file lists, stat before import, `conds.pt` required, `load` error naming the download command, `installed` needs every file, `chatterbox.vc` imported (class only) added to the VC *Decided here:*; markers. |
| backend-chatterbox.md 6c (`Cangjie5_TC.json` not needed for a V2 load) | spec_change | partly | §15.2 | §15.2 says the load list is §14.9's less `Cangjie5_TC.json` and why. The §14.9 row edit is cross-section. |
| backend-chatterbox.md 7 (another rate fails the load) | spec_gap | applied | §15.2 | `model.sr` vs registry `sample_rate`; marker. |
| backend-chatterbox.md 9 (one soundfile-decodable reference, no limits, exaggeration 0.5) | spec_change | applied | §15.6, §15.3 P7 | Replaced "reads any format librosa can"; `voice_invalid` details; P7 prepares with `exaggeration=0.5`; markers. |
| backend-chatterbox.md 10 (`forget_voice` per model) | spec_gap | applied | §15.3 P7 | Entries held by voice keys; only that model's unheld entries dropped; `cache_mb` = tensor bytes; marker. |
| backend-chatterbox.md 11 (V2 `language_id` must match `language`) | spec_gap | applied | §15.9 | `bad_request` with `details.param` `language_id`, never changed; marker. |
| backend-chatterbox.md 12 (seed only in the command's `seed`) | spec_gap | applied | §15.5 | `params.seed` refused, `params_resolved.seed` filled, null/out-of-range refused at host; marker. |
| backend-chatterbox.md 13 (who synchronises; peak reading) | already_in_spec | no change | §15.4 step 5 | Checked: chatterbox.py:484-512 matches §15.4 step 5, §8.9.3, §8.10. |
| backend-chatterbox.md 14 (progress and cancel through P5) | spec_gap | applied | §15.3 P5, §15.4, §15.8 | Hook order (cancel check, count, host step, `progress` = steps ÷ cap, an estimate); V2 reports no progress. Code follow-up: registry.py:306-313 declares `progress ["synthesize"]`, `cancel "step"` for V2 too; §15.8 now states V2's as `[]` and `call`. |
| backend-chatterbox.md 15 (what the adapter imports at start-up) | spec_gap | applied | §15.2 | torch only, the four `setdefault` variables, NVML-based `cuda_available`, `is_initialized()` guards; marker. |
| backend-chatterbox.md 16 (the parity adapter's OOM markers) | spec_gap | partly | §15.4 | Bullet added in §15.4 (marker). The §8.12.3 first-bullet text is cross-section. |
| backend-chatterbox.md 17 (load notes reach only the log) | spec_gap | applied | §15.3 | Load log line format; `load`'s `done` has no `notes`; recipe records the patch set; marker. Related code follow-up: `ready` lacks `patch_set`, so recipes' `patch_set` is null (followups-open.md:43, :45). |
| backend-chatterbox.md 18 (engine holds 350, host 1,000) | already_in_spec | no change | §15.4 step 1, §15.8 | Checked; the refusal-code aside is folded under pipeline-flow / chatterbox-patches (§15.8 row). |
| window1-steps.md 11 (D13: when the kit counts) | spec_change | partly | §15.10 | §15.10 states `parity-v1-builtin` on the built-in conditionals without an accepted kit (marker). The §17.4 `preflight` row is cross-section. |
| window1-steps.md 16 (patch telemetry, `hit_token_cap`, `speech_tokens` null) | code_followup | code follow-up | §15.4, §15.10 | Same as backend-chatterbox 1b / w1-golden 4: gpu_worker.py:644-655 omits `engine`. |
| window1-steps.md 19 (r01 with a kit) | spec_change | applied | §15.6 | Kit file never changed; trimmed mono 24-bit WAV copy as `ref_audio`; marker. |
| window1-steps.md 27 (M0 judge's transcripts in `nq_cpu`) | spec_gap | partly | §15.10 | `wer`/`cer` row says window 1's transcripts come from `nq_cpu` into `judge-m0.json` (marker). The §17.4 `nq_cpu` row is cross-section. |
| window-baseline-kit.md 16 (r01 trim recorded, file never changed) | spec_change | partly | §15.6 | §15.6 now says the window cuts a copy to kit-check's `trim` span (via window1-steps 19). The §17.3 sentence is cross-section. |
| w1-golden.md 3 (runs A and B bit-identical) | already_in_spec | no change | §15.10 | Checked: tol_m = max(floor, 3 × p90) gives the floors; class decided from samples (§17.7). The measured class is folded under w1-decide 7. |
| w1-golden.md 4 (`hit_token_cap`, `speech_tokens` null) | code_followup | code follow-up | §15.4, §15.10 | gpu_worker/`DONE_FIELDS` should carry `engine`; §15.10 "Stored" records that `parity-v1-builtin` took them from the host log. |
| w1-golden.md 5 (renders over full scale written clipped) | already_in_spec | no change | §15.10 | Checked: rule 1 asks only finite and non-empty; takes use §13.4.5's encode gain. |
| registry.md §8.6/§15.7 seed: a range and a param | spec_gap | applied | §15.7 | Bullet under the table: `ModelInfo.seed` range and optional `int` ParamSpec, role `other`, default null. |
| registry.md D6: where `capabilities/<engine>.json` is read from | code_followup | code follow-up | §15.8 | registry.py:411 reads `<repo>/capabilities/`; the file is `engine/voxpop_engine/capabilities/chatterbox.json` (D6). §15.8 states D6's location. |
| registry.md D6: the manifest's format and what it offers | spec_gap | partly | §15.8 | §15.8 points to the file, says its `capabilities` override the provisional values and the offer rule. The format paragraph is §8.6's (cross-section). |
| registry.md Unspecified ModelInfo values chosen | spec_gap | partly | §15.8, §16.2 | ModelInfo paragraphs added to §15.8 and §16.2. For V2, §15.8 states `progress []`, `cancel call` (§15.4), not the registry's values (code follow-up, see backend-chatterbox 14). The §8.6 `max_chars` row is cross-section. |
| window2-steps.md 18 (Chatterbox V3's "parity's settings") | spec_gap | cross-section | §17.5 | §15.7's defaults already match the registry's; nothing in §15 changes. |
| w1-parity-smoke.md 2 (patch telemetry null) | code_followup | code follow-up | §15.4 | Same as backend-chatterbox 1b. |
| pipeline-flow.md §6.9 vs §15.8 (350 limit) | spec_change | partly | §15.8 | Safe call length row: 400 `text_too_long`, counted on NFC text without fault tokens; marker (with chatterbox-patches). The §6.9 `text` row is cross-section. |
| w1-decide.md 1a (registry reads a folder that doesn't exist) | code_followup | code follow-up | §15.8 | registry.py:411 should be `Path(__file__).resolve().parent / "capabilities"`, JSON shipped with the package; until then the engine serves 120 s / 180 s / `not_run`. |
| w1-decide.md 1b (manifest location and format) | spec_gap | partly | §15.8 | Location pointer in §15.8. The §8.6 format paragraph and §19 module-map row are cross-section. |
| w1-decide.md 2 (`exaggeration` affects pace, not style) | already_in_spec | no change | §15.7, §15.8 | Both controls stay hidden as §17.7 says; owner question left for the owner (not a SPEC change). |
| w1-decide.md 4 (measured times) | spec_change | applied | §15.8 | 64 s and 137 s with their rules and sources; V2 58 s / 80 s; markers. |
| w1-decide.md 6 (golden manifest `parity-v1-builtin`) | spec_change | applied | §15.10 | "What" and "Stored": builtin reference, provisional, `repeats`, `self_check_b_against_a`, determinism, null verdicts, token telemetry from the host log; markers. §17.1's evidence line is cross-section. |
| w1-decide.md 7 (determinism class) | spec_change | applied | §15.8 | `seed_reproducible` with the pair counts and judge; marker. |
| window-rules.md 1 (90th percentile method) | spec_gap | applied | §15.10 | Linear interpolation, cells with m in both runs, `per_cell` duration table; marker. |
| window-rules.md 2 (condition 2) | spec_gap | applied | §15.10 | All three metrics, n − 3, missing = outside, inclusive with `math.isclose`; marker. |
| window-rules.md 3 (condition 1's terms) | spec_gap | applied | §15.10 | `finite` flag and `duration_s` > 0; null `max_gap_s` reads as 0; marker. |
| window-rules.md 4 (conditions 4 and 5 before they exist) | spec_gap | applied | §15.10 | `not_run`; state `fail` / `not_measurable` / `pass`; marker. |
| window-rules.md 8 (the golden pairs) | spec_gap | partly | §15.10 | Cell key `<item>-s<attempt>` stated in §15.10. The pair definitions are §17.7's (cross-section). |
| chatterbox-patches.md module location | spec_change | applied | §15.3 | `backends/chatterbox_patches.py`, worker-side module rule; marker. |
| chatterbox-patches.md T0: a text over 350 is refused by the engine | spec_change | applied | §15.8, §15.12 | §15.8 row says 400 `text_too_long`; T0 row names the code and the host's 1,000 backstop. |
| chatterbox-patches.md T0: `manual_seed` immediately before `generate` | already_in_spec | no change | §15.4 | Checked: chatterbox.py:494 calls `parity_generate` (conds, `no_grad`, seed, `generate`). |
| chatterbox-patches.md P5: `GenerationCancelled` | spec_gap | applied | §15.4 | A `CommandCancelled` with `at: "section"`; marker. |
| chatterbox-patches.md P5: the host's cancel flag | spec_gap | applied | §15.3 P5 | `CallWatch` in a `ContextVar`, fresh hook per `T3.inference`, cancel check before counting; marker. |
| chatterbox-patches.md P5: runs | spec_gap | applied | §15.4 `max_token_run`, §15.3 P5 | No 50-token window, N − 1 at a cap, logging once at 10 and at the end; markers. |
| chatterbox-patches.md P3: positional `output_attentions` | spec_gap | applied | §15.3 P3 | Marker. |
| chatterbox-patches.md P4 | spec_change | applied | §15.3 P4 | Shape counts start/stop tokens, CFG copy on the batch axis; ChapterStream's keyword condition; marker. |
| chatterbox-patches.md P3–P5: once per process, idempotent | spec_gap | applied | §15.3 | `__voxpop_patch__` mark, `__voxpop_original__`/`__wrapped__`, all targets checked first, `PatchError`; marker. |
| chatterbox-patches.md P2 | spec_gap | applied | §15.3 P2, §15.4 table | perth import and `perth_net` failures; `watermark_device` read back; marker. |
| chatterbox-patches.md P7 and §8.7.3: two caches | spec_change | applied | §15.3 P7 | `exaggeration=0.5`, P7 cache vs the host's LRU, ownership by voice keys; marker. |
| chatterbox-patches.md `conds_cache_hit` | spec_gap | applied | §15.4 table | Marker. |
| chatterbox-patches.md the built-in voice | spec_gap | applied | §15.4 step 3, §15.3 P7 | Entry (model key, `"builtin"`), re-set each call; load fails without it; marker. |
| chatterbox-patches.md S3, the warm-up | spec_change | applied | §15.3 S3, §15.9 | Failure fails the load, unseeded, cancel at the next token (English), V2 warmed with `language_id="en"`; markers. |
| chatterbox-patches.md §15.5, S2: null seed refused at the host | already_in_spec | no change | §15.5 | Checked; the host refusal sentence was added with backend-chatterbox 12. |
| chatterbox-patches.md §0 rule 3: refused, never clamped | spec_gap | applied | §15.4 step 1 | Re-check with `validate_params`, details shape, all six sampler values passed, P6 the one change; marker. |
| chatterbox-patches.md §15.4: the multilingual model | spec_gap | applied | §15.4 | P4 still applies; V2 telemetry null; marker. |
| chatterbox-patches.md Extras added | spec_gap | applied | §15.4 step 6 | `patch_version` row, `notes` strings, `precision` `fp32_tf32`; marker. |
| w1-nq-probe.md 1a (the judge decodes the take file itself) | spec_change | applied | §16.1 | Replaced "decoded by faster-whisper itself" with `judge_audio()`'s decode (s16 mono 16 kHz, ÷ 32,768, no `metadata_errors`), `bad_request` for no frames; marker; *Decided here:* kept and reworded as the fold says. |
| w1-nq-probe.md 1b (no T1 check decodes a real FLAC) | code_followup | code follow-up | §16.12 T1, §9.7.2 | No envcheck row or T1 test calls `judge_audio` (only faster_whisper.py:181, :556). No SPEC edit until built. |
| w1-nq-probe.md 5a (the lock's `CUDA_VISIBLE_DEVICES=""` hid the GPU) | spec_change | partly | §16.4 `gpu_fp16` row | §16.4 says the GPU host never gets the lock's value (client drops it, worker_client.py:855-868; lock and hash unchanged); marker. The §14.8 note and §14.4 `host_env` row are cross-section. |
| w1-nq-probe.md 8 (third run: nq_gpu, golden_b re-run, v2_smoke, wrap_up) | already_in_spec | no change | §16.8 | Checked: §16.8's slowdown note covers the ~31% slowdown (an M1 scheduling input). |
| protocol-messages.md Errors (CTranslate2's OOM text holds a fatal marker) | spec_change | partly | §16.2 | §16.2's errors bullet lists the judge's markers and that they are checked before the CUDA markers. The §8.12.3 first-bullet text is cross-section. |
| window1-steps.md 23 (golden_b: what counts as under load) | spec_gap | partly | §16.7 Throughput | Both hosts load first; counts only if it ends while run B generates; skipped items in `under-load.json`; "alone" from `nq_cpu`; marker. The §17.4 `golden_b` row is cross-section. |
| window1-steps.md 25 ("5 files twice") | spec_gap | partly | §16.7 Stability | The five first-seed renders, topped up, re-transcribed in the same process; marker. The §17.4 `nq_gpu`/`nq_cpu` rows are cross-section. |
| window1-steps.md 26 (nq-probe-data.json judge ids) | spec_gap | applied | §16.8 Output | Ids are §16.3's; `-<placement>` appended to a repeated (fake) id; marker. |
| window1-steps.md 28 (`cpu_threads` 16 run) | spec_change | partly | §16.3 | §16.3's `cpu_threads` sentence says window 1 didn't test it (`not_run`); marker. The §17.4 `nq_cpu` row text is cross-section. |
| window1-steps.md 29 (the no-CUDA confirmation) | spec_gap | applied | §16.7 Confirmation | `/proc/<pid>/maps` and `fd` readings after start, load and each transcription, OR-combined, count recorded; marker. |
| window1-steps.md 30 (the nq steps run with whatever sets exist) | spec_gap | partly | §16.7 (after the data table) | Stated with R1 naming what's missing; marker. The §17.4 sentence is cross-section. |
| window1-steps.md 32 (D12: placement copied into window.json) | spec_gap | partly | §16.8 Output | "`wrap_up` copies the placement into `window.json` (§17.4)". The pending/re-run detail belongs in §17.4 (cross-section). |
| window1-steps.md 34 (H items' `label_checked`) | spec_gap | applied | §16.7 H row | `label_checked` false until recorded in `kit.json`; `waiting_for_owner`; marker. Code follow-up: nothing writes `label_checked` into `kit.json` yet. |
| window-baseline-kit.md 15 (the owner's confirmation) | spec_gap | partly | §16.7 H row | H labels: the script texts or the `--label` correction (§17.3). The `--verbatim`/`--label` rule itself is §17.3's (cross-section). |
| window-baseline-kit.md 19 ("about 525 words") | spec_change | applied | §16.7 H row | 482 words (484 whitespace tokens; g09's two dashes), checked against texts-v1.json; marker. |
| host-pool.md the CPU NQ worker (§16) | already_in_spec | no change | §16.4 | Checked: host_pool.py:838-845 `cpu_nq()`: no lease, outside Tier 1 and the arbiter. |
| w1-golden.md 1 (CPU judge can't decode: faster-whisper 1.2.1 vs PyAV 19) | superseded | no change | §16.1 | Fixed by `judge_audio()`; the §16.1 wording is folded under w1-nq-probe 1a. |
| db-states.md 6 (§12.7 item 3: the queued check and mirror items) | spec_gap | partly | §16.4 | §16.4 states the check item is queued in lane `cpu` and moved to `gpu` under the GPU placement (scheduler.py:865-870). The §12.7 item 3 SQL comments are cross-section. |
| seeds-nq-text.md §16.6: which Whisper commit is pinned | spec_gap | applied | §16.6 | Commit `31243bad…`, tag `v20250625`, four files hashed in `UPSTREAM_SHA256`, `whisper-en-2` for later changes; marker. |
| seeds-nq-text.md §16.6: vendored with its spelling map | spec_gap | applied | §16.6 | Embedded map in upstream order; T0 provenance checks; marker. |
| seeds-nq-text.md §16.6: the spelling map's corrupt entry | spec_gap | applied | §16.6 | `archaeology` correction over the embedded map; marker. |
| seeds-nq-text.md §16.6: brackets in the expected text | spec_change | applied | §16.6 | Expected side turns `( ) [ ] < >` into spaces; `compare` / `compare_transcripts`; marker. |
| seeds-nq-text.md §16.6: edge spaces and lone "." words | spec_gap | applied | §16.6 | Single spaces; words with no letter or digit dropped; "$20", "50%", "3.5" kept; marker. |
| seeds-nq-text.md §16.6: WER and CER with an empty reference | spec_gap | applied | §16.6 | 0.0 / null rule, pooled the same; `Alignment.exact` is "word for word"; marker. |
| seeds-nq-text.md §17.7: what "consecutive" means | spec_change | partly | §16.6 | §16.6 says the alignment is split into stretches at each hit (marker). The §17.7 Failures definitions are cross-section. |
| seeds-nq-text.md §16.6: input the normaliser can't handle | spec_gap | applied | §16.6 | `TextNormError`, a `ValueError`; marker (with nq-gate 12). |
| db-records.md §12.5.3: judges need only four fields | code_followup | code follow-up | §12.5.3, §16.3 | records.py:28 `_JUDGE_REQUIRED` checks 4 fields; should cover §16.3's list (nq.judge_record already enforces the 15 fields before storing). |
| fault-engine-killed.md E4 (A's take is circled by NQ) | spec_change | cross-section | §9.11 | §16.5's new best-take bullet (pipeline-flow) is the rule §9.11 test 6 should cite; the §9.11 Set-up edit is outside §15–§16. |
| engine-wiring.md 16 (`idle_unload_s` at once; `nq_placement` at start) | spec_gap | partly | §16.4 | §16.4: the engine reads `nq_placement` at start (wiring.py:722-723); marker. The §6.7 table edits are cross-section. |
| nq-worker-fake.md 1 (`--placement` or `--device`) | spec_change | applied | §16.1, §16.4, §16.12 | §8.2's command line in §16.1; setting values `cpu`/`gpu` in §16.4; fault test 8 row says `--device cpu`; markers. |
| nq-worker-fake.md 3 (when nice 10 is applied) | spec_gap | partly | §16.4 `cpu_int8` row | Between §8.3 steps 7 and 8, every thread raised, never lowered, failure logged, GPU and `--selfcheck` not reniced; marker. The §8.3 step 7a line is cross-section. |
| nq-worker-fake.md 4 (the judge's fields at `ready`: `judges`) | spec_gap | partly | §16.1 | §16.1 names `ready.judges` (marker). The §8.5 field-table row is cross-section. |
| nq-worker-fake.md 8 (the CPU worker's drain) | already_in_spec | no change | §16.4 | Checked: §8.11.4 and §8.10 already say it. |
| nq-worker-fake.md 11 (the real NQ adapter contract) | spec_gap | partly | §16.2 | `create_adapter(...)` → `nq_worker.AsrAdapter`, `selfcheck(host, *, device)`, `backend_missing`; marker. The general §8.15 statement (or §19 row) is cross-section. |
| pipeline-flow.md §16.1 `nq_placement` | code_followup | code follow-up | §16.4, §16.5 | A GPU check that errors fails its item instead of a `not_run` check; recovery re-queues checks at lane `cpu` (recovery.py:180-181) and a left-over `cpu` check isn't re-laned (followups-open.md §2). §16.4/§16.5 stay. |
| pipeline-flow.md §12.7 item 4: the best take | spec_gap | applied | §16.5 | New "Best take (M0)" bullet: rank by state then `wer` (null as 1.0), owner's circle kept, lone `not_run` circled, own transaction; marker. §12.7 item 4 should cite §16.5 (cross-section). |
| pipeline-flow.md Judge for a failed check | spec_gap | applied | §16.5 `not_run` row | Fake judge, else `ready.judges`, else the `none` judge (no marker: not owner-flagged). |
| pipeline-flow.md The judge model | already_in_spec | no change | §16.2 | Checked: scheduler.py:683 `JUDGE_MODEL`. |
| nq-gate.md 1 (the judge's field names) | spec_change | partly | §16.3 | Mapping sentence added to §16.3 (marker). The §8.9.2 `judge` bullet is cross-section. |
| nq-gate.md 2 (the rules a record must meet) | spec_gap | applied | §16.3 | 15 fields, device/fake rule, null GPU fields on CPU, null `cpu_threads` on CUDA, plain JSON; marker. |
| nq-gate.md 3 (`not_run` vs `judge_id NOT NULL`) | spec_gap | applied | §16.3 | The `none` judge; marker. |
| nq-gate.md 4 (§16.5's fields have no columns) | spec_gap | applied | §16.5 | `nq_checks` mapping (`components_json` keys, `reasons_json`, `heard_text`, `words_path`, nulls, `role`, `profile`, `expected_sha256`); marker. |
| nq-gate.md 5 (what reasons look like) | spec_gap | applied | §16.5 | `reasons_json` objects and order; `not_run`'s one reason; marker. |
| nq-gate.md 6 (`not_run` codes) | spec_gap | applied | §16.5 `not_run` row | Seven codes and the §8.12 mapping; marker. |
| nq-gate.md 7 (the gap rule) | spec_gap | applied | §16.5 `pass` row | Rows with text, 6-decimal rounding, overlaps 0, edges not gaps, null `max_gap_s`; marker. |
| nq-gate.md 8 (`nothing_heard`) | spec_gap | applied | §16.5 `listen` row | Normalised transcript has no words; `[mismatch, nothing_heard]`; marker. |
| nq-gate.md 9 (`qc` flags) | spec_gap | applied | §16.5 `listen` row | `flags`, `encode_gain`, `clipping` > 10; measurements and `fault` aren't flags; marker. |
| nq-gate.md 10 (leading spaces) | spec_change | applied | §16.2, §16.5, §16.10 | Adapter keeps the space, worker trims; gate trims again; fixtures store trimmed rows; markers. |
| nq-gate.md 11 (rows "validated before they are written") | spec_gap | partly | §16.5 | Re-applied rules and `bad_output` with no file stated in §16.5 (marker). The §13.3.6 sentence is cross-section. |
| nq-gate.md 12 (the normaliser can fail) | spec_gap | applied | §16.6 | `listen` + `mismatch` with null `diff` and `error`, null `wer`/`cer`, not `not_run`; marker. |
| nq-gate.md 13 (which check decides the take's verdict) | spec_gap | partly | §16.5 | Newest check decides, `not_run` never replaces a verdict that ran; v0 opens no flag, queues no retry or mirror (marker). The §12.7 item 4 edit is cross-section. |
| nq-gate.md 16 (`rtf`) | code_followup | code follow-up | §16.5, §8.9.3 | nq.py:613-615 falls back to wall time ÷ duration; scheduler.py:945-980 starts the clock before `load` and never passes `done["rtf"]`. Pass the worker's `rtf`; keep wall time only as a fallback. |
| backend-faster-whisper.md 1 (four arguments left out) | spec_change | applied | §16.2 | New table row; 34 parameters; T0 signature test; 1.0 vs int 1; marker. |
| backend-faster-whisper.md 2 (`vad_parameters` in the call and the judge) | spec_gap | applied | §16.2 `vad_parameters` row | null kept in the record, `inf` / `None` in the call, fresh copies; marker. |
| backend-faster-whisper.md 3 (the warm-up) | spec_gap | applied | §16.2 | 1 s of zeros, VAD off, seeded, failure fails the load; marker. |
| backend-faster-whisper.md 4 (where the judge's versions come from) | spec_change | applied | §16.3 | `"<installed version>"` in the JSON; metadata at start-up; `load` refuses a mismatch; marker. |
| backend-faster-whisper.md 5 (`gpu_name`) | spec_gap | applied | §16.3 | `nvidia-smi` query before `ready`; start-up error `backend` if unreadable; marker. |
| backend-faster-whisper.md 6 (telemetry names) | already_in_spec | no change | §8.9.3, §16.3 | Checked: faster_whisper.py:116-123 matches. |
| backend-faster-whisper.md 7 (GPU memory figures) | spec_change | partly | §16.2 | `vram_model_mb`, `vram_reserved_mb`, null `vram_peak_mb` and why, stated in §16.2 (marker). The §8.9.3 and §8.7.1 rows are cross-section. |
| backend-faster-whisper.md 8 (`vad` and `segments`) | spec_change | partly | §16.2 | `vad.speech_s` to 6 decimals, intervals null, segments' statistics; marker. The §8.9.2 `vad`/`segments` bullets are cross-section. |
| backend-faster-whisper.md 9 (language) | spec_gap | applied | §16.2 | Fixed `"en"`; other `language` refused with `bad_request`; marker. |
| backend-faster-whisper.md 10 (cancel and progress) | spec_gap | applied | §16.2 | Five cancel points, generator closed, progress segment end ÷ duration; marker. |
| backend-faster-whisper.md 11 (CTranslate2's errors) | spec_gap | partly | §16.2 | Markers before CUDA markers; missing cuBLAS and failed import are `load`; marker. The §8.12.3 bullets are cross-section. |
| backend-faster-whisper.md 13 (construction) | already_in_spec | no change | §16.2 | Checked: faster_whisper.py:116-123, :491. |
| backend-faster-whisper.md 15 (does `set_random_seed(0)` repeat a fallback transcript?) | code_followup | code follow-up | §16.2, §16.7 | Unverified; a T2 check (two transcriptions of a fallback-triggering take in one process) is still open. §16.2 stays. |
| w1-decide.md 5a (fixture words have no leading spaces) | spec_change | applied | §16.10 | Bullet rewritten; example's `" By"` → `"By"`; marker. |
| w1-decide.md 5b (`owner_verdict` and `vad_speech_s` null) | spec_change | applied | §16.10 | Marker. |
| w1-decide.md 5c (extra fields, coverage, recomputed metrics) | spec_gap | applied | §16.10 | `set`, per-judge `model_key`/`placement`/`transcribe_s`, K's `planted_into`/`source_path`, full settings, 30 F + 36 K files, no H; example updated; marker. |
| w1-decide.md 8a (NQ placement: R1, cpu, provisional) | already_in_spec | no change | §16.8 | Checked: R1 and the slowdown note cover it; the window's result lives in `nq-probe.json`. |
| w1-decide.md 8b (`nq_placement` stored as `cpu`) | spec_change | applied | §16.4, §16.8 | §16.4 setting values `cpu`/`gpu`; §16.8 says the placement is stored as `cpu`/`gpu`; marker. |
| w1-decide.md 9 (G1 for a unit that loads no model) | already_in_spec | no change | — | A build-process record (M0-PLAN G1), not SPEC behaviour. |
| w2-wrapup.md 3 (`passage.words` vs the WER denominator) | spec_gap | partly | §16.6 | §16.6 notes the normalised word count can differ ("nine-year-old", p01 201 → 203). The §17.6 record sentence is cross-section. |
| w2-wrapup.md 6 (G1 for a CPU-only gpu unit) | already_in_spec | no change | — | A build-process record; §16.7's confirmation already covers the judge's own check. |
| window-rules.md 14 (K signatures as counts) | spec_gap | partly | §16.7 Detection | "Beyond" = strictly greater count; position unused; compared over shared K items; marker. The §17.4 signature column is cross-section. |
| window-rules.md 15 (agreement on F) | spec_gap | applied | §16.7 Agreement | Reference choice, pooling, difflib matching, "differ" defined; marker. |
| window-rules.md 16 (the paired bootstrap) | spec_gap | applied | §16.8 | `random.Random(0)`, `int(random() × n)`, interpolated percentiles, exact Fraction thresholds; marker. |
| window-rules.md 17 (what R1 covers) | spec_gap | applied | §16.8 R1 row | Marker. |
| window-rules.md 18 (R1 before the disagreement step) | spec_change | applied | §16.8 | "Disagreement, after R1"; `not_applied` under R1; marker. |
| window-rules.md 19 (the owner's steps before the rule) | spec_gap | applied | §16.8 | `waiting_for_owner` cases; labelled renders join H under F keys; marker. |
| window-rules.md 20 (the turbo rule's placement) | spec_gap | applied | §16.9 | Marker. |
| window-rules.md 21 (setting values) | spec_change | applied | §16.4, §16.8 | `cpu`/`gpu` stored, placement names in the rule; §16.8 column header "Placement"; marker. Owner decision still open (followups-open.md:145). |
| window-rules.md 22 (writing the setting, D12) | spec_gap | applied | §16.8 Output | Engine lock (§4.5 step 8), exit 1 when an engine runs, database created as a first start would; marker. |
| window-rules.md 23 (states of nq-probe.json) | spec_gap | applied | §16.8 Output | `decided` / `not_run` / `waiting_for_owner`; R6's `later_pass`; marker. |
| window-rules.md 24 (what decide reads) | spec_gap | applied | §16.8 Output | Inputs, `last-w<n>`, exit codes 0–3; marker. |
| window-rules.md 25 (smaller points) | spec_gap | applied | §16.7, §16.8 | Stability compares text/start/end exactly; failed confirmation is a note, not an R1–R6 input; slowdown note strictly above 1.15; markers. |

## Counts

147 items: 84 applied, 33 partly (the §15–§16 part applied; the rest listed below), 2 cross-section
only, 0 rejected, 11 code follow-ups (classified so; the follow-ups found inside applied items are
listed below too), 17 no change (16 already in spec, 1 superseded, each checked against the code).

## Cross-section: changes for other sections (not made here)

| Item | Section | What to change |
|---|---|---|
| w1-nq-probe 5a | §14.8, §14.4 | The `host_env` note and row: a GPU-mode `nq` host never gets the lock's `CUDA_VISIBLE_DEVICES`; `nq`'s `{"CUDA_VISIBLE_DEVICES": ""}` is CPU mode only; lock and hash unchanged. §16.4 now says so. |
| backend-chatterbox 5 | §9.7.2 item 2 | The parity backend's rows (`imports`, `chatterbox_version`, `perth_watermarker`, `patch_targets`, `sm_120`, `cuda_not_initialized`), no install, the arch-list source; `gpu_worker` adds `env_lock`, `no_cuda_context`. §15.12 now states them. |
| backend-chatterbox 6c | §14.9 | `chatterbox-mtl-v2` row: `Cangjie5_TC.json` stays in the download but isn't needed for a load. |
| backend-chatterbox 16 | §8.12.3 | First bullet: the parity adapter's "CUDA out of memory" `RuntimeError` is `oom`; "CUDA error: out of memory" stays fatal. |
| protocol-messages Errors; backend-faster-whisper 11 | §8.12.3 | Adapter equivalents (types or substrings) are checked before the fatal markers; the NQ adapter's list; a missing cuBLAS or failed import is `load`. |
| window1-steps 11 | §17.4 | `preflight` row: kit-check on the owner kit, only an accepted kit is used, otherwise `parity-v1-builtin`, H `not_run`, kit mode recorded. |
| window1-steps 23 | §17.4 | `golden_b` row: what counts as under load, `under-load.json`. |
| window1-steps 25 | §17.4 | `nq_gpu`/`nq_cpu` rows: which "5 files twice". |
| window1-steps 27 | §17.4 | `nq_cpu` row: `judge-m0.json` of every other golden render, may finish later. |
| window1-steps 28 | §17.4 | `nq_cpu` row: the 16-thread run is `not_run` in M0. |
| window1-steps 30 | §17.4 | Under the steps table: the nq steps run on whatever of H, F, K exist. |
| window1-steps 32 | §17.4 | After the window: `wrap_up` copies the placement or records `pending`; re-run `--only wrap_up` after `decide`. |
| window-baseline-kit 15 | §17.3 | `--verbatim all\|<keys>` / `--label KEY=TEXT`, kept while SHA-256 and script text are unchanged; unconfirmed is a defect. |
| window-baseline-kit 16 | §17.3 | kit-check never changes `r01`; `trim` `{start_s, end_s, keep_silence_s: 0.3}` (−50 dBFS rule). |
| db-states 6 | §12.7 item 3 | Name the queued rows: check (`kind check`, lane `cpu`, reason `nq_check`, parent = the generate item); mirror (`kind mirror`, lane `io`, `paid = 1`, take `mirror_state` `pending`). |
| seeds-nq-text §17.7 "consecutive" | §17.7 | Safe-length Failures: stretches split at hits; skip ≥ 10 deletions; hallucination ≥ 20 substituted + inserted; catastrophic WER > 0.30 exactly; undefined WER is catastrophic. |
| registry D6 format; w1-decide 1b | §8.6, §19 | The manifest file's location and format (schema 1, `engine_key`, `source`, `models{capabilities, probes, evidence}`), the offer rule; add the path to §19's module map. |
| registry ModelInfo values | §8.6 | `max_chars` row: 0 means no text limit (asr). |
| fault-engine-killed E4 | §9.11 test 6 | Set-up: A's take is circled by its NQ result (`circled_by = 'nq'`, §16.5's best-take rule; the circle route is M1a). |
| engine-wiring 16 | §6.7 | `idle_unload_s` applies at once; `nq_placement` is read at engine start. |
| nq-worker-fake 3 | §8.3 | Add step 7a: the CPU NQ worker sets its niceness (§16.4). |
| nq-worker-fake 4 | §8.5 | Field row `judges` (`nq` only): model key → judge object; the engine mints the id; the fake judge's object. |
| nq-worker-fake 11 | §8.15 (or §19) | The NQ backend contract (`create_adapter`, `selfcheck(host, *, device)`, `backend_missing`); §16.2 now states it. |
| window2-steps 18 | §17.5 | `spike_chatterbox_v3`: the registry's multilingual defaults; overrides of kind `setting`. |
| pipeline-flow §6.9 vs §15.8 | §6.9 | `text` row: the safe call length (350, §15.8) counted on NFC text without fault tokens; 400 `text_too_long` with `{"field": "text", "limit_chars": 350}`. |
| pipeline-flow best take; nq-gate 13 | §12.7 item 4 | Cite §16.5's best-take rule; newest check decides except a `not_run` never replaces a verdict that ran; gate v0 opens no flags, queues no retry or mirror; the circle is its own transaction. |
| nq-gate 1 | §8.9.2 (and §9.4 step 7) | `judge`: §16.3's record; the fake's older ten names and the mapping. |
| nq-gate 11 | §13.3.6 | "Validated before they are written": the re-applied rules; `not_run` (`bad_output`), no file. |
| backend-faster-whisper 7 | §8.9.3, §8.7.1 | `vram_peak_mb` null for the NQ judge in M0 and why; GPU judge `vram_reserved_mb` estimate; `nvidia-smi` readings in `load`. |
| backend-faster-whisper 8 | §8.9.2 | `vad` `{speech_s, intervals}` with intervals null in 1.2.1; `segments`' seven fields. |
| w1-decide 6 | §17.1 | Evidence line: `parity-v1.json` (or `parity-v1-builtin.json`). |
| w2-wrapup 3 | §17.6 | `passage.words` (whitespace words, 201) vs the judge's normalised reference (203). |
| window-rules 8 | §17.7 | The golden pairs: SS_in, SS_x, DS (3 per item); cell keys `<item>-s<attempt>`. |
| window-rules 14 | §17.4 | Planted-defect Signature column as counts; strictly greater; position unused; shared K items. |

## Code follow-ups (no SPEC change; SPEC stays the contract)

1. `gpu_worker` drops the Chatterbox adapter's `engine` block from `tts.generate`'s `done`
   (gpu_worker.py:615-655; protocol.py `DONE_FIELDS` has no `engine`), so `speech_tokens`,
   `hit_token_cap`, `max_token_run` and the patch telemetry reach only the host log
   (backend-chatterbox 1b, window1-steps 16, w1-golden 4, w1-parity-smoke 2; followups-open.md:43, :45).
2. `ready` doesn't carry `patch_set` or `adapter_version` (gpu_worker.build_ready ignores
   `ready_fields()`'s extras), so a recipe's `patch_set` (takes.py:315) is null; §15.3 says every
   take records the patch version (related to backend-chatterbox 17; followups-open.md:43, :45).
3. The registry declares `progress ["synthesize"]` and `cancel "step"` for `chatterbox-mtl-v2`
   (registry.py:305-313), but V2 has no P5 hook: no progress within a call and cancel only between
   calls (§15.4); §15.8 states `[]` and `call` (backend-chatterbox 14).
4. `registry.DEFAULT_CAPABILITIES_DIR` is `<repo>/capabilities/` (registry.py:411); D6's file is
   `engine/voxpop_engine/capabilities/chatterbox.json`, so the engine still serves 120 s / 180 s /
   `not_run`. Point it at `Path(__file__).resolve().parent / "capabilities"` and ship the JSON with
   the package (registry D6, w1-decide 1a).
5. No T1 check decodes a real FLAC through `judge_audio` in the `nq` env (w1-nq-probe 1b).
6. A GPU-placement check that errors fails its item instead of recording a `not_run` check, and
   recovery re-queues checks at lane `cpu` (recovery.py:180-181) without re-laning under `gpu`
   (pipeline-flow §16.1; followups-open.md §2).
7. `records.py:28` checks only four judge fields; §12.5.3 asks for §16.3's list (db-records).
8. The check's `rtf` is wall time (started before `load`) ÷ duration; pass the worker's own `rtf`
   from `done` and keep wall time as a fallback (nq-gate 16; nq.py:613-615, scheduler.py:945-980).
9. Unverified: whether `ctranslate2.set_random_seed(0)` makes a temperature-fallback transcript
   repeat within one process; needs a T2 check (backend-faster-whisper 15).
10. Nothing writes `label_checked` into `kit.json` yet; the owner's label check needs it
    (window1-steps 34).

## Check (independent check of the fold, 2026-12-22)

Status: **done**. The checker edited only `spec-work/15.md`, `spec-work/16.md` and this section.

### What was verified

- All 147 items, against their errata and the code as built: `backends/chatterbox.py`,
  `backends/chatterbox_patches.py`, `backends/faster_whisper.py`, `nq.py`, `nq_worker.py`,
  `textnorm.py`, `registry.py`, `scheduler.py` (`Flow`, `_run_gpu`), `settings.py`, `wiring.py`,
  `worker_client.py`, `hostenv.py`, `host_pool.py`, `gpu_worker.py`, `protocol.py`
  (`classify_exception`, the `tts.generate` parser, `ready_event`, `DONE_FIELDS`), `takes.py`,
  `recovery.py`, `states.py`, `tools/probe_rules.py`, `tools/nq_probe.py`, `tools/gpu_window.py`,
  `capabilities/chatterbox.json`, `fixtures/golden/parity-v1-builtin.json`, `texts-v1.json` and
  `fixtures/nq/20261216-w1/` (66 files: 30 F, 36 K).
- Figures re-computed: the H texts hold 484 whitespace tokens and 482 words (g09's two em dashes
  stand alone); 40 × 1.216615 + 15 → 64 s; 90.671 × 1.5 → 137 s; V2 40 × 1.0587 + 15 → 58 s and
  53.319 × 1.5 → 80 s; the determinism pairs (SS_in 6/6, SS_x 30/30, DS 0/30 identical); the 34
  `transcribe` keywords; `ERROR_REASONS`, `JUDGE_FIELDS`, `FIGURES`, the R1–R6 conditions and the
  exact-Fraction thresholds in `nq_decision`.
- The 84 applied and 33 partly applied items are true to the code apart from the corrections
  below. The 2 cross-section-only, 17 no-change and 11 code-follow-up calls hold; nothing was
  rejected, and nothing needed to be.
- The folder's two judgement calls hold: `chatterbox-mtl-v2`'s `progress` `[]` and `cancel`
  `call` (§15.4 already said a V2 call is cancelled only between calls, and the §8 fold also lists
  the registry's values as a code follow-up), and §15.4's engine block on `done` as the contract.
- Consistency with the wave-1 folds of §6, §8, §12 and §13 was checked where §15–§16 point at
  them (§6.7 `nq_placement`, §8.5 `judges`, §8.6 manifest and `installed`, §8.7.3, §8.8 rule 2,
  §8.9.2, §8.9.3, §8.12.3, §8.15, §12.4.5, §12.6.1, §12.7 items 3–5, §13.3.6): they agree, except
  the cross-section points below.

### Corrections made

| # | Where | What was wrong | Now |
|---|---|---|---|
| C1 | §15.2 load bullet | "before importing anything": torch is already imported at start-up | "before it imports chatterbox" (`check_snapshot` runs before `model_class`) |
| C2 | §15.3 P7 row | "`cache_mb` is the bytes of the conditionals' tensors" | each cached voice counted at its conditionals' tensors (`T3Cond`, S3Gen dict), in MiB, as §8.7.3 says (`gpu_worker._Model.cache_mb`, `conds_mb`) |
| C3 | §15.4 OOM bullet | the marker was said to match only a `RuntimeError` | any error whose message holds "CUDA out of memory" (`classify_exception` matches the text on every exception type) |
| C4 | §15.6 reference bullet | "any other number of files" is `voice_invalid`, and "an MP3 included" | two or more files are `voice_invalid` (an empty list is the parser's `bad_request`, `_abs_paths`); the MP3 claim removed (open item 1) |
| C5 | §15.8, V2 `ModelInfo` | V2's `[]`/`call` sat beside a `registry.py` citation as if built | adds that the registry still gives `["synthesize"]`/`step`: a code follow-up, not the contract |
| C6 | §15.12 self-check bullet | labelled "the standard check's backend rows" and read as if it clashed with §14.7's ban on in-process `get_arch_list()` | "the real-imports self-check's backend rows" (§9.7.2 item 2), NVML-based under `PYTORCH_NVML_BASED_CUDA_CHECK=1`, and not §14.7's standard check |
| C7 | §15.4 step 6 | the block's carrier wasn't named, and the as-built gap only lived in the ledger | "as `done`'s `engine` (§8.9.3)", with the as-built note (`gpu_worker.py:615-655`) |
| C8 | §15.3 load-log bullet | "a take records the patch set through its recipe" with no as-built note | names `ready`'s `patch_set`; notes that `gpu_worker`'s `ready` drops it, so recipes' `patch_set` is null |
| C9 | §15.8 intro | the D6 path stated as served | notes that `registry.DEFAULT_CAPABILITIES_DIR` is `<repo>/capabilities/`, so 120 s / 180 s / `not_run` are still served |
| D1 | §16.1 command line | "the engine translates `nq_placement` when it spawns the worker" | the setting picks the lane; `cpu_nq()` always starts `--device cpu`, the GPU lane's `nq` host `--device cuda` (`host_pool.py:838-844, 930`) |
| D2 | §16.1 decode bullet | silent on the decode sitting between the seed and the call | the decode runs after the seed, as the call's argument, and draws nothing from CTranslate2's generator (`faster_whisper.py:555-556`) |
| D3 | §16.2 errors bullet | "naming `setup/setup-engine.sh nq`" read as applying to a library that can't be loaded | that case is `load` with the library's message; only a failed import names the command |
| D4 | §16.3 rules bullet | non-empty `asr`, `model_key`, `compute_type`, `input` missing; `gpu_name` not among the nullable strings | added (`nq.py:119-123`) |
| D5 | §16.3 `none` judge | "every other field null" also nulled `model_key` | `model_key` is the configured judge model (`nq.no_judge`) |
| D6 | §16.5 `not_run` row | `bad_output` didn't cover an unreadable result file or a SHA-256 mismatch | added (`scheduler._read_result_file`) |
| D7 | §16.5 `not_run` row | `unreadable` presented as produced | as-built note: nothing produces it; a missing take reaches the worker, `bad_request`, so `transcribe_failed` (code follow-up 11) |
| D8 | §16.5 `reasons_json` | `mismatch` shown only as `{diff}` | adds `{diff: null, error}` for a `TextNormError` (§16.6), matching `nq.py:324-328` |
| D9 | §16.5 `nq_checks` bullet | `rtf` undefined | the worker's `rtf` (§8.9.3), wall time ÷ `duration_s` as fallback (`nq.py:613-615`), with the as-built note (follow-up 8) |
| D10 | §16.4 last bullet | GPU checks "are `not_run`" with no as-built note | notes `_run_gpu` failing the item and recovery's lane `cpu` (follow-up 6) |
| D11 | §16.6 vendoring bullet | "nothing else of the vendored code changes" | the merged imports (`english.py`'s relative import of `basic` gone) are the other change, per `textnorm.py`'s docstring |
| D12 | §16.7 H row | `label_checked` written "in `kit.json`" as if something wrote it | notes that nothing writes it yet (follow-up 10) |
| D13 | §16.8 exit codes | "0 decided", though R1 (state `not_run`) also exits 0 and stores `cpu` | 0 = a placement decided by R1–R6 and stored, or recorded with `--no-setting` |
| D14 | §16.8 `wrap_up` | copy only | copies when `nq-probe.json` exists, else `pending` (`gpu_window.record_nq_placement`) |
| D15 | §16.10 example | `golden_a/g05-s2.flac` | `golden_a/A.g05-s2.flac`, the as-built render name (fixtures' `audio.path`) |

### New code follow-up (add to the list above)

11. Nothing produces the `not_run` reason `unreadable` (`nq.NOT_RUN_REASONS`): the engine never
    checks the take file before it dispatches the check, so a missing or unreadable take reaches
    the worker, which answers `bad_request` (`nq_worker.py:729-731`) and the check is
    `transcribe_failed`. nq-gate 6 says the engine passes `unreadable` itself (scheduler
    `run_check` / `_check_request`).

### Left open

1. **MP3 references.** backend-chatterbox 9 says an MP3 that librosa could read is refused. The
   adapter refuses what `sf.info` can't read, and the `chatterbox` env has soundfile 0.14.0,
   whose bundled libsndfile 1.2 reads MP3, so a valid MP3 probably passes and reaches
   `prepare_conditionals`. Not verified (no WSL access) and no test covers it; §15.6 now states
   only the soundfile rule. The owner may want an explicit WAV/FLAC check.
2. Unverified, as the folder said: whether `set_random_seed(0)` repeats a fallback transcript
   (code follow-up 9).
3. `chatterbox-mtl-v2`'s `progress`/`cancel`: SPEC says `[]`/`call`, the registry
   `["synthesize"]`/`step`. As built the difference is cosmetic (a V2 cancel takes effect after
   the call either way; with `["synthesize"]` the host sends only §8.8's `frac` 0 and 1), but the
   registry owner should change it, or the owner should accept the registry's values.

### Cross-section (new, besides the folder's table)

| Section | What to change |
|---|---|
| §8.6 `progress` row | "Every M0 model lists one call" is untrue once `chatterbox-mtl-v2` lists none (§15.8): "lists at most one call". |
| §8.9.3 | Add `engine` (`tts.generate`: object or null, the adapter's engine block, §15.4 step 6), with the as-built note that `gpu_worker` drops it (§15.4 step 6 now names `done`'s `engine`). |
| §14.7 | The sentence "The self-check never calls … `torch.cuda.get_arch_list()` (in-process)" should name envcheck's standard check: the parity backend's real-imports self-check (§9.7.2 item 2) reads it in process under the NVML-based check (§15.12). |
| §8.12.3 last bullet | "naming the environment's setup command" applies to a failed import only; a library that can't be loaded is `load` with the library's message (`faster_whisper._libraries`). |
| §8.5 | `ready` has no `patch_set` or `adapter_version` row, though §12.5.2 and §15.3 read `patch_set` from `ready` (the adapter's `ready_fields` provides both; `gpu_worker.build_ready` drops them). Check how the §8 and §12 folds placed backend-chatterbox's "§12.5.2 against §8.5" item. |

Status of the folder's cross-section table: the rows for §6.7, §6.9, §8.3, §8.5, §8.6 (both),
§8.9.2 (both), §8.9.3/§8.7.1, §8.12.3 (both), §8.15, §12.7 items 3 and 4 and §13.3.6 are already
in those files from the wave-1 folds. The rows for §9.7.2, §9.11, §14.4/§14.8, §14.9, §17.1,
§17.3, §17.4, §17.5, §17.6, §17.7 and §19 are still to do, and §9.4 step 7 (nq-gate 1's
"and §9.4 step 7") should be checked for a pointer to `nq.judge_from_report`.
