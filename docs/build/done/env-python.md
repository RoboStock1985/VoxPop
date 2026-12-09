# env-python: done
Files: setup/setup-engine.sh (python command only; shared export_vars/start_log/check_uv for later envs), setup/env_tools.py (manifest, python-lock), setup/python.lock.json.
Result: CPython 3.12.13 installed at ~/.local/share/voxpop/python/cpython-3.12.13-linux-x86_64-gnu; manifest_sha256 f352bd2e...0f45 recorded. Second run verified and changed nothing (lock md5 identical, ~/.local/bin unchanged).
Tests: bash -n ok; first run, second run, and `python3.12 -I -c 'import sys; print(sys.version)'` all pass.
Follow-ups: env commands (`<env>`, --check, lock, ...) belong to later units; the "full check" should also compare pyvenv.cfg home. Setup log is written to ~/.local/share/voxpop/logs/.
