# env-parity: done

Built the parity env `chatterbox` at `~/.local/share/voxpop/envs/chatterbox` by `setup/setup-engine.sh chatterbox` (with `VOXPOP_LIBRARY=/mnt/c/Users/david/Music/VoxPop`). Source facts re-checked (3.12.13, chatterbox_tts-0.1.7, torch 2.12.1+cu130). C: has 492 GB free.

Files (mine): `setup/envs/chatterbox/{env.lock.json,site-packages.sha256,pip-freeze.txt,pin-violations.json}`. Manifest sha 35a5e500ff42c463...; 3 pin violations (numpy, torch, torchaudio) recorded.
Archive: `C:\Users\david\Music\VoxPop\Backups\envs\chatterbox-35a5e500ff42c463.tar.gz` (4.2 GB) + `.sha256`, verified with `sha256sum -c`.
Edits outside my files (needed for the tests): `setup/setup-engine.sh` (`--full-check` for clones), `engine/voxpop_engine/envcheck.py` and `gpu_worker.py` (no_cuda_context rule; see errata 1).

Tests (all pass): `setup-engine.sh chatterbox` (rc 0, up to date); `... --full-check` (rc 0); `selfcheck.sh chatterbox` (fake and real pass); `python -s -m voxpop_engine.backends.chatterbox --selftest` (pass). Also 82 engine tests (-k envcheck/gpu_worker/selfcheck) pass.
Checks: 0 files with link count above 1 in the clone; the source's find listing (path, size, mtime, link count) hashes identically before and after; no GPU process was started by me (nvidia-smi showed 0% util; no CUDA context in any check).

Follow-ups from dependencies: did the env-parity ones (real T1 `--selftest` in the clone; real `gpu_worker --selfcheck` through selfcheck.sh). `gpu_worker --host chatterbox --home <tmp> --selfcheck` run directly with the real interpreter was covered by selfcheck.sh's real step. Left: `w1-parity-smoke` (GPU), gpu-worker-host `done.engine`/`ready` fields, the two sister-app comments (make_icon.py:311, fields.tsx:130).
Follow-up for owner: commit the four files; amend SPEC §14.7 per errata 1; `.sh` files must stay LF (Windows python edits can add CRLF; I stripped it).
