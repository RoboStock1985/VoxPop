# Unit: protocol-messages (done)

## What it builds
`engine/voxpop_engine/protocol.py`, worker protocol v1. It is a worker-side module that uses the standard library, the registry and `redact`.
- **Framing (§8.4).**
  - `read_lines(fd)` reads with `os.read`. It enforces the 1 MiB limit exactly, however the reads split a line, and yields `None` for a line that is too long.
  - `loads_line` is a strict decoder. It refuses invalid UTF-8 and JSON, NaN, Infinity, `1e999`, a field given twice, a lone surrogate, and nesting too deep to parse.
  - `encode_line` writes compact UTF-8 and caps each line at 1 MiB. `decode_event` is the client's reader.
  - `ProtocolWriter` writes one flushed line per event and is thread-safe. A malformed terminal event becomes `internal`, nothing is sent for a `req_id` after its terminal event, and `ready` goes at most once. On a broken pipe it calls `on_broken` once; it doesn't exit, because §8.17 makes that a drain.
  - Also here: `log_line`, `stderr_log_line` and `STDERR_TAIL_LINES`.
- **Commands (§8.7).** `CommandParser(fake=, models=, tmp_dir=)`, or `.for_host(host, ...)`, has `.parse(line)`, which returns a `Command` (or None for a blank line).
  - It refuses with `bad_request` everything §8.4 lists, plus any `fault` in real mode. A refusal names the command whenever the line's `req_id` is usable.
  - It checks every command's fields against the host's registry entries.
  - It validates `params` with ParamSpec v1 and returns `params_resolved`.
- **Events (§8.5, §8.8, §8.10).** Builders: `ready_event`, `progress_event`, `lease_event`, `models_event`, `done_event` (requires every field in `DONE_FIELDS`), `error_event` and `cancelled_event`. `event_problems` checks shapes. `ProgressLimiter` enforces §8.8 rule 2.
- **Errors (§8.12.1, §8.12.3).** `ERROR_CODES` holds each code with its `fatal` value. `HostError` holds strings only. `classify_exception` matches out-of-memory and accelerator errors by class name, so it never imports torch; it also uses the CUDA markers and takes adapter-documented `oom=` equivalents.
- **Exit codes (§8.11.3).** `EXIT_*` constants, `EXIT_NAMES`, `describe_exit`, and `exit_now`, which uses `os._exit`.
- **`ready` support (§8.5, §8.11.2, §8.15).** `default_limits(fake, time_scale)`, `code_sha256()`, `worker_module_files()`, and `check_ready(...)`. `check_ready` returns the client codes `protocol_mismatch`, `wrong_mode`, `code_mismatch`, `env_mismatch` and `cuda_at_start`, checking in the table's order.

`engine/tests/test_protocol.py` has 123 tests covering the §9.7.1 inventory:
- framing and the 1 MiB limit, including through a real pipe;
- parsing and every refusal;
- ParamSpec validation through `tts.generate`;
- `fault` refused in real mode on every command;
- event shapes, with `DONE_FIELDS` pinned to the SPEC;
- the writer's guards;
- `classify_exception`, including a weakref check that it keeps no reference to the tensors;
- `check_ready`, `code_sha256` and the default limits;
- exit codes, including a subprocess proving `exit_now` skips finalisation.

## Tests
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_protocol.py`: 123 passed.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`: 1106 passed.
- Fakes only. No model, GPU or lease is touched.

## Decisions
All are in `docs/build/spec-errata/protocol-messages.md`. The main ones:
- the line limit doesn't count the newline;
- a refusal echoes a usable `req_id`;
- blank lines are skipped;
- `seed` travels only in the command field, and `params.seed` is refused;
- `{{fault:` in text is refused in both modes;
- `code_sha256` also covers `__init__.py`, `ids.py` and `redact.py`, hashing each file with its path and length;
- adapter-documented out-of-memory equivalents are checked before the CUDA markers.

## Follow-ups
- **protocol-loop:** feed `read_lines(0)` into `CommandParser.parse`, and send each `HostError.event()`. Answer `Command.by_reader` commands on the reader thread. Wire `ProtocolWriter(on_broken=...)` to a drain. Send `internal` with `fatal=True` before `ready`. Exit through `exit_now`.
- **gpu-worker-host and nq-worker-fake:** build `ready_event` with `code_sha256()`, `registry.registry_sha256(host, fake=...)` and `default_limits(fake, VOXPOP_FAKE_TIME_SCALE)`, and pass `tmp_dir=<app home>/tmp` to the parser.
- **worker-client:** use `encode_line` for commands, `decode_event`, `check_ready`, `describe_exit`, `stderr_log_line` and `STDERR_TAIL_LINES`.
- **The faster-whisper adapter** must call `classify_exception(exc, oom=("CUDA failed with error out of memory",))`. Otherwise CTranslate2's out-of-memory error matches the fatal "CUDA failed with error" marker.
- **faults:** check fault names and stages against the §9.5.3 catalogue; protocol checks only the shape.
- **registry (another unit's file):** `ModelInfo.progress` holds `synthesize`/`transcribe`, but §8.6 says it lists command names (for example `tts.generate`).
