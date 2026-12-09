# Done: fake-device

Built `engine/voxpop_engine/fake_device.py` (device.json read/write, FakeDeviceMemory with settle/never-settle and pid-reuse, FakeWindowsGpu + stream, FakeHost for foreign_procs/kmsg/windows_events, section ledger append + `replay_ledger`, fake-time helpers), plus `fake_readings` / `readings_for` in `gpu.py`. Tests: `engine/tests/test_fake_device.py` (28).

Commands: `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_fake_device.py` (28 passed); full suite run (all passed after hygiene fix).

Decisions: see docs/build/spec-errata/fake-device.md. Follow-ups: engine wiring should call `gpu.readings_for(paths.app_home, fake=paths.fake)`; fake workers call `write_reservation`, `enter_section`/`exit_section`.
