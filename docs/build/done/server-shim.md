# server-shim: done

## What it builds
`engine/voxpop_engine/server_shim.py`, the shim of SPEC §8.14, through which a supervisor host
(§10.3.9) starts a model server that can't speak the worker protocol:

```
<env python> -s -m voxpop_engine.server_shim --home <app home> --host <key> --lease-fd <n> -- <server argv…>
```

It does §8.14's steps in order, then `exec`s the server, which keeps the shim's pid:
1. **`setsid()`.** The server leads its own session and process group. A shim that already leads
   its own group (the supervisor used `start_new_session=True`) is accepted.
2. **Signals, then PDEATHSIG.** SIGTERM, SIGINT, SIGPIPE and SIGXFSZ go back to their default
   actions, unblocked. Then `PR_SET_PDEATHSIG(SIGTERM)` is armed and read back.
   - If the supervisor is already gone at that point, the shim exits 1. Gone means: the parent is
     pid 1 or has changed, or `VOXPOP_PARENT_PID` is neither the parent nor the parent's parent.
3. **The ownership marker.** `VOXPOP_OWNER_HOME` and `VOXPOP_OWNER_HOST` are set, and
   `VOXPOP_PARENT_PID` is the supervisor's pid.
4. **The lease fd.** It is checked with `protocol.check_lease_fd` (`/proc/self/fd` and `fstat`
   only) and made inheritable, so the server shares the engine's OFD. Nothing calls `flock`.
5. **The environment.** It is built from nothing by `hostenv.build` for environment and host
   `<key>`, exactly as the engine builds a host's.
   - From the supervisor's environment it takes only `USER`, `LOGNAME` and `VOXPOP_*`, plus the
     values of the names in the env lock's `host_env`.
   - `VOXPOP_LEASE_FD` is the fd the server holds.
   - Credentials are never copied. The shim logs one WARNING with their names only.
6. **`exec`.** The server starts in its private `HOME`, never the repo, or the shim exits 1.

Public pieces: `main`, `parse_args`/`ShimArgs`, `lead_own_group`, `reset_signals`,
`arm_pdeathsig`, `supervisor_gone`, `keep_lease_fd`, `server_paths`, `lock_host_env_names`,
`server_environment`, `credential_names`, `resolve_program`, `ShimError`, and constants
(`MODULE`, `OWNER_HOME_ENV`, `OWNER_HOST_ENV`, `EXIT_FAILED`, `RESET_SIGNALS`, ...).
- It is a worker-side module (§8.15): only the standard library and `voxpop_engine` at module
  level.
- It is already listed in `protocol.WORKER_MODULES`, so it is in `code_sha256` and in the T1
  self-check's import check.

## Files
- `engine/voxpop_engine/server_shim.py` (new).
- `engine/tests/test_server_shim.py` (new): 30 tests.
- `docs/build/spec-errata/server-shim.md`.

## Acceptance: met
"A fake server started through the shim leads its own process group, carries the marker, shares
the lease description and gets SIGTERM when its supervisor dies."

The acceptance test runs a real chain: the test (as the engine) → a supervisor process → the shim
→ an exec'd fake Python server. Fakes and a temporary lease only.
- **Its own group.** The server's pid is the shim's (exec, not fork), and pgid = sid = pid. The
  test checks this from inside the server and with `os.getpgid`/`os.getsid`.
- **The marker.** `/proc/<pid>/environ` holds `VOXPOP_OWNER_HOME=<app home>` and
  `VOXPOP_OWNER_HOST=zonos3`.
  - The whole environment equals `server_environment(...)`: no keys, no `DISPLAY`,
    `SSH_AUTH_SOCK`, proxy, WSL interop or `PYTHONPATH`.
  - `lifecycle.find_processes` lists the server as this home's process, not an orphan.
- **The lease description.**
  - The server's fd is the same file, through the same OFD: a seek on the engine's fd moves the
    server's `pos` in fdinfo.
  - `lifecycle.lease_involvement(server)` is `holder` while the engine holds the lock.
  - A second test closes the engine's last fd: the lock stays held through the server's reference
    alone, and frees when the server exits.
- **SIGTERM when its supervisor dies.**
  - The supervisor ignored SIGTERM and SIGINT and blocked SIGTERM before starting the shim. The
    server still started with neither ignored nor blocked, and with PDEATHSIG = SIGTERM after
    exec.
  - The supervisor exits: the server's handler records signal 15 (not a kill), and it exits.
- **Also:**
  - the sweep's `model_server` role, for a server whose executable (a copied `dash`) is under
    `<install home>/envs/zonos3/bin/`;
  - the EPERM path of `setsid()`;
  - six failure cases that exit 1 and start nothing: bad arguments, a lease fd not open, a lease
    fd not a lease, a missing program, a program not on `PATH`, and the supervisor gone;
  - the command line; the supervisor-gone rule; the server environment against the engine's own
    `hostenv.build` for a host, name for name and value for value; a credential name in the
    lock is refused; the install home and model cache; the lock's `host_env` names; resolving
    the program; worker-side import rules.

