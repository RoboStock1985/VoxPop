# Errata: w2-spike-voxcpm2

Every decision here is Claude's, made with the owner away; owner to review.

1. **§17.5 "stock settings" and `optimize`: run 1 never compiled.**
   - `tools/spike/spike_voxcpm2.py` loaded with `device="cuda:0"`. voxcpm 2.0.3's
     `VoxCPM2Model.optimize()` tests `self.device != "cuda"`. For `"cuda:0"` it prints "Warning:
     torch.compile disabled - VoxCPMModel can only be optimized on CUDA device" and carries on
     eager (run 1's `spike.log`). The constructor still ran its warm-up generate.
   - So run 1 (17:54–17:59 UTC) recorded `works` with `overrides: []`, but it had run the eager
     path, which is §17.5's override (`optimize` off). The stock path (torch.compile,
     `mode="reduce-overhead"`) was never tried.
   - **Decision:** the script now passes `device="cuda"`. That is what the package's own default
     (`device=None`, auto) resolves to, and the host sees one card.
   - The script also records `compiled` with a note. It is true once `optimize()` has wrapped the
     modules (`_feat_encoder_raw` is set), so a silent fallback is recorded, not hidden.
   - The step was then re-run (run 2, 18:02–18:07 UTC). It compiled, and its record is the unit's
     result. Run 1's records are kept: the tool moved them to `spike_voxcpm2.aside-1/`.
   - This is `w2-env-voxcpm2`'s file. It was edited minimally (the device, the `compiled`
     check and its notes) because the unit's record must answer §17.5's question truthfully.
2. **The result's `pieces` was a list, but the tool reads a count.**
   - The script wrote p01's `pieces` as a list of per-piece records. `gpu_window.py`'s passage
     record accepts `pieces` only as an int; otherwise it uses the job's split, which is null
     here because `piece_chars` is None. So run 1's record says `"pieces": null`, although p01
     was 5 pieces.
   - **Decision:** the script now writes `pieces` as the count and the per-piece list as
     `piece_records`. Run 2's record says `"pieces": 5`. The tool is unchanged.
3. **§17.5 "Caches": the tool's listing is capped.**
   - `caches-before.json` and `caches-after.json` both stop at 200,000 entries
     (`"truncated": true`). Their empty `leaks` can't see a change past the cap.
   - **Decision:** I checked by modification time instead, read-only. Nothing in `~/.cache`,
     `~/.nv` or `~/.triton` changed during either run.
   - The compile caches went where §14.8's host settings put them, under
     `~/.local/share/voxpop/cache/voxcpm2/`: `inductor` 39 MB, `triton` 32 MB, `nv` 365 MB and
     `numba`. Triton compiled its C helpers in VoxPop's own `TMPDIR`. Nothing new appeared in
     `/tmp` from VoxPop.
   - The record's `cache_leaks: []` stands. The cap is left for the tool's owner (follow-up).
4. **§17.6 `works` needs the judge's WER, which comes after the window.**
   - **Decision:** as for `qwen3tts` (that unit's erratum 5), the record's `verdict` is `works`
     with `provisional: true` and `intelligibility.state: pending`. That meets this unit's
     acceptance; `judge` in `w2-wrapup` makes it final.
5. **§17.5 attempt order.** Attempt 1 (the stock settings, compile on) passed, so attempt 2
   (`optimize` off) didn't run, as §17.5's "overrides tried, in order" means.
   - The eager numbers are still known, from run 1 (aside-1): RTF 0.965 and 6,877 MB in process.
     They are recorded in the done file for M4, not in the record.
