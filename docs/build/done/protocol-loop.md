# protocol-loop: done

## What it builds
The host side of worker protocol v1, added to `engine/voxpop_engine/protocol.py`. It is still a worker-side module: the standard library, `registry`, `redact` and `lease`, plus `netguard` imported lazily.

- **Start-up hardening (§8.3, §10.3.3, §10.4.5).**
  - `start_host(fake=, gpu=, lease_fd=, oom_score_adj=)` runs steps 1–7 in order:
    1. the socket guard when `VOXPOP_NETGUARD=1`;
    2. `claim_stdout()`: the protocol stream becomes a private, non-inheritable dup of fd 1, and fd 1 goes to stderr;
    3. `HostSignals` handlers;
    4. `arm_parent_death_signal()`: PDEATHSIG with SIGTERM;
    5. `parent_is_gone()` → exit 3;
    6. `check_lease_fd()` (`/proc/self/fd` and `fstat` only; a regular `nvidia0.lock`; a fake host refuses the real lease directory) and `protect_lease_fd()` (non-inheritable, closed in forked children, `spawn`); or, for the CPU NQ worker, no lease fd and `CUDA_VISIBLE_DEVICES=""`;
    7. `write_oom_score_adj()`.
  - A failed check goes through `fail_startup()`: an `error` `internal` with `fatal: true` and `details.reason` (for example `lease_fd_invalid`), then exit 1.
  - `serve()` runs the loop and always ends through `exit_now`.
- **`HostSignals`.** SIGTERM and SIGINT only record the signal and log it with one `os.write`, taking no lock. SIGUSR1 makes `faulthandler` dump every thread's stack (`chain=False`).
- **`HostLease`**, the lease fd inside a host (§8.10, §10.3.2, §10.4.6).
  - A section begins with `LOCK_EX | LOCK_NB` on the shared OFD. This is a no-op when the engine already holds the lease, which is the normal case, and the host sends `acquired` with 0 s waited.
  - Otherwise the host waits as §10.3.4 says: `waiting` with the holder, `holder` when it changes, a stop check between tries, and `lease_wait_s` → `lease_timeout`. Any other lock failure is `lease_error`.
  - `teardown()` is the drain's `LOCK_EX`: polling with no time limit, and the `teardown` holder note when the engine is gone. **The host never calls `LOCK_UN`.**
