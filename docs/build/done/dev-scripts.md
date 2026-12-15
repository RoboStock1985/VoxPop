# Done: dev-scripts

## Built
- `engine/dev-engine.sh`: removes the user's `/tmp/vp-dev-<8 hex>` roots older than 24 h, makes a fresh root with `home library lease models`, exports `VOXPOP_GPU_LEASE_DIR` and `VOXPOP_MODELS`, prints `dev root: <path>`, then `exec py.sh -m voxpop_engine --fake --dev-no-auth --port 8690 --home --library "$@"`.
- `engine/selfcheck.sh [control chatterbox nq]`: fake loop on each env's interpreter (`gpu_worker --host chatterbox` or `nq_worker --device cpu`, `CUDA_VISIBLE_DEVICES=""`, throwaway lease dir); real imports for non-control envs (`PYTORCH_NVML_BASED_CUDA_CHECK=1`); `import torch` must fail for `control`. Worker JSON lines pass through, then one summary line per env. Exit 0, 1 or 2.
- `engine/tests/helpers/procs.py`: `find`, `kill_fake`, `assert_none_left` (argv `--home <home>` or environ `VOXPOP_OWNER_HOME`; kills only `--fake`).
- `engine/tests/helpers/lease_holder.py`: plays `otherapp` on a test lease (OFD, `LOCK_EX`, holder note, ledger lines, hold/gap/times, SIGTERM-safe, refuses the real dir).
- `engine/tests/test_dev_scripts.py`: 9 tests.

## Tests
- `pytest -q tests/test_dev_scripts.py`: 9 passed.
- `selfcheck.sh control`: pass (exit 0).
- Full `pytest -q`: 2662 passed, 2 failed. Both failures are outside this unit's files. One was `test_dev_engine...` in that run only because the test file still held a non-hex name for the old-root fixture. I fixed it, and the file passes on its own (9 passed). The other is `test_hygiene` (`setup/make_icon.py:311` and `ui/src/kit/fields.tsx:130` name the sister app). Both are already in earlier units' follow-ups. The dev-engine test starts a real fake engine on 8690 and stops it with SIGTERM (exit 0, no process left).
- Acceptance: `selfcheck.sh control` passes; the dev engine starts on 8690 on a fresh root and stops cleanly; the lease holder plays another app on a test lease. Met. No GPU, model or paid call.

## Follow-ups from dependencies
- gpu-worker-host: "selfcheck.sh runs gpu_worker --host chatterbox --home <tmp> --fake --selfcheck without --lease-fd": done.
- nq-worker-fake: fake `nq_worker --device cpu --selfcheck` with `CUDA_VISIBLE_DEVICES=""`, and the real one in `nq`: done (the real path is tested only by wrapper; the `nq` env is not built).
- backend-faster-whisper: real `nq_worker --device cpu --selfcheck` runs its checks: done, same caveat.
- worker-client: small `VOXPOP_FAKE_TIME_SCALE` start bound: not needed here. Left for the e2e harness unit.

## Decisions
See `docs/build/spec-errata/dev-scripts.md`.

## Follow-ups
- Owner: build the `chatterbox` and `nq` WSL envs (`setup-engine.sh`), then run `selfcheck.sh` with no arguments.
- Owner: reword the two sister-app comments so `test_hygiene` passes.
- e2e harness unit: `ui/e2e/wsl-procs.sh` (§9.8.3) is not in this unit; `procs.py` is its pytest twin.
- Scenario units: use `lease_holder` (`python -m tests.helpers.lease_holder`, cwd `engine/`) and `procs.assert_none_left`.
- A leftover `gpu_worker` of `/tmp/vp-test-d09dafd5` (pid 1397) belongs to someone else's test; I did not touch it.
