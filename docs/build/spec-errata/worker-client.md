# worker-client: SPEC errata and decisions

Unit: `engine/voxpop_engine/worker_client.py` and `engine/tests/test_worker_client.py`
(2026-12-09). *Decided by Claude, owner to review* applies to every item below.

## §8.13 `LeaseHandle` is not defined anywhere
- **Problem.** The constructor takes `lease: LeaseHandle | None`, but no section defines it.
- **Decision.** `LeaseHandle` is a Protocol with one property, `fd`: the engine's OFD of the lease
  file for that host (§10.3.2). `LeaseFd(fd)` is a plain implementation.
  - The client reads `fd` at each spawn. The pool opens a fresh OFD for each host process and
    closes it once that process is reaped and the lease released (§10.3.6).
  - The client never locks, unlocks or closes it.
- **Placement checks at construction** (`ValueError`):
  - a GPU process without a handle;
  - the CPU NQ worker with one;
  - a CPU placement for any host but `nq`.

## §8.13, §3.2: how the host is spawned (no hidden kill)
- **Problem.** The sister app used `asyncio.create_subprocess_exec`. Its transport SIGKILLs a
  child that is still running when the transport is closed or garbage-collected, for example
  when the loop shuts down. That is a kill path, which §8.13 and §8.11.2 forbid.
- **Decision.**
  - The host is started with `subprocess.Popen` on the event-loop thread, with
    `start_new_session=True`, `close_fds=True` and `pass_fds=(lease fd,)`.
  - Its pipes are wrapped in asyncio pipe transports. A write only buffers, so sends never block.
  - Its exit is watched through a pidfd, with a waiter thread where pidfds are missing.
  - Signals go through the pidfd (`signal.pidfd_send_signal`), so a recycled pid is never
    signalled.
  - Only SIGTERM (a drain request) and SIGUSR1 (stacks) can be sent. `_signal` refuses anything
    else, and a test scans the module's code for any kill, terminate or lock call.
- If the pipes can't be connected after `Popen`, the client closes the host's stdin. The host then
  drains (no CUDA context exists before `ready`). It is never killed.

## §8.11.2 the clocks
- **Unleased command: "clock starts at send".**
  - **Problem.** A command can be sent while an earlier one is still outstanding in the host. That
    happens only after a caller gave up. The command would then be charged for the earlier
    command's run.
  - **Decision.** The clock starts at the send, or when the command before it ends, whichever is
    later.
