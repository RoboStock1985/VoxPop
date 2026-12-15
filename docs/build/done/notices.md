# notices (done)

Built: `tools/make_notices.py` (stdlib only; run in WSL by the control python; `--check` mode), generated
`THIRD_PARTY_NOTICES.md` (UI runtime packages from package-lock, the four envs read with `python -I` through
importlib.metadata, fonts, Whisper normalizer code, model weights, de-duplicated licence texts), and
`engine/tests/test_notices.py` (current hashes match; every input listed; a changed hash is detected).

Files: tools/make_notices.py, THIRD_PARTY_NOTICES.md, engine/tests/test_notices.py,
docs/build/spec-errata/notices.md.

Tests (run from the repo through wsl py.sh): make_notices.py writes the file; `pytest -q tests/test_notices.py`
3 passed. Full `pytest -q`: see the result in the return message (the suite is slow; some scenario tests take minutes).

Decisions: see spec-errata/notices.md. Inputs are all files in setup/envs/<key>/, ui/package-lock.json,
setup/models.lock.json, fonts.lock.json, font OFL files, textnorm.py.

Follow-ups: from dependencies, did the fonts (fonts.lock.json read) and textnorm ones. Owner: regenerate and commit
THIRD_PARTY_NOTICES.md whenever any input changes (e.g. after each env rebuild; env.lock.json holds timestamps). The
file is ~0.9 MB because of the chatterbox env's licence texts.
