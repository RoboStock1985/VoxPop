# Errata: evidence-trail (SPEC §10.10.1–§10.10.5, §10.11.1)

Decided by Claude while the owner was away ("make sensible decisions without asking"). Owner to review.

## §10.10.1 The kernel log
- **The rate cap counts seconds of kernel time, not seconds of reading.** At start-up the whole ring
  buffer is read in one go. Counting by read time would suppress almost all of that backlog, and
  the backlog is the evidence the stream exists to keep. So the cap counts by each record's own
  timestamp: only a real flood (more than 100 records in one kernel second) is capped.
- **When and how suppression is reported.** The suppression line is written once the flooded
  second is over: when a record from a later second arrives, after 1 s with no records, or at
  `stop`. Its form is `<instant> - - - … <n> lines suppressed`. The fields VoxPop doesn't have
  are `-`, so every line still starts with an instant.
- **`<priority>` is kmsg's syslog priority** (facility × 8 + level). For kernel lines (facility 0)
  that is the level.
- **`kernel.state`** is `{"schema": 1, "boot_id", "seq"}`.
  - Suppressed records count as consumed.
  - An unknown boot id (when `boot_id` can't be read) never skips anything, because a reboot
    restarts `seq`.
  - The state is written after each batch, without fsync: after a WSL crash the boot id changes,
    so the state no longer applies. The daily log is fsynced after each batch.
- **Overwritten records.** EPIPE (the ring buffer overwrote records before they were read) is
  counted and logged, and reading goes on. No marker goes into the log, because each line carries
  its `seq`, so gaps show.
- **The fake kernel log** (`ScriptedKernelLog`):
  - A scripted line in `/dev/kmsg` form keeps its fields.
  - A bare message gets priority 6, its list index as `seq`, and the clock's monotonic time as its
    kernel time.
  - The boot id is `fake`.
  - Lines added to `device.json` while the engine runs are followed.

## §10.10.2 The rolling record
- **Cadence.** The record ticks on its own 3 s timer and uses the newest stream sample from the
  last two intervals (6 s). If there is none, `win` is null with `win_error`: the stream's last
  error, or "no sample from the nvidia-smi.exe stream for N s".
- **"Records which one"** (the reasons field): every non-null `win` object carries `event_field`.
- **Back-off.** A stream that can't start counts like one that exited: 5 s, doubling to at most
  5 min. The back-off resets to 5 s once a restarted stream delivers a sample.
- **`wsl`** comes from `/proc/meminfo`, in MiB (kB // 1024).
  - In fake mode `/proc/meminfo` stays real. It isn't a §10.11.1 source and isn't GPU evidence,
    like `/proc/locks`.
  - When `win` is null, `wsl.device_used_mb` comes from `DeviceMemory.read()`. If that is
    unreadable, `device_used_mb` is null and `device_error` gives the reason.
- **`lease` and `voxpop`** come from status providers the engine wires (`lease_status`,
  `voxpop_status`), which aren't built yet. A provider that raises gives null plus
  `<name>_error`, and the record carries on.
- **The 60 minutes in memory** are reloaded from the hourly files at `start`, so a restarted
  engine still has the last hour.
- **Fake time (§9.6.5).** Under `--fake`, `evidence_for` scales these by `VOXPOP_FAKE_TIME_SCALE`:
  - the record's interval, its memory window and its restart back-off;
  - the long-wait thresholds.

  The fake stream already scales its own interval. The kernel rate cap isn't scaled, because it
  counts kernel time.

## §10.10.3 Windows events
- **`windows-events.json` format:**
  - `{"schema": 1, "result", "detected_at", "start", "end", "logs", "levels", "providers", "truncated", "events"}`;
  - each event is `{"at", "log", "provider", "id", "level", "message"}`.
- **Which 500 are kept.** Get-WinEvent returns newest first, and the newest 500 are kept.
  `truncated` says whether more matched (the script asks for 501).
- **Messages** are cut at 4,000 characters.
- **The provider match runs twice**: in PowerShell, which cuts the output, and again in Python,
  so the fake's scripted events are filtered the same way.
- **"No events found"** (`NoMatchingEventsFound`) is an empty collection, not a failure.
- **Timeout** 60 s: a cold `powershell.exe` start plus filtering two logs.
- **The incident record's value** is `collect_windows_events`'s return, `collected` or
  `failed: <reason>`. `not_run` is for the incident unit to use.

## §10.10.4 The lease log
- **Foreign sections** are seen through `LeaseLog.observe_holder`. It runs on every
  rolling-record tick (3 s), and the arbiter may call it too.
  - `held_s` is a lower bound: from the note's `since` (else from when the holder was first seen)
    to when it was last seen holding.
  - A section shorter than a tick may be missed.
  - A holder that can't be identified (`unknown`) counts as foreign.
  - A section still held at shutdown isn't logged.
- **`work_item_id`** is passed by the caller, not derived from `req_id`.
- **Long waits.** `check_wait(req_id, interactive=, waited_s=)` raises `lease_wait_long` (level
  info, §10.10.7):
  - An interactive request gets one notice, after 60 s.
  - A production request gets one notice per 15-minute mark passed. If a check skipped past
    several marks, it still raises only one.
  - `end_wait` forgets the request.

## §10.10.5 The version record
- **Shape:**
  `{"recorded_at", "windows": {"gpu_name", "driver_version", "vbios_version"} | {"error"}, "wsl": {"driver_version", "cuda_version", "kernel"} | {"error", "kernel"}, "envs": {env: {"torch", "torch_cuda", "cudnn"}}, "sysmem_fallback"}`.
- **Inputs not built yet.** `envs` (from §14's self-check records) and `sysmem_fallback` (from
  §17's machine baseline) are passed in.
- **Fake mode:** the kernel and the environments' versions are `fake` (§9.6.3).
- **What pauses the lane:**
  - the driver (Windows' figure, else WSL's);
  - the WSL kernel;
  - an environment's `torch` or `torch_cuda`.

  cuDNN alone doesn't pause (SPEC says "torch or CUDA"). A value that is unknown on either side (a
  failed query, or `fake`) is never a change.
- **The notice** has one sentence per change ("The NVIDIA driver changed from A to B.", "The WSL
  kernel changed …", "The chatterbox environment's torch CUDA version changed …"), followed by
  SPEC's advice sentence.
- **Storing it as the setting `gpu.versions` isn't done here.** The key isn't in `settings.py`'s
  registry (that file is another unit's) and should be an internal, read-only key. This is a
  follow-up for the settings or engine-startup unit.
