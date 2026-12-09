# gpu-readings: done
Built `engine/voxpop_engine/gpu.py`, which holds the GPU readings behind the §10.11.1 interfaces:
- **Interfaces** (runtime-checkable Protocols):
  - `DeviceMemory`: `read()` and `versions()`.
  - `WindowsGpu`: `sample()`, `compute_apps()`, `versions()` and `open_stream()`, which returns a
    `GpuStream` with `get(timeout)`, `close()`, `ended` and `event_field`.
  - `Clock`: `monotonic()`, `time()` and `sleep()`.
- **Real implementations:**
  - `WslDeviceMemory`: WSL `nvidia-smi`, 5 s timeout, first GPU.
  - `InteropWindowsGpu`: `/mnt/c/Windows/System32/nvidia-smi.exe` through interop, 10 s timeout,
    cwd `/mnt/c`. Its stream is `InteropGpuStream`, the `-lms 3000` process, which falls back to
    `clocks_throttle_reasons.active` when the newer field is rejected.
  - `SystemClock`.
  - `GpuReadings` and `real_readings(env)` wire the three; building them runs nothing.
- **Failures:** a failed reading is `Unreadable(reason)` with `state` `not_measurable`, and readings
  never raise. Queries go through `helpers.run_helper` via `HelperRunner`: one call at a time per
  tool, never killed. While an abandoned call still runs, the next reading is `not_measurable`.
  Failures are logged once and recovery is logged once.
- **Utilisation** comes only from Windows: the WSL query and `GpuMemory` have none.
- **Parsers:** `parse_nvidia_smi` (kept), `parse_wsl_versions`, `parse_windows_sample`,
  `parse_compute_apps`, `parse_windows_versions` and `parse_stream_line`. `vram_check` is kept
  unchanged.
- **Removed:** the sister app's module-level `query_gpu()` and `last_query_error()`. Nothing in
  VoxPop used them.

Files:
- `engine/voxpop_engine/gpu.py`
- `engine/tests/test_gpu.py`
- `engine/tests/fixtures/gpu/`: `wsl_memory.json`, `wsl_versions.json`, `windows_sample.json`,
  `windows_compute_apps.json`, `windows_versions.json` and `windows_stream.json`. Each holds
  transcripts with expected readings or `not_measurable` reasons; every file has both.

Tests:
- `py.sh -m pytest -q tests/test_gpu.py`: 96 passed. Every fixture case is replayed through the
  injected runner or spawner. An autouse guard refuses any real nvidia-smi start.
- Full suite `py.sh -m pytest -q`: collection error in `tests/test_auth.py` (it needs `test_api`,
  another unit; already there before this unit).
- Full suite with `--ignore=tests/test_auth.py`: 573 passed, 1 failed. The failure is
  `test_hygiene`, on sister-app names in `engine/voxpop_engine/dbcheck.py` (a unit running in
  parallel), `ui/src/lib/storage.ts` and `ui/tests/storage.test.ts`. None of these are this unit's
  files.

Decisions: see `spec-errata/gpu-readings.md`. Among them: `Clock.sleep`; `versions()` on both
interfaces; a 10 s Windows timeout; the probe-then-fallback for the reasons field; closing the
stream from its reader thread; removing the T0 test that ran the real nvidia-smi; fixtures written
in nvidia-smi's formats rather than recorded.

Follow-ups:
- **fake-device:** build the fakes:
  - `DeviceMemory`: `read` from §9.6.2; `versions` returns `fake`.
  - `WindowsGpu`: `sample` from `windows_used_mb`/`windows_util_pct`; `compute_apps`; `versions`
    returns `fake`; a scripted `open_stream`.
  - A controllable `Clock` that honours `VOXPOP_FAKE_TIME_SCALE`.
  - A `--fake` selection next to `real_readings()`, and `smi_fail` mapped to `Unreadable`.
- **Engine start-up:** pass `env=helpers.tool_environment(paths)` to `real_readings()` (§3.4).
- **evidence-trail:** owns the restart back-off (5 s doubling to 5 min) and the 3 s record. Use
  `stream.get(timeout)`. While the stream fails, write `win: null` with `win_error`, and take
  `DeviceMemory.read()` every 3 s.
- **GPU window or machine-baseline:**
  - Add real recordings to the six fixtures.
  - Check that `nvidia-smi.exe -lms` flushes each line through the interop pipe. If it buffers,
    the record must use one-shot samples instead.
  - Confirm the invalid-field message and its exit code (2).
  - Add a read-only real query test under `tests_gpu/` (T2).
- **admission:** may supersede the sister app's `vram_check`.
