# library-paths: done
Built: engine/voxpop_engine/library.py (slugify, check_name/is_legal_name, short_id/folder_name, check_rel/make_stored/parse_stored, Library.resolve (symlink-safe)/to_stored/to_windows, layout helpers for work: and Projects/Voices, unique_path, store_file/place with `<name>.<8hex>.part` + fsync + hard-link no-clobber + folder fsync, is_part_file, ensure_dirs for the six folders + work dir) and engine/tests/test_library.py (100 tests, including a DrvFs run).
Tests: `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_library.py` -> 100 passed. Full suite with `--ignore=tests/test_auth.py` passes (test_auth needs test_api from another unit).
Decisions: docs/build/spec-errata/library-paths.md.
Follow-ups: engine start-up should call Library.ensure_dirs; config.Paths.ensure()/library_dir/exports_dir still use the LyreBird layout (Library/); write-intent and sweep units use is_part_file and Library.place.
