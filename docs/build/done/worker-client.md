# worker-client: done

## What it builds
**`engine/voxpop_engine/worker_client.py`**: the engine-side client of one host process (§8.13).
`WorkerClient(paths, host=, fake=, device=, log=, lease=)` runs one per host key, with at most one
process at a time. It starts the host on the first call, drives it over JSON lines, and starts a
fresh process on the next call after one exits.

**What it keeps from the sister app:**
- **The FIFO.** Commands take turns through a turnstile. Answers are matched by `req_id`. A
  command whose caller gave up, or that made the host hung, stays in line until its terminal
  event, which then goes to `on_late` (lesson G6).
- **Bypass commands.** `cancel`, `ping` and `shutdown` never wait for the turn.
- **Sends never block.** stdin is an asyncio write-pipe transport.
- **The stderr tail.** Each host stderr line is logged as `[<host> <pid>] <line>`, redacted, and
  the last 20 are kept, also after the exit.

**The API (§8.13):**
- `start()`, `load(model_key, evict=)`, `unload(model_keys)`, `prepare_voice(cmd)`,
  `generate(cmd)` and `transcribe(cmd)`;
- `cancel(req_id) -> bool`, `ping() -> dict | None` and `stop() -> int | None`;
- `request_drain()` (SIGTERM) and `dump_stacks()` (SIGUSR1);
- `state`, `pid`, `ready_info` and `loaded`;
- `WorkerError(code, message, fatal, req_id, details)` and `Cancelled(req_id, at)`.

Added: `request(command)` for a whole §8 dict, `wait_exit(timeout)`, `stderr_tail`, `returncode`,
`missed_pings`, `LeaseHandle` (a Protocol with `fd`) and `LeaseFd`.

