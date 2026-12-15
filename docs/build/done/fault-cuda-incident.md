# Done: fault-cuda-incident (T0 fault test 2)

Built `engine/tests/scenarios/test_fault_cuda_incident.py` (one scenario, ~28 s, in-process on
fakes: `wiring.build` over a throwaway root and lease directory, real `gpu_worker --fake` hosts,
`VOXPOP_FAKE_TIME_SCALE=0.1`, owner attended).

Checks, in order: A (`{{fault:cuda}}`), B, C queued -> A's host exits 2 -> incident note steps
`admission_stopped, host_stop_sent, host_reaped, settle, requeued, breaker, backoff, canary,
resumed` (timestamps ordered; lease kept; host exit 2, no signal; settle `settled`) -> A requeued
with `infra_incidents` 1, `attempt` 1 -> back-off 30 s x scale (k=1) -> canary passes (duration > 0,
rms below 0 dBFS) and is the first section after the fault's, before any line -> B and C done ->
A's re-dispatch (`<item>:2`) is incident 2: quarantined (infra 2), B3 spared, back-off doubles (k=2)
-> line D (`cuda`) is incident 3: B1 trips (`burst` 3), lane `paused`/`breaker`, no back-off, notice
`gpu_paused` ("3 GPU errors within 10 minutes ... a test line runs first"), F queued behind waits ->
`procedure.resume()` runs the canary before F, F completes. Section ledger replays clean (crashed
hosts closed at the next entry).

Tests: `pytest -q tests/scenarios/test_fault_cuda_incident.py` -> 1 passed (3 runs). Full suite:
see the result line at the end of this file.

Decisions and spec mismatches: docs/build/spec-errata/fault-cuda-incident.md (Tier 1 means one GPU
host and CPU NQ placement; one more fault line, not two; in-process because no route records
`last_user_action_at`).

Follow-ups: for the wiring/routes owner: record `last_user_action_at` and pass it to `wire_gpu`
(a live engine is always "unattended", so B2 trips at the second incident). None from slice-t0
were meant for this unit.
