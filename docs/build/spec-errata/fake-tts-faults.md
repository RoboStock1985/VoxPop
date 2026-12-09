# Errata: fake-tts-faults
- §9.5.3 `cuda` at generate/load/prepare: the fraction of steps can fall past the last step (or the wait is zero when VOXPOP_FAKE_SEC_PER_SEC=0), so the fault never fired. Decision: `_steps` fires a pending fail callback after the loop, so `cuda` and `crash` always occur inside the section.
- §9.6.4: SPEC does not say whether a fatal `cuda` writes an `exit` line. Decision: no (the process exits 2 holding the lease, like a kill); every other outcome (success, oom, nan, cancel, load_fail, voice_invalid) writes `exit`. Tests close the open section with `replay_ledger(crashed=...)`.
- §9.5.3 `oom`: a fault placed `at` load no longer fires in generate (fault `at` is respected).
- §9.6.2/§9.6.4: the section is only written when `req_id` is passed to load/prepare/generate (host names it `chatterbox` by default via `FakeTts.host`); VRAM registration happens after load and unload.
- `hang`: SIGTERM is ignored and SIGUSR1 dumps all stacks via faulthandler, installed only on the main thread; after the hang the call carries on normally. `fork` default: real `os.fork()` child sleeps then `_exit(2)`.
