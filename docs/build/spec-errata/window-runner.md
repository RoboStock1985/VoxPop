# Spec errata: window-runner

1. **§17.1 against §9.7.3: what the go-ahead flag holds (M0-PLAN E11).** §17.1 says `run` needs
   the flag to "name this window's id"; §9.7.3 compares `VOXPOP_GPU_WINDOW` with today's UTC date.
   Decision, as E11 settled it: the flag holds the UTC date only.
   - A value in window-id form is refused (`bad_go_ahead`).
   - "Names this window" means the window id's date equals the flag (`wrong_window` otherwise).
   - The flag must equal today's UTC date (`stale_go_ahead` otherwise).
2. **Later CPU-only steps (D10).** A step marked `later_ok` may run in an earlier day's window.
   Two conditions: the window recorded its go-ahead, and the flag is today's date.
   - D10 names `known_bad`, `judge`, `report` and `nq_probe.py decide`. Added `nq_cpu`: §17.4 says
     CPU transcription left unfinished "may finish afterwards, under the same go-ahead".
   - Also added `wrap_up`. It uses no CUDA, and M0-PLAN's w2 judge unit runs `--window last-w2
     --only wrap_up` after `judge`, maybe on a later day.
   - `report` isn't a step and needs no flag: it only reads records and writes a draft.
3. **The holder purpose is cut to 40 characters.** §17.1's `gpu_window:<window id>:<step>` can be
   longer than lease v1's 40-character `purpose` (§10.2.3, `lease.TEXT_MAX`).
   `gpu_window:20261210-w2:spike_chatterbox_v3` is 42 characters. Decision: cut it to 40. Readers
   cut it to 40 for display anyway, and `step.json` keeps the full step name.
4. **One lease section per GPU step, on one open file description (OFD) that the step's hosts
   share.** §10.3.5 has one section per command in the engine; §17.1 gives each GPU-heavy step
   the purpose `…:<step>`.
   - Decision: the window holds the lease for the whole step. It passes the step's OFD to every
     host of the step, so a host's own `LOCK_EX` is a no-op (§10.3.2).
   - It releases only after the hosts have stopped and VRAM has settled.
   - A window is an exclusive session (§17.1 asks the owner to stop the sister app), so taking
     turns per command gains nothing. A host given another OFD would block in its own teardown.
   - §10.3.2 gives tools the purpose `probe`; for windows, §17.1's `gpu_window:<id>:<step>` wins.
5. **"Refuses if the preflight fails" has two readings. Decision: both apply.**
   - **Start checks before anything runs** (§9.7.3 items 2–4, purpose
     `gpu_window:<id>:start_check`):
     - The app home's engine lock is taken and held for the whole run. This also keeps D12's
       database writes safe.
     - When a built GPU step will run: the real lease within 60 s, with the guard run while
       holding it.
   - **The plan's `preflight` step** (§17.4) is a gate: if it doesn't pass, the window stops.
   - The M0 units run a window one `--only <step>` at a time. So a built GPU step is refused
     (`gate_not_passed`) unless the window's gate has passed in that window, or runs first in
     the same invocation.
6. **The guard before there is a baseline (D11).** `guard.Guard` returns `not_measurable` with no
   usable baseline, and takes no samples.
   - Decision: when every reason is about the baseline (not measured, stale or malformed), the
     window applies D11's test itself. The guard's scans must find no foreign app, and Windows
     `memory.used` must be at most 4,096 MiB in each of 5 samples, 1 s apart.
   - Any other `not_measurable` (a failed reading or scan) doesn't count as idle.
   - `shared` is never overridden. The owner is away, so busy means stop, not a question.
7. **Where the guard's baseline comes from.** `settings.py` has no `gpu.idle_baseline` key yet (a
   guard follow-up). Decision, in this order:
   1. `window.json`'s `idle_baseline` for this window.
   2. Else the newest earlier window's.
   3. Else `Machine.baseline`, a hook for the database setting once it exists.
8. **Stop rules in a tool process.**
   - **Device incident.** Either a fatal CUDA error, or a host exit during a GPU command after
     `ready`. The second counts because it happens inside the step's lease section (§10.9.1).
     - It gets an `i_<hex>` id in `window.json` `incidents`, and the step fails.
     - The hosts stop gracefully, and VRAM settles through `incidents.VramSettle`.
     - Later steps get `not_run`: "not reached: …; the owner decides whether to continue after a
       canary".
     - The window stays `stopped`, and later GPU steps are refused (`window_stopped`).
       `--continue-after-incident` runs the plan's `canary` step first. While the plan has no
       canary, that is refused too (`no_canary`).
     - A canary that fails sets the incident to `paused_canary`; one that passes sets it to
       `recovered`.
     - CPU-only steps may still run.
   - **Wedge (§10.9.6, M0-PLAN G5).** The settle fails. The tool hands the step's OFD to a
     detached keeper (`gpu_window.py _keep-lease`, holder purpose `gpu_window:<id>:wedged`). The
     keeper holds the lease until WSL restarts; SIGTERM releases it. Exit 4.
   - **Hung host.** It is never killed. The tool closes its own fd without `LOCK_UN`, so the hung
     host's reference keeps the lease held for the owner's choice. A hung host isn't a device
     incident (§10.9.1). Exit 3.
   - **Other stops.** The window also stops when the guard finds the card not idle before a
     context (that step is `not_run`), and when the lease stays busy for 60 s at a step (also
     `not_run`). A gate that doesn't pass, or an interrupt, stops it too. These stops clear at
     the next run, whose start checks look at the card again.
9. **Every GPU step settles.** §10.3.5's teardown row: planned stops settle too.
   - `before_mb` comes from the telemetry's WSL readings, plus a reading after each `load`.
   - `host_mb` is the hosts' reported `vram_reserved_mb`, so VRAM that never comes back is caught
     (`vram_not_returned`).
10. **States in `window.json`.** §1.5.4's four states are step results. `window.json` also shows
    `pending` (not reached by any run yet) and `running` (running now, or a run was cut off).
    - Re-running a step moves its existing folder, finished or not, to `<step>.aside-<k>`, and
      records that under the step's `aside`. Nothing is deleted.
    - With neither `--from` nor `--only`, `run` resumes every step that hasn't ended.
11. **Additions to the evidence tree.**
    - `kernel/`: the kernel log for the whole run, through `evidence.KernelLogger`. Each step's
      `logs/kernel.log` holds its own period, ±1 s.
    - `<step>/logs/hosts.log`.
    - `note-draft.md`: what `report` writes when the note already exists.
    - In `telemetry.jsonl`, the `win` object carries `age_s`: the newest sample from the `-lms`
      stream, reused while fresh. After 5 s without one it is null, with `win_error`.
    - `window.json` adds `runs` (every invocation: argv, the flag, start checks, steps, exit),
      `stopped`, `continues`, `owner_time` and `decisions`.
12. **FLAC outputs.** §17.1: "every rendered output, 24-bit FLAC at the native rate, with any
    clipping recorded". `audio.encode_take` rescales hot audio; the window doesn't. Samples at or
    past full scale are counted (`clipped_samples`) and written at full scale.
13. **Exit codes** (the SPEC gives none):
    - 0: every step ended `pass`, `not_measurable` or `not_run`.
    - 1: a step failed.
    - 2: refused or bad usage.
    - 3: the window stopped.
    - 4: wedged.
    - 130: interrupted.
14. **Fake mode and the test lease.**
    - "Refuses in fake mode": `--fake` (accepted only so it can be refused), or any
      `VOXPOP_FAKE_*` variable. This matches `config.default_paths`' real-mode rule.
    - "With a test lease directory": `VOXPOP_GPU_LEASE_DIR` set at all (§9.7.3 item 2).
15. **Continuation windows (D10).** `<date>-w<n><letter>` records `continues`: the newest earlier
    window of its plan.
    - With neither `--from` nor `--only`, it runs its gate steps again. It also runs every step
      the earlier parts didn't end with `pass`, `fail` or `not_measurable`.
    - `report` drafts one note for the whole chain, named after the first part's date.
16. **`report`.** It writes `docs/research/<YYYY-MM-DD>-gpu-window-<n>.md` only when no such note
    exists, or with `--force`.
    - Otherwise the fresh draft goes to `<window dir>/note-draft.md`, so a note edited by hand is
      never overwritten.
    - It doesn't touch `STATUS.md`. The build runner or the owner links the note.
17. **Plan skeletons.** This unit defines w1's and w2's step lists: names, order, GPU flags and
    estimates. The bodies are left unbuilt.
    - `capability` and `safe_length` aren't steps of their own: §17.4 runs them inside
      `golden_a`'s host process.
    - An unbuilt step ends `not_run` and touches nothing. An unbuilt gate stops the window.
