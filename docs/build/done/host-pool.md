# host-pool: done

## What it builds
**`engine/voxpop_engine/host_pool.py`** holds `HostPool`, which replaces the sister app's
`WorkerPool` (§8.13). It keeps one `WorkerClient` per GPU host key and runs Tier 1 (§10.6.1): at
most one VoxPop GPU host process alive at a time.

It is three things at once:
- **The arbiter's `HostPool`:** `ensure_ready`, `current`, `models`, `last_load_at`,
  `has_context`, `vram_mb` and `idle_models`. It hands out `PoolHostClient` objects, which are
  the arbiter's `HostClient` (`host`, `fd`, `send`, `cancel`).
- **The incident procedure's `HostsPort`:** `gpu_hosts`, `send_stop` and `reap`.
- **The source of the GPU status's `hosts` and `tier`:** `status()` and `tier()`.

**One OFD per host process (§10.3.2).**
- Each spawn opens a fresh lease OFD and passes it to the host.
- The engine closes its fd once the process is reaped and the lease is released.
- Between processes the client's lease handle has no fd (-1). A client therefore can never
  respawn a host by itself, and a send for a process that has gone sends nothing.

**Spawn → `ready` takes no lease (§10.3.5's table).** The first `load` (the arbiter's own
section) covers the start.

**The teardown section.** It is used for a Tier 1 switch, an idle unload, quit, and the canary's
fresh host (`ensure_fresh`):
1. The pool takes the lease through the host's own OFD, with purpose `teardown`.
2. It sends `shutdown` and waits for the exit within §10.4.1's teardown timeout:
   `clamp(3 × shutdown_s, 60 s, 300 s)`, scaled.
3. The purpose becomes `settle`, and the injected settle port gets an
   `incidents.PlannedStop`.
4. The pool releases the lease and closes the OFD. Each section reaches the lease log through
   `on_section`.

If something goes wrong in a teardown:
- **Past the timeout, in state `D`:** the host is `stuck_host`. `on_wedge` runs, the lease is
  kept, and the pool refuses to start hosts.
- **Past the timeout, any other state:** the host is hung.
- **A failed settle:** `settle_failed`. `on_wedge` runs and the lease is kept.
- Nothing is ever signalled to stop a host in a teardown.

**Idle unload (§10.6.1).**
- A host is torn down after `idle_unload_s` (600 s × `VOXPOP_FAKE_TIME_SCALE`) with no command
  and no `ensure_ready` claim.
- It isn't unloaded while any of these is true:
  - the lane `wanted(host)`;
  - VoxPop holds the lease or is waiting for it;
  - a spawn or teardown is under way;
  - a command is in flight;
  - the host is hung.
- Such a host is looked at again every 30 s (scaled).
- An idle teardown still waiting for the lease is withdrawn when work for that host arrives.
- `set_idle_unload_s()` applies the setting.

**Hung hosts (§10.4.2).** Nothing is killed on a timeout.
- **How a host becomes hung:**
  - the client's own clock raises `hung`;
  - `mark_hung(flight)`, which is the arbiter's `on_hung`;
  - a teardown passes its timeout;
  - a start ignores its drain request.
