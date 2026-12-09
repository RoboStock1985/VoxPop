# Errata: fake-device (SPEC §9.6.1-§9.6.5)

- §9.6.2: "first query that finds its pid gone": the exit is tracked in the querying object's memory, so a fresh engine process that first sees an already-dead pid's file starts the settle clock then. Freed files are deleted.
- §9.6.1: `windows_used_mb` null uses the WSL figure; `foreign_procs` are process scans, so the fake `compute_apps()` is always `[]`.
- §9.6.1: a malformed device.json or a wrong-typed field falls back to defaults (spec silent). Tests write atomically so partial files shouldn't occur.
- §9.6.4: SPEC gives no way to know a SIGKILLed process's death time; `replay_ledger(crashed={pid: ns})` closes its open section then. Equal timestamps order exits before enters. An exit without enter, or a double enter by one pid, are also reported.
- §9.6.5: invalid VOXPOP_FAKE_TIME_SCALE (outside 0<v<=1, or non-numeric) raises ValueError; SEC_PER_SEC must be >= 0.
- `gpu.py` gained `fake_readings(app_home, env)` and `readings_for(app_home, fake=, env=)`; fake clock is the real SystemClock (the scale shrinks timers, not the clock).