- **`HostLoop`**, with the `HostBackend` and `CommandContext` that host units plug in.
  - **Reader thread.** It parses each line (`CommandParser`) and answers `ping` (§8.7.7: state, running, cached status, live RSS, `lease_held`) and `cancel` (§8.7.6) at once. It refuses commands during `shutdown` or a drain (`shutting_down`) and queues everything else.
  - **Main thread.** It runs one command at a time: the lease section, the backend's handler, the synchronise point before outputs and before every terminal event of a section, then the terminal event.
  - **Cancel.** Every case of §8.11.1 is covered: queued (answered at once), lease_wait, section (`ctx.step()`), after_call (`ctx.gpu_done()` discards a call model's output before it is written), writing (the write finishes, then the file is deleted), finished, and "cancel wins" over an error from a library that swallowed the stop.
  - **Errors.** `cuda` sends the error and exits 2 at once. `oom` frees memory before its error, and the host stays up.
  - **`shutdown`** unloads, synchronises, answers `done` with `unloaded`, and exits 0. It makes no lock call, and stdin EOF afterwards changes nothing.
  - **Drain** (§8.11.4), on SIGTERM, SIGINT, stdin EOF, a broken event pipe or `lease_error`:
    - queued commands end `shutting_down`;
    - the running command stops as a cancel does;
    - with a CUDA context: `LOCK_EX`, unload, synchronise, delete the holder note, exit 4;
    - without one: exit 4 at once.
- Also: `ProtocolWriter.set_on_broken()`, `StartupError`, `LeaseCallError`, `CommandCancelled`, `rss_mb()`, `engine_pid()`, and constants (`PARENT_PID_ENV`, `LEASE_FD_ENV`, `LEASE_FD_INVALID`, `IDLE_POLL_S`, `TEARDOWN_PURPOSE`, `PROGRESS_PHASE_OF`).

## Files
- `engine/voxpop_engine/protocol.py` (edited). It gains the host sections and an updated docstring. Nothing that existed before was changed.
- `engine/tests/test_protocol_loop.py` (new): 33 tests.
  - In-process: the loop runs on the test's main thread with a dummy backend on a temporary lease. The test plays the engine through the shared OFD, and a child process holding its own OFD plays another app.
  - Subprocesses: real host processes.
  - The C10 guard is armed around every test.
- `docs/build/spec-errata/protocol-loop.md`.

## Acceptance: met
- **`ping` within 1 s mid-command.** Three pings during a 2 s step loop each arrive in well under 1 s, `in_section`, with `running` and `lease_held`. Another ping arrives during one 2 s blocking call.
- **Cancel at a step.** `done` with `found: true`, then `cancelled` with `at: "section"`, within 1 s. The model stopped part-way, the synchronise came before `cancelled`, and no output file was left.
- **Drain on stdin EOF.** Exit 4. The host's only lock calls were `LOCK_EX|LOCK_NB`, and the drain's `LOCK_EX` came before the unload. The lease is still held afterwards, so no `LOCK_UN` happened. The `teardown` holder note named the host and was deleted before return.
- **Drain on SIGTERM**, and on SIGINT. Mid-command, the command ends `cancelled` with `at: "section"`; the queued command and later commands get `shutting_down`; `ping` says `draining`; three `LOCK_EX`, no `LOCK_UN`, the lease still held, and no note because the engine is alive.
- **In a real process:** SIGTERM gives exit 4 with every stdout line JSON (stray prints and child output went to the log), and the lease stays held.
- Also covered:
  - a drain waits out another app's section before unloading;
  - a drain with no context exits at once with no lock call;
  - a broken event pipe drains;
  - `shutdown` gives exit 0 with no lock call;
  - the lease events against a held test lease (the holder's pid); `lease_wait_s`; `lease_error`; `cuda` → exit 2; `oom`;
  - `ready` comes first, and a drain signal before `ready` exits 4;
  - parent gone → exit 3; a refused or missing lease fd → exit 1 with `lease_fd_invalid`;
  - the lease fd is closed in forks and never inherited across exec, with start method `spawn`;
  - PDEATHSIG delivers SIGTERM, so a host whose engine died drains (exit 4);
  - SIGUSR1 dumps stacks and nothing else; `oom_score_adj` 500.

## Tests (2026-12-09, about 18:30)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_protocol_loop.py`: **33 passed** in about 20 s. Three runs in a row all passed.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`: **1413 passed** in 136.7 s, exit 0. `test_protocol.py`'s 123 tests are unchanged and pass.
- Fakes only. No model, real lease or GPU was touched.

## Decisions
Details are in `docs/build/spec-errata/protocol-loop.md`. The main ones:
- **The engine holds the lease (§10.3.2 wins over §8.10).** A host's section starts with a `LOCK_EX` that is normally a no-op. The host waits with §8.10's events only when another OFD holds the lease. It never sends `released` and never unlocks; the engine releases after the terminal event.
- **A drain exits 4**, which settles §10.4.6's "exit 0", and `shutdown` exits 0 with no lock calls. Only a host with a CUDA context takes `LOCK_EX`, always, with no time limit.
- **`lease_fd_invalid`** is sent as a fatal `internal` with `details.reason`, because `ERROR_CODES` is pinned.
- **Every command can be stopped while queued or waiting for the lease.** Once running, only the cancellable ones stop. `shutdown` can't be cancelled.
- `ping` and `cancel` are still answered during `shutdown` and a drain.
- Signal handlers take no lock: they set a flag that the main thread polls at least every 0.05 s.

## Follow-ups
- **arbiter-core and worker-client:** take the lease through the host's OFD before sending a leased command, and release it after the terminal event. A host's `lease waiting` means the engine didn't. The engine must then adopt the host's `acquired` as a section on that OFD and release after the terminal event, or the lease stays held until the host exits. Log it as an engine fault in normal running.
- **gpu-worker-host:**
  - `main()` = parse argv → `start_host(fake=, lease_fd=args.lease_fd, oom_score_adj=)` → build the backend (a `HostBackend` subclass) → `ready_event(...)` → `serve(start, backend, CommandParser.for_host(host, fake=, tmp_dir=<app home>/tmp), host=, ready=, limits=)`.
  - Handlers call `ctx.step()` per model step, `ctx.progress()`, `ctx.output(path)` and `ctx.gpu_done()` before writing outputs.
  - Override `synchronize`, `has_cuda_context`, `status`, `unload_all`, `needs_lease` (a `voice.prepare` cache hit), `discard` (a cancelled `load`), `free_memory` and `classify`.
  - Fake hosts write the section ledger (§9.6.4): `enter` after `acquired`, `exit` at `gpu_done`/the synchronise point.
- **nq-worker-fake:** `start_host(gpu=False)` for `--device cpu`, which refuses `--lease-fd` and a non-empty `CUDA_VISIBLE_DEVICES`. Override `HostBackend.audio_duration_s` so `asr.transcribe`'s `max_hold_s` counts the audio.
- **gpu-worker-faults:** the subprocess cases of §9.7.1 row 2 can reuse this file's `HOST` and `MIDDLE` patterns (a PDEATHSIG test whose stdin stays open, and an unbuffered `Popen` for `select`).
- **Owner/SPEC:**
  - fold the §8.10/§10.3.2 decision into §8.10's text;
  - change §10.4.6 step 5 to exit 4;
  - add `lease_fd_invalid` to §8.12.1, or keep it as a `details.reason`.
