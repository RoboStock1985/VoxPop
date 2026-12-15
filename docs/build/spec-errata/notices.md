# Errata: notices

1. SPEC 2.5, "each environment's lock or manifest (14)". The files differ per env (control, nq and tools have
   env.lock.json, requirements.in and requirements.lock.txt; chatterbox has env.lock.json, pin-violations.json,
   pip-freeze.txt and site-packages.sha256). Decision: hash every file in setup/envs/<key>/ for the four keys, so
   the header lists all of them (19 inputs in total, with the UI lock, models.lock.json, fonts.lock.json, the three
   font licence files... see header, and engine/voxpop_engine/textnorm.py).
2. SPEC 2.5 does not say how textnorm is an input. Decision: the SHA-256 of textnorm.py is recorded; its row
   (Whisper v20250625, commit, MIT) is read from its WHISPER_* constants.
3. The generated file reads the installed envs (needs WSL and a built env); the T0 test reads only the header hashes
   and the input files, so it never needs the envs. Licence texts are de-duplicated by content.
