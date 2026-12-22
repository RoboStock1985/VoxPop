# Errata: worker-orphans (SPEC §8.3 step 4, §8.11.4, §4.6 step 3, §9.5.3, §9.8.3, §10.4.4)

1. **A fake `hang` outlives a dead engine for ever (§9.5.3 against §4.6 step 3 and §10.4.4).**
   - §9.5.3: `hang` blocks for its value, "for ever" by default (the fake sleeps 10**9 s), and
     ignores cancel, SIGTERM and stdin.
   - §4.6 step 3 and §10.4.4: a hung host whose engine has gone "drains when the engine has
     exited (PDEATHSIG)".
   - These can't both hold. With the engine gone, nothing can end a fake hang: PDEATHSIG's
     SIGTERM is ignored, stdin EOF is ignored, and nobody is left to kill it. This is how five fake
     `gpu_worker --host chatterbox --home /tmp/vp-test-*` hosts were still running about an hour
     later on 2026-12-15. They were hung in-process-engine tests whose pytest died or was stopped
     mid-hang. Their parent was PID 1, and they ignored SIGTERM.
   - The CPU NQ worker's `asr_hang` had the same problem. It doesn't ignore SIGTERM, but its
     sleep never checks for a stop.
   - **Decision:** in fake mode, every long wait of the fake TTS and the fake ASR ends once the
     host's engine is gone. A wait sleeps in slices of up to 0.25 s and checks
     `protocol.sleep_unless_orphaned`. The engine is gone when `getppid()` is 1, or differs from
     `VOXPOP_PARENT_PID` (`parent_is_gone`, the §10.4.6 definition).
   - The host then drains as §8.11.4 says, and exits 4. It takes the lease if it had a section,
     which a dead engine's host already holds through its own OFD. Then it unloads.
   - **While the engine lives, nothing changes.** A hang still ignores cancel, SIGTERM and stdin,
     and the hung-host tests (§9.11 #5) are unchanged.
   - A real host has no such wait: its stuck call returns, or it doesn't.
2. **A hang never restores SIGTERM (§9.5.3, §8.11.5).**
   - `fake_tts._hang` sets SIGTERM to `SIG_IGN` and leaves it there. After a `hang=<s>` that ends
     while the engine lives (the "Keep waiting" variant), the host would ignore SIGTERM for the
     rest of its life, including PDEATHSIG and the owner's Stop it.
   - **Decision:** `gpu_worker.FakeAdapter.generate` restores the SIGTERM handler that was in
     place before the call. A SIGTERM that arrived during the hang stays ignored, as §9.5.3 says.
   - `fake_tts.py` isn't this unit's file, so the fix sits at the adapter.
3. **"The engine is gone" is a drain trigger too (§8.11.4, §8.3 step 4).**
   - §8.11.4 lists SIGTERM, SIGINT, stdin EOF and a failed event write. All of them can be missed:
     - PDEATHSIG's SIGTERM is ignored during a hang;
     - PDEATHSIG fires when the forking *thread* exits, not the engine;
     - stdin gives no EOF while another process still holds the pipe's write end;
     - an event write can't fail while nobody writes.
   - **Decision:** every host started through `protocol.serve` runs a daemon thread
     (`watch_engine`, every 0.25 s) that calls `request_drain("the engine is gone")` once
     `parent_is_gone()` is true. This is §10.4.6's definition of "the engine is gone". It's
     defence in depth; PDEATHSIG and EOF normally come first.
   - It is a no-op during `shutdown`, because `request_drain` ignores it then. In-process
     `HostLoop` tests don't start the thread.
4. **"Promptly" has no number.**
   - SPEC says hosts drain on the engine's death, but gives no deadline. §8.11.4 says a host with
     no CUDA context exits "at once"; a fake drain takes well under a second.
   - **Decision:** `tests/test_worker_orphans.py` allows `DRAIN_DEADLINE_S = 10 s` from the
     engine's SIGKILL until every worker of its home is gone. The slack is for a machine running
     other suites at the same time.
5. **§9.8.3's "a test fails if any process of its home is left" was not enforced suite-wide.**
   - Only a few tests called `procs.assert_none_left`.
   - **Decision:** `tests/conftest.py` remembers every root made through
     `tests.helpers.roots.make_root` (the `vp_root` fixture, `LiveEngine`, and the rest).
   - After each test, every process of a root that test made (argv `--home` inside it, or
     `VOXPOP_OWNER_HOME` inside it) must be gone within 5 s. Otherwise the test fails, and only
     then are the fake ones SIGKILLed (§9.1 rule 6). A test that has already failed only gets the
     clean-up.
   - At the end of the session, all of this session's roots are checked once more, with a 2 s
     grace. A leftover there makes the session's exit status 1, and both checks list their
     findings under "leftover test processes".
   - Other sessions' roots are never matched, so suites running at the same time don't interfere.
6. **A bare `{{fault:asr_hang}}` doesn't hang through the engine (§9.5.3: "seconds (for ever)").**
   - The fake TTS writes `asr.hang_s = null` into the sidecar for a bare token.
     `fake_asr._asr_state` then reads `hang` as `hang_s is not None`, which is false.
   - The NQ check command carries no `fault` field, so only the sidecar counts.
   - **Not fixed here:** `fake_tts.py` and `fake_asr.py` aren't this unit's files. The test uses
     `{{fault:asr_hang=3600}}` instead. It is a follow-up for the owner of the fakes.
7. **Poison-pill request ids (§1.2.3 and §9.11 #4, against fault-vram-poison's erratum).**
   - `fault-vram-poison` recorded that both dispatches of P are `<item>:1`, because an
     infrastructure requeue kept the content attempt. Its test asserted that.
   - SPEC §1.2.3 says the id is `<work item id>:<n>`, with n counting the item's dispatches from
     1. §9.11 #4 says "`<item>:1` and `<item>:2`". `scheduler.req_id` and `test_fault_cuda_incident`
     (which waits for `<a>:2`) both do this now.
   - So the poison-pill test failed on every run: `fault-hung-host` and `fault-fork-cpu-isolation`
     both reported it.
   - **Decision:** SPEC is right. The test now expects `[<p>:1, <p>:2]` (it is in this unit's
     files, and the required scenario run includes it). fault-vram-poison's erratum is withdrawn.
8. **A dev engine outlives a killed test process (§4.6, §9.8.3).**
   - §4.6 ends an engine on stdin EOF only with `--launcher-stdin`. `LiveEngine` runs
     `--dev-no-auth`, which can't take `--launcher-stdin`.
   - So when a test process was killed (a stopped run, a tool timeout), its dev engine stayed up.
     It held its port, and kept its workers alive, because their engine still lived.
   - Checked on the original helper: after the test process was SIGKILLed, the engine was still
     running 10 s later.
   - **Decision (test harness only):** `tests/helpers/live_engine.py` starts the engine through a
     one-line `python -c` that sets `PR_SET_PDEATHSIG(SIGTERM)`, then `execv`s the unchanged
     engine command, with the same pid and argv. It exits 3 if the test process is already gone.
     SIGTERM is the engine's ordinary shutdown (§4.6), which stops its hosts.
   - With this, a SIGKILLed test process takes its engine and workers down within about 1 s.
   - The engine itself is unchanged.
9. **Where SPEC deliberately keeps a worker alive. Kept as written; the tests clean up.**
   - **A hung host is never killed while its engine lives** (§10.4.2, §10.4.4). The tests that
     hang a fake end it themselves (§9.1 rule 6): `test_fault_hung_host`, the hang tests in
     `test_host_pool`, `test_worker_client`, `test_gpu_window` and `test_arbiter_hosts`.
   - **A drain whose engine has gone waits for the lease for as long as another app holds it**
     (§10.4.6). A test that plays another app (`tests/helpers/lease_holder.py`, a bounded
     `--hold-s`) releases the lease itself. The conftest check flags anything left, because
     `lease_holder` has `--home` in its argv.
   - **A fake `fork` child lives its own N seconds** (§9.11 #7: the engine never signals it). It
     isn't a worker, but its argv is its host's, so the conftest check matches it.
     `test_fault_forked_child` ends it itself.
   - With the fix, none of these outlives its engine for long. Once the engine is gone, the hang
     ends. After that, the lease is held only by a live foreign holder, or by a hung host that
     drains in turn.
