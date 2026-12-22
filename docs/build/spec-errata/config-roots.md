# Errata: config-roots
- §4.3 says the real lease is `<pw_dir>/.local/state/gpu-lease`; §9.2 says real paths come from `$HOME` so tests can use a temporary HOME. Decision: `config.real_home()` = `$HOME` if set, else the password database; the lease and every "real path" use it.
- §4.3 fake mode: `--library` is required, and env/stored/default are ignored. Decision: fake mode takes the library from the `library_root` argument (--library) only; `VOXPOP_LIBRARY` is ignored there.
- §4.3 real mode: `VOXPOP_FAKE_*` refusal is in §9.2, not §4.3; implemented in `default_paths` (code `startup`) since it is a start-up refusal.
- §9.2's "real library equals /mnt/c/Users/david/Music/VoxPop" is subsumed by the "no Music folder" rule of §4.3; only the latter is implemented (it is stricter).
- §4.3 does not say whether the real-mode OneDrive check is case-insensitive or matches "OneDrive - Corp". Decision: any path segment starting with `onedrive`, case-insensitive.
- §3.6 vs skeleton: `Paths.models_dir` was `<install home>/models`; now `models_root` (VOXPOP_MODELS) else `<app home>/models` per §4.3. `RuntimeOptions.paths` default is now None (default_paths needs arguments in fake mode and may raise).
- Windows-style app/home/models paths (`C:\...`) are relative on POSIX and so refused as relative; only the library accepts `C:\` forms.
- Added `ConfigError(code, message)` (code `startup` or `library`) and `check_port()` with `ENGINE_PORTS`; the port constants for 8690-8696 are in config.

## Added 2026-12-17: the model cache may lie under `/mnt/` (§4.3)
- **Was:** the model cache was refused under `/mnt/`, like the install home and the app home.
- **Now:** only the two homes are refused. The owner keeps every model in `E:\AI Models`
  (2026-12-16) and chose that knowing loads from the USB drive are much slower.
- **Why it's safe:** the cache holds only weights, with no SQLite database.
- `<app home>/models` is a symlink to `/mnt/e/AI Models/VoxPop/models`, so the tools that use the
  default path follow it unchanged. Fake mode still refuses the real cache: it compares real paths.