**Options** (all calls): `on_progress`, `on_lease`, `on_late`, `lease_wait_s` and `fault` (fake
mode only). Added: `req_id`, `max_hold_s` (§10's cap) and `audio_s`.

**The spawn (§8.2, §3.2).**
- The command line is `<python> -s -m voxpop_engine.gpu_worker --host <key> --home <home>
  [--fake] --lease-fd <n>`.
  - The NQ worker is `nq_worker --device cpu|cuda`.
  - The CPU NQ worker also gets `--oom-score-adj 500`, and has no lease and
    `CUDA_VISIBLE_DEVICES=""`.
- The process starts with `subprocess.Popen` on the loop thread, with cwd `engine/`, in a new
  session, with `close_fds` and `pass_fds=(lease fd,)`.
- The environment is built from nothing by `hostenv.build`, plus `VOXPOP_MODELS` and
  `VOXPOP_LEASE_FD`. Real mode adds the lock's `host_env` and drops `VOXPOP_FAKE_*`.
- The exit is watched through a pidfd, and signals go through it.
- Asyncio's subprocess transport is not used: it SIGKILLs a running child when it is closed.

**The `ready` checks (§8.5).** `protocol.check_ready` runs with the engine's `code_sha256`
(computed once by `engine_code_sha256()`) and the registry hash. In real mode it also checks the
expected `env.lock.json` hash, and `cpu_nq` applies to the CPU placement. A failed check sends
`shutdown`, waits for the exit, and raises the code.

**The clocks (§8.11.2).**

| Phase | Clock | Bound | On expiry |
|---|---|---|---|
| start | spawn | `start_s` (fake: never below 5 s) | SIGTERM; `start_timeout` if the host exits within the 10 s grace, else `hung` |
| leased command | `lease acquired` | `max_hold_s`, capped by the caller | `hung` |
| waiting for the lease | none | the host's `lease_wait_s` | the host answers `lease_timeout` |
| unleased command | its send, or the end of the command before it | the `limits` bound | `hung` |
| cancel outside a section | the cancel's send | 10 s | `hung` |
| `ping` | send | 5 s | recorded in `missed_pings`, returns None |
| `shutdown` | send | `shutdown_s` | `hung` |

Fake mode scales the client's own bounds by `VOXPOP_FAKE_TIME_SCALE`.

**`hung`.**
- The caller gets `WorkerError("hung")`, and the host gets SIGUSR1 once.
- Commands and `stop()` are refused without sending. `ping` and `cancel` still go, as do the
  explicit `request_drain()` and `dump_stacks()`.
- The late answer goes to `on_late`, and `hung` clears ("it answers by itself").
- If the process ends first, `on_late` gets a client-made `{"ev": "exited", ...}`.

**Client codes (§8.12.2):**
- `hung`;
- `exited`, with `returncode`, `exit`, `signal`, the last `stderr` line, `cmd`, `in_section` and
  `requested`;
- `start_timeout`, `protocol_mismatch`, `wrong_mode`, `code_mismatch`, `env_mismatch` and
  `cuda_at_start`;
- `not_installed`, whose message names `setup-engine.sh <env>`;
- `env_not_allowed`, mapped from hostenv.

Host codes pass through with their `fatal` and `details`.

**No kill.** The client has no kill method and no kill code path. Its `_signal` sends only
SIGTERM and SIGUSR1, and it never calls `flock`.

## Files
- `engine/voxpop_engine/worker_client.py` (new)
- `engine/tests/test_worker_client.py` (new): 30 test functions, 40 cases
- `docs/build/spec-errata/worker-client.md`

## Acceptance: met
**The §9.7.1 inventory for `test_worker_client.py` passes against fake hosts.** Real
`gpu_worker --fake` and `nq_worker --fake` processes run on a temporary lease directory. A small
stand-in host plays the cases no fake host can produce.
- **FIFO matching.**
  - Five concurrent calls (`load`, `voice.prepare`, two `tts.generate`, and `unload` through
    `request`) each get their own answer. They are sent one at a time, in order.
  - A reused `req_id` is refused.
  - An abandoned generation is cancelled and stays in line. The next command gets its own
    `done`, and the abandoned one's late `cancelled` reaches `on_late`.
- **Bypass commands.**
  - During a generation, `ping` is answered in under 1 s with `in_section`, and `cancel` reaches
    the running command (`Cancelled` at `section`, no WAV).
  - A command still waiting in the client is withdrawn at once (`Cancelled` at `queued`, never
    sent).
- **The clocks and bounds.**
  - A section past `max_hold_s` is `hung` at the host's bound: SIGUSR1, the stacks reach the log,
    later commands are refused, `ping` is still answered, and the late `done` reaches `on_late`.
    The host is never sent SIGTERM.
  - The caller's `max_hold_s` cap works, and an `exited` reaches `on_late` when the hung host
    dies.
  - A lease wait longer than the bound is not `hung`, and `lease_wait_s` gives `lease_timeout`.
  - An unleased CPU NQ transcription is `hung` at its `limits` bound from the send, and a cancel
    outside a section is `hung` after the scaled 10 s. Both late answers reach `on_late`.
  - An unanswered `ping` is recorded and is not a failure.
  - A `shutdown` past `shutdown_s` is `hung`, with no SIGTERM, until the explicit
    `request_drain()`.
  - A start timeout drains to `start_timeout`. A start that ignores SIGTERM is `hung`.
- **Every client code.**
  - `exited` (a crash), and the respawn after it.
  - A fatal `cuda` passed through, and the host replaced.
  - `oom`, not fatal.
  - Ten `ready` failures, each answered with `shutdown` and exit 0: three `protocol_mismatch`,
    five `wrong_mode`, `code_mismatch` and `cuda_at_start`.
  - `code_mismatch` against a real fake host.
  - `env_mismatch`, and a pass, in real mode with the stand-in.
  - `not_installed`.
  - A host's own start-up refusal: `internal`, `lease_fd_invalid`, exit 1.
  - An exit during start-up.
  - `env_not_allowed`.
- **The rest.**
  - The spawn: the command line, the environment built from nothing, a new session, cwd, and the
    lease fd in the child.
  - Both NQ placements.
  - Sends that never block on a host that reads nothing.
  - The redacted stderr tail of 20.
  - An engine SIGKILLed while using a client: its host drains, exit 4, which is PDEATHSIG from the
    loop thread.

**No kill path.** A test scans the module's code tokens, with comments and docstrings left out. It
finds no `SIGKILL`, `kill`, `killpg`, `terminate`, `create_subprocess_*`, `flock`, `lockf`,
`LOCK_EX`, `LOCK_UN` or `SIGINT`. It also checks that `_signal` refuses SIGKILL and SIGINT, and
that `WorkerClient` has no `kill`. Only the tests send SIGKILL, and only to processes they started:
cleanup, the hung-start test, the hung-command test (playing the owner's Stop) and the PDEATHSIG
test's stand-in engine.

## Tests (2026-12-09)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_worker_client.py`:
  **40 passed** in 118.9 s, after the last edit. No host process was left running.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`:
  **2002 passed, 1 failed** in 516.6 s, on the final code.
  - **The one failure is in other units' files:** `test_hygiene.py::test_no_sister_app_names_outside_docs`
    flags two comments, `setup/make_icon.py:311` and `ui/src/kit/fields.tsx:130`. Earlier units
    reported the same failure. This unit's files pass the scan.
  - **An earlier full run was stopped at 78% by a SIGINT** that came from outside the suite,
    probably a console Ctrl+C from concurrent work reaching `wsl.exe`. No test sends SIGINT
    except to a single host pid. That run also had one transient `code_mismatch` in
    `test_nq_worker_fake.py`, because another unit edited `backends/faster_whisper.py` at 23:11
    while it ran.
  - The rerun was started under `setsid`, so a stray SIGINT can't reach pytest. It passed except
    for the hygiene test.
- Fakes only. No model, real lease, GPU or paid API was touched. Real mode ran only against the
  stand-in.

## Decisions
All are in `docs/build/spec-errata/worker-client.md`. The main ones:
- `LeaseHandle` is defined as a Protocol with `fd`, read at each spawn.
- `Popen` with a pidfd, instead of asyncio's subprocess (which has a kill path).
- An unleased clock starts at the send, or when the command before it ends.
- The fake `start_s` has a 5 s floor.
- A hung host still gets `ping` and `cancel`. SIGUSR1 is sent once per hung episode.
- `stop()` returns None when nothing ran, and `ping()` returns None on a miss.
- `on_late` gets `exited` when the process ends first.
- Added: `request()`, `wait_exit()` and the options `req_id`, `max_hold_s` and `audio_s`.

## Follow-ups from dependencies
- **protocol-messages** ("use `encode_line`, `decode_event`, `check_ready`, `describe_exit`,
  `stderr_log_line` and `STDERR_TAIL_LINES`"): **done**, all six are used.
- **protocol-loop** (take the lease before a leased send, release after the terminal event, adopt
  a host's `acquired` after its `waiting`, log it as an engine fault): **partly done here.**
  - Done: the client logs every `waiting` as an engine fault and passes all lease events to
    `on_lease`.
  - Left for **host-pool and arbiter-hosts**: the locking itself, because §8.13 says the client
    never locks.
- **gpu-worker-host** (for worker-client and arbiter):
  - **Done:** no `acquired` without GPU work is handled by the send clock; `models` replaces
    `loaded` whole; a failed `load`'s `load_failed` or `oom` updates `loaded` before the error is
    raised.
  - **Left for the dispatcher (host-pool or arbiter-hosts):** `voice_unknown`'s prepare-and-retry
    (§8.7.3).
- **nq-worker-fake** (worker-client and the NQ dispatch):
  - **Done:** both placements are spawned as asked; `ready` is checked with `cpu_nq=True`; ASR
    faults pass through at `at: asr`.
  - **Left for the NQ dispatch (nq-gate and pipeline-flow):**
    - mint judge ids from `ready_info["judges"]`, and check each result's `judge`;
    - read `out_json`, verify `out_json_sha256`, and delete the file.
- **hostenv:**
  - **Done:** the client calls `build()` and maps `EnvNotAllowed` to `env_not_allowed`. In real
    mode it adds the lock's `host_env` and checks `env_lock_sha256` against
    `setup/envs/<env>/env.lock.json`.
- **gpu-worker-faults:** none of its follow-ups was addressed to this unit. The make_icon hygiene
  fix stays with icon-mark. On `ping` during a hang: these tests show the reader thread answers
  it.

## Follow-ups
- **host-pool:**
  - Make one client per host key.
  - Give each spawn a fresh lease OFD through the `LeaseHandle`. Keep it until the host is reaped
    and the lease released.
  - Hold the lease around `start()`, `stop()` and every leased command, and release it after the
    terminal event. After a host's `waiting`, adopt its `acquired`.
  - **Stop it (§10.4.2):** `request_drain()`, then `wait_exit(teardown timeout)`, then SIGKILL
    through `client.pid` (§10's only kill), then `wait_exit(10)`.
  - **`HostClient.send`** over `client.request(command, req_id=..., on_late=...)`:
    - `done`, `error` and `cancelled` map to `Outcome`;
    - after `hung`, keep waiting for `on_late`;
    - its `{"ev": "exited"}` maps to `Outcome("exit")`.
  - Call the client only from the engine's loop thread.
- **app-core:** call `worker_client.engine_code_sha256()` at engine start, so the value is pinned
  then.
- **The e2e harness and dev-scripts:** with a small `VOXPOP_FAKE_TIME_SCALE`, the fake start bound
  is still at least 5 s.
- **icon-mark and kit-buttons-fields, or the owner:** reword the comments at
  `setup/make_icon.py:311` and `ui/src/kit/fields.tsx:130`. Until then `test_hygiene` fails.
- **The owner, and SPEC §8.13 and §8.11.2:** fold in the errata:
  - the `LeaseHandle` definition;
  - `stop() -> int | None`;
  - `ping` returning None on a miss;
  - `on_late`'s `exited`;
  - `request` and `wait_exit`;
  - the fake `start_s` floor;
  - `ping` and `cancel` allowed to a hung host;
  - the unleased clock starting when the command reaches the head.
