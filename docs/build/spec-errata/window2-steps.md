# Spec errata: window2-steps

Unit `window2-steps`: window 2's plan in `tools/gpu_window.py`, run on fakes. Each item gives the
SPEC section, what is ambiguous, contradictory or doesn't match reality, and what was decided.
All decisions are Claude's, made while the owner was away; owner to review.

1. **§17.5 prep 4, "spike scripts with `--result`": the inputs.** SPEC says only that the script
   writes its result as JSON to `--result`. *Decided:* the scripts' contract is
   `<env python> -s tools/spike/spike_<engine>.py --job <job.json> --result <result.json>`. The
   job (schema 1) carries everything a script needs: the snapshot, overrides, parity's settings,
   the reference, the lines with seeds and output paths, `rest_s`, the cache folder, the server's
   URL. `spike_job` and `read_result` document the two shapes. The w2-env units write the scripts
   to this contract.

2. **§17.5, who starts the servers.** The table says ZONOS3's server is "started in its own
   process group through §8's start shim", and that `gpu_window.py` stops each process. It doesn't
   say where the server's command line comes from; that is upstream knowledge the w2-env-zonos3
   unit gains. *Decided:* `gpu_window.py` is the supervisor. It asks the spike script for the
   command (`spike_zonos3.py --server-argv --job <job.json>` prints a JSON array, touching no GPU),
   starts the server through the shim, runs the spike script as the server's client, and stops the
   server itself.

3. **§17.5, in-process spike scripts and the shim.** §8.14's shim is written for servers; for
   spike scripts §17.5 asks only for "its engine's environment with the host settings of §14.8".
   *Decided:* every spike process goes through the shim: spike scripts, servers and clients. That
   gives each one its own process group and session, PDEATHSIG SIGTERM, the ownership marker the
   sweep needs, the step's lease OFD, and an environment built from nothing for its engine. Every
   process is then stopped one way: SIGTERM to its process group.

4. **The w2 preflight.** §17.5 doesn't spell out window 2's preflight. `PLANS` says
   "confirmations, environments, lease free, the guard". *Decided:*
   - **The gate checks:** the confirmations, no VoxPop process, the lease free, the kernel log,
     the card idle (window 1's baseline, else D11), the owner kit (D13), and a reference for the
     clones.
   - **Recorded, but not gating:** the full check of each spike environment plus `nq`, and each
     spike's readiness. A spike that can't start is blocked on its own and doesn't hold up the
     others (D14; §17.6 "A blocked engine ... doesn't hold up M0").

5. **The reference for the clones (§17.5 "clone from `r01`"; D13).** *Decided:* the reference is
   an accepted owner kit's `r01`, trimmed to kit-check's span. Without a kit it is the newest
   window 1's `r01-builtin`, from window 1's `decisions.reference`. With neither, the gate fails.
   For Qwen3-TTS ("r01's first two sentences with their exact text"), the job gives r01's whole
   audio, its text and its sentences. Cutting the clip at the end of the second sentence is left
   to the qwen3tts spike script: there are no word timings for `r01-builtin`.

6. **§17.6, when the verdict is known.** `works` needs p01's WER ≤ 0.15, "judged after the
   window", yet a spike step must write its verdict. *Decided:*
   - The spike step writes the verdict its own checks give (`works`, `works_with_overrides` or
     `blocked`), with `provisional: true` and `intelligibility.state: pending`.
   - `judge` (the M0 judge: large-v3, cpu_int8, in a CPU `nq` host) writes p01's WER and CER and
     makes the verdict final. `works` becomes `blocked` when WER > 0.15, with the blocker filled
     in.
   - WER is compared with 0.15 inclusively, with a 1e-9 tolerance.
   - A p01 the judge can't hear is `not_measurable`, and its verdict stays provisional.

7. **§17.6 timeboxes: "the step stops at its next safe point, never by a kill".**
   *Decided:*
   - The cap is checked before each attempt, and every telemetry interval while a process runs.
   - At the cap, the running process's group gets SIGTERM, the graceful stop request. That is the
     tool's next safe point. A process still running after the bound is hung.
   - The step ends `fail` with reason exactly `timebox`.
   - The verdict is `blocked`, with symptom "timebox reached [during attempt k (...)]". Its `next`
     names the rest of the attempt that was cut off and the attempts not yet tried.
   - The cap counts from the step's start.
   - When the bar is already met and the cap comes during the CUDA server's second start (item
     9), the verdict stands and the second start is recorded as `timebox`. A cap stops work; it
     doesn't undo a result.

