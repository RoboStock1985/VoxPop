# lifecycle-identity: done

Built `engine/voxpop_engine/lifecycle.py`: `python_module`, `find_processes` (roles engine, gpu_host, nq_worker, model_server, helper; same uid, not self, not zombie, realpath comparisons, orphan flag, start ticks), `same_process` (pid-reuse guard), `EngineLock`/`acquire_engine_lock`, `write_pidfile`/`remove_pidfile` (.part + rename, removal only if it names this pid). No signalling (the sweep's).

Files: engine/voxpop_engine/lifecycle.py, engine/tests/test_lifecycle.py, engine/tests/fixtures/proc/{voxpop,other_apps}.json (materialised as a fake /proc by the test), engine/tests/test_hygiene.py (exception for other_apps.json).

Tests: `py.sh -m pytest -q tests/test_lifecycle.py` 20 passed. Full suite (ignoring test_main.py and test_auth.py, which fail to collect from other units' unfinished work): 240 passed, 1 failed = test_hygiene on other units' files (ui storage files, test_main.py LB_READY). My files are clean.

Decisions: see spec-errata/lifecycle-identity.md. Follow-ups: the sweep unit uses find_processes/same_process; other units must add hygiene exceptions.
