# Errata: server-shim (SPEC §8.14 steps 1-6, §10.3.9, §10.4.8)

1. **§8.14 step 5: where the server's environment values come from.**
   - §5.4.5 says `hostenv.build()` builds model servers' environments, but the shim's command line
     carries only `--home` and `--host`. `hostenv.build` also needs the install home (for `PATH`),
     the model cache, and the environment lock's `host_env` settings, which the engine adds for
     hosts in real mode (worker_client `expected_env_lock`).
   - **Decision:** the shim calls `hostenv.build(paths, <key>, <key>, engine_environ=<inherited>,
     engine_pid=<supervisor pid>, extra=…)`:
     - app home = `--home`;
     - install home = the inherited `VOXPOP_HOME` (the engine's own, which every host inherits
       through `VOXPOP_*`), else the app home, as `Paths.installs` defaults;
     - model cache = the inherited `VOXPOP_MODELS` (§8.2), else `<app home>/models`;
     - per-environment settings: for each name in `setup/envs/<key>/env.lock.json`'s `host_env`,
       the inherited value (so the engine stays the one that decides, in fake and real mode);
     - `VOXPOP_LEASE_FD` = the fd the server holds.
   - So the server's environment is exactly what the engine builds for a host of the same
     environment, plus the marker. Nothing else from the supervisor passes. A test checks this
     name for name and value for value.
   - **Gap:** an engine started with `--home` but no `VOXPOP_HOME` has its install home under its
     own `HOME`, which hosts can't see (their `HOME` is private). Its servers then get
     `<app home>/envs/<key>/bin` on `PATH`. Only `PATH` lookups inside the server are affected,
     because the shim resolves the program itself. Follow-up below.

2. **§8.14 step 5 / §5.4.5: credentials the supervisor passes.** The allowlist never copies them.
   The shim logs one WARNING naming them, never their values, and still starts the server. A
   credential name among the lock's `host_env` names makes `hostenv.build` refuse, and the shim
   exits 1 (`env_not_allowed`).

3. **§8.14 step 3: `VOXPOP_PARENT_PID` of a server.** §8.2's table says "the engine's pid" for
   hosts. For a server, the sweep's orphan rule (`lifecycle._is_orphan`: the named pid is gone or
   isn't the parent any more) only works if the variable names the server's actual parent.
   **Decision:** a server's `VOXPOP_PARENT_PID` is its supervisor's pid (the shim's parent).

4. **§8.14 step 2: the race before PDEATHSIG is armed.** §8.3 step 5 covers it for hosts; §8.14
   doesn't mention it. **Decision:** after arming, the shim exits 1, and the server never starts,
   when:
   - its parent is pid 1, or has changed since the shim started; or
   - `VOXPOP_PARENT_PID` names a process that is neither the parent nor the parent's parent (a
     reparenting to a subreaper). The variable holds either the supervisor's own pid or, when the
     supervisor passed its own environment on, the engine's.

5. **§8.14 step 2: inherited signal state.** An ignored or blocked SIGTERM survives `exec`, and
   PDEATHSIG would then never stop the server. Python also starts the shim with SIGPIPE and
   SIGXFSZ ignored. **Decision:** before arming, the shim puts SIGTERM, SIGINT, SIGPIPE and SIGXFSZ
   back to their default actions and unblocks them. A test runs a supervisor that ignored and
   blocked SIGTERM.

6. **§8.14 step 2: a PDEATHSIG that can't be armed.** A host logs this and relies on stdin EOF
   (protocol-loop). A server has no such fallback. **Decision:** exit 1. The value is also read
   back with `PR_GET_PDEATHSIG`.

7. **§8.14 step 1: `setsid()` when the shim already leads its group.** A supervisor using
   `start_new_session=True`, as worker_client does for hosts, makes `setsid()` fail with EPERM.
   **Decision:** accepted when the shim already leads its own process group, and logged as
   "already leads its own process group". Otherwise the shim exits 1.

8. **§8.14 step 4: the fake-lease refusal.** A fake host refuses the real lease fd (§9.2), but the
   shim has no `--fake` flag. **Decision:** the shim checks the fd as `protocol.check_lease_fd(fd,
   fake=False)` does: open, a regular file named `nvidia0.lock`, using `/proc/self/fd` and `fstat`
   only. The fake supervisor has already refused the real lease for the same OFD. Other inherited
   fds are left as the supervisor passed them.

9. **§8.14 step 6: the server's cwd and program.** The SPEC says neither.
   - The shim must run with its cwd in the repo's `engine/`, so a server exec'd as it is would
     write relative files into the repo on `/mnt/c`, and `python -m …` would put `engine/` on its
     `sys.path`.
   - **Decision:** the server starts in its private `HOME` (`<app home>/cache/<key>/home`).
   - A bare program name is looked up on the server's own `PATH`. A name with a slash is made
     absolute against the shim's cwd before the `chdir`.
   - `argv[0]` is passed as given.

10. **§8.14 / §10.4.8: "an executable under `envs/<key>/`" doesn't hold for Python servers.**
    - A uv venv's `bin/python` is a symlink to `<install home>/python/cpython-…/bin/python3.12`
      (checked on this machine). `/proc/<pid>/exe` is that resolved path, which is outside
      `envs/`.
    - So `lifecycle._classify` labels a Python server `helper`, not `model_server`. The sweep
      treats both roles the same (sweep errata 4), so nothing is mis-swept.
    - A test proves the `model_server` match with a server whose binary really is under
      `<install home>/envs/<key>/bin/`.
    - Follow-up below, for lifecycle.

11. **The command line.**
    - `--host` must be a registry environment that is a model host (`registry.ENVIRONMENTS[key].host`),
      which keeps `envs/<key>/` a safe path. `--home` must be an absolute path to an existing
      directory.
    - Every failure, a bad argument included, exits 1; argparse's exit 2 is never used.
    - Unknown options, `--fake` among them, are refused.
