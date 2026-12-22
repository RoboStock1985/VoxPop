# worker-orphans (done)

Workers no longer outlive their engine. On 2026-12-15, five fake `gpu_worker --host chatterbox
--home /tmp/vp-test-*` processes were still running about an hour after their tests.

## What was found (acceptance 1)
- **Which tests.** The leaked hosts were fakes hung by a bare `hang` fault, which means for ever
  (10**9 s). They came from tests whose own pytest process played the engine in-process
  (`wiring.build`, `HostPool` or `WorkerClient` over a `vp_root`, hence `--home /tmp/vp-test-*`):
  - `tests/scenarios/test_fault_hung_host.py`, its first test (`{{fault:hang}}`);
  - the bare-hang tests in `test_host_pool.py` (2), `test_worker_client.py` (1) and
    `test_gpu_window.py` (1).
- In a normal run each of these tests ends its hung fake itself. But when the pytest process died
  mid-hang, the host stayed. Ways it died: a stopped run, a tool timeout, failing iterations while
  `fault-hung-host` was building its test (about 15:00–15:27 that day), or the 16:20 TaskStop.
- **Why the host stayed.**
  - During a hang SIGTERM is `SIG_IGN`, so PDEATHSIG did nothing.
  - stdin EOF is ignored, and nothing else could end the sleep.
  - The host was re-parented to WSL's session init, and later to PID 1. This matches the
    STATUS note: parent PID 1, and SIGTERM ignored for more than 8 s.
- **Reproduced on the original HEAD.** In `test_fault_hung_host`'s first test, pytest was
  SIGKILLed while its host was hung. The host was still alive 20 s later, with SIGTERM in its
  `SigIgn`. On the fixed tree, the same host was gone within 1 s.
- **The same flaw elsewhere:**
  - **The CPU NQ worker's `asr_hang`.** On the original code, the worker was still alive 10 s
    after its live engine's SIGKILL.
  - **Dev engines from `LiveEngine`.** These run `--dev-no-auth`, so nothing watches stdin. They
    outlived a SIGKILLed test process (still alive after 10 s on the original helper) and kept
    their workers alive.
- **Idle and working workers were already fine.** PDEATHSIG and stdin EOF drained them; the
  fault-engine-killed test checks this. In normal runs no test leaked: the new per-test check
  reported nothing over the scenario suite or the full suite.

## What was built (acceptance 2 and 3)
- **`protocol.py`:**
  - `sleep_unless_orphaned(seconds)` sleeps in slices of up to 0.25 s and returns early once the
    engine is gone. That is `parent_is_gone`: ppid is 1, or differs from `VOXPOP_PARENT_PID`.
  - `engine_is_gone()` is the quiet form of `parent_is_gone`.
  - `watch_engine(on_gone)` is a daemon thread, checking every 0.25 s.
  - `serve()` starts `watch_engine(lambda: loop.request_drain("the engine is gone"))` in every
    host. This is defence in depth for the cases where PDEATHSIG is ignored, or stdin's write end
    lives on in another process.
- **`gpu_worker.py`:**
  - `FakeAdapter` gives the fake TTS that sleep, so a `hang` ends once the engine is gone.
  - `FakeAdapter.generate` restores the SIGTERM handler that a hang set to `SIG_IGN`.
- **`nq_worker.py`:** the fake ASR adapter gets the same sleep, so `asr_hang` can't outlive the
  engine either.
- **`tests/conftest.py`** (§9.8.3):
  - Every root made through `roots.make_root` is remembered.
  - After each test, the processes of the roots that test made (argv `--home` inside the root,
    or `VOXPOP_OWNER_HOME`) must be gone within 5 s. Otherwise the test fails, and then the fake
    ones are SIGKILLed.
  - At the end of the session all roots are checked again, and a leftover sets the exit status
    to 1.
  - Findings are listed under "leftover test processes". Roots of other sessions running at the
    same time are never matched.
- **`tests/helpers/live_engine.py`:** the engine starts through a one-line `python -c` that arms
  `PR_SET_PDEATHSIG(SIGTERM)` and then `execv`s the unchanged command, with the same pid and argv.
  A killed test process now takes its dev engine and workers down within about 1 s.
- **`tests/test_worker_orphans.py`** (new, 7 tests):
  - A live fake engine is SIGKILLed in three states: idle workers after a line and its check;
    its TTS host hung inside a section, with the lease held; its CPU NQ worker hung in a check.
    In each case every worker of its home is gone within `DRAIN_DEADLINE_S` = 10 s, and the
    lease is free with the ledger whole. Nothing signals a worker.
  - A stand-in engine with a hung host whose stdin stays open: SIGTERM is ignored and no EOF
    comes, yet the host exits 4 ("the engine is gone", "drained").
  - The conftest leftover check itself.
  - `sleep_unless_orphaned` and `watch_engine`.
