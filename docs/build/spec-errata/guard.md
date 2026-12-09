# Errata: guard (SPEC §10.8.1–§10.8.5, §10.8.7, §10.11.1)

Decided by Claude while the owner was away ("make sensible decisions without asking"); owner to review.

## §10.8.5: the ComfyUI row misses the owner's ComfyUI
- **Problem:** the SPEC matches a `python.exe` whose command line contains `ComfyUI\main.py`.
  - The owner's `start-comfyui.bat` (read-only check) runs `venv\Scripts\python.exe main.py --listen 0.0.0.0 --port 8188 ...` from inside `C:\repos\ComfyUI`, so the command line never contains `ComfyUI\main.py`.
  - A venv's `python.exe` is also a launcher. Its child, the real interpreter, is the process that holds the CUDA context and that `nvidia-smi.exe` lists, and the child has the base Python's path.
- **Decision:** the row also matches a `python*.exe` that runs a bare `main.py` from an interpreter inside a `ComfyUI` folder.
  - A `python*.exe` child of a matched `python*.exe` inherits its parent's app (one level). This is `foreign_apps.match_windows`.
  - The PowerShell query adds `ParentProcessId` and `ExecutablePath` to the SPEC's `ProcessId,Name,CommandLine`. It is still one read-only call.
- **Python names:** Windows rows accept `pythonw.exe` and versioned names such as `python3.11.exe`, and compare case-insensitively. WSL rows are case-sensitive substrings, as `pkill -f` matches them.

## §10.8.2: the scans
- **The listener query:** `Get-NetTCPConnection` runs inside its own `try`.
  - If it fails, only the corroboration is lost (`listeners_error`); the processes still count.
  - The script sets UTF-8 output, and a leading BOM is tolerated.
  - An empty process list counts as a failed scan.
- **WSL's `/proc/net/tcp`/`tcp6`:** if neither can be read, the failure is logged. It doesn't make the verdict `not_measurable`, because listeners only corroborate.
- **Order:** the 5 samples come first, then the compute apps, then the WSL, Windows and listener scans, then one WSL device-memory read, which is the "guarded reading" for reuse. A run takes about 5–8 s. Running the PowerShell scan in parallel with the sampling is a possible follow-up.
- **No valid baseline:** the 5 samples aren't taken, because they can't be judged. The scans still run, so the owner sees which apps are present.
- **Failures:** the first failed sample stops the sampling, and the verdict is `not_measurable`; no partial means are used.

## §10.8.3: where `gpu.idle_baseline` lives
- **Problem:** `gpu.idle_baseline` isn't a key in `settings.py`'s registry. Neither §6.7's nor §12.8's table lists it, and settings keys are flat (`gpu_guard_decisions`).
- **Decision:** the guard reads the stored value through an injected `baseline()` callable on every run, so a newly measured baseline counts at once.
  - `parse_baseline` validates `{measured_at, used_mb, util_p95_pct, driver_version}`.
  - The baseline is stale when it carries `"stale": true` (§10.10.5 "marked stale"), or when its `driver_version` differs from `WindowsGpu.versions()`. The guard queries that on each run that has a stored baseline: one extra `nvidia-smi.exe` call.
  - A stale baseline makes the verdict `not_measurable`.
- **`compute_baseline(samples, driver_version, measured_at)`:** it is for the window tool (median `used_mb` rounded halves-up, nearest-rank p95 of utilisation). It needs at least 60 samples; per M0-PLAN E6, a window passes all 120.

## §10.8.4: the verdict
- **Rounding:** `foreign_mb` is rounded to the MiB (halves up) and floored at 0 *before* it is compared with 1,536, so the number shown always agrees with the verdict.
- **Activity:** `activity` is the unrounded mean utilisation strictly greater than `util_p95_pct + 10`.
- **`unknown` for activity alone:** `shared` from activity alone, with no app found, also lists `unknown`. The SPEC states this only for memory, but this way every `shared` verdict names at least one app for §10.8.6's notice.
- **"(or a `compute_app` listing)":** a compute-app listing is evidence (`compute_app`).
  - It names the app, and its memory (`compute_mb`) is recorded when `nvidia-smi.exe` reports it.
  - The verdict still follows the table exactly: an app with `memory` residency never blocks `clear` on its own.
  - Compute apps that match no row are recorded (`unmatched_compute_apps`) but don't change the verdict. An always-on desktop CUDA app would otherwise block `clear` for good, and the baseline already absorbs it.
