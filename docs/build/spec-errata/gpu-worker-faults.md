# gpu-worker-faults: SPEC errata and decisions

Unit: `engine/tests/test_gpu_worker_faults.py` (2026-12-09). Tests only; no engine code changed.

## §8.11.1 "after_call" is unreachable with today's models
- **Problem.** Both registry models have `cancel: "step"`, and `after_call` arises only from a
  "call"-mode model or a library that swallows the stop, which the fake never does.
- **Decision.** The test starts the host through a small launcher that wraps `FakeAdapter.generate`'s
  `ctx` so `step()` does nothing (a library swallowing the exception). The host then ends
  `cancelled`/`after_call` with no output. The host code is untouched.

## §9.5.3 `hang`: "ignoring stdin"
- **Problem.** The fake's `hang` blocks the main thread only; the reader thread still answers
  `cancel` and `ping`. The catalogue says it ignores stdin.
- **Decision.** The test pins what matters for `hung`: SIGUSR1 dumps stacks, SIGTERM and a
  cancel have no effect until the hang ends (the cancel then wins at the next step), no drain.
  It does not assert whether `ping` is answered during a hang.

## §8.10 item 3: `waiting` holder with no holder note
- **Observed.** With no holder note, `holder` in `waiting` is still an object (found from
  `/proc/locks`: pid, app `voxpop`, null purpose), not null; null is only when it cannot be read.
  Tests assert this. A note naming the sister app later produces a `holder` event.

## §8.11.4 drain: lease after the host exits
- **Observed/decided.** The host never unlocks; the test's engine OFD shares the description, so
  the lease stays held after the host exits until the test releases it. Tests assert exactly that.

## Test technique (§9.7.1 "engine SIGKILL", "PDEATHSIG")
- A stand-in engine process starts the host; the test process sets `PR_SET_CHILD_SUBREAPER` for the
  duration so it can read the orphaned host's exit code (4). PDEATHSIG alone is isolated by
  keeping the host's stdin pipe open in the test (no EOF).
