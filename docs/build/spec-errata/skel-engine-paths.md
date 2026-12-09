# Errata: skel-engine-paths
- SPEC §1.1.1/§19 give no VoxPop library.py shape for M0. Decision: kept LyreBird's take naming, but `kind` is any lowercase word (not music/sfx), and `write_sidecar` takes an optional `licence` (default "unspecified") because `config.MODELS` is not copied. A later unit replaces take naming (UTC, FLAC, work:/library: grammar, §1.8.8).
- SPEC §6965 (no library fallback): `default_paths()` raises RuntimeError when no library is given and the Windows Music folder is not found, instead of using `<home>/library`.
- config: dropped PRESETS_DIR/presets_dir and the settings default_export_preset, default_takes, crt_effect, ui_sounds; added Paths.work_dir and Paths.models_dir (SPEC §1.8.2). Lease dir (`gpu_lease_dir`) is left to the lease unit.
