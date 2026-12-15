# LyreBird patch applied (lb-apply)

- Date: 2026-12-10. Tree: c:\repos\MusicPrompter at b9f631f, was clean, LyreBird not running.
- Command: `tools/lyrebird_patch.sh apply-real` (reads patches/lyrebird-gpu-lease-v1.diff). 11 files, uncommitted.
- Files: modified docs/SPEC.md, engine/lyrebird_engine/{__main__,config,gpu_worker,scheduler,worker_client}.py,
  engine/tests/{conftest,test_scheduler,test_worker_fake}.py; new engine/lyrebird_engine/gpu_lease.py, engine/tests/test_gpu_lease.py.
- `test-real`: 1056 passed (4m19s). An earlier full run had 1 failure,
  test_scheduler.py::test_an_unacknowledged_cancel_kills_the_worker (0.5 s cancel_ack timing); it passed
  alone twice (31 passed per file run) and in the second full run. Judged a load-timing flake.
- `git status --porcelain` shows only those 11 files.
- Revert: `git -C /mnt/c/repos/MusicPrompter apply -R /mnt/c/repos/VoxPop/patches/lyrebird-gpu-lease-v1.diff`
