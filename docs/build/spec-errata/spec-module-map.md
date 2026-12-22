# Errata: spec-module-map

- SPEC §19 ("_Pending._") -> filled in. The table is generated from the tree plus `docs/build/m0-units.json`. Decision: origin is **A** when the owning unit lists LyreBird sources, **N** when it lists none, **K** only for `engine/py.sh` and `engine/pytest.ini` (§2.1 says K), **E** for the three pre-M0 `setup/` files not owned by any unit (`models.lock.json`, `download_models.py`, `download-models.ps1`). The origin is therefore approximate for **A** versus **K**; refine per file if the owner cares.
- SPEC §2.1 / §19: the tree also holds `engine/tests_gpu/`, `docs/build/`, and subpackages `backends/`, `paid/`, `routes/`, `sql/` that §2.1 does not list. Decision: named in §19 rather than editing §2.1's drawing.
- Files `engine/voxpop_engine/__init__.py` etc. have a unit owner that is not obviously theirs (for example `env-control` owns `__init__.py`). Table follows `m0-units.json` as is.
- Scope: the table covers `engine/voxpop_engine/`, `tools/`, `setup/` and `engine/` scripts; tests, ui, launcher are summarised by folder.