- **Listeners:** a listener alone never names an app. Otherwise the sister app's engine port, 8642, would mark it resident when it has no GPU worker.
- **"While no VoxPop command runs":** the guard takes a `busy()` predicate.
  - Samples taken while a VoxPop command ran count for memory, but not for activity.
  - If every sample was busy, the verdict is `not_measurable` ("A VoxPop command ran during every sample...").
  - A `busy()` that raises counts as busy.
- **`not_measurable`:** it lists the apps found plus `unknown`, with `reason` as the first failure and `reasons` as all of them.
- **The status object:** the `guard` object (§10.5.6) gains `reason`, which is null unless the verdict is `not_measurable`.

## §10.8.1: when it runs, and reuse
- **Problem:** after a handover from the lease-sharing sister app, the SPEC reuses only a `clear` verdict.
  - Under §11.1 the sister app holds a lease fd only for a worker process, one OFD per worker. So `lyrebird_sharing: yes` implies its GPU worker exists, and the verdict is `shared` (process residency, as PLAN §6 Rule 4 requires).
  - The reuse would therefore never apply to the line-by-line alternation it was written for.
- **Decision:** `Guard.reusable` also accepts a `shared` verdict without activity whose only app is the sister app.
  - The arbiter's remembered choice decides the same way when the readings haven't changed.
  - The 60 s count from the full check; a reuse never extends them.
  - Reuse also needs all of these: WSL device memory within 512 MiB, the same WSL `(app, pid)` matches, and sharing still `yes`.
- **Triggers:** they are named in `guard.TRIGGERS`. Only `handover` with `previous_holder == lyrebird` can reuse; the arbiter decides when each trigger fires.
- **`handover_is_foreign`:** the previous holder counts as foreign when a foreign holder was seen during the wait, or when the lease directory's mtime differs from the one after VoxPop's own last write there. An unknown mtime also counts as foreign (the safe side). `lease_dir_mtime_ns` only stats the directory.

## §10.8.7: `lyrebird_sharing`
- **Case not in the SPEC's table:** a sister engine with neither a GPU worker nor a lease fd counts as `not_running`. It holds no GPU memory, and the patch can't be judged until a worker starts.
- **Precedence:** `mismatch` (any lease fd with another identity) wins. Then `not_measurable` (an unreadable fd directory, or no lease identity to compare with), then `yes`, then `no_patch` (a GPU worker without a lease fd), then `not_running`.
- **A sister process:** `python -m lyrebird_engine…`. A **lease fd** is an fd whose link target is a file named `nvidia0.lock` in a directory named `gpu-lease`; a ` (deleted)` suffix is tolerated, and the file is compared by `os.stat` `(st_dev, st_ino)`. By the SPEC's name rule, VoxPop's fake lease directory (`fake-gpu-lease`) doesn't count.
- **Fd failures:** a failure to read fds affects only `lyrebird_sharing`. The verdict comes from the process listing.
- **Notices:** they go out through `on_notice(key, text)`.
  - `lease_no_patch` is sent once per `Guard` instance, which means once per engine start.
  - `lease_mismatch` is sent on each change into `mismatch`.
  - The texts are in `foreign_apps.py`. Pausing the lane on `mismatch` (`lease_problem`) is the arbiter's job.

## §10.11.1 and §9.6.1: the fake `ProcessScan`
- **Matching:** `FakeProcessScan` recognises apps from `cmdline` through the table, as real mode does. It ignores the `app` label of `foreign_procs` records.
- **Optional record fields:** `argv`, `name`, `exe`, `parent`, `ports` (its listeners) and `lease_fd` (`same` or `other`).
- **Failures:** `device.json` can't script a scan failure, because `fake_device.write_device` refuses unknown top-level fields. Unit tests use `FakeProcessScan(fail={...})` instead. A device.json field for this could come later.
- **Fake mode:** `scan_for(app_home, fake=True)` reads `foreign_procs` on every scan, and never runs PowerShell.

## The `unknown` row
- **Label:** "An app VoxPop can't identify".
- **Hint:** "Look in Task Manager's GPU memory column for the app using the card".
- **Residency:** `memory`.