- **What the pool does then:**
  - SIGUSR1 for the stacks, unless the client already sent one;
  - each thread's state and `wchan` from `/proc`, and the stderr tail (`hung_evidence()`);
  - the `host_hung` notice, with Keep waiting and "Stop it (may need a WSL restart, which you
    run)", or "Stop it (it hasn't used the GPU)" for a host that never used the GPU;
  - `on_hung` events: `hung`, `keep_waiting`, `recovered_by_itself`, `stopped_by_owner`,
    `stuck` and `exited`.
- **A send that went hung** waits for the late answer with no limit. A late answer clears the
  episode.
- **`keep_waiting()`** raises the notice again after one more timeout period.

**Stop it (`stop_hung`) is the pool's only kill (§10.4.4).**
- It runs only on the owner's click.
- It takes the lease on the host's OFD when VoxPop holds none, then sends SIGTERM, waits the
  teardown timeout, sends SIGKILL and waits 10 s.
- **If the host is gone,** the stop is a `stopped_by_owner` device incident:
  - a command in flight ends `exit` with `code: "stopped_by_owner"`;
  - a hung teardown, or a host with no section, goes to `on_incident(HostGone)` with the hold.
- **If it survives SIGKILL,** it is `stuck_host`: the GPU is wedged and the lease kept.

**Sends.**
- `done`, `error` and `cancelled` map to `arbiter.Outcome`.
- A process that ended maps to `exit`: `exited`, or `stopped_by_owner` after Stop it.
- Leased commands carry §10.4.1's `max_hold_s` cap.
- `cancel` goes to the client (§10.4.3).

**Deaths.**
- An idle host that exits by itself goes to `on_incident(HostGone(kind="host_died",
  in_section=False))`.
- An exit the arbiter already got through a send, or one inside a section, does not.
- `gpu_hosts()` lists a dead host until it has been reaped.

**The rest.**
- **Tier 2 (§10.6.2) is refused:** `conflict` before a probe, `not_built` after it.
  `residency_probe_passed()` is False.
- **An earlier run's hosts:** `leftovers()` lists the ones still finishing, and they hold the
  Tier 1 slot (§10.4.8).
- **Quit:** `close()` tears every host down. A hung host is left running and never killed; the
  return value is `VP_EXIT`'s `left_running`.
- **The CPU NQ worker:** `cpu_nq()` gives its client, outside Tier 1 and without a lease.
- **Wiring helpers:** `set_wedged()`, `host_info()`, `host_vram()`, `close_released_fds()` and
  `poke()`.

## Files
- `engine/voxpop_engine/host_pool.py` (new)
- `engine/tests/test_host_pool.py` (new): 21 test functions, 26 cases
- `docs/build/spec-errata/host-pool.md`

## Acceptance: met
All three parts were shown on real fake hosts (`gpu_worker --fake` and `nq_worker --fake`), on a
temporary lease directory.

**At most one GPU host is ever alive.**
- A /proc sampler ran every 10 ms through chatterbox → nq → chatterbox switches. It saw both
  hosts, and never more than one process at a time.
- The same holds with the real `GpuArbiter` dispatching through the pool: a `tts.generate`
  (with its lifecycle load), then a `switch: now` load on nq.
- One `WorkerClient` per host key, across spawns.
- Each spawn got a fresh OFD. Afterwards only the live host's OFD is open in the engine.

**An idle host unloads after the scaled idle time.**
- With `idle_unload_s=60` at scale 0.05 (3 s), the host exited 2.8–6 s after its last command.
- The unload ran under a `teardown` lease, with the settle under `settle`, then a release.
- `idle_unload_at` was announced about 3 s ahead.
- It was not unloaded while the lane wanted it or while a section was held, and it went after
  both ended.
- An idle teardown waiting behind another app's lock was withdrawn when work for that host
  arrived.

**A hung host gets no signal but SIGUSR1.**
- A spy recorded every route to signal: `os.kill` (which `Popen.send_signal` uses), `os.killpg`,
  and `pidfd_send_signal` where it exists.
- **A hung `tts.generate`** got only SIGUSR1. Its stacks reached the log, the lease stayed held,
  and the notice was raised. Its late `done` was the send's outcome and the episode ended
  `recovered_by_itself`. The arbiter's later `mark_hung` added nothing.
- **A teardown hung past its timeout** (a stand-in that ignores `shutdown`) got only SIGUSR1,
  with the lease held as `teardown`.
- **Quit** left a hung host running with only SIGUSR1.
- **Stop it**, after the owner's click:
  - SIGTERM, then SIGKILL after the teardown timeout, for a hang that ignores SIGTERM;
  - SIGTERM only, when the host drains;
  - SIGTERM then SIGKILL after taking the lease itself, for a host hung at start.

**Also tested:**
- A teardown in state `D` (a patched `process_state`) wedges with the lease kept.
- A failed settle wedges with the lease kept.
- Every outcome mapping: `done`, `load` error, `cancelled` at `section`, crash `exit`.
- A stale `PoolHostClient` starts nothing.
- An idle host's death goes to `on_incident`.
- `send_stop` and `reap` under an outside hold.
- The CPU NQ worker runs beside a GPU host.
- An earlier run's leftover holds the slot until it exits.
- `ensure_fresh`.
- Tier 2 refusal.
- §10.4.1's timeout table.
- An AST scan: SIGKILL and `os.kill` appear only in `_owner_sigkill`, reached only from
  `stop_hung`. Nothing else in the module signals, locks or unlocks.

## Tests (2026-12-10)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_host_pool.py`:
  **26 passed** in 118 s on the final code, with another unit's full suite running at the same
  time. An earlier run of 24 cases also passed, before the last two tests were added.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`:
  **2116 passed, 1 failed** in 690 s, on the final code, with other units' suites running at the
  same time. An earlier run, before the last stop-it and quit cleanups, gave 2114 passed and the
  same 1 failed.
  - **The one failure is in other units' files:** `test_hygiene.py::test_no_sister_app_names_outside_docs`
    flags `setup/make_icon.py:311` and `ui/src/kit/fields.tsx:130`, as earlier units reported.
    This unit's files pass the scan.
- pyflakes and mypy (`--platform linux --check-untyped-defs`) are clean on both files.
  pyflakes does report the `_real_lease_guard` import, which is used as an autouse fixture.
- Fakes only: no model, real lease, GPU or paid API was touched. Every test process the tests
  started is gone at the end, which an autouse /proc check enforces.

## Decisions
All are in `docs/build/spec-errata/host-pool.md`. The main ones:
- **Spawn is unleased; stop is a leased teardown.** §10.3.5's table wins over §8.13's wording.
- **The teardown timeout is §10.4.1's.** The client's earlier `shutdown_s` hung only dumps the
  stacks; state `D` at the pool's timeout means stuck.
- **Idle unload:** it measures from the last command or claim, and never runs during VoxPop's
  sections or lease waits.
- **Two SIGUSR1s are possible** per hang, one per clock.
- **Keep waiting** re-raises the notice after one more period.
- **The wait after SIGKILL** (10 s) is not scaled.
- **No pidfd in the engine's Python:** the fallback is `os.kill` after a start-ticks check.
- **Stop it's incident** goes through the route chosen before the kill: the send's `exit`, the
  teardown's hook, the reap's detail, or its own hook.
- **The `hosts` status shape** is §10.5.6's.

## Follow-ups from dependencies
**worker-client → host-pool:**
- **Done:**
  - one client per host key;
  - a fresh lease OFD per spawn, through the `LeaseHandle`, kept until reaped and released;
  - Stop it as `request_drain()` → `wait_exit(teardown timeout)` → SIGKILL → `wait_exit(10)`;
  - `HostClient.send` over `client.request(..., req_id=, on_late=)`, mapping `done`, `error`
    and `cancelled` to `Outcome`, waiting for `on_late` after `hung`, and mapping `exited` to
    `Outcome("exit")`;
  - the client is used only from the loop thread.
- **Partly:**
  - the lease is held around `stop()` (teardown) but not `start()` (§10.3.5, errata);
  - leased commands are held by the arbiter, not the pool;
  - "adopt a host's `acquired` after its `waiting`" isn't needed, because the engine always
    holds before it sends.
- **Left for arbiter-hosts:** `voice_unknown`'s prepare-and-retry (§8.7.3) is a dispatch policy.
  The pool sends one command at a time.

**arbiter-lane:** none addressed to this unit.
- The arbiter-core follow-ups this unit covers for arbiter-hosts:
  - a real `HostPool` and `HostClient`;
  - `ensure_ready` doing the teardown and spawn under the engine's hold;
  - `last_load_at` on the shared clock (`clock=`);
  - `on_change` for `poke()`;
  - `mark_hung` for `on_hung`;
  - Stop it ending the send with `exit`;
  - Keep waiting repeating the notice.

**incidents-procedure → host-pool/arbiter-hosts:**
- **Done:** the `host_hung` notice (`alert_key` `host_hung:<host>:<stamp>`).
- **Left for arbiter-hosts:** the 500-line stderr buffer for `Detected.host_stderr`. The client
  keeps 20 lines, and the full log is in the engine log.

**incidents-settle → arbiter-hosts:** planned stops settle through the injected port with a
`PlannedStop`, and failures go to `on_wedge`. Arbiter-hosts wires these as in the next section.

## Follow-ups
**arbiter-hosts (the wiring):**
- **Build the pool:**
  - `HostPool(paths, lease=<the arbiter's LeaseClient>, fake=..., clock=<the arbiter's clock>,
    settle=<the shared VramSettle>, wanted=lambda h: any(r.host == h for r in arbiter.waiting()),
    on_change=arbiter.poke, on_notice=<notices>, on_section=<lease log>,
    on_hung=<proc.record("hung", ...) and the alert>, leftovers=<the sweep's finishing
    hosts>)`.
  - `on_wedge=lambda kind, host, detail, settle: proc.wedge(kind, host=host, detail=detail,
    settle=settle)`.
  - `on_incident=lambda g: proc.handle(Detected(kind=g.kind, host=g.host,
    in_section=g.in_section, cuda_initialized=g.cuda_initialized, pid=g.pid,
    host_stderr=g.stderr))`.
- **The arbiter:**
  - `GpuArbiter(hosts=pool, on_hung=pool.mark_hung, ...)`.
  - In its `on_incident`, pass `stopped_by_owner=(outcome.code == "stopped_by_owner")`,
    `cuda_initialized=pool.host_info(host)["cuda_initialized"]` and the pid and stderr from
    `host_info`.
  - Call `pool.close_released_fds()` from `on_section`, after a section whose host died.
- **The procedure and the canary:**
  - `IncidentProcedure(hosts=pool, host_vram=pool.host_vram, ...)`.
  - When the procedure wedges the GPU, also call `pool.set_wedged(kind)`.
  - `ArbiterCanary(arbiter, fresh=pool.ensure_fresh)`.
- **Handover detection (§10.8.1).** The pool's own teardown sections write lease notes, and the
  arbiter's handover test reads them as another app's. Today this is harmless, because a fresh
  host's first load runs the context guard anyway. Let the arbiter adopt the directory mtime
  after a pool section, from `on_section`.
- **A `PoolError` from `ensure_ready`** (`hung`, `wedged`, `closing`, `host_unavailable`) makes
  the arbiter fail the request with `host_unavailable`. Consider keeping it queued instead.
- **The lane during a hung teardown** shows `switching` while `ensure_ready` waits. Show `hung`
  from the pool's `on_hung` events.
- **The lifecycle `load`'s LRU `evict`** (arbiter-core's follow-up) is still open.

**routes-gpu / routes-admin:**
- `POST /api/v1/hosts/{host_key}/decision`:
  - `keep_waiting` → `pool.keep_waiting(host)`;
  - `stop` → `await pool.stop_hung(host)`;
  - answer 409 for `PoolError("not_hung")` or `("conflict")`.
- `GET /api/v1/gpu`: `hosts=pool.status()` and `tier=pool.tier()`. Map §10.5.6's host shape to
  §6's GpuStatus if §6 keeps its own.
- Settings:
  - `update_settings(..., residency_probe_passed=pool.residency_probe_passed())`;
  - `pool.set_idle_unload_s(...)` when `idle_unload_s` changes.
- At quit, `left = await pool.close()` gives `VP_EXIT`'s `left_running`.

**nq-gate / pipeline-flow:** the CPU NQ worker's client is `pool.cpu_nq()`.

**Owner, to confirm:**
- The spawn is unleased.
- The teardown timeout is §10.4.1's 300 s, so the client's 120 s `shutdown_s` hung only dumps
  the stacks.
- The wait after SIGKILL isn't scaled in fake mode.
- Two SIGUSR1s per hang are acceptable.
- §10.12 says the idle unload is 5–60 min; `settings.py` accepts 60 s–24 h.

**icon-mark and kit-buttons-fields, or the owner:** reword `setup/make_icon.py:311` and
`ui/src/kit/fields.tsx:130`. Until then `test_hygiene` fails.