8. **§17.6's `timebox` object.** *Decided:*
   - `budget_h` is the preparation timebox: half a working day is 4 h, and about a day is 8 h
     (the example's ZONOS3 value).
   - `used_h` is null, since the window can't know the preparation time; the note fills it in.
   - `window_cap_min` is §17.5's cap, and `window_used_min` is the step's elapsed time.
   - `reached` was added.

9. **§17.5, ZONOS3's memory ratio ("0.5 for the first start, then once more derived from the
   measured budget", PLAN §6 Rule 7).** *Decided:*
   - **Start 1** uses `--memory-ratio 0.5` and runs g01, then p01, then 60 s of rest.
   - **Between the starts:** the budget is start 1's device-wide delta. After VRAM settles, the
     ratio is budget ÷ the free memory read just before the launch, rounded up to a thousandth.
   - **Start 2** runs g01 only, to check that the derived ratio works.
   - A budget that doesn't fit means no start, with the reason recorded.
   - A second start that fails is a note: the verdict comes from start 1.

10. **§17.5, "if time runs out and the CUDA server works, the ggml spike is `not_run`".**
    *Decided:* time runs out when less of the window's UTC day (D10) is left than the ggml cap,
    and the CUDA server's verdict is `works` or `works_with_overrides`. The step is then
    `not_run`. Its record has `verdict: null` and `not_run: {reason, moved_to: "M4"}` (M0-PLAN
    unit 145's "a recorded not_run").

11. **§17.5 and §10.9.1, device incidents from processes that aren't hosts.** *Decided:*
    - **`cuda_error`:** the result's `error.kind` is `cuda_fatal`. Or a GPU process failed and
      its log tail holds one of §8.12.3's CUDA error markers (out-of-memory lines don't count).
    - **`host_died`:** a GPU process died by a signal VoxPop didn't send.
    - **`server_error`:** the client reports an HTTP 5xx or a dropped connection (its `error.kind`
      is `server_error`). Or the server dies by a signal during the requests or while loaded and
      idle.
    - **An ordinary failure, not an incident:** a server or spike script that exits with a code
      (not a signal), whose attempt failed. The next override is then tried.
    - **The record:** an incident makes the verdict `blocked`, with the incident as the blocker.

12. **The bound before a process is hung.** §17.5 says "One that won't exit is hung (§10)" with
    no time. `HOST_EXIT_S` (30 s) is a host's. *Decided:* `SpikeTools.exit_s` is 120 s after
    SIGTERM for spike processes, because a CUDA server's shutdown can take a while. A hung process
    is never killed: the window stops, and the runner closes its OFD without `LOCK_UN`, so the
    lease stays held through the process's own reference.

13. **The settle with processes that aren't hosts (§17.5: "wait until every descendant has exited
    and VRAM has settled; then release the lease").** The runner's settle knew only `host()`
    hosts. *Decided* (small runner changes in `gpu_window.py`):
    - **`StepContext.procs`:** `stop_hosts` also stops a step's own processes and reports the
      hung ones.
    - **`settle_before_mb` and `settle_host_mb`:** the device reading taken just before the last
      GPU process stopped, and what it held.
    - **`settle_now`:** settles between two GPU processes of one step. A failed one is kept as
      `failed_settle`, and the runner treats it as a wedge.

14. **§17.5's cache listings, and which `~`.** Spike processes get a private `HOME` (§14.8), so
    their tools' caches land in the app home. *Decided:*
    - **Which home:** `~` is the real user's home (`Path.home()`). That is where a write would
      break §0 rule 2.
    - **The listing:** an `lstat` of each root and everything under it, with links not followed,
      at most 200,000 entries.
    - **What counts as a leak:** a new entry, or a file or link whose size or mtime changed. A
      directory's own mtime is ignored, and a deletion isn't a leak.
    - **Where it goes:** the full listings are in `caches-before.json` and `caches-after.json`.
      The record keeps the first 50 leaks and the count.

15. **`env` overrides and the shim (§8.14 step 5: the server's environment is built from
    nothing).** `FLA_TILELANG=0` and `ZONOS3_USE_TRAINING_SONIC_EXPERTS=0` only reach the server if
    `setup/envs/zonos3/env.lock.json` names them in `host_env`. *Decided:*
    - The tool hands the shim the lock's `host_env` values, as the engine does for hosts, with the
      attempt's `env` overrides on top.
    - An `env` override that the lock doesn't name fails its attempt before anything starts ("it
      can't reach the process"), rather than being dropped silently.

16. **§17.6's `model_key`.** The spike engines aren't in the registry yet. *Decided:*
    - Chatterbox V3 is `chatterbox-mtl-v3` (weights `chatterbox`, at its pinned revision).
    - The others use `setup/models.lock.json`'s names: `qwen3-tts-base`, `voxcpm2` and
      `zonos3-mini`.
    - `model_rev` comes from the lock, unless the script reports the revision it loaded.

17. **§17.5, p01's pieces.**
    - Chatterbox V3: sentence ends, at most 350 characters a piece, split by the tool
      (`split_passage`).
    - Qwen3-TTS: one call.
    - VoxCPM2 ("as its documentation advises") and ZONOS3: `pieces: null`, so the script decides.

18. **§17.5, Chatterbox V3's "parity's settings".** *Decided:*
    - The stock attempt uses the registry's defaults for the multilingual model: exaggeration
      0.5, cfg_weight 0.35, temperature 0.8, repetition_penalty 1.2, min_p 0.08 and top_p 0.92,
      with `language_id` en.
    - The second attempt adds TF32 and the watermarker on CUDA, as overrides of kind `setting`.

19. **§17.5, VoxCPM2's "`optimize` off if it is on by default".** The window can't know the
    default. *Decided:* it is always listed as attempt 2. If optimize is already off by default,
    the script runs it as the stock settings and may say so in `notes`.

20. **§17.6's record file and re-runs.** *Decided:*
    - The record is written to `spikes/<record>.json`, with ZONOS3's two names per D21.
    - It is copied to `<step>/spike.json`, so a re-run's old folder, moved aside, keeps its own.
    - A spike with no verdict writes no record. That covers a guard or lease stop, which says
      nothing about the engine.

21. **Window 2's canary.** §17.5 has none. *Decided:* window 1's canary (a fresh `chatterbox`
    host and one short line) is the canary for `--continue-after-incident`.

22. **Window 2's wrap_up.** *Decided:*
    - The same checks as window 1's: no VoxPop process, the lease free, memory back.
    - No owner tasks, since §17.5 says the owner's part is the window itself.
    - `decisions.spikes` records each verdict, and `complete` says whether every target engine has
      a final verdict or a recorded `not_run`. `complete` isn't a check.

23. **§17.6, the measurements.**
    - **In process:** `vram_peak_mb` is the script's `max_memory_reserved` plus `context_mb` (or
      its `peak_mb`). The device-wide delta is also kept, as `device_delta_mb`. `ram_load_peak_mb`
      is the script's `VmHWM` after load (else the largest sampled), and `ram_steady_mb` its
      `VmRSS` after `rest_s`.
    - **Servers:** `vram_peak_mb` is the device-wide delta, with `vram_preallocated` true when a
      memory ratio was given. `ram_load_peak_mb` is the sum over the server's process group of
      each process's largest sampled `VmHWM`. `ram_steady_mb` is the group's `VmRSS` after the
      tool's own 60 s rest.

24. **The report (§17.6: "the research note gives each engine's verdict, its numbers and, for a
    blocker, the record's text").** *Decided:* `draft_note`'s line for each spike now gives the
    verdict (marked provisional until judged), CUDA, the load and first-start times, RTF, WER and
    CER, peak VRAM, RAM, the overrides, the cache leak count, and the blocker with what was tried
    and what is next.

25. **A conflict with another unit's test (not SPEC).**
    `engine/tests/test_gpu_window_w1.py:283` asserts `gw.RUN_PLANS["w2"] is gw.PLANS["w2"]`. That
    held while window 2 had no bodies, and window1-steps itself asked this unit to attach them to
    `RUN_PLANS`. *Decided:* `PLANS` stays declared (unchanged) and `RUN_PLANS["w2"]` is built, so
    that assertion now fails. The file belongs to window1-steps and isn't this unit's to edit. Its
    owner should replace the line with `assert gw.RUN_PLANS["w2"].names() ==
    gw.PLANS["w2"].names()`.
