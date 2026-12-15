# slice-t0 done
Built: `engine/tests/scenarios/test_slice.py`, SPEC §9.10 steps 1-9 plus the garble variant, on a live
fake engine on 8691. Real pass (no xfail): API -> arbiter -> fake host -> fake NQ -> FLAC take with
provenance and verdict -> Range audio -> clean stop (exit 0, VP_EXIT, no process left, lease free).
Files: that test; `docs/build/spec-errata/slice-t0.md`. No production file changed.
Tests: slice test alone: 1 passed (26 s). Full suite: see the end of this file.
Follow-ups done: engine-wiring's slice-t0 list (all six items; device decided, see errata).
Decision: device `cuda` + precision `fake` is asserted (errata).
Follow-ups: SPEC owner: amend §9.10 step 3 to device `cuda`.

## Full suite result
`pytest -q`: 2765 passed, 4 failed (25:55). On rerun: test_gpu_window_w2::test_a_hung_server_is_never_killed and
both test_live_engine_ports tests passed (port clashes with other units' tests). Still failing, not mine:
`test_setup_scripts::test_no_forbidden_installs` (`setup/setup-engine.sh:177`, a `uv pip install --no-index` line
another unit is editing). Follow-up: the setup/ owner. The known failures did not show up in this run.
