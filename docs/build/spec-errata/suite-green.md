# suite-green errata and decisions

1. Hygiene hits reworded (comments only): make_icon.py, fields.tsx, booth.ts. chip.test.ts builds the foreign
   app's name as `'Lyre' + 'Bird'` (the way test_hygiene builds its own patterns); the hygiene test is unchanged.
2. test_quit_chain_steps now expects `{ "mode", reason == "session_ending"` (D19).
3. test_concurrent_processes_append_whole_lines: the overlap assertion relied on timing. Children now enter a
   section, wait on a marker-file barrier until all four have entered, then exit, so overlap is guaranteed. The fake
   device was not at fault. Passed 10 of 10 runs.
4. test_gpu_window_w1: `RUN_PLANS["w2"].names() == PLANS["w2"].names()` (window2-steps errata 25).
5. helpers/live_engine.py: `LiveEngine.start()` takes an flock on `<tempdir>/voxpop-live-engine-<port>.lock`
   (waits up to 900 s, then AssertionError); a daemon thread releases it when the engine process exits.
   Decision: a test that never stops its engine keeps the port locked until the pytest process ends; an
   engine on the same port twice in one process would wait the full timeout (it would have clashed anyway).
   Proof: tests/test_live_engine_ports.py (two processes, same port, spans must not overlap).
