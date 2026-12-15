# Done: window2-steps

Window 2's plan (SPEC §17.5 and §17.6; M0-PLAN D14, D21 and D22) is in `tools/gpu_window.py`, run
end to end on fakes. Nothing touched the GPU, the real lease, a model or a paid API.

## What it does
- **The plan.** `RUN_PLANS["w2"]` is `build_plan(PLANS["w2"], W2_BODIES, canary=W2_CANARY)`.
  - `PLANS` stays declared.
  - The canary is window 1's: a fresh `chatterbox` host and one short line. With it,
    `--continue-after-incident` works for window 2.
- **`preflight`** is the gate. Its checks:
  - the confirmations, no VoxPop process, the lease free and the kernel log readable;
  - the card idle, by the guard on window 1's baseline (else D11);
  - the owner kit (D13);
  - the reference for the clones: an accepted kit's `r01`, else window 1's `r01-builtin`.

  It also records, without gating, the full check of `chatterbox-v3`, `qwen3tts`, `voxcpm2`,
  `zonos3` and `nq`, and each spike's readiness. A spike that can't start is blocked on its own
  (D14).
- **The five spikes, in §17.5's order.** Each is one lease section.
  - **Readiness, without GPU work.** The spike needs its environment installed, its script
    written, its lock, the preflight's check of its environment passed, the weights on disk and
    the reference. ggml also needs `setup/envs/zonos3/ggml-build.json`, with no blocker and the
    binary's SHA-256 matching. If anything is missing, the spike is `blocked` and nothing starts.
  - **The cache listings.** `~/.cache`, `~/.nv` and `~/.triton` are listed before and after the
    spike. New or changed entries are recorded as leaks: the full listings and the leaks go in
    `caches*.json`, and the first 50 leaks, with the count, go in the record.
  - **The attempts.** They run in §17.5's override order, under the cap.
    - The guard runs before each GPU process.
    - Every process starts through the real server shim, from the run's main thread, with the
      step's lease OFD. It leads its own process group, has PDEATHSIG SIGTERM and carries the
      ownership marker.
    - **In process:** the spike script runs alone.
    - **Servers:** `spike_zonos3.py --server-argv` gives the command line. The server starts
      through the shim, and the spike script runs as its client. The server then rests for 60 s
      before its group's `VmRSS` is read. Last, SIGTERM goes to its process group, and the step
      waits until every process of the group and every descendant has exited.
    - **The CUDA server** starts at `--memory-ratio` 0.5. Once VRAM has settled, it starts again
      at budget ÷ free (PLAN §6 Rule 7).
    - VRAM settles between GPU processes. After the last one, the runner settles from the reading
      taken just before it stopped.
  - **The record.** `spikes/<record>.json` is schema 1, with D21's `zonos3-cuda_server` and
    `zonos3-ggml_cuda`. It holds:
    - §17.6's fields;
    - also `attempts`, `settles`, `provisional`, `intelligibility` and `not_run`.

    A copy goes to `<step>/spike.json`. The outputs are `<step>/a<k>.g01.flac` and
    `<step>/a<k>.p01.flac`. Each attempt's job, result and process logs are in
    `<step>/attempt-<k>/`.
  - **How a spike step ends:**
    - `pass` for `works` or `works_with_overrides` (provisional until judged);
    - `fail` with reason `timebox` when the cap is reached (verdict `blocked`, saying what is
      left to try);
    - `fail` with reason `blocked: …` otherwise;
    - `not_run` for ggml when time runs out and the CUDA server works (moved to M4).
  - **The stop rules:**
    - `cuda_error`: the result reports `cuda_fatal`, or a failed GPU process's log shows a fatal
      CUDA error;
    - `host_died`: a GPU process died by a signal VoxPop didn't send;
    - `server_error`: an HTTP 5xx, a dropped connection, or a server dying by a signal;
    - hung: a process still running 120 s after SIGTERM. It is never killed: the window stops and
      the lease stays held through the process's OFD.