- **Checked against the original code:** the live hung-host test, the stand-in test and the NQ
  test all fail on it, and pass on the fixed tree.
- **Two repairs in my files** (the required scenario run includes them):
  - `test_fault_poison_pill.py` now expects `<p>:1, <p>:2`, per SPEC §1.2.3 and §9.11 #4 and the
    code (errata 7). It failed on every run before.
  - `test_fault_forked_child.py` read the forked child's descriptors in the instant after
    `fork()`, before its `after_in_child` hook had closed the lease fd. It flaked once here. It
    now reads them after the lease is released, with the child still alive.

## Files
- `engine/tests/test_worker_orphans.py` (new)
- `engine/voxpop_engine/protocol.py`
- `engine/voxpop_engine/gpu_worker.py`
- `engine/voxpop_engine/nq_worker.py`
- `engine/tests/conftest.py`
- `engine/tests/helpers/live_engine.py`
- `engine/tests/scenarios/test_fault_poison_pill.py`
- `engine/tests/scenarios/test_fault_forked_child.py`
- `docs/build/spec-errata/worker-orphans.md`

## Tests
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_worker_orphans.py tests/scenarios`
  - **66 passed** (8:37).
  - `ps` afterwards found no `/tmp/vp-test-*` or `/tmp/vp-live-*` process.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`
  - **2804 passed, 1 failed** (32:18).
  - `ps` afterwards found no `/tmp/vp-test-*` or `/tmp/vp-live-*` process, and the conftest check
    reported no leftovers.
  - **The failure is not this unit's:** `test_gpu_window_w2.py::test_a_hung_server_is_never_killed`
    (window2-steps' file). On a clean checkout of the original HEAD, it failed 2 of 3 runs alone.
    `slice-t0` saw it flake too.
  - Its cause: after the test SIGKILLs the hung fake server, pytest itself still holds a descriptor
    of the lease's open file description, so `lock_free()` is false until that is closed.
  - In an earlier full run, `test_arbiter::test_at_most_one_command_in_flight` also failed. It is
    the known timing flake, and passed on rerun.
- An earlier full run was cut off when the WSL VM restarted underneath it (uptime 1 min, not
  caused here); it was rerun.

## Decisions (details in the errata)
1. With the engine gone, a fake hang ends and the host drains. A real host never has such a wait.
   While the engine lives, the hang is unchanged.
2. After a hang, the SIGTERM handler is restored.
3. "The engine is gone" is an extra drain trigger in every served host (0.25 s poll).
4. "Promptly" is 10 s in tests; the drains measured here took about 1 s or less.
5. §9.8.3 is enforced suite-wide by conftest (5 s grace per test, 2 s at the end of the session).
6. `LiveEngine` arms PDEATHSIG for its engine (test harness only).
7. The poison-pill request ids follow SPEC §1.2.3, which withdraws fault-vram-poison's erratum.
8. SPEC's deliberate keep-alives are kept, and the tests clean up after them (errata 9).

## Dependencies' follow-ups
- **fault-engine-killed, "rerun the full suite when the machine is quiet":** done; results above.
  Its "earlier test's fake host left running, shared port locks" is what the LiveEngine PDEATHSIG
  and the conftest check now prevent.
- **fault-hung-host and fault-fork-cpu-isolation, "the poison-pill test fails":** fixed here
  (errata 7). fault-fork-cpu-isolation's full-suite run is also done here.
- **fault-fork-cpu-isolation, "M2 paid-guard":** left for the M2 paid-guard unit.
- **gpu-worker-host, host-pool and engine-wiring:** none were meant for this unit. Theirs are for
  backend-chatterbox, arbiter-hosts, settings, slice-t0 and the owner.

## Follow-ups
- **window2-steps owner (`tools/gpu_window.py` or its test):** fix the flaky
  `test_a_hung_server_is_never_killed` (above). Either close the runner's lease descriptor
  deterministically once a hung server keeps the lease, or let the test wait for the lock.
- **The owner of the fakes (`fake_tts.py`, `fake_asr.py`):** a bare `{{fault:asr_hang}}` doesn't
  hang through the engine (the sidecar's `hang_s` is null, which reads as "no hang"). Mark "for
  ever" in the sidecar (errata 6). `fake_tts._hang` could restore SIGTERM itself too; for now the
  adapter does it.
- **SPEC owner:** fold errata 1–3 into §8.11.4, §9.5.3 and §4.6 step 3: fake waits end without an
  engine; "engine gone" is a drain trigger; a hang restores SIGTERM. Fold 4 into §9.8.3/§9.11 #6
  (a number for "promptly"). Fold 7 into §9.11 #4.
- **m0-fake-exit:** the conftest leftover check now runs in every suite, so its "nothing left
  running" exit check can rely on it.
