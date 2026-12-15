# engine-startup: done

Engine assembly: §4.5's start-up sequence, steps 1-18, in `engine/voxpop_engine/__main__.py`.

## What was built
- `start(args)` runs steps 2-15 in order and prints `VP_STARTING` for sweep, database, migrate (only after
  an older database was migrated), recover, gpu and listen. A failure after step 8 closes the database,
  removes the pidfile and releases the lock before `VP_ERROR`. An unexpected exception is `startup` with
  only its class name.
  - Step 2: credential variables scrubbed (warning logged once the file handler exists), `RLIMIT_CORE` 0,
    §1.8.3 cache variables set, roots resolved (fake-mode refusals happen here, before any write).
  - Steps 3-5: folders (`secrets/` 0700), logging with redaction, the launcher secret.
  - Step 7: `lifecycle.sweep` with progress lines. Step 8: `engine.lock` and `engine.pid`.
  - Steps 9-12: `Database`, `ensure_db_uuid`, a stored library read when needed, `Library.ensure_dirs`, `recovery.recover`
    (its notice goes to the event bus).
  - Step 13: the lease directory and `nvidia0.lock` are made. Step 14: `EventBus`, `AuthManager`,
    `Scheduler` (paused with the recovery reason, `restart`, or `<check>_failed`), `build_engine`, `create_app`.
  - Step 15: `bind_sockets`.
- `serve(st)`: uvicorn on the bound sockets without signal capture, SIGTERM/SIGINT/SIGHUP through
  `loop.add_signal_handler`, SIGUSR1 `faulthandler`, `vp-lifeline` with `--launcher-stdin`, `VP_READY`
  once `server.started`, then the daily backup in the background (step 18).
- `main()` and `shutdown_engine()` (minimal: database closed, pidfile removed, lock released, `VP_STOPPING`,
  `VP_EXIT`; the engine-shutdown unit replaces it).
- `engine/tests/helpers/live_engine.py`: `LiveEngine`, a real fake engine process on 8691-8693.
- `engine/tests/test_startup.py`: 29 tests (order, 5 s budget, folders, pidfile, lock release, lease
  directory, credentials scrub, one fixture per error code `startup`, `engine_running`, `db`, `library`,
  `port_in_use`, every §9.2 refusal checked to write no file, real mode refusing `VOXPOP_FAKE_*`).
  `no_env` and `env_mismatch` are `run-engine.sh`'s (not this unit).

## Tests
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_startup.py tests/test_main.py`: 68 passed.
- Full suite: 2628 passed, 2 not clean, none in this unit's files:
  - `test_hygiene.py::test_no_sister_app_names_outside_docs` fails on `setup/make_icon.py:311` and
    `ui/src/kit/fields.tsx:130` (comments naming the sister app; other units' files).
  - `test_fake_device.py::test_concurrent_processes_append_whole_lines` failed once under load in the full
    run and passes alone (28 passed) and in the earlier full run: a flaky test of another unit.
- `VP_READY` arrives about 1 s after the spawn (the test asserts under 5 s).

## Follow-ups taken from dependencies
- Done: sweep (call `emit_starting("sweep")`, `lifecycle.sweep`, map `StaleEngine`), recovery (`recover` and
  pause), routes-admin (`scheduler` in parts), app-core (build with `build_engine`/`create_app`).
- Left: sweep's `leftovers` (poll, wedge, tier-1) for the GPU-stack wiring unit; routes-admin's
  `arbiter`, `windows_memory`, `sleep_watch`, `gpu_status`, `unload_idle` parts and `shutdown_mode`
  (shutdown/GPU-stack units); app-core's drop of `health_token` (errata 2: kept).

## Decisions
See `docs/build/spec-errata/engine-startup.md` (10 items): `engine_running` over `stale_engine`; `health_token`
kept in `VP_READY`; `migrate` printed after the open; stored-library placeholder; step 13 minimal, no
`gpu_stack`; scheduler without arbiter; uvicorn signals.

## Follow-ups
- GPU-stack unit: `wire_gpu`, `procedure.at_start`, kernel-log and version-record checks, sweep leftovers,
  `gpu_status`/`unload_idle`/`windows_memory`/`sleep_watch` parts, a `Flow` over the pool.
- engine-shutdown: replace `shutdown_engine` with §4.6 and the real `VP_STOPPING` phases and `wedged`.
- First schema change: read the stored library before opening the database so the pre-migration backup works.
- Owner/other units: reword the two hygiene hits; check the flaky fake-device test.
