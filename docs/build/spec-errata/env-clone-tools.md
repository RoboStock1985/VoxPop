# Errata: env-clone-tools

- SPEC 14.6 step 5/14.7 `files`: the format of `site-packages.sha256` is unspecified. Decided: it holds the full
  `env_tools.py manifest` text of site-packages (one `<sha256>  <path>` line per file, __pycache__ left out); the
  "manifest SHA-256" used in the archive name is the SHA-256 of that text.
- 14.6 step 5 pin violations: markers are evaluated with `packaging` for python_version 3.12, Linux, `extra=""`
  (requirements that need an extra are skipped). `packaging` comes from the running interpreter, else from the clone's
  own site-packages. `installed` is null for a missing distribution.
- 14.6 step 9: the library folder is not known to WSL setup; the archive goes to `$VOXPOP_LIBRARY/Backups/envs`
  and is skipped with a warning when VOXPOP_LIBRARY is unset.
- 14.6 step 1: the source is read from `$VOXPOP_CLONE_SOURCE` (default `~/orpheus-tts-setup/chatterbox-env`) so tests can use a fake.
- 14.6 `env.lock.json` has no `uv_version`/indexes for a clone: written as null/empty. `cuda_arch` is fixed `sm_120`.
- 14.7 `cuda_arch`: only `torch._C._cuda_getArchFlags()` is used (no child-process fallback).
- Pre-existing, not this unit: `tests/test_hygiene.py::test_no_sister_app_names_outside_docs` fails on
  setup/make_icon.py:311 and ui/src/kit/fields.tsx:130 (comments naming LyreBird).
