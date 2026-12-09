# skel-repo: done
Built: .gitignore (with `!engine/tests/fixtures/db/*.db`), README.md, LICENSE, engine/py.sh (control env, CWD engine/), engine/pytest.ini, engine/tests/conftest.py (lazy imports, vp-test- prefix), engine/tests/test_hygiene.py (scans `git ls-files --cached --others --exclude-standard` outside docs/; patterns built from fragments; EXCEPTIONS dict with reasons).
Tests: `py.sh -m pytest -q tests/test_hygiene.py` 3 passed; `py.sh -m pytest -q` 3 passed.
Decisions: see docs/build/spec-errata/skel-repo.md.
Follow-ups: reword the header comment in setup/envs/control/requirements.in and drop its exception; later units add exceptions (foreign-GPU guard, lease holders, sweep fixtures) with reasons.
