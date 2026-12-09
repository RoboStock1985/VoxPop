# lifecycle-identity errata

- SPEC 4.4 "any other child (helpers)" and "model server" both match on `VOXPOP_OWNER_HOME`. Decision: a process with that mark that is not an engine/gpu_worker/nq_worker module is `model_server` if its `/proc/<pid>/exe` realpath is under `<install home>/envs/`, else `helper`.
- SPEC 4.4 does not say what a relative or empty `VOXPOP_OWNER_HOME` does. Decision: it never matches (must be absolute).
- SPEC 4.4 says the matcher finds "orphans"; the sweep decides actions. Decision: `find_processes` returns every match (children carry an `orphan` flag) rather than only orphans; engines are never flagged orphan.
- SPEC 3.6 names no lock helper. Decision: `lifecycle.EngineLock`/`acquire_engine_lock` (flock LOCK_EX|LOCK_NB, O_CLOEXEC so children don't inherit it), raising `EngineLockHeld`; path is `<app home>/engine.lock` via `lock_path` (config.Paths has no property, config.py not mine).
- Hygiene: `fixtures/proc/other_apps.json` necessarily names the sister app, so it is an exception in test_hygiene.py. test_hygiene currently fails only on other units' files (ui/src/lib/storage.ts, ui/tests/storage.test.ts, engine/tests/test_main.py `LB_READY`); those units need their own exceptions or rewording.
