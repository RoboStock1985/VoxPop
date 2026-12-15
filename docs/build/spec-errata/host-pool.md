# Spec errata: host-pool

Decisions taken while building `engine/voxpop_engine/host_pool.py` (SPEC §8.13, §10.6, §10.3.5,
§10.4.1–§10.4.4). The owner was away and asked for sensible defaults; each can be changed later.

## Leases around start and stop (§8.13 vs §10.3.5)
- **The problem.** §8.13 says "`start` and `stop` run while the caller holds the host's lease".
  §10.3.5's table says spawn → `ready` takes no lease, because a host creates no CUDA context
  before its first `load`.
- **Decided:** follow §10.3.5's table.
  - The spawn is unleased. The first `load` (the arbiter's own section) covers PLAN §6 Rule 1's
    "start".
  - A stop is always a leased teardown section: `teardown`, then `settle`, released after the
    reap.
  - The unit title's "the engine's hold through start" is read the same way.

## The teardown timeout (§10.4.1 vs §8.11.2)
- **The problem.** §10.4.1 sets the teardown timeout at `clamp(3 × expected_s, 60 s, 300 s)`,
  which is 300 s for a real host. The client built by worker-client (§8.11.2) makes `shutdown`
  hung after the host's own `shutdown_s` (120 s real, 10 s fake).
- **Decided:**
  - The pool's teardown timeout is §10.4.1's.
    - `expected_s` is the host's `ready.limits.shutdown_s`, else 120 s.
    - The floor and cap are scaled by `VOXPOP_FAKE_TIME_SCALE`.
  - The client's earlier `hung` only dumps the stacks (SIGUSR1).
  - At the pool's timeout:
    - a process in state `D` is `stuck_host` (the GPU is wedged, the lease kept);
    - any other is hung (the notice, Keep waiting or Stop it).
- **The spawn bound.** §10.4.1's spawn → `ready` row (300 s) isn't applied. The client's start
  bound (`start_s` plus a 10 s grace) stands as worker-client built it.
- **Its start-timeout SIGTERM.** This SIGTERM is not in §10.4.4's list. It is kept, because no
  context or lease exists before `ready`.

## `shutdown` and the host's `LOCK_EX` (§10.4.6 vs §8.7.8)
- **The problem.** §10.4.6 says a host also takes `LOCK_EX` on `shutdown`. §8.7.8, and the host
  as built, never lock on `shutdown`.
- **Decided:** the pool holds the lease through the host's own OFD for every teardown. Both
  readings are then safe.

## Idle unload (§10.6.1)
- **The span.** "No GPU command for 10 minutes" is measured from the end of the host's last
  command, or from the last `ensure_ready` for it (a claim counts as use). The span is
  `idle_unload_s` × the fake scale.
- **When it waits.** "No queued request for it" is the `wanted(host)` hook: the arbiter's
  `waiting()`; an error counts as wanted. The unload also waits while any of these is true:
  - VoxPop holds the lease, or is waiting for it;
  - a spawn or teardown is under way;
  - a command is in flight;
  - the host is hung.
- **The look-again gap.** A host that is due but can't go is looked at again every 30 s
  (scaled).
- **Withdrawal.** An idle teardown still waiting for the lease is withdrawn when work for that
  host arrives (`ensure_ready`). Once it holds the lease, it goes on.
- **The setting's range.** `settings.py` allows `idle_unload_s` of 60–86,400 s; §10.12 says
  5–60 min. That isn't changed here.

## Hung hosts (§10.4.2)
- **Two clocks.** A command can be made hung by the arbiter's timeout (`mark_hung`, wired to
  the arbiter's `on_hung`) or by the client's own bound. Each may send one SIGUSR1, so a host
  may get two stack-dump requests. The pool sends none when the client has already marked the
  host hung.
- **Nothing else is sent** to a hung host.
- **Keep waiting** re-raises the notice after one more timeout period if the host is still
  hung. Nothing is sent, and it can be repeated.
- **The notice** is §10.10.7's `host_hung`. It has two actions:
  - `keep_waiting` ("Keep waiting");
  - `stop_hung`: "Stop it (may need a WSL restart, which you run)", or "Stop it (it hasn't used
    the GPU)" when no GPU command was ever sent to that process.
