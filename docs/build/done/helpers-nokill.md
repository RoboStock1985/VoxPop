# helpers-nokill: done
Built engine/voxpop_engine/helpers.py (run_helper with Popen, SIGTERM then 10 s grace then
HelperAbandoned logged and left running; HelperTimeout/HelperCancelled; SamplerGuard + NotMeasurable;
abandoned() list; tool_environment via hostenv.tool_env). No SIGKILL and no subprocess.run anywhere
(source-scan test). interop.py now uses run_helper (InteropError wraps HelperError; set_tool_env).
Files: engine/voxpop_engine/helpers.py, engine/tests/test_helpers.py, engine/voxpop_engine/interop.py,
engine/tests/test_interop.py.
Tests: pytest tests/test_helpers.py tests/test_interop.py -> 19 passed. Full suite with
--ignore=tests/test_auth.py: 392 passed, 1 failed (test_hygiene sister-app names in ui/ files, not
this unit). test_auth.py fails collection: needs test_api (another unit).
Decisions: see spec-errata/helpers-nokill.md.
Follow-ups: engine startup should call interop.set_tool_env; ui/ files mention lyrebird/musicprompter (hygiene test).