- **Leased commands.**
  - The send clock is replaced at `lease acquired` by the `max_hold_s` the host sent.
  - The caller may cap it with the option `max_hold_s` (§10's cap).
  - A `lease waiting` stops the clock: the client has no clock while the host waits, and the host
    answers `lease_timeout` itself.
  - A `waiting` event is also logged as an engine fault (the protocol-loop follow-up). Adopting
    the host's section, and releasing after the terminal event, is the arbiter's job, which it can
    do through `on_lease`.
- **Where the bounds come from.**
  - Before `ready`, the client uses `default_limits(fake, scale)`.
  - After `ready`, it uses the host's `ready.limits`, which the host has already scaled, with the
    model's own `limits` over them. The formulas are the host's `max_hold_s` formulas.
  - An `asr.transcribe` needs the audio's length. The caller can pass it as the option `audio_s`.
    Otherwise the client reads it from the file's header, as the NQ worker does.
- **The fake time scale (§9.6.5).** The client's own bounds are multiplied by
  `VOXPOP_FAKE_TIME_SCALE`. These are the default `start_s`, the 10 s start grace, the 10 s
  cancel bound and the 5 s ping bound. The scale is read once, when the client is made.
- **`start_s` gets a floor in fake mode.**
  - **Problem.** A fake host's start is Python start-up, about 1.5–2 s here from drvfs, and no
    time scale shrinks it. At scale 0.1, the scaled `start_s` is 1.5 s, so every start would time
    out.
  - **Decision.** In fake mode the start bound is `max(start_s × scale, 5 s)`
    (`FAKE_START_FLOOR_S`). The real value (60 s) is unchanged.

## §8.11.2 and §8.5: what a failed start does
- **Start timeout.**
  - At `start_s` the client sends SIGTERM (a drain request).
  - If the process exits within the grace (10 s × scale), the client raises `start_timeout`
    (fatal).
  - If it doesn't, the host is `hung` (phase `start`): SIGUSR1 once, and `WorkerError("hung")`.
    It is never killed.
- **A `ready` that fails a check.**
  - The client sends `shutdown` and waits up to `shutdown_s` for the exit. It uses the host's
    `ready.limits` if they are well formed, else the defaults.
  - Then it raises the check's code (fatal).
  - If the host doesn't exit in time, it is `hung`, with `details.refused` set to the code.
- **A start-up error before `ready`** (§8.11.3: a fatal `error`, then exit 1).
  - The client waits for the exit, then raises the host's own code. For example, a refused
    lease fd gives `internal` with `details.reason` `lease_fd_invalid`. The exit details are
    added.
  - An exit with no event at all is `exited`.
- **`env_not_allowed`** (hostenv's follow-up): an `EnvNotAllowed` from `hostenv.build` becomes
  `WorkerError("env_not_allowed")`, fatal, and nothing is spawned.
- **A failure to spawn** is `internal` (fatal), as it was in the sister app. §8.12.2 has no code
  for it.

## §8.11.2 `hung`: "it sends nothing else"
- **Decision.** While a host is hung, the client still allows a few things:
  - **Refused:** every command, and `stop()`'s `shutdown`. They raise `hung`, with
    `details.refused` true.
  - **Still sent:** `ping` and `cancel`. The host's reader thread answers them, and they never
    reach the stuck main thread.
    - `ping` is liveness evidence (§8.7.7).
    - `cancel` is §10.4.3's normal path.
  - **Still available:** `request_drain()` (SIGTERM, the owner's Stop, §10.4.2) and
    `dump_stacks()`. These are explicit requests, not reactions to a timeout.
- **"SIGUSR1 once" means once per hung episode.** The episode ends when the hung command's late
  answer arrives. Then `hung` clears ("it answers by itself", §10.4.2 item 6), the late event goes
  to `on_late`, and a later hang sends SIGUSR1 again.
- **A host that is still exiting.** A call that needs a fresh process waits for the previous one to
  exit, up to `shutdown_s`. The previous one may be exiting after a fatal error, a drain or a
  shutdown. If it hasn't exited by then, it is `hung` (phase `exit`), per §8.11.4: "a host stuck
  in a drain is a hung host".

## §8.13 signatures and behaviour
- **`stop()` returns `int | None`.** None means no process was running; the SPEC says `int`.
  - It bypasses the turn.
  - It sends `shutdown` only if no stop or drain was asked for already, and the host hasn't
    reported a fatal error.
  - It doesn't close stdin early. EOF after `shutdown` changes nothing (§8.7.8).
- **`ping()` returns None** when no process is ready (it never starts one), and when the answer
  misses its bound.
  - A miss is recorded in `missed_pings`, as wall times.
  - It is also counted in a later hung's `details.missed_pings`: §8.11.2's "recorded with any
    later hung state".
- **`cancel()` returns True** when the target was outstanding: sent, or still waiting in the
  client. It doesn't wait for the host's `found`.
  - A command still waiting in the client is withdrawn at once and raises
    `Cancelled(at="queued")`.
  - The turn is a small turnstile rather than an `asyncio.Lock`, so a waiting command can be
    withdrawn without cancelling its caller's task.
- **A caller that gives up.** When its task is cancelled during a cancellable command, the client
  does three things:
  - sends `cancel` for the command, as the sister app did;
  - keeps the command in the FIFO;
  - passes its late terminal event to `on_late`.

  The 10 s cancel bound applies when the command is outside a section.
- **Options added to §8.13's list:**
  - `req_id`: minted as `c:<n>` when absent. A malformed one, or one already used with the
    process, is refused with `bad_request` before anything is sent.
  - `max_hold_s` and `audio_s`: see "the clocks" above.
- **Bad options are refused before anything is sent.**
  - An unknown option is a `TypeError`.
  - A malformed value is a `ValueError`.
  - A `fault` in real mode is `bad_request`.
- **`request(command)`** sends a whole §8 command, `cmd` included. The pool and the arbiter hold
  commands as dicts.
- **`on_late` also hears of an exit.**
  - **Problem.** §8.11.2 item 4 passes a late terminal event to `on_late`. But a hung command can
    also end because its host is stopped (the owner's Stop) or dies. The arbiter-core errata
    needs the pool's `send` to end with `exit` then, and nothing would tell it.
  - **Decision.** When the process exits, each hung or abandoned command still in the FIFO gets
    `on_late` with a client-made event:
    `{"ev": "exited", "req_id", "cmd", "returncode", "exit", "signal", "stderr", "in_section"}`.
- **`wait_exit(timeout)`** (added). It waits for the live process to exit and returns its code,
  or the last process's code when none is live. It sends nothing. The pool needs it for the
  Stop flow (§10.4.2) and for the settle after a teardown (§10.3.5).
- **`exited` details:**
  - `returncode`, `exit` (`describe_exit`), `signal`, and `stderr` (the last tail line);
  - `cmd` and `in_section`, so that §10 can treat an exit inside a section as a device incident;
  - `requested`: the stop the client had asked for, if any.
- **States.** `stopping` also covers a host that reported a fatal error and exits next.
- **`models` events** replace `loaded` whole. It is cleared at each spawn and exit.
- **`released`** is never sent by VoxPop hosts (protocol-loop's decision). The client only marks
  the command as out of its section.
- **`voice_unknown`'s prepare-and-retry** belongs to the dispatcher (§8.7.3). The client only
  raises the error.

## §8.2 and §5.4.5: the environment
- **How it is built.** `hostenv.build(paths, env, host, cpu=<CPU NQ>, extra=...)`. `extra` adds
  `VOXPOP_MODELS` (`paths.models_dir`) and, for GPU processes, `VOXPOP_LEASE_FD`.
- **The environment name.**
  - In fake mode it is `control`, the interpreter's own environment (§3.2). This sets PATH, HOME
    and the caches.
  - In real mode it is the host key.
- **Real mode only:**
  - the lock's `host_env` is added (hostenv's follow-up);
  - `VOXPOP_FAKE_*` is dropped (§8.2: fake mode only).
- **`VOXPOP_LEASE_FD` is removed for a process with no lease**, even when the engine's own
  environment has it.
- **`--oom-score-adj 500`** goes to the CPU NQ worker only (§10's table). GPU processes never get
  it.
- **The expected environment lock in real mode** is the SHA-256 of
  `setup/envs/<env>/env.lock.json`, which is what envcheck stamps. A missing lock file means
  `env_mismatch`.
- **`not_installed`** means `<install home>/envs/<env>/bin/python` is missing. The message names
  `bash <repo>/setup/setup-engine.sh <env>`.

## §8.5 `code_sha256` "computed once at start"
- **Decision.** `engine_code_sha256()` caches the value at its first use. The engine should call
  it at start-up (follow-up for app-core).
- The tests reset the cache in each test, because other units edit worker-side modules while the
  suite runs.

## Test technique
- **The stand-in host** (`STANDIN`) plays the hosts no fake host can be:
  - a `ready` that fails each §8.5 check;
  - a host that never answers a ping or a shutdown;
  - one that never sends `ready`;
  - one that never reads stdin.

  Real mode is tested only with the stand-in, so no model, GPU or real lease is ever involved.
- **Fake hosts' section lock.** A fake host takes `LOCK_EX` through the OFD it shares with the
  engine, and a host never unlocks. A test that needs another holder therefore plays the engine
  first: it releases its OFD after the terminal event (§10.3.6).
- **Who signals hosts.** Only the tests send SIGKILL, and only to processes they started: cleanup,
  the hung-start test, the hung-command test (playing the owner's Stop) and the PDEATHSIG test's
  stand-in engine. The client itself never does.