- **The minutes** count from when the command was sent: the timeout plus the time since.

## Stop it (§10.4.2 step 7, §10.4.4)
- **It is the pool's only kill.** It runs only from `stop_hung`, the owner's route.
- **The lease.** It takes the lease through the host's OFD when VoxPop holds none. If VoxPop
  holds it through another OFD, it goes on and logs this. The drain's `LOCK_EX` then waits, and
  SIGKILL follows the teardown timeout.
- **The wait after SIGKILL** (10 s, §10.12) is not scaled by the fake time scale. §9.6.5's list
  doesn't name it, and a shortened wait could wedge the GPU for nothing.
- **Which route raises the `stopped_by_owner` incident:**
  - **A command in flight:** its `send` ends `exit` with `code: "stopped_by_owner"`, which goes
    to the arbiter's incident hook. The wiring passes `stopped_by_owner=True` to
    `incidents.detected_from` when it sees that code.
  - **A hung teardown:** `on_incident(HostGone(kind="stopped_by_owner", in_section=True))`,
    awaited with the pool's teardown hold. The pool then releases.
  - **The procedure's own reap:** `HostReaped.detail["stopped_by_owner"]`. No second incident is
    raised.
  - **Anything else** (a host hung at start): `on_incident` with Stop it's own hold, released
    when the host is reaped.

## No pidfd in the engine's Python
- The control environment's standalone CPython 3.12.13 has neither `os.pidfd_open` nor
  `signal.pidfd_send_signal`. The client then uses a waiter thread and `Popen.send_signal`.
- Stop it's SIGKILL uses a pidfd where one exists. Otherwise it uses `os.kill`, after a
  start-ticks identity check (`lease.process_matches`).

## Commands for a process that has gone
- A `PoolHostClient` belongs to one spawn. Between processes the client's lease handle has no fd
  (-1), so a client can never respawn a host on a stale OFD.
- A send to a process that has gone sends nothing:
  - it is `exit` (`exited`) when the process died;
  - it is `error` `host_unavailable` when the pool had stopped it.

## Deaths and the incident procedure (§10.9.2)
- `gpu_hosts()` lists a dead host until the pool has reaped it (its OFD still open), so step 3
  reaps it.
- An exit that the arbiter already got through a send, or that happens while VoxPop holds the
  lease through the host's OFD, never also goes to `on_incident` as `host_died`. Only an idle
  host's death does, with `in_section=False`.
- A dead host's OFD that a section still holds the lease through is closed after the release:
  at the next `ensure_ready`, or by `close_released_fds()`.

## Status, tiers and the rest
- **The `hosts` shape.** The GPU status's `hosts` follows §10.5.6, which `arbiter.gpu_status`
  takes. §6's GpuStatus table has another shape (`host_key`, `env_key`, `fake`, `bound_s`); the
  mapping is the routes unit's.
- **Host states:**
  - `ready`: alive, with no CUDA context;
  - `loading`: a `load` in flight;
  - `draining`: being torn down;
  - `stuck`: state `D` at the teardown timeout.
- **Tier 2 (§10.6.2) is refused:**
  - `conflict` before any pair is `monitored`;
  - `not_built` after that, because it arrives with the probe in M4;
  - `residency_probe_passed()` is False, for `settings.update_settings`.
- **Quit (§10.4.7).** `close()` tears each host down under the lease (`quit`). A host that is
  hung, or hangs in its teardown, is left running with the lease held and never killed. The
  list returned is `VP_EXIT`'s `left_running`.
- **An earlier run's hosts (§10.4.8).** The `leftovers()` hook gives their pids. They occupy the
  Tier 1 slot until they exit, checked every 1 s (scaled).
- **The canary's fresh host (§10.9.7).** `ensure_fresh(host, since)`, which is
  `ArbiterCanary`'s `fresh`, tears down a host started before `since`.
- **The CPU NQ worker (§16).** `cpu_nq()` gives one client outside Tier 1 and the arbiter, with
  no lease.
- **§10's cap.** The pool passes §10.4.1's `max_hold_s` for the command (scaled) as the client's
  `max_hold_s` cap.
