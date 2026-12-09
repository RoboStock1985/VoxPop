# protocol-loop: SPEC errata and decisions

Unit: the host side of `engine/voxpop_engine/protocol.py` (start-up hardening, `HostSignals`, `HostLease`, `HostLoop`, `HostBackend`, `CommandContext`, `start_host`, `serve`) and `engine/tests/test_protocol_loop.py` (2026-12-09).

## Who holds the lease during a section (§8.10 against §10.3.2, §10.3.4–§10.3.6)
- **The contradiction.** lease-locking left this open.
  - §8.10 and the tests in §9.7.1 and §9.11 have the *host* wait, acquire, release and then write its outputs. They also send `waiting`, `holder`, `acquired` and `released` events, and honour `lease_wait_s`.
  - §10.3.2 ("Decided here") says only the engine calls `flock` on a host's OFD while the engine is alive. The engine takes the lease before it sends a command and releases it after the terminal event. A host calls only `LOCK_EX`, on teardown.
  - §10.3.4 runs the guard and admission after acquiring and before dispatch, which only the engine can do.
- **Decision: the engine holds the lease (§10.3.2 wins), with a host-side check that keeps §8.10's events.**
  - At the start of a leased section, the host makes one `LOCK_EX | LOCK_NB` through its own OFD.
    - If the engine already holds the lease through that OFD, which is the normal case, this is a no-op. It succeeds at once, and the host sends `lease acquired` with `waited_s: 0` and its `max_hold_s`. The client's clock therefore still starts at `acquired`.
    - If the try fails, another OFD holds the lease: either the engine didn't take it first (a test playing the engine, or an engine fault), or another app holds it. The host then waits as §10.3.4 says (§8.10 item 4). It polls 0.1 s growing ×1.5 to 1.0 s, sends `waiting` with the holder (§10.3.8), and sends `holder` when the holder changes (checked every 1.0 s). It checks for a cancel, `shutdown` or drain between tries, and honours `lease_wait_s` (→ `lease_timeout`).
  - **The host never calls `LOCK_UN`**, so it never sends `released`. After the terminal event, the engine releases through the shared OFD (§10.3.6). The section order is therefore: `acquired` → GPU work → synchronise → outputs written → terminal event → the engine releases. §8.10 item 2's "lease released → output files written" is read with the engine doing the release. Nothing touches the GPU after the synchronise point.
  - A host's `LOCK_EX` can never end a hold, so §10.3.2's reason for one caller per OFD (a host must not release the engine's teardown hold) still holds.
  - **Follow-up for arbiter-core and worker-client:** when a host had to wait (`lease waiting` came before `acquired`), the engine didn't hold the lease. The engine must then treat the host's `acquired` as the start of a section on that OFD and release after the terminal event. Otherwise the lease stays held until the host exits. A `waiting` event from a host in normal running is an engine fault worth logging.
  - **In a section the host writes no notes.** The engine owns the holder and waiter notes for sections. A host that waits as a fallback therefore leaves no waiter note, and the sister app's turn-taking (§10.3.7) can't see it. That is acceptable for a fallback. The one note a host writes is the drain's `teardown` holder note when its engine is gone (§10.4.6).
- **`lease_held` in `ping`** is the host's own knowledge: true from the section's `acquired` to its terminal event, and after a drain's `LOCK_EX`. When the engine holds the lease for the host between commands, the host can't see it without a lock call, and `ping` makes none.

## Drain (§8.11.4 against §10.4.6)
- **Exit code.** §10.4.6 step 5 says a drain exits 0; §8.11.3 and §8.11.4 say 4. Decision: a drain exits **4** (`EXIT_DRAINED`) and `shutdown` exits **0**. §10.4.6 folds `shutdown` into the drain, but §8.7.8 says a host never locks or unlocks during `shutdown`, so `shutdown` is handled on its own path and makes no lock call at all.
- **When the drain takes `LOCK_EX`.** §8.11.4 says only "if the process holds a CUDA context and not the lease"; §10.4.6 says always, as defence in depth. Decision:
  - A host **without** a CUDA context exits 4 at once with no lock call (§8.11.4's last rule).
  - A host **with** a context always takes `LOCK_EX`. It makes one try, then polls as §10.3.4 says with no time limit. The host can't tell whether the engine holds the lock through the shared OFD, and the call is a no-op when it does.
  - Then it unloads (`unload_all`), synchronises, deletes its holder note if it wrote one, and exits 4. It never calls `LOCK_UN`.
  - A test shows that a drain waits out another app's section before tearing down.
- **"The engine is gone"** (the `teardown` holder note, §10.4.6 step 3) means any of these: stdin closed without `shutdown`, the event pipe broke, or `parent_is_gone()` (the parent is pid 1, or isn't `VOXPOP_PARENT_PID`). SIGTERM or SIGINT from a live engine (a start timeout, or the owner's Stop) writes no note.
- **Triggers during `shutdown`.** SIGTERM, SIGINT and stdin EOF that arrive after `shutdown` change nothing: the host still exits 0. §8.7.8 says this for EOF, and §8.10 item 5 says a host never locks during `shutdown`.
- **`lease_error`** (§8.12.1): the host sends the error (`fatal: true`) and then drains without further lease calls. It still unloads and synchronises, which is "drains (§8.11.4) without further lease calls". It exits 4.
- **The running command during a drain** stops as a cancel does (§8.11.1). It ends with `cancelled` at `lease_wait`, `section` or `after_call`. Queued commands, and commands that arrive later, end with `shutting_down`.
- **A drain signal before `ready`** (after step 3's handlers are installed) exits 4 without sending `ready`. Before step 3, SIGTERM still ends the process, which §8.11.5 says is harmless.
- **Models event.** A drain or `shutdown` that unloaded anything sends `models` with reason `shutdown` and `loaded: []`. For a drain its `req_id` is null.

## Cancel (§8.11.1, §8.7.6)
- **A queued target** is answered by the reader thread at once: `done` (`found: true`), then `cancelled` with `at: "queued"`. The command never starts. The table's "never started" holds without waiting for the running command to finish.
- **Every command can be stopped while queued or while waiting for the lease**, `unload` included. Once running, only `CANCELLABLE_COMMANDS` stop (load, voice.prepare, tts.generate, asr.transcribe). A running `unload` is `found: true` and ends with its own `done` ("or with its own terminal event if it finished first").
- **`shutdown` can't be cancelled.** A cancel that targets it answers `found: true`, and the shutdown ends with its own `done`.
- **The `call` model and the write.** `ctx.gpu_done()`, called after the model call and before outputs are written, checks for a cancel. A `call` model's output is therefore discarded before it is written, and it ends `after_call`. A cancel that arrives during the write lets the write finish; the loop then deletes the files (`out_wav`/`out_json` and anything registered with `ctx.output`) and sends `cancelled` with `at: "after_call"`.
- **"Cancel wins"** (lesson G5). A non-fatal error raised while a stop is pending is reported as `cancelled`: at `section` for a `step` model still in its section, otherwise at `after_call`. A fatal `cuda` error still exits 2.
- **A cancelled or failed command leaves no output file.** The command's own `out_wav`/`out_json` and any registered outputs are deleted. The parser already refuses output paths that exist.

## ping (§8.7.7)
- `ping` and `cancel` are still answered during `shutdown` and a drain. `ping` reports `shutting_down` or `draining`, which is why those states exist. Every other command is then refused with `shutting_down`.
- `state` for a running command that holds no lease (the CPU NQ worker, a cache hit) is `in_section`. No other state fits.
- `running.last_progress_s` counts from the last `ctx.step()` or `ctx.progress()` call, whether or not a progress event was sent, so it shows the backend making progress. It is null before the first one.
- `rss_mb` is read live from `/proc/self/statm`: no library call. `loaded` and `vram_reserved_mb` are the backend's `status()`, cached at the last command boundary.

## Start-up (§8.3, §10.3.3)
- **`lease_fd_invalid` isn't one of §8.12.1's codes**, and `test_protocol.py` pins `ERROR_CODES`. A refused lease fd therefore sends `error` `internal` with `fatal: true` and `details: {"reason": "lease_fd_invalid"}`, then exits 1. The other start-up refusals work the same way, with reasons `cpu_lease_fd`, `cuda_visible`, `bad_arguments` and `oom_score_adj`.
- **A GPU process without `--lease-fd`** is refused (`lease_fd_invalid`), in fake mode as well (§10.3.3 step 1: "otherwise it fails start-up").
- **The lease fd check** reads only `/proc/self/fd/<n>` and `fstat`: the fd must be a regular file whose name is `nvidia0.lock`. A fake host also refuses the real lease directory (`lease.is_real_lease_dir`).
- **PDEATHSIG** is armed through `prctl` from `ctypes.CDLL(None)`. A failure logs a warning, and stdin EOF still starts the drain.
- **Signal handlers** only record the signal (`HostSignals.signum`) and log it with one `os.write` to fd 2. They take no lock, because a Python handler that set a `threading.Event` could deadlock on a lock the interrupted main thread holds. The main thread polls the flag at least every `IDLE_POLL_S` (0.05 s), in every command checkpoint, and between lease tries. `faulthandler.enable(all_threads=True)` and `faulthandler.register(SIGUSR1, all_threads=True, chain=False)` write to stderr.
- `start_host` runs steps 1–7. Steps 8 (the backend) and 9 (`ready`) belong to the host (gpu-worker-host, nq-worker-fake). `serve` runs the loop and ends with `exit_now`.

## Other
- **The host's lease wait runs on the main thread** (§8.10 item 4), not on a `vp-lease` thread. §10.3.4's thread rule is about the engine's event loop, and a host has no event loop.
- **`max_hold_s`** follows §8.11.2's formulas from `ready.limits`, with the model's own `limits` taking precedence. `asr.transcribe` needs the audio's duration, which only the NQ worker knows (`HostBackend.audio_duration_s`); the default counts it as 0. **Follow-up for nq-worker-fake:** override `audio_duration_s`.
- **`lease_wait_s: 0`** makes one try. If that fails, the host sends `waiting`, makes one last try, and answers `lease_timeout`. lease.py's zero timeout sends no event, but §8.10 sends `waiting` "only if the first try fails", which this is.
- **`lease_hold_s`** in `done` runs from the host's `acquired` until the terminal event is built. The engine's `release()` gives the real `held_s` for the lease log.
