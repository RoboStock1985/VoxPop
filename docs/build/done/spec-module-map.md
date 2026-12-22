# spec-module-map: done

Built: SPEC §19 now holds a 92-row module table (file, origin, owning unit) generated from the tree and docs/build/m0-units.json, plus a paragraph on the other folders (tests, tests_gpu, setup/envs, launcher, ui, docs/build, assets).

Files: docs/SPEC.md (§19 only), docs/build/spec-errata/spec-module-map.md.

Tests: `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q` -> 2805 passed (33 min).

Decisions: see the errata file (origin A/N from LyreBird sources, K for py.sh and pytest.ini, E for three pre-M0 setup files).

Follow-ups: none from dependencies were meant for this unit. Origin A versus K could be refined per file by the owner. §20 was not edited (errata are logged in docs/build/spec-errata/).
