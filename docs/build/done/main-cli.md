# main-cli: done

Built `engine/voxpop_engine/__main__.py` and `engine/tests/test_main.py`.
- parse_args with every §4.1 rule (port/ports/dev-no-auth/launcher-stdin refusals, `--version` prints `voxpop 0.0.1`), candidate_ports, bind_sockets (EADDRINUSE/EACCES skip, eth0 busy moves on, `port_in_use`), eth0 only inside 172.16.0.0/12.
- VP_* format_line/emit/emit_starting (compact UTF-8, no NaN, 64 KiB cap, a failed write logged once, message cut to 200).
- read_launcher_secret byte by byte, watch_lifeline, main(): VP_ERROR + exit 1 on failure, unexpected exceptions reported as `startup` without text.
- STUBS: `run_engine` (prints VP_READY, waits for SIGTERM/SIGINT/SIGHUP/stdin EOF, VP_STOPPING, VP_EXIT) and the start-up steps 7-14 (engine-startup / engine-shutdown replace them).

Tests (fake only, subprocess on ports 8685/8692/8694):
- `... py.sh -m pytest -q tests/test_main.py` -> 39 passed.
- `... py.sh -m pytest -q` -> collection error in tests/test_auth.py: it imports `test_api`, which does not exist yet (a later unit's file; not mine). With `--ignore=tests/test_auth.py` the rest passes.

Decisions: see docs/build/spec-errata/main-cli.md.
Follow-ups: credential-variable scrub and core-dump off (§5.4.2); pidfile/flock; uvicorn serve; health token wiring into AuthManager; test_api.py.
