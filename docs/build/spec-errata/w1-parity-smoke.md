# Spec errata: w1-parity-smoke

Unit `w1-parity-smoke` (M0-PLAN unit 132): window 1's `parity_smoke` (SPEC §17.4, D13) and the T2
smoke test. Each item gives the section, the problem and the decision. All were decided by Claude
while the owner was away; owner to review.

1. **§17.4 "device memory ... after the context".**
   - The host's `load` command creates the CUDA context and loads the weights in one call, so there
     is no reading between the two. `gpu_window.smoke()` records `device_after_context_mb: null`.
     `followups-open.md` already lists this for the `gpu_worker` owner.
   - *Decision:* leave it null in `step.json`. The done file gives an estimate, labelled as derived:
     after `unload`, the card read 3,402 MiB with 60 MiB still reserved by torch. Before CUDA it read
     2,710 MiB. So the context and the non-torch allocations come to about 630 MiB.
2. **§17.4 "the patch telemetry".**
   - `gpu_worker`'s `tts.generate` `done` doesn't carry the adapter's `engine` block yet. So
     `renders.json` has `engine`, `speech_tokens` and `hit_token_cap` as null, and `step.json` has
     `patch_telemetry: null`. This is an open follow-up for the `gpu_worker` owner, "best before
     `w1-parity-smoke`", and it hadn't been done.
   - The adapter logs the same block on every generation (`chatterbox: chatterbox-en telemetry
     {...}`). It is in `parity_smoke/logs/hosts.log`, along with the load line naming the patch set.
   - *Decision:* not a failure. The unit's acceptance names timings, memory and RAM. The done file
     copies the telemetry from `hosts.log`. The follow-up stays with the `gpu_worker` owner.
3. **§17.4 `max_memory_reserved` with two renders in the step.**
   - Without the kit (D13), the step renders `g01`, the smoke line, and `r01-builtin`.
     `step.json`'s `max_memory_reserved_mb` (3,308) is the `g01` render's. The longer
     `r01-builtin` render peaked at 3,648 MiB, which is `hosts[0].vram_peak_mb`.
   - *Decision:* §17.4 asks for the smoke line's figure, so 3,308 MiB stands. The done file reports
     both. Window 1's host RAM and VRAM records should use the host's peak, 3,648 MiB.
4. **§17.4 "`VmHWM` after load and `VmRSS` after 60 s loaded and idle".**
   - `gpu_worker` resets `VmHWM` at each command (`5` to `/proc/self/clear_refs`), so each command
     reports its own peak. After the rest, `hwm_at_rest_mb` (3,104.6) is the peak since the last
     command, not the process's lifetime peak.
   - *Decision:* "VmHWM after load" is the `load` reply's `rss_peak_mb`: 5,329.4 MiB. "At rest" is
     `VmRSS` after 60 s: 3,104.6 MiB. These are the figures for §17.4's "each host's RAM at its
     loading peak and at rest".
5. **D13: `voice.prepare` with `r01`, without the kit.**
   - There is no owner kit, so the host used the model's built-in conditionals and there was no
     `voice.prepare`. `r01-builtin` (r01's text on the built-in voice) was rendered with seed
     `probe_seed("reference/r01", 1)` = 1,422,557,186.
   - `r01-builtin.flac` has 9 clipped samples: the float output peaked at +0.31 dBFS before the
     24-bit write.
   - *Decision:* keep the render as it is. It is a deterministic record, and 9 of 332,160 samples is
     mild. Flagged for window 2: if its clone preparation doesn't normalise the reference,
     normalise a copy's peak to −1 dBFS there, and don't touch this file.
6. **The T2 smoke test's listed command reports `not_run`.**
   - `tests_gpu/conftest.py` `real_app_home()` returns `Path(VOXPOP_HOME or
     config.DEFAULT_APP_HOME)`. The default is `"~/.local/share/voxpop"`, and the `~` is never
     expanded. So with no `VOXPOP_HOME`, `test_parity_smoke_chatterbox_env` is skipped with
     "not_run: environment chatterbox isn't installed at ~/.local/share/voxpop/envs/chatterbox".
     pytest still exits 0.
   - *Decision:* `tests_gpu/conftest.py` belongs to the `tests-gpu` unit, and this unit owns no
     files, so it wasn't edited. The test was run again with the same default spelled out:
     `VOXPOP_HOME=/home/david/.local/share/voxpop`, passed through `WSLENV`. It passed.
   - Follow-up for the `tests-gpu` owner: add `.expanduser()` in `real_app_home()`.
7. **G1 under the owner's 2026-12-16 decision.**
   - The only compute-only context was RoboStock's worker (PID 31760), which is allowed while idle.
   - *Decision:* apply G1 as `w1-preflight-baseline`'s errata 3 and 8 do: the median of 5 samples,
     plus steady memory. Before the step (15:04 UTC) and before the T2 test (15:08:51), utilisation
     was 0–1 %. Memory was 2,691–2,726 MiB against the baseline's 2,676.
   - The guard's own check before the context (15:05:40) said `clear`: 25 MiB foreign, a mean of
     0.4 % utilisation. No wait was needed.
   - ChapterStream's backend (PID 41308) and Ollama were running with no context on the card, so
     they didn't block (errata 7 of `w1-preflight-baseline`).
