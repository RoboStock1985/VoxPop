# skel-repo errata
- SPEC 1.1.1 / 2.2 item 4: `engine/voxpop_engine/envcheck.py` (FORBIDDEN_PATHS) and the header comment of `setup/envs/control/requirements.in` (env-control unit) name the sister app. Decision: listed both in `EXCEPTIONS` of `engine/tests/test_hygiene.py` with reasons. The envcheck one is a legitimate guard; the requirements.in comment should be reworded by its owner, then its exception dropped.
- SPEC 2.4 lists `.gitignore` entries without `ui/test-results/` ordering; kept all, added `!engine/tests/fixtures/db/*.db` (D8).
- conftest: LyreBird's `presets` fixture dropped (music/SFX only); `windows_temp_dir` no longer needs `config.win_to_wsl` (inlined drive mapping) so it does not depend on an unwritten module; prefix `vp-test-`. `paths`/`db`/`library` import `voxpop_engine.config/db/library` lazily; they fail only when used until those units land.
- Added a hygiene test that `.gitignore` keeps fixture DBs but ignores other `*.db`.
