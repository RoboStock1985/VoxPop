# Spec errata: window1-steps

Window 1's plan (SPEC §17.4, with §15.10, §16.7, §17.7; M0-PLAN D11, D12, D13) on top of the
window runner. Decided by Claude while the owner was away ("make sensible decisions without
asking"); owner to review.

1. **The declared plans stay; `run` uses the built ones.** window-runner's follow-up said to attach
   the bodies with `dataclasses.replace` on `PLANS["w1"]`. `engine/tests/test_gpu_window.py`
   (window-runner's file) checks that the skeleton runs every step `not_run` ("not built yet").
   - Decision: `PLANS` keeps the declared plans (names, order, flags, estimates).
   - `RUN_PLANS` is `PLANS` with the built bodies attached by `build_plan()`, plus w1's canary.
   - `main()` uses `RUN_PLANS` by default. `window2-steps` adds w2's bodies the same way.
2. **Detailed records go in files; `measurements` stay short.** §17.1 puts "measurements" in
   `step.json`, and `report` prints every measurement. Per-render lists would flood the note.
   - Decision: each step keeps its detail in its own folder: `renders.json`, `judges.json`,
     `planted.json`, `under-load.json`, `samples.jsonl`, `kit-check.json`, `envcheck-<env>.json`
     and `machine-baseline.json`. `measurements` hold counts, medians and the key figures.
   - Window-level files: `nq-probe-data.json` and `judge-m0.json`.
3. **Steps find earlier steps' files across the window's parts.** A step reads the newest folder
   of the step it needs that ended `pass`, `fail` or `not_measurable`. It searches this window
   first, then the parts it continues (D10). The running step reads its own folder. So `--only`,
   continuation windows and later-day CPU steps work. A `fail`ed `golden_a` (some renders
   missing) still provides the renders it has.
4. **Preflight: "the owner's confirmations".** The owner is away.
   - Decision: the check is the recorded go-ahead, with the owner's reply quoted when `--reply`
     gave one. With no reply, the record says the standing permission applies (D10).
   - It fails only when no go-ahead is recorded, which `run` never allows.
5. **Preflight: "standard checks pass" and "weights verified (full check)" in one run.**
   `envcheck --mode full` runs every standard check, plus the file check and the weight re-hash.
   - Decision: one `full` run each for `chatterbox` and `nq`, in the env's own interpreter. It
     uses no CUDA.
   - `Machine.env_check(env, mode)` is the seam. On the real machine it is `run_envcheck`, with a
     30-minute timeout.
6. **Preflight runs every check, then fails listing each failure.** It doesn't stop at the first
   failure, so one gate run shows the owner everything to fix.
7. **Preflight: "no VoxPop host running".** Decision: the guard's WSL process scan, looking for
   `-m voxpop_engine`, `.gpu_worker`, `.nq_worker` or `.server_shim`, and the lease keeper
   (`gpu_window.py _keep-lease`), excluding this process. An unreadable scan fails the check.
8. **Preflight: "the kernel log is readable".** When the run has GPU steps, its kernel logger is
   already reading, and its status decides. Otherwise the machine's kernel source is opened
   read-only and closed again.
9. **Preflight: the card.** The guard runs here too, or D11's test before any baseline. With the
   owner away, Windows `memory.used` above 4,096 MiB fails the check (D11) instead of asking.
10. **Preflight: the §17.2 re-run.** It doesn't gate: its checks are facts, and `not_measurable`
    entries are normal.
    - It is kept in `preflight/machine-baseline.json`, as window-baseline-kit suggested.
    - New `run --sysmem-fallback TEXT` carries the owner's reading into the re-run. Then the
      newest window's record holds the value the §10.10.5 version record wants.
11. **D13: when the kit counts.**
    - Only an accepted kit-check is used, with the owner's confirmations carried over from
      `kit.json`.
    - A missing folder, any defect, or kit-check failing to run means the built-in conditionals.
      The preflight still passes, and the reason is recorded.
    - The preflight never writes the owner's `kit.json`. Its result goes in
      `preflight/kit-check.json`.
    - The window records:
      - `kit`: the mode, and with a kit each file's name, SHA-256, transcript, duration and r01's
        trim;
      - `decisions.kit`;
      - `decisions.golden_set`: `parity-v1`, or `parity-v1-builtin` (provisional).
12. **idle_baseline holds the lease while it samples.** The step creates no CUDA context, so it
    isn't a GPU step. But holding the lease (purpose `gpu_window:<id>:idle_baseline`) stops
    lease-sharing GPU work from starting mid-measurement.
    - Before sampling, it runs the guard (D11 before any baseline) and the VoxPop process scan.
    - The lease wait and the samples run off the event loop: the lease refuses to wait on a loop,
      and the runner runs bodies inside `asyncio.run`.
13. **idle_baseline: 120 samples, not §10.8.3's 60.** §17.4 says 120, and guard.py already takes
    "at least 60".
    - Windows figures come from the `nvidia-smi.exe -lms` stream: memory, utilisation, power,
      temperature and clocks. If the stream stalls or ends, it falls back to one query a sample
      (memory and utilisation only). Each sample also has WSL's device memory.
    - The statistics: median, 95th percentile (nearest rank, as the guard computes it) and
      maximum of each figure.
    - A median above 4,096 MiB fails the step (D11): the card wasn't idle.
    - `Machine.idle_interval_s` is 1 s on the real machine.
14. **D12: `gpu.idle_baseline` is written as its own row in the `settings` table.** It goes
    through `db.Database`, while `run` holds the engine lock. `settings.py`'s registry has no
    such key, so `update_settings` would refuse it.
    - `get_settings` ignores the row, with a warning, until the key is registered (see
      Follow-ups in the done file).
    - The value is exactly guard.py's `{measured_at, used_mb, util_p95_pct, driver_version}`.
      window.json's `idle_baseline` holds the same value.
    - Opening the database creates it with the engine's own migrations if it doesn't exist yet.
      `nq_probe.py decide` does the same.
15. **parity_smoke: "device memory after the context" isn't measurable from outside the host.**
    The context is made inside the first `load`. It is recorded as null.
    - Before CUDA (after `ready`), after the weights (after `load`) and the peak (device readings
      after each line) are measured.
    - `max_memory_reserved` is the generate result's `vram_peak_mb`.
16. **parity_smoke: the patch telemetry and §15.10's `hit_token_cap`/`speech_tokens` come from
    the generate result's `engine` block.** `gpu_worker` doesn't pass that block on yet (the
    backend only logs it), so these are null until it does. See Follow-ups.
17. **parity_smoke: RAM at rest.** `VmRSS` and `VmHWM` are read from `/proc/<pid>/status` after the
    smoke line(s), after `rest_s` (60 s) loaded and idle. `VmHWM` after load is the load result's
    `rss_peak_mb`.
18. **D13's `r01-builtin`.** It is rendered in `parity_smoke`, only without a kit: r01's text on
    the built-in voice, seed key `reference/r01`, attempt 1. Its path is in
    `decisions.reference`, for window 2's clones. With a kit, `decisions.reference` names the
    kit's r01.
19. **r01 with a kit.** The file is never changed.
    - A copy cut to kit-check's `trim` span and mixed to mono is written as a 24-bit WAV in the
      step's scratch folder.
    - That copy goes to `voice.prepare` as `ref_audio` only: chatterbox's voice inputs are
      `ref_audio`.
20. **Capability seeds and items (§17.7).** Each item uses key `capability/<item>`, attempts 1–2:
    the same two seeds at every level of both controls, so the levels differ only by the control.
    - These seeds don't reuse run A's.
    - The default level is rendered too: 60 renders, as §17.4 lists.
21. **Safe-length items and seeds.** Items are `p01.s1.<nominal>` and `p01.s6.<nominal>`, cut
    with `probe_rules.cut_piece`. The seed key is `safe_length/<item>`, attempts 1–3.
    - Nominal 1,000 and 2,000 are recorded as `not_run` (§17.7).
    - The limit stays 350.
22. **A render that fails.**
    - A failure that isn't a stop rule is recorded under `missing` in `renders.json`, with its
      reason, and the step goes on.
    - A host that ended stops the step: run A must be one process. Jobs not reached are recorded
      as missing.
    - Any missing render fails the step, but the renders it has stay usable (M0-PLAN w1-golden:
      "each missing cell is recorded with its reason").
23. **golden_b: what counts as "under load".** The TTS host and the CPU judge are both loaded
    first. Then run B and the judge's pass over run A run concurrently.
    - A transcription counts only if it ended while run B was still generating.
    - Once run B ends, the judge stops, and the items not reached are listed as skipped.
    - Run A's transcripts made here are kept in `under-load.json`. The judge's F transcripts
      "alone" come from `nq_cpu`.
24. **The planted defects, made precise.** §17.4 leaves these open:
    - **Snapping.** The frames are 20 ms windows that slide one sample at a time and lie wholly
      inside ±150 ms of the target (so centres fall within ±140 ms) and inside the audio.
      Energy is the sum of squares over the channels. A tie goes to the frame nearest the
      target, then the earlier one.
    - **The fade-out** is `linspace(1, 0, N)` over the last 50 ms, so the last sample is exactly 0.
    - **Crossfades** are 10 ms, centred on the join (half before, half after). So `drop_span`
      removes exactly b − a samples and `repeat_span` adds exactly b − a.
    - `repeat_span` has one join, so one crossfade (§17.4 says "crossfades").
    - **Where.** Each defect's position is recorded in source samples (`at`, `end`, `length`) and
      in seconds (`at_s`, `end_s`, `len_s`, `target_s`), with the crossfade or fade length.
    - **Short renders.** The generator itself refuses `drop_span` and `repeat_span` for renders
      under 3 s, and `known_bad` records those as skipped.
    - **Files.** K files are 24-bit FLAC at the source's rate. libsndfile's encoder adds no time
      stamp, so the same input gives the same bytes; a test checks this.
    - **The source** is the run A FLAC, the stored 24-bit file.
25. **"5 files twice".** The first-seed renders of g01, g03, g05, g07 and g09, topped up from the
    other F renders if any is missing. Each is transcribed a second time in the same loaded
    process, after the pass.
26. **nq-probe-data.json judge ids.** Ids are §16.1's, minted from the results' `judge` reports.
    The fake ASR reports the same judge at both placements, because its judge has no device or
    compute type. Decision: when two judges share an id, the placement is appended, so
    `nq_decision` (which refuses repeated ids) can read fake windows. Real judges differ anyway.
27. **The M0 judge's transcripts of every golden render are made in `nq_cpu`.** §17.4 puts the
    per-render metrics "after the window". After its probe items, `nq_cpu`'s large-v3 transcribes
    run B, the in-process repeats, and the capability and safe-length renders. Run A's come from
    the probe pass.
    - The result is `judge-m0.json`, keyed `<window>/<step>/<file>`.
    - `w1-decide` can then compute §15.10's metrics, the determinism pairs, capability and safe
      length without running a judge itself.
    - `nq_cpu` is `later_ok`, so this may also finish on a later day.
28. **nq_cpu's optional `cpu_threads` 16 run is `not_run`.** The worker's `cpu_threads` is fixed at
    8 (the faster-whisper placement, §16.4), and without the kit there's no H.
29. **The no-CUDA confirmation (§16.7).** The CPU host's `/proc/<pid>/maps` is read for
    `libcuda.so` and `/dev/dxg`, and its `/proc/<pid>/fd` links for `/dev/dxg`.
    - Readings are taken after start, after load and after every transcription, and combined
      with OR. The number of readings is recorded.
    - A brief open between two readings could be missed. The readings are frequent.
30. **The nq steps run with whatever sets exist.** They are `not_run` only when there is nothing
    to transcribe. The set counts are recorded, and R1 names anything missing.
31. **wrap_up.**
    - "Memory back" means Windows `memory.used` at most 256 MiB above the idle baseline; below it
      is fine.
    - Any check that can't be measured makes the step `not_measurable`.
    - The note is drafted to `<window>/note-draft.md`, never `docs/research/`: `report` writes the
      research note, and a test must never write into the repository.
    - The owner's after-window tasks go into `owner_time`, replaced on a re-run:
      - golden verdicts, 15 min;
      - the capability A/B, 10 min;
      - the H label check, 5 min, or `not_run` without a kit.
    - The estimates add up to §17.4's "about 30 minutes".
    - window.json gets `closed`.
32. **D12: nq-probe.json's placement copied into window.json.** `decide` normally runs after
    `wrap_up`, because CPU work may finish later. So `wrap_up` copies the placement when
    `nq-probe.json` exists (newest part first), and otherwise records `pending` with the command
    to run. After `decide`, re-running `--only wrap_up` (a `later_ok` step) copies it.
33. **The canary** (window-runner's "add the plan's canary step") is §10.9.7's TTS pass: a fresh
    `chatterbox` host, `chatterbox-en`, `CANARY_TEXT` with `CANARY_SEED`, checked by
    `incidents.check_tts_canary`. Its FLAC is kept.
34. **H items' `label_checked`.** `kit.json` has no such field yet, so H items carry `false`
    until the owner's label check (after the window) records it. See Follow-ups for w1-decide.
35. **Machine seams added for the steps:** `shell` (§17.2), `env_check`, `idle_interval_s`,
    `rest_s`, and `derived_audio`.
    - `derived_audio` is a hook told of every audio file derived from a host's output (the K
      set). The fake ASR recognises audio only by its key, so T0's machine writes the edited
      sidecar there.
    - The real machine sets no hook.
36. **The settle's `host_mb` is the host's last reported reservation, not its peak (§10.9.5).**
    `GuardedHost` used the largest `vram_reserved_mb` any result reported. A step that unloads
    its own models (`nq_gpu` after turbo, the smoke tests: §17.4 says "unload") has already
    given that memory back before the hosts stop. So the settle's "half the host's VRAM back"
    could fail, and whether it did depended on telemetry timing: a false wedge. Found as an
    intermittent `vram_not_returned` after `nq_gpu` on fakes.
    - Decision: `host_mb` is what the host last reported holding: the unload's result, or the last
      command's. For a host that dies mid-command, that is its last known reservation, as before.
    - The peak is kept as `vram_peak_mb` in `step.json`'s `hosts`.
    - window-runner's tests pass unchanged. The end-to-end test checks that `nq_gpu`'s settle
      expects 0 MiB back while its peak was 4,500 MiB.
