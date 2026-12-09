# Done: evidence-trail

Built `engine/voxpop_engine/evidence.py`, which covers SPEC §10.10.1–§10.10.5 behind the
§10.11.1 seams. Building any part opens nothing, and `start` begins the work.

## The kernel log (§10.10.1)
- **Interface and sources.**
  - `KernelLog` is the interface.
  - `DevKmsg`, the real source, opens `/dev/kmsg` read-only and non-blocking, reads one record per
    read, skips past EPIPE, waits with `select`, and reads the boot id.
  - `ScriptedKernelLog`, the fake, reads the fake device's `kmsg` lines and uses the boot id
    `fake`.
- **`KernelLogger`** runs the `vp-kmsg` thread.
  - It writes `kernel-<YYYYMMDD>.log` lines as `<instant> <s.µs> <seq> <priority> <message>`.
  - `kernel.state` (boot id and last `seq`) stops a restart from writing a record twice.
  - At most 100 lines per kernel second are written, followed by `… <n> lines suppressed`.
  - `status` is `available` or `unavailable: <reason>`, and an unavailable log raises one
    `kernel_log_unavailable` notice.
- **Helpers:** `parse_kmsg` and `read_kernel_log`.

## The rolling record (§10.10.2)
- **`RollingRecord`** runs the `vp-record` thread and writes one line every 3 s.
- **The stream:**
  - It starts through `WindowsGpu.open_stream`.
  - When it ends or can't start, it is restarted after 5 s, doubling to at most 300 s. The
    back-off resets once a sample arrives.
  - The `event_field` it uses is recorded in each `win` object.
- **Without a fresh sample**, `win` is null with `win_error`, and `wsl.device_used_mb` comes from
  `DeviceMemory`.
- **Other inputs:** `/proc/meminfo`, plus the `lease` and `voxpop` status providers.
- **Retention:** 60 minutes in memory, reloaded from disk at start, and hourly
  `gpu-record-<YYYYMMDD>-<HH>.jsonl` files, of which the newest 24 are kept.
- **Lease log link:** each tick passes the lease holder to the lease log, which logs foreign
  sections.

## Windows events (§10.10.3)
- **Sources:** the `WindowsEvents` interface, the real `PowerShellWindowsEvents` (`Get-WinEvent`
  through `interop.run_powershell`), and the fake `ScriptedWindowsEvents`.
- **`collect_windows_events`:**
  - It queries from detection − 10 min to now.
  - It keeps events whose provider matches, at most 500.
  - It writes `windows-events.json`.
  - It returns `collected` or `failed: <reason>`, and a failure is written to the file too.

## The lease log (§10.10.4)
`LeaseLog` writes `lease-<YYYYMMDD>.jsonl`:
- `section` writes one line per VoxPop section and checks `guard` and `outcome`.
- `foreign_section` and `observe_holder` write one line per foreign section.
- `check_wait` and `end_wait` raise `lease_wait_long` notices: once after 60 s for an interactive
  request, and every 15 minutes for a production one.
- `recent` returns the last 60 minutes.

## The version record (§10.10.5)
- `version_record` builds the record.
- `version_changes` finds what changed: the driver, the WSL kernel, or an environment's torch or
  CUDA version.
- `versions_notice` writes the notice text.
- Constants: `VERSIONS_SETTING = "gpu.versions"` and `VERSIONS_PAUSE_REASON = "versions_changed"`.

## Wiring
`evidence_for(app_home, fake=, readings=, env=, notify=, lease_status=, voxpop_status=)` returns an
`EvidenceTrail` with `start`, `stop`, `collect_windows_events` and `versions`.
- **`--fake`:** only fakes are wired, and the timers are scaled by `VOXPOP_FAKE_TIME_SCALE`.
- **Real mode:** `/dev/kmsg`, `Get-WinEvent` and the real GPU readings.

## Files
- `engine/voxpop_engine/evidence.py`
- `engine/tests/test_evidence.py` (35 tests)

## Tests
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_evidence.py`: **35 passed**.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`: **1380 passed**.

An autouse guard in `test_evidence.py` records and refuses any opening of `/dev/kmsg` or the boot
id, and any process start (`nvidia-smi`, `nvidia-smi.exe`, PowerShell). Every test must leave it
empty. The full fake trail (threads, records, kernel lines, events, versions) runs under that
guard.

**Real formats, checked once by hand (read-only, outside the tests):**
- The `Get-WinEvent` script runs on Windows PowerShell and returns the expected keys with 24-char
  instants.
- `DevKmsg` parsed 1,000 real records (its per-read cap).

Nothing touched the GPU, the lease or the models.

## Decisions
See `docs/build/spec-errata/evidence-trail.md`. The main ones:
- The rate cap counts per kernel second, so the start-up backlog isn't suppressed.
- `event_field` is recorded in each `win` object.
- The back-off resets on a sample.
- `/proc/meminfo` stays real in fake mode.
- Foreign sections come from the 3 s ticks, and their `held_s` is a lower bound.
- cuDNN alone doesn't pause the lane.

## Follow-ups
- **engine-startup:**
  - Call `evidence_for(paths.app_home, fake=paths.fake, readings=gpu.readings_for(...), env=helpers.tool_environment(paths), notify=<§7 notices>, lease_status=…, voxpop_status=…)`.
  - Call `.start()` at start-up and `.stop()` at shutdown.
  - `lease_status` returns `{"held", "holder": {"app", "pid", "host", "purpose", "since"}, "waiters"}`.
  - `voxpop_status` returns `{"section", "hosts"}`.
- **settings / engine-startup:**
  - Add `gpu.versions` as an internal, read-only key.
  - At start-up, store `trail.versions(envs=<§14 self-check versions>, sysmem_fallback=<§17 baseline>)`.
  - Compare it with the stored record using `version_changes`. On a change, pause the lane
    (`versions_changed`) with `versions_notice` and mark the idle baseline stale.
- **arbiter:**
  - Write `lease_log.section(...)` for each section, from `WaitResult`, `release`'s `held_s`, the
    guard, admission and settle.
  - Call `check_wait` while waiting and `end_wait` afterwards.
  - It may call `observe_holder` each time it re-identifies the holder (every 1 s).
- **incident-notes:**
  - It edits this module, using `read_kernel_log`, `record.recent()`, `lease_log.recent()`,
    `collect_windows_events` and `kernel.status`.
  - It adds the §10.10.6 keyword filter.
- **§13 housekeeping:** 14-day retention for `kernel-*.log` and `lease-*.jsonl`.
- **GPU window:** confirm that `nvidia-smi.exe -lms` flushes each line through interop (from
  gpu-readings).
- **Worth the owner's look:** the one-time read-only events check found a `WHEA-Logger` warning
  (event 17, a corrected hardware error) in the System log at 2026-12-08T17:16:46Z. It may matter
  to the November crash investigation.
