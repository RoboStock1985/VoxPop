# Done: tests-gpu

The T2 tier's guards and smoke tests (SPEC §9.7.3). Nothing touched the GPU, the real lease or a model.

## Files
- `engine/tests_gpu/conftest.py`: `--gpu`; `evaluate()` (flag, today's UTC date via
  `gpu_window.check_environment`, then `gpu_window.start_checks`: engine lock, real lease within
  60 s released, guard idle); the session start and an autouse fixture re-check before each test and
  skip as `not_run: <code>: <why>`; `gpu_home` (`/tmp/vp-gpu-<8 hex>/`, made only once the guards
  pass); a "T2 not_run" summary. The real machine is built only after the flag checks pass.
- `engine/tests_gpu/test_smoke.py`: three `no_gate` tests of the gate on fakes (no flag, bad or old
  date, test lease dir, fake mode: the machine factory raises if called), and the parity (`chatterbox`)
  and NQ smoke tests (`envcheck` in the env's interpreter; skipped as `not_run` if the env isn't installed).

## Tests
`MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests_gpu`:
3 passed, 2 `not_run` (reason: no go-ahead). With `--gpu` and no date, the same.

## Decisions
See `docs/build/spec-errata/tests-gpu.md`.

## Follow-ups
- From window-runner: "tests-gpu may import check_environment": done. Others are not for this unit.
- Not exercised: the gate's passing path (needs a real go-ahead window; first gpu unit).
- Left for window1-steps: the real-model `parity_smoke` is a window step, not a T2 test.
