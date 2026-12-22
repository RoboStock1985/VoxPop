# Spec errata: w2-spike-qwen3tts

Unit 139, window 2's Qwen3-TTS 1.7B Base spike (SPEC G1, §17.5 row `spike_qwen3tts`, §17.6).
Every decision here is Claude's, owner to review.

1. **§14.7 / §17.5 preflight: envcheck's stdout must carry only its JSON.**
   - Problem: window 2's preflight (17:15 UTC) recorded `qwen3tts`'s full check as `fail`, "no
     JSON from envcheck (exit 0)", so `spike_problems` marked `spike_qwen3tts` not ready. The
     reason quoted SoX's warning, but that is on **stderr** (pysox's `os.system` probe and its
     logger) and harmless. The real cause was on stdout: importing `qwen_tts` (its 25 Hz
     tokenizer's `whisper_encoder.py`) `print`s a "flash-attn is not installed" banner before
     envcheck prints its JSON, so `json.loads(stdout)` fails.
   - Decision: `engine/voxpop_engine/envcheck.py` (unit `env-control`'s file; `env-nq` and
     `env-clone-tools` edited it before, the same precedent) gains `stdout_to_stderr()`: while the
     checks run, Python's `sys.stdout` and file descriptor 1 both go to stderr, and only the final
     document is printed on stdout. It's standard library only, and fixes the class of problem
     (any package's import-time banner) rather than this one message. Nothing else changed.
   - Not changed: `tools/gpu_window.py run_envcheck` still expects the whole of stdout to be JSON,
     which is §14.7's contract.

2. **SoX and flash-attn aren't needed for this spike.**
   - `sox` (pysox) is imported only by the 25 Hz tokenizer (`tokenizer_25hz/vq/speech_vq.py`);
     the 1.7B Base model uses the 12 Hz tokenizer from its snapshot's `speech_tokenizer/`. The
     missing `sox` binary is therefore no blocker, and VoxPop installs no system packages anyway.
   - flash-attn isn't in the environment; the model runs on its PyTorch attention. That's the
     stock setting for this pinned environment, so it isn't an override.

3. **§17.5 preflight re-run inside the same window.**
   - Problem: the spike reads its readiness from the preflight's `envcheck-qwen3tts.json`, which
     window 2's first preflight (17:13–17:20 UTC) had recorded as `fail`. Fixing envcheck doesn't
     change that record.
   - Decision: re-run the preflight (`--only preflight`, 17:34–17:42 UTC) rather than edit the
     record by hand. The tool moved the first preflight aside to `preflight.aside-1/` (nothing
     deleted; `window.json` lists it under the step's `aside`). The new one passed, with
     `qwen3tts`'s full check `pass` and `spike_qwen3tts` ready; `zonos3` still fails (its own
     units' matter). The chatterbox-v3 spike's record is unaffected.

4. **§17.5 "peak VRAM, in process (`max_memory_reserved` plus the measured context overhead)".**
   - Problem: the spike's context measurement read 0.0 MB (WSL `nvidia-smi` before and after the
     load, minus torch's reserved memory, came out at or below zero), so the record's
     `vram_peak_mb` is 5,102 MB, reserved only. The tool's own device-wide reading in the same
     step was 2,579 MiB before and 8,344 MiB at peak, a delta of **5,765 MiB**, which suggests a
     context of about 660 MB (chatterbox-v3 measured 459 MB).
   - Decision: the record is left as the tool wrote it (`vram_method: in_process`), since §17.5
     names that method for in-process engines; this erratum and the done file give the device
     delta as the better upper figure. Follow-up for M4: measure the context once per engine
     with `torch.cuda.mem_get_info` deltas, or take the step's device delta when the in-process
     context reads 0.

5. **§17.6 "works" before the judge.** As for chatterbox-v3 (its erratum 3): the record's
   `works` with `provisional: true` and `intelligibility.state: "pending"` meets this unit's
   acceptance; `w2-wrapup`'s `judge` makes it final, or `blocked` if WER is above 0.15.

6. **§17.5 "cloned from `r01`'s first two sentences with their exact text".** There's no owner
   kit, so `r01` is window 1's `r01-builtin` (D13). The clip was cut by character share at
   4.42 s of 13.84 s (an estimate; no word timings), as `w2-env-qwen3tts`'s erratum 6 decided.
   The record's notes say so. Building the voice-clone prompt took 28.5 s; it's kept out of
   every line's `gen_s`, so it's in neither `warmup_s` nor the RTF.