## Tests (2026-12-10)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_server_shim.py`:
  **30 passed** in 12.9 s. Three runs in a row all passed (13.6 s and 14.8 s for the others).
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`:
  **2116 passed, 1 failed** in 691 s (three units' full suites were running at once).
  - The one failure is `tests/test_hygiene.py::test_no_sister_app_names_outside_docs`. It flags
    two files that belong to other units and that this unit may not edit:
    - `setup/make_icon.py:311` (icon-mark);
    - `ui/src/kit/fields.tsx:130` (kit-buttons-fields).
  - Each has a comment naming the sister app. This unit's files have no hygiene matches.
  - `test_gpu_worker_fake`'s `worker_module_problems() == []`, which now covers
    `server_shim.py`, passes.
- Fakes only. No model, real lease, GPU or paid API was touched. The C10 guard is armed around
  every test.

## Decisions
Details are in `docs/build/spec-errata/server-shim.md`. The main ones:
- **The environment.** `hostenv.build` builds it, as §5.4.5 says for model servers.
  - The install home is the inherited `VOXPOP_HOME`, else the app home.
  - The model cache is the inherited `VOXPOP_MODELS`.
  - The lock's `host_env` names are carried with the engine's values.
- **Parentage.** A server's `VOXPOP_PARENT_PID` is its supervisor's pid, so the sweep's orphan
  rule works for it. If the supervisor is gone before PDEATHSIG is armed, the shim exits 1.
- **Signals.** They are reset before arming, so an ignored or blocked SIGTERM can't survive exec.
  A PDEATHSIG that can't be armed means exit 1, because a server has no stdin-EOF fallback.
- **`setsid` EPERM** is accepted when the shim already leads its own group.
- **cwd and program.** The server's cwd is its private `HOME`. A bare program name is looked up
  on the server's `PATH`.
- **`--host`** must be a registry model environment. Every failure exits 1, never argparse's 2.
- **Credentials** the supervisor passes are dropped and named in a WARNING. A credential name in
  the lock's `host_env` makes the shim refuse to start.

## Follow-ups
**From the dependencies' done files (step 0a):**
- **hostenv:** "the host launcher must call `build()` and map `EnvNotAllowed` to a start
  failure". **Done for servers:** the shim calls `build()` and exits 1 on `EnvNotAllowed`. The
  host part belongs to worker-client.
- **sweep, errata 5:** "M4: decide how model servers with a CUDA context but no lease fd are
  protected". **Partly answered:**
  - A server started through the shim always holds the engine's OFD (the shim won't start one
    without a valid lease fd). So the sweep sees it as `holder` during a section and as `waiting`
    while another app holds the lease, like a host.
  - Still open for M4: a server that keeps a CUDA context between sections while nobody holds the
    lease counts as `free`.
- **protocol-loop and lease-locking:** no follow-ups for this unit.

**New:**
- **The M4 supervisor (and the M0 window 2 spike tool):**
  - Start the shim from a thread that outlives the server, because PDEATHSIG follows the forking
    thread (lesson P3).
  - Pass `pass_fds=(lease_fd,)`, `cwd=ENGINE_DIR` and `-s`, and either your own environment or a
    `hostenv` one.
  - Tear down with `os.killpg(<server pid>, SIGTERM)`, never SIGKILL for a lease holder.
  - Any variable a server needs must be in `setup/envs/<key>/env.lock.json`'s `host_env`; nothing
    else passes.
  - If a server needs a cwd other than its private `HOME`, add a `--cwd` option. It wasn't added.
- **Servers must exit on SIGTERM.** A server that traps it and keeps running keeps the engine's
  OFD alive, and with it any lock held through it, and the sweep never kills a lease holder.
- **lifecycle (sweep):**
  - Classify `model_server` by the `VOXPOP_OWNER_HOST` marker plus `argv[0]` under
    `<install home>/envs/<key>/`. `/proc/<pid>/exe` of a venv Python resolves to
    `<install home>/python/cpython-…`, outside `envs/` (errata 10).
  - Such servers count as `helper` today, which the sweep treats the same way.
- **worker-client / hostenv:** consider exporting the engine's install home to every host (for
  example `VOXPOP_HOME`). Then the servers of an engine started with `--home` but no
  `VOXPOP_HOME` get the right `PATH` (errata 1's gap).
- **protocol (§8.15):** `server_shim.py` imports `hostenv`, `config` and `credentials`, which
  `WORKER_MODULES` doesn't list, so `code_sha256` doesn't cover them. Add them, or accept it.
- **icon-mark and kit-buttons-fields:** reword the sister-app comments in `setup/make_icon.py:311`
  and `ui/src/kit/fields.tsx:130`, or add `test_hygiene` exceptions. They are the full suite's
  only failure.
- **SPEC owner:** fold errata 3-9 into §8.14:
  - `VOXPOP_PARENT_PID` is the supervisor's pid;
  - signals are reset before PDEATHSIG is armed;
  - the parent-gone check;
  - exit 1 when PDEATHSIG can't be armed;
  - `setsid` EPERM;
  - the server's cwd.