- **`judge`** (a CPU step, `later_ok`). The M0 judge (large-v3, cpu_int8, in a CPU `nq` host)
  hears each spike's p01. WER and CER go into the record. `works` becomes `blocked` when WER is
  above 0.15, and the verdict becomes final.
- **`wrap_up`.** It checks that no VoxPop process is left, the lease is free and memory is back.
  It records `decisions.spikes` (the verdicts, and `complete`), closes the window and drafts the
  note.
- **The spike script contract**, for the w2-env units, is documented on `spike_job` (the job)
  and `read_result` (the result), with `--server-argv` for servers.
- **Framework changes in `gpu_window.py`:**
  - `StepContext.procs`: `stop_hosts` stops a step's own processes too and reports the hung
    ones.
  - `settle_before_mb`, `settle_host_mb`, `settle_now` and `failed_settle` on `StepContext`, and
    `WindowRunner.settle()`.
  - `Machine.spikes`, a `SpikeTools`. `real_machine` wires in `real_spike_tools`.
- **Refactors, same behaviour:**
  - `w1_preflight`'s checks moved into `check_confirmations`, `check_no_voxpop`,
    `check_lease_free`, `check_card_idle`, `check_env` and `check_owner_kit`;
  - `w1_wrap_up`'s into `wrap_up_checks`, `set_owner_tasks`, `close_window` and
    `end_with_checks`.
- **`report`.** Each spike's line now gives:
  - the verdict, and whether it is provisional;
  - CUDA, the load and first-start times, RTF, WER and CER, VRAM and RAM;
  - the overrides and the cache leaks;
  - the blocker, with what was tried and what is next.

## Files
- `tools/gpu_window.py`: edited ("Window 2's steps", the runner hooks, the refactors, the report
  line, `RUN_PLANS`).
- `engine/tests/test_gpu_window_w2.py`: new, 12 tests.
- `docs/build/spec-errata/window2-steps.md`: 25 items.

## Tests (2026-12-10)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_gpu_window_w2.py`:
  **12 passed** (68 s).
  - After the last fix to the process code, the first 9 tests passed twice in a row. All 12
    then passed in this command, and again inside the full run below.
