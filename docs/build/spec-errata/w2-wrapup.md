# SPEC errata: w2-wrapup

Unit `w2-wrapup` (window 2's `judge`, `wrap_up` and research note), 2026-12-16. Every decision is
Claude's, made while the owner was away, for the owner to review.

1. **§17.5 `wrap_up` "Windows memory back within 256 MiB of the idle baseline".**
   - Problem: the step ended `not_measurable` ("no idle baseline to compare with"). Window 2
     has no `idle_baseline` of its own, and `find_baseline` skips window 1's because it compares
     `window_key` `(date, part)`, which is equal for `20261216-w1` and `20261216-w2` (the bug
     `w2-spike-chatterbox-v3` erratum 1 already reported). `not_measurable` gives rc 0.
   - Decision: accept the step's state as the tool wrote it. `tools/gpu_window.py` isn't this
     unit's file, so it isn't changed. The check was done by hand right after the step: Windows
     2,691 MiB at 0 %, +15 MiB from window 1's baseline of 2,676 MiB, within the 256 MiB. The
     note records both. The fix stays with the `window-runner` owner.

2. **§17.6 "the verdict becomes final" (the `judge` step) vs the step folders' copies.**
   - Problem: `judge` rewrites `spikes/<engine>.json` (WER, CER, `intelligibility`,
     `provisional: false`, `judged`), but not the copy each spike step wrote to
     `<step>/spike.json`, nor the step's own `step.json` measurements. Those still say
     `provisional: true` and `intelligibility.state: pending`, and `report` prints the step
     measurements, so the drafted note shows `provisional: True` for the four spikes.
   - Decision: `spikes/<engine>.json` is the authoritative record (§17.6 names only it); the
     step files are the in-window snapshot. The note says so at the top of its hand-written
     section. Nothing in the library was edited by hand. Follow-up for the `window-runner`
     owner: refresh the copy after `judge`, or label it a snapshot.

3. **§17.6 `passage.words` vs the WER denominator.**
   - Problem: each record's `passage.words` is 201 (p01's whitespace words), but the judge's
     WER is over 203 reference words after the rules' normalisation (`cell_metrics`;
     "nine-year-old" becomes three words). Both one-error spikes show WER 1/203 = 0.0049.
   - Decision: record both as measured. The WER is the judge's figure, the one the bar applies
     to; `passage.words` is a description of the text. The note explains the difference.

4. **§17.6 "`p01` is intelligible, with WER ≤ 0.15": what the bar doesn't see.**
   - Problem: `chatterbox-v3` passes with one substitution ("fated" for "faded") and 117 clipped
     samples in `p01`; `qwen3tts` passes with one repeated word ("every every summer"). The bar
     is about intelligibility only, and §17.6 leaves quality to M4 and M5.
   - Decision: the verdicts stay `works`, as §17.6 defines. The note lists each difference the
     judge heard and the clipping, and asks the owner to listen to those two files first.

5. **§17.6 "every target engine has a verdict" with two ZONOS3 records (D21).**
   - Problem: ZONOS3-Mini has two records, `zonos3-cuda_server` (`blocked`) and
     `zonos3-ggml_cuda` (`works`). §17.6 doesn't say which is the engine's verdict.
   - Decision: an engine's verdict is its best path's, so ZONOS3-Mini **works** (through the
     ggml-CUDA server). The CUDA server's `blocked` stays in its record and in the note as a
     documented blocker for M4 (PLAN §15). `wrap_up`'s `decisions.spikes.complete` is true:
     all five records are final (`provisional: false`). The parity engine (`chatterbox-en`) isn't
     a window-2 spike; window 1 covers it.

6. **G1 for a `gpu` unit whose steps don't use the card.**
   - Problem: `judge` and `wrap_up` are CPU-only (`later_ok`), but the unit is marked `gpu`, and
     the judge is a real model (large-v3 on CPU).
   - Decision: G1 was done anyway (19:14–19:15 UTC): Windows `nvidia-smi.exe` at 0–1 % and
     2,687–2,709 MiB over five samples, with only RoboStock's idle worker (PID 31760) as a
     compute context; no LyreBird, ComfyUI or ChapterStream GPU server (ChapterStream's dev
     frontend and backend, and Ollama, held no context); no GPU process, VoxPop process,
     `libcuda` mapping or lease lock in WSL. The judge's own check confirms it made no CUDA
     context (`no_cuda`: `libcuda` not mapped, `/dev/dxg` not opened, 6 samples). At about
     19:20, after the window had closed, a RoboStock `pytest tests/unit` (PID 55340) opened a
     context; it was recorded and not touched.

7. **§17.1 "the research note … `report` drafts it" and the hand-written part.**
   - Problem: §17.1 lists what the note has, but the draft has only the records; the per-engine
     findings the spike units asked for (pkuseg, clipping, Qwen's speed and VRAM figures,
     VoxCPM2's compile, ZONOS3's blocker analysis) aren't in any record.
   - Decision: as window 1 did, the note keeps the draft and adds a section "Results and
     decisions (written by hand by `w2-wrapup`)". `report` without `--force` leaves an edited
     note as it is and writes the fresh draft to the window's `note-draft.md` (rc 0), so the
     unit's test 3 can be re-run without losing the edits.

8. **§17.1 "`STATUS.md` links it".**
   - Problem: `docs/STATUS.md` isn't among this unit's files.
   - Decision: not edited. The link is a follow-up for whoever updates `STATUS.md` next (the
     orchestrating session or the owner).
