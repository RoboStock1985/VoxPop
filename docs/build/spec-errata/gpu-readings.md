# Errata: gpu-readings
- §10.11.1/§10.7.1 give no shape for a failed reading. Decided: every reading returns its value or
  `gpu.Unreadable(reason)` (frozen, `state == "not_measurable"`); readings never raise for a GPU
  condition, and `helpers.NotMeasurable` (sampler overlap, §3.3) becomes `Unreadable` too.
- §10.11.1 `Clock` lists only `time.monotonic` and `time.time`. Decided: the interface also has
  `sleep(seconds)`, so fake time can drive §10's waits (the guard's 1 s spacing, settle's 0.5 s
  polling) without real waiting.
- §10.10.5's version record reads the WSL `nvidia-smi` header and Windows
  `--query-gpu=name,driver_version,vbios_version`, but §10.11.1 lists no seam for them, and §9.6.3
  wants `fake` in fake mode. Decided: `DeviceMemory.versions()` (WSL header: smi, driver, CUDA) and
  `WindowsGpu.versions()`.
- §10.8.2/§10.10.5 give no timeout for `nvidia-smi.exe`. Decided: 10 s, because a Windows process
  started through interop can be slow; the WSL queries keep §10.7.1's 5 s. Both go through
  `run_helper` (SIGTERM, 10 s grace, abandoned, never killed).
- §10.10.2 doesn't say how a rejected `clocks_event_reasons.active` is detected. Decided:
  `open_stream()` first runs a one-shot query with the same fields. A non-zero exit whose output
  says "is not a valid field" and names that field means it retries with
  `clocks_throttle_reasons.active`. `stream.event_field` records which name was used. If both are
  rejected, the result is `not_measurable`.
- §10.4.4/§10.10.2 say the stream "ends when the engine closes its pipe". On CPython, closing the
  pipe from another thread waits on the buffered reader's lock while the reader is blocked waiting
  for a line. Decided: `close()` marks the stream ended at once. The stream's own reader thread
  closes stdout when the next line arrives (within 3 s). The tool's next write then fails and it
  ends by itself; nothing signals it. stderr is merged into stdout, so a driver message becomes an
  unreadable line and part of the end reason.
- §10.10.2 record: the stream yields exactly the example's `win` keys. nvidia-smi.exe's own
  timestamp (local time) must be present but isn't kept, because `at` comes from the Clock. Memory
  used and total must parse. The other fields are `null` when `[N/A]` or `[Not Supported]`. A value
  printed with a unit (nounits ignored) makes the line unreadable.
- §3.3 and helpers-nokill's `SamplerGuard`: `run_helper` releases the guard from a thread after
  the process ends. A back-to-back reading could therefore be falsely `not_measurable`, and two
  concurrent readers would collide. Decided: `gpu.HelperRunner` serialises calls per tool and waits
  up to 0.2 s for the guard. Only a process that is still running (abandoned) makes the next
  reading `not_measurable`, and no new process starts while it runs.
- §9.7 T0 says no GPU, but the copied `test_real_nvidia_smi_read_only_query` ran the real WSL
  `nvidia-smi` in T0 (it skipped only when the binary was missing). Removed. `test_gpu.py` now has
  an autouse guard that refuses to start any nvidia-smi. A read-only real query belongs in T2
  (`tests_gpu/`, in a GPU window).
- The acceptance asks for "recorded nvidia-smi outputs", but this unit may not touch the real
  GPU. Decided: the fixtures are written in nvidia-smi's exact formats: comma-space CSV, CRLF from
  the Windows tool, `[N/A]` and `[Not Supported]`, its error texts with exit codes 2/6/9/15/255, and
  the RTX 5090's 32,607 MiB. Each fixture's `source` field says so. Real recordings are added as
  cases from a GPU window.
- §10.8.2 compute apps: nvidia-smi.exe doesn't quote its CSV, so a Windows path may contain a
  comma. Decided: the pid runs to the first comma and the memory starts after the last. `[N/A]`
  per-process memory (WDDM) gives `used_mb: null`. No output, or "No running processes found",
  gives `[]`.
- A Windows sample's validity isn't specified. Decided: all three values must be integers, with
  total > 0, 0 <= used <= total and 0 <= util <= 100. Anything else is `not_measurable`, so the
  guard asks the owner instead of guessing.