- With the related files (`test_gpu_window.py`, `test_gpu_window_w1.py`,
  `test_gpu_window_baseline.py` and `test_server_shim.py`), everything passed except w1's stale
  assertion (below). Those files cover the refactored window 1 preflight, wrap-up and runner.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`
  (run with `-p no:cacheprovider`): **2761 passed, 5 failed** in 26 min.
  - `test_gpu_window_w1.py::test_the_run_plans_attach_every_w1_body_and_a_canary` is **caused
    by this unit, as expected**. Line 283 asserts `gw.RUN_PLANS["w2"] is gw.PLANS["w2"]`, which
    held only while window 2 had no bodies. window1-steps itself asked this unit to attach the
    bodies to `RUN_PLANS`. The file is window1-steps', not this unit's (errata 25; follow-up
    below).
  - `test_hygiene::test_no_sister_app_names_outside_docs`: the known hits, in other units'
    files. This unit's files are clean.
  - `test_launcher_source::test_quit_chain_steps`: stale since `launcher-selftest` (D19), as
    earlier units recorded.
  - `test_fake_device::test_concurrent_processes_append_whole_lines`: the known load flake. It
    passed when rerun alone.
  - `scenarios/test_slice.py::test_one_line_from_the_api_to_a_played_flac_take_with_provenance_and_verdict`:
    **not this unit's.** It fails alone too ("no checked take" within 90 s), but it runs a live
    engine, and no engine module imports `tools/gpu_window.py`. While this run went,
    `engine/voxpop_engine/wiring.py`, `__main__.py`, `scheduler.py`, `routes/admin.py` and
    `routes/gpu.py` were being edited by another unit (13:28–13:48).

How the tests stay safe:
- The real lease directory is guarded.
- `real_machine`, `real_spike_tools`, `spawn_keeper`, `real_shell`, `run_envcheck`,
  `gpu.real_readings` and `interop.run_powershell` raise in every test.
- Spike scripts and servers are small fake Python programs. They go through the real shim, under
  a test lease, a test app home and a temporary home for the caches, on 127.0.0.1 ports picked
  free.
- The only processes a test kills are the fake servers it left hung on purpose.
- The fake device frees an exited process's VRAM after 0.02 s (`settle_s`), as the driver does at
  exit. With the 0.5 s default, the scaled settle's guard called the memory "unexplained" and
  settled early.

## Acceptance: met
- **A spike step writes a schema-1 record and verdict.** In the end-to-end run, every spike
  writes its record:
  - `chatterbox-v3` is `works_with_overrides`, after attempt 1 failed;
  - `qwen3tts` is `works`, with a cache leak recorded;
  - `voxcpm2` is `works` in the window, then `blocked` by the judge (WER > 0.15);
  - `zonos3-cuda_server` is `works_with_overrides`, with both starts and the derived ratio;
  - `zonos3-ggml_cuda` is `works`.

  Every evidence path exists. The focused tests also cover `blocked` (can't start, incident,
  hung) and `not_run` (time runs out).
- **A fake server is stopped by its process group with SIGTERM only.** The ggml test checks
  that:
  - exactly one `killpg(<server pid>, SIGTERM)` is sent, and no other signal;
  - the server and its child (same group) each log signal 15 and exit;
  - the settle passes and the lease is free.

  The end-to-end run checks the same for all three server starts, with no SIGKILL anywhere.
- **A reached cap ends the step with `timebox`.** A hanging VoxCPM2 spike with a 3 s cap gives:
  - the step `fail` with reason `timebox`, and the window not stopped;
  - verdict `blocked`, "timebox reached during attempt 1 (stock settings)", whose next steps
    name attempt 2 (`optimize=off`);
  - the spike stopped by SIGTERM to its group (exit −15, not hung);
  - the settle passes and the lease is free.

## Decisions
All 25 are in `docs/build/spec-errata/window2-steps.md`. The main ones:
- **The spike script contract:** `--job`/`--result`, and `--server-argv` for servers.
- **The supervisor:** `gpu_window.py` supervises the servers; the spike script is their client.
- **The shim for every process:** every spike process goes through it.
- **The preflight:** it gates on window-level checks only.
- **The reference:** the kit's `r01`, else window 1's `r01-builtin`.
- **Provisional verdicts:** a verdict stays provisional until `judge`.
- **The timebox:** SIGTERM at the cap; the reason is exactly `timebox`; the next steps name what
  is left.
- **The memory ratio:** 0.5, then budget ÷ free, rounded up.
- **"Time runs out" for ggml:** less of the window's UTC day is left than the cap.
- **Incidents:** how each kind is classified.
- **Hung:** a 120 s bound after SIGTERM.
- **The cache listings:** of the real home.
- **`env` overrides:** an override the lock's `host_env` doesn't name fails its attempt.
- **Model keys:** the spike engines' keys.

## Follow-ups from dependencies
- **window-runner → window2-steps, all done:**
  - `ctx.guard_before_context(name)` before every process that creates a CUDA context, and
    `ctx.lease_fd` passed (`pass_fds`, `--lease-fd`, `VOXPOP_LEASE_FD` through the shim);
  - `DeviceIncident("server_error")` for a server failing mid-request, and `HostHung` for a
    process that won't exit;
  - `spikes/<engine>.json` with its verdict (D21's names for ZONOS3), read by `report`.
- **server-shim → "the M0 window 2 spike tool":**
  - **Done:**
    - the shim started from a thread that outlives the server (the run's main thread);
    - `pass_fds=(lease_fd,)`, `cwd=ENGINE_DIR` and `-s`;
    - teardown with `os.killpg(<pid>, SIGTERM)` only;
    - servers that don't exit on SIGTERM are hung, never killed.
  - **Enforced here, left for w2-env-zonos3:** "any variable a server needs must be in
    `host_env`". An `env` override the lock doesn't name fails its attempt. The list goes in
    zonos3's lock.
  - **Left:** a `--cwd` option, only if upstream's server needs a cwd other than its private
    `HOME` (w2-env-zonos3 will know).
- **window-rules:** nothing was addressed to this unit. Its `cell_metrics`, `sentences` and
  `transcript_of` are used here.
- **window1-steps → "attach w2's bodies with `build_plan` into `RUN_PLANS`; leave `PLANS`
  declared":** done. This is what makes their line-283 assertion stale (below).

## Follow-ups
- **window1-steps' test owner:** in `engine/tests/test_gpu_window_w1.py:283`, replace
  `assert gw.RUN_PLANS["w2"] is gw.PLANS["w2"]` with
  `assert gw.RUN_PLANS["w2"].names() == gw.PLANS["w2"].names()`. It is a one-line follow-up
  unit; this unit may not edit that file.
- **w2-env-chatterbox-v3, w2-env-qwen3tts, w2-env-voxcpm2 and w2-env-zonos3:** write
  `tools/spike/spike_<engine>.py` to the contract on `spike_job` and `read_result`:
  - read `--job` and write `--result` (also on a failure, when possible);
  - write each line's `out_wav`; with `pieces`, join them in order;
  - report `cuda`, `times`, `lines`, `vram` and `ram`, and `error.kind` `cuda_fatal` for a
    fatal CUDA error;
  - exit on SIGTERM;
  - ZONOS3's client reports `server_error` for an HTTP 5xx or a dropped connection;
  - in process, wait the job's `rest_s` loaded and idle before reading `VmRSS`.
- **w2-env-qwen3tts:** §17.5 clones from "r01's first two sentences with their exact text". The
  job gives r01's whole audio, its text and its `sentences`. The script must cut the clip at the
  end of the second sentence, or record why not. `r01-builtin` has no word timings.
- **w2-env-voxcpm2:** if `optimize` is already off by default, attempt 2 equals the stock
  settings. Say so in `notes`.
- **w2-env-zonos3:**
  - `setup/envs/zonos3/env.lock.json`'s `host_env` must name `FLA_TILELANG` and
    `ZONOS3_USE_TRAINING_SONIC_EXPERTS`, plus any compile settings the server needs (e.g.
    `MAX_JOBS=4`). The shim drops everything else.
  - Record the pinned upstream as `source: {repo, commit}`.
  - `--server-argv` builds the server's command from the job: the port, the memory ratio, the
    `--attn` flag override, caches under `cache_dir`, and `compile_jobs` 4.
- **w2-build-zonos3-ggml:** write `setup/envs/zonos3/ggml-build.json` as `{"schema": 1, "binary":
  "<absolute path>", "sha256": "<hex>", "commit": "<40 hex>", "blocker": null}`. A missing
  toolkit is `"blocker": {"symptom": …}` (D14).
- **The envcheck owner:** `envcheck --env <spike env> --mode full` must work for
  `chatterbox-v3`, `qwen3tts`, `voxcpm2` and `zonos3`. The w2 preflight runs it, and a failing
  check blocks that spike without GPU work.
- **The w2 gpu units:**
  - Run `--plan w2 --only preflight` first, then one `--only spike_<x>` per unit; `w2-wrapup`
    runs `--only judge`, `--only wrap_up`, then `report`.
  - Check that 120 s after SIGTERM is enough for the real ZONOS3 server to exit.
  - The real `~/.cache` listing may be large (only `lstat` calls).
- **The incidents/settle owner:** the settle's step 4 ends "settled (unexplained)" while
  VoxPop's own just-exited process still holds VRAM, if that memory takes longer than
  `SETTLE_MIN_S` to come back and the guard (with a baseline) calls it foreign. Seen on fakes
  with a 0.5 s release delay. The next guard then stops the window. Consider excluding the
  stopped processes' own memory.
- **The SPEC owner:** fold errata 1–24 into §17.5 and §17.6: the contract, the provisional
  verdict, the timebox semantics, the memory-ratio check, and the ggml time rule.
- **Whoever owns the live-engine slice (`tests/scenarios/test_slice.py`):** it failed alone
  during this run while engine files were being edited by another unit. Recheck it once that
  unit ends.
