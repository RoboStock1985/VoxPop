# env-clone-tools: done

Built: `setup/env_tools.py` gained `clone-source`, `clone-verify`, `clone-artifacts` (manifest, freeze, pin
violations, `--compare` for byte-identical re-clones), `clone-pathscan`, `clone-lock`. `setup/setup-engine.sh`
gained `cmd_clone` (steps 1-9: `venv --without-pip`, `cp -R --no-dereference` of site-packages only, hard-link and
escaping-symlink refusal, first clone commits files, later clones compare and roll back, path scan, stamp + standard
check, tar.gz archive with .sha256) and refuses `lock` for `chatterbox`. `envcheck.py`: clone `distributions` from
pip-freeze.txt, clone `files` from site-packages.sha256, `cuda_arch`, `watermarker`.
Tests: `engine/tests/test_env_clone.py` (10 tests, fake source venv in tmp).
Results: `tests/test_env_clone.py tests/test_setup_scripts.py` 13 passed. Full suite: 2013 passed with
`test_hygiene.py::test_no_sister_app_names_outside_docs` deselected; that one fails before and after for reasons outside
this unit (see errata). The real clone was NOT run (no real source touched).
Decisions: see spec-errata/env-clone-tools.md.
Follow-ups: (for the owner) fix the two LyreBird-name comments (setup/make_icon.py:311, ui/src/kit/fields.tsx:130);
(for a later unit) running `setup/setup-engine.sh chatterbox` for real with VOXPOP_LIBRARY set; the shell flow is only
syntax-checked, not executed against a fake source.
