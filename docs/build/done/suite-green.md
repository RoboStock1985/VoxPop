# suite-green: done

Changed: setup/make_icon.py, ui/src/kit/fields.tsx, ui/src/state/booth.ts (comments reworded);
ui/tests/chip.test.ts (`OTHER_APP = 'Lyre' + 'Bird'`); engine/tests/test_launcher_source.py (mode, D19);
engine/tests/test_fake_device.py (barrier makes overlap deterministic; fake_device.py unchanged);
engine/tests/test_gpu_window_w1.py (errata 25); engine/tests/helpers/live_engine.py (per-port flock on
`<tmp>/voxpop-live-engine-<port>.lock`, released by a watcher thread when the engine exits);
new engine/tests/test_live_engine_ports.py (two processes, same port, take turns). Decisions: spec-errata/suite-green.md.

Results: targeted set 90 passed + port tests 2 passed; concurrent-lines test 10/10; `npm test` 96 pass, `npm run build` ok.
Full suite (log docs/build/logs/suite-green-full.log): 2768 passed, 1 failed:
test_setup_scripts::test_no_forbidden_installs (setup-engine.sh:171, another unit's in-flight edit); re-run
afterwards it passes (3 passed). test_slice.py passed in the run.

Follow-ups: a test that never stops its live engine holds its port lock until the pytest process exits.
